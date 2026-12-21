"""افتتاحیه باید ماندهٔ اول دوره باشد، نه گردش دوره."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from adapters.db import models
from adapters.db.models.business import BusinessField, BusinessType
from adapters.db.models.warehouse_document import WarehouseDocument
from app.core.responses import ApiError
from app.services.bank_account_service import get_bank_accounts_turnover_report
from app.services.cash_flow_report_service import get_cash_flow_report
from app.services.cash_register_service import get_cash_petty_turnover_report
from app.services.opening_balance_service import _validate_opening_balance_permanent_accounts
from app.services.person_service import get_people_transactions_report
from app.services.pnl_service import get_pnl_period_report
from app.services.product_service import get_item_movements_report
from app.services.warehouse_reports_service import _is_opening_balance_warehouse_doc

FY_START = date(2026, 3, 21)
FY_END = date(2027, 3, 20)
OPENING = Decimal("7000000")
PERIOD = Decimal("100000")


def _session(table_names):
    engine = create_engine("sqlite://")
    models.Base.metadata.create_all(
        engine, tables=[models.Base.metadata.tables[name] for name in table_names]
    )
    return engine


@pytest.fixture
def db():
    engine = _session(
        (
            "businesses",
            "currencies",
            "fiscal_years",
            "accounts",
            "documents",
            "document_lines",
            "bank_accounts",
            "cash_registers",
            "petty_cash",
            "persons",
            "person_bank_accounts",
            "person_social_contacts",
            "person_groups",
            "products",
            "categories",
            "warehouse_documents",
            "warehouse_document_lines",
            "invoice_item_lines",
        )
    )
    with Session(engine, autoflush=False) as session:
        session.add_all(
            [
                models.Business(
                    id=1,
                    name="Test",
                    business_type=BusinessType.SHOP,
                    business_field=BusinessField.TRADING,
                    owner_id=1,
                    default_currency_id=1,
                ),
                models.Currency(id=1, name="Rial", title="Rial", symbol="IRR", code="IRR"),
                models.FiscalYear(
                    id=1,
                    business_id=1,
                    title="1405",
                    is_last=True,
                    start_date=FY_START,
                    end_date=FY_END,
                ),
                models.Account(id=10, business_id=1, code="10203", name="بانک", account_type="bank"),
                models.Account(
                    id=20,
                    business_id=1,
                    code="30101",
                    name="سرمایه",
                    account_type="accounting_document",
                ),
                models.Account(
                    id=30,
                    business_id=1,
                    code="10401",
                    name="دریافتنی",
                    account_type="person",
                ),
                models.Account(
                    id=40,
                    business_id=1,
                    code="50001",
                    name="فروش",
                    account_type="accounting_document",
                ),
                models.Account(
                    id=50,
                    business_id=1,
                    code="70201",
                    name="هزینه اداری",
                    account_type="accounting_document",
                ),
                models.Account(
                    id=60,
                    business_id=1,
                    code="10202",
                    name="صندوق",
                    account_type="cash_register",
                ),
                models.BankAccount(
                    id=1,
                    business_id=1,
                    name="بانک ملت",
                    code="100",
                    currency_id=1,
                ),
                models.CashRegister(
                    id=1,
                    business_id=1,
                    name="صندوق اصلی",
                    code="100",
                    currency_id=1,
                ),
                models.Person(
                    id=1,
                    business_id=1,
                    alias_name="مشتری یک",
                    person_types='["مشتری"]',
                    code=1001,
                ),
                models.Product(
                    id=1,
                    business_id=1,
                    code="P1",
                    name="کالا",
                    track_inventory=True,
                    main_unit="عدد",
                ),
                models.Document(
                    id=1,
                    code="OB-1",
                    business_id=1,
                    fiscal_year_id=1,
                    currency_id=1,
                    created_by_user_id=1,
                    document_date=FY_START,
                    document_type="opening_balance",
                    description="افتتاحیه",
                ),
                models.DocumentLine(
                    document_id=1,
                    account_id=10,
                    bank_account_id=1,
                    debit=OPENING,
                    credit=Decimal("0"),
                    debit_base=OPENING,
                    credit_base=Decimal("0"),
                ),
                models.DocumentLine(
                    document_id=1,
                    account_id=60,
                    cash_register_id=1,
                    debit=OPENING,
                    credit=Decimal("0"),
                    debit_base=OPENING,
                    credit_base=Decimal("0"),
                ),
                models.DocumentLine(
                    document_id=1,
                    account_id=30,
                    person_id=1,
                    debit=OPENING,
                    credit=Decimal("0"),
                    debit_base=OPENING,
                    credit_base=Decimal("0"),
                ),
                models.DocumentLine(
                    document_id=1,
                    account_id=20,
                    debit=Decimal("0"),
                    credit=OPENING * 3,
                    debit_base=Decimal("0"),
                    credit_base=OPENING * 3,
                ),
                models.DocumentLine(
                    document_id=1,
                    product_id=1,
                    quantity=Decimal("10"),
                    debit=Decimal("0"),
                    credit=Decimal("0"),
                    extra_info={"movement": "in", "warehouse_id": 1},
                ),
                models.Document(
                    id=2,
                    code="REC-1",
                    business_id=1,
                    fiscal_year_id=1,
                    currency_id=1,
                    created_by_user_id=1,
                    document_date=date(2026, 6, 1),
                    document_type="receipt",
                    description="دریافت دوره",
                ),
                models.DocumentLine(
                    document_id=2,
                    account_id=10,
                    bank_account_id=1,
                    debit=PERIOD,
                    credit=Decimal("0"),
                    debit_base=PERIOD,
                    credit_base=Decimal("0"),
                ),
                models.DocumentLine(
                    document_id=2,
                    account_id=60,
                    cash_register_id=1,
                    debit=PERIOD,
                    credit=Decimal("0"),
                    debit_base=PERIOD,
                    credit_base=Decimal("0"),
                ),
                models.DocumentLine(
                    document_id=2,
                    account_id=30,
                    person_id=1,
                    credit=PERIOD,
                    debit=Decimal("0"),
                    credit_base=PERIOD,
                    debit_base=Decimal("0"),
                ),
                models.Document(
                    id=3,
                    code="SAL-1",
                    business_id=1,
                    fiscal_year_id=1,
                    currency_id=1,
                    created_by_user_id=1,
                    document_date=date(2026, 7, 1),
                    document_type="invoice_sales",
                ),
                models.DocumentLine(
                    document_id=3,
                    account_id=40,
                    credit=PERIOD,
                    debit=Decimal("0"),
                    credit_base=PERIOD,
                    debit_base=Decimal("0"),
                ),
                models.DocumentLine(
                    document_id=3,
                    account_id=30,
                    person_id=1,
                    debit=PERIOD,
                    credit=Decimal("0"),
                    debit_base=PERIOD,
                    credit_base=Decimal("0"),
                ),
            ]
        )
        session.flush()
        yield session
    engine.dispose()


def test_cash_flow_puts_opening_cash_in_opening_not_operating(db):
    report = get_cash_flow_report(
        db,
        1,
        fiscal_year_id=1,
        date_from=FY_START.isoformat(),
        date_to=FY_END.isoformat(),
        include_indirect=False,
    )
    assert report["opening_cash"] == float(OPENING * 2)
    assert report["net_change"] == float(PERIOD * 2)
    assert report["closing_cash"] == float(OPENING * 2 + PERIOD * 2)
    assert report["sections"]["operating"]["inflows"] == float(PERIOD * 2)
    assert all(row["document_type"] != "opening_balance" for row in report["by_document_type"])


def test_bank_turnover_excludes_opening_from_period_deposit(db):
    report = get_bank_accounts_turnover_report(
        db,
        1,
        fiscal_year_id=1,
        date_from=FY_START.isoformat(),
        date_to=FY_END.isoformat(),
        skip=0,
        take=50,
    )
    assert report["summary"]["opening_balance"] == float(OPENING)
    assert report["summary"]["total_deposit"] == float(PERIOD)
    assert report["summary"]["current_balance"] == float(OPENING + PERIOD)
    assert [item["document_code"] for item in report["items"]] == ["REC-1"]


def test_cash_turnover_excludes_opening_from_period_deposit(db):
    report = get_cash_petty_turnover_report(
        db,
        1,
        fiscal_year_id=1,
        date_from=FY_START.isoformat(),
        date_to=FY_END.isoformat(),
        skip=0,
        take=50,
    )
    assert report["summary"]["opening_balance"] == float(OPENING)
    assert report["summary"]["total_deposit"] == float(PERIOD)
    assert report["summary"]["current_balance"] == float(OPENING + PERIOD)
    assert all(item["document_type"] != "opening_balance" for item in report["items"])


def test_people_transactions_treat_opening_as_beginning(db):
    report = get_people_transactions_report(
        db,
        1,
        fiscal_year_id=1,
        date_from=FY_START.isoformat(),
        date_to=FY_END.isoformat(),
        person_ids=[1],
        skip=0,
        take=50,
    )
    assert report["summary"]["opening_debit"] == float(OPENING)
    assert report["summary"]["opening_credit"] == 0.0
    assert all(item["document_type"] != "opening_balance" for item in report["items"])
    last = report["items"][-1]
    assert last["running_balance"] == float(-OPENING)


def test_pnl_ignores_opening_balance_document(db):
    ob_sales = models.DocumentLine(
        document_id=1,
        account_id=40,
        credit=Decimal("999999"),
        debit=Decimal("0"),
        credit_base=Decimal("999999"),
        debit_base=Decimal("0"),
    )
    db.add(ob_sales)
    db.flush()
    report = get_pnl_period_report(
        db,
        business_id=1,
        fiscal_year_id=1,
        date_from=FY_START.isoformat(),
        date_to=FY_END.isoformat(),
        include_zero_balance=True,
        skip=0,
        take=50,
    )
    assert report["summary"]["total_sales"] == float(PERIOD)
    assert report["summary"]["total_sales"] != float(PERIOD + 999999)


def test_item_movements_count_opening_stock_not_period_in(db):
    report = get_item_movements_report(
        db,
        1,
        fiscal_year_id=1,
        date_from=FY_START.isoformat(),
        date_to=FY_END.isoformat(),
        include_zero_balance=True,
        skip=0,
        take=50,
    )
    by_id = {item["product_id"]: item for item in report["items"]}
    assert by_id[1]["opening_balance"] == 10.0
    assert by_id[1]["total_in"] == 0.0
    assert by_id[1]["closing_balance"] == 10.0


def test_temporary_pnl_accounts_rejected_on_opening_balance(db):
    with pytest.raises(ApiError) as err:
        _validate_opening_balance_permanent_accounts(db, [50])
    assert err.value.code == "OPENING_BALANCE_TEMPORARY_ACCOUNT"
    _validate_opening_balance_permanent_accounts(db, [10, 20, 30])


def test_warehouse_opening_docs_are_detected():
    assert _is_opening_balance_warehouse_doc(
        WarehouseDocument(source_type="opening_balance", extra_info={})
    )
    assert _is_opening_balance_warehouse_doc(
        WarehouseDocument(source_type="manual", extra_info={"opening_balance_sync": True})
    )
    assert not _is_opening_balance_warehouse_doc(
        WarehouseDocument(source_type="invoice", extra_info={})
    )
