"""انتقال مانده پایان سال باید بانک/صندوق بدون شناسه و مانده اشخاص را یک‌بار و کامل بیاورد."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from adapters.db import models
from adapters.db.models.business import BusinessField, BusinessType
from app.services.year_end_closing_service import (
    _create_opening_balance_for_new_fiscal_year,
    _is_person_control_account_code,
    _is_treasury_gl_account_code,
)

OLD_START = date(2025, 3, 21)
OLD_END = date(2026, 3, 20)
NEW_START = date(2026, 3, 21)
NEW_END = date(2027, 3, 20)


def test_person_and_treasury_account_code_helpers():
    assert _is_person_control_account_code("10401")
    assert _is_person_control_account_code("20201")
    assert not _is_person_control_account_code("20305")
    assert _is_treasury_gl_account_code("10203")
    assert not _is_treasury_gl_account_code("70902")


@pytest.fixture
def carry_db():
    engine = create_engine("sqlite://")
    tables = (
        models.User,
        models.Business,
        models.Currency,
        models.FiscalYear,
        models.Account,
        models.Person,
        models.Product,
        models.Warehouse,
        models.BankAccount,
        models.CashRegister,
        models.Document,
        models.DocumentLine,
        models.WarehouseDocument,
    )
    with engine.begin() as connection:
        for model in tables:
            connection.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
    with Session(engine, autoflush=False, expire_on_commit=False) as db:
        db.add_all(
            [
                models.User(
                    id=1,
                    first_name="Test",
                    last_name="Owner",
                    password_hash="fixture",
                    referral_code="YECF01",
                ),
                models.Currency(id=1, name="Rial", title="Rial", code="IRR", symbol="IRR"),
                models.Business(
                    id=1,
                    name="Carry Co",
                    owner_id=1,
                    default_currency_id=1,
                    business_type=BusinessType.SHOP,
                    business_field=BusinessField.TRADING,
                ),
                models.FiscalYear(
                    id=1,
                    business_id=1,
                    title="1404",
                    start_date=OLD_START,
                    end_date=OLD_END,
                    is_last=False,
                ),
                models.FiscalYear(
                    id=2,
                    business_id=1,
                    title="1405",
                    start_date=NEW_START,
                    end_date=NEW_END,
                    is_last=True,
                ),
                models.Account(id=1, business_id=None, code="10201", name="تنخواه", account_type="asset"),
                models.Account(id=2, business_id=None, code="10202", name="صندوق", account_type="asset"),
                models.Account(id=3, business_id=None, code="10203", name="بانک", account_type="asset"),
                models.Account(id=4, business_id=None, code="10401", name="دریافتنی", account_type="asset"),
                models.Account(id=5, business_id=None, code="12101", name="موجودی کالا", account_type="asset"),
                models.Account(id=6, business_id=None, code="13101", name="بدهکاران تجاری", account_type="asset"),
                models.Account(id=7, business_id=None, code="20201", name="پرداختنی", account_type="liability"),
                models.Account(id=8, business_id=None, code="20305", name="حقوق پرداختنی", account_type="liability"),
                models.Account(id=9, business_id=None, code="21101", name="بستانکاران تجاری", account_type="liability"),
                models.Account(id=10, business_id=None, code="30101", name="سرمایه", account_type="equity"),
                models.Account(id=11, business_id=None, code="30106", name="سنواتی", account_type="equity"),
                models.Person(id=1, business_id=1, alias_name="مشتری", person_types='["مشتری"]'),
                models.Person(id=2, business_id=1, alias_name="تامین کننده", person_types='["تامین‌کننده"]'),
                models.Person(id=3, business_id=1, alias_name="کارمند", person_types='["کارمند"]'),
                models.BankAccount(id=1, business_id=1, name="بانک اصلی", currency_id=1),
                models.CashRegister(id=1, business_id=1, name="صندوق اصلی", currency_id=1),
                models.Document(
                    id=1,
                    business_id=1,
                    fiscal_year_id=1,
                    currency_id=1,
                    created_by_user_id=1,
                    code="OPEN-1404",
                    document_type="manual",
                    document_date=OLD_START,
                    is_proforma=False,
                ),
            ]
        )
        db.add_all(
            [
                # بانک و صندوق بدون شناسه خزانه باید در افتتاحیه بمانند.
                models.DocumentLine(document_id=1, account_id=3, debit=1000, credit=0),
                models.DocumentLine(document_id=1, account_id=2, debit=300, credit=0),
                # گردش خزانه دارای شناسه جدا منتقل می‌شود.
                models.DocumentLine(document_id=1, account_id=3, bank_account_id=1, debit=0, credit=200),
                models.DocumentLine(document_id=1, account_id=4, person_id=1, debit=500, credit=0),
                models.DocumentLine(document_id=1, account_id=7, debit=0, credit=100),
                models.DocumentLine(document_id=1, account_id=7, person_id=2, debit=0, credit=400),
                # شخص روی حقوق پرداختنی نباید دوباره به حساب اشخاص برود.
                models.DocumentLine(document_id=1, account_id=8, person_id=3, debit=0, credit=250),
                models.DocumentLine(document_id=1, account_id=10, debit=0, credit=850),
            ]
        )
        db.commit()
        yield db
    engine.dispose()


def _opening_lines(db: Session):
    opening = (
        db.query(models.Document)
        .filter(
            models.Document.business_id == 1,
            models.Document.fiscal_year_id == 2,
            models.Document.document_type == "opening_balance",
        )
        .one()
    )
    return opening, db.query(models.DocumentLine).filter(models.DocumentLine.document_id == opening.id).all()


def test_year_end_opening_keeps_untagged_treasury_and_skips_payroll_persons(carry_db):
    db = carry_db
    _create_opening_balance_for_new_fiscal_year(
        db,
        business_id=1,
        old_fiscal_year_id=1,
        new_fiscal_year_id=2,
        user_id=1,
        currency_id=1,
    )
    opening, lines = _opening_lines(db)

    bank_lines = [line for line in lines if line.account_id == 3]
    cash_lines = [line for line in lines if line.account_id == 2]
    assert sum((line.debit or 0) - (line.credit or 0) for line in bank_lines) == Decimal("800")
    assert any(line.bank_account_id is None and line.debit == Decimal("1000") for line in bank_lines)
    assert any(line.bank_account_id == 1 and line.credit == Decimal("200") for line in bank_lines)
    assert sum((line.debit or 0) - (line.credit or 0) for line in cash_lines) == Decimal("300")

    person_lines = [line for line in lines if line.person_id is not None]
    assert {(line.person_id, line.account_id, line.debit, line.credit) for line in person_lines} == {
        (1, 4, Decimal("500"), Decimal("0")),
        (2, 7, Decimal("0"), Decimal("400")),
    }
    assert not any(line.person_id == 3 for line in lines)
    assert not any(line.account_id in {6, 9} for line in lines)

    payroll = [line for line in lines if line.account_id == 8]
    assert len(payroll) == 1
    assert payroll[0].credit == Decimal("250")
    assert payroll[0].person_id is None

    payable_remainder = [
        line for line in lines if line.account_id == 7 and line.person_id is None
    ]
    assert len(payable_remainder) == 1
    assert payable_remainder[0].credit == Decimal("100")

    plug = [
        line
        for line in lines
        if line.account_id == 11 and (line.description or "").startswith("بستن اختلاف")
    ]
    assert plug == []
    assert sum(line.debit or 0 for line in lines) == sum(line.credit or 0 for line in lines)
    assert opening.extra_info["posted"] is True
