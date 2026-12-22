"""چک ثبت‌شده در دریافت/پرداخت پاس نمی‌شود و سند متوازن می‌ماند."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.responses import ApiError
from app.services.check_allocation_service import (
    PERSON_REVERSAL_FLAG,
    add_receipt_payment_check_allocation_adjustments,
    check_settlement_total,
    link_allocated_checks,
    release_document_check_allocations,
)
from app.services.invoice_service import _is_account_payment_line, _sum_receipt_doc_payments_for_invoice
from adapters.db.models.check import CheckStatus, CheckType
from adapters.db.models.document import Document
from adapters.db.models.document_line import DocumentLine


class _Session:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    def flush(self):
        return None


def _line(**kwargs) -> DocumentLine:
    line = DocumentLine()
    for key, value in kwargs.items():
        setattr(line, key, value)
    return line


def test_check_settlement_total_ignores_cash():
    total = check_settlement_total([
        {"transaction_type": "bank", "amount": 40},
        {"transaction_type": "check", "check_id": 7, "amount": 60},
        {"transaction_type": "check_expense", "check_id": 8, "amount": "15"},
    ])
    assert total == Decimal("75")


def test_payment_allocation_offsets_person_and_notes():
    db = _Session()
    document = SimpleNamespace(id=11, business_id=3)
    person_account = SimpleNamespace(id=20201)
    notes_account = SimpleNamespace(id=20202)

    add_receipt_payment_check_allocation_adjustments(
        db,
        document,
        is_receipt=False,
        person_lines=[{"person_id": 9, "amount": 100}],
        account_lines=[{"transaction_type": "check", "check_id": 4, "amount": 100}],
        get_fixed_account=lambda _db, code: notes_account,
        get_person_account=lambda *_args, **_kwargs: person_account,
        is_person_receivable=False,
    )

    assert len(db.added) == 2
    reversal, offset = db.added
    assert reversal.person_id == 9
    assert reversal.debit == 0
    assert reversal.credit == Decimal("100")
    assert reversal.extra_info[PERSON_REVERSAL_FLAG] is True
    assert offset.check_id is None
    assert offset.credit == Decimal("100")
    assert offset.extra_info["is_check_allocation_offset"] is True


def test_link_allocated_checks_keeps_issued_status(monkeypatch):
    monkeypatch.setattr(
        "app.services.check_allocation_service.check_linked_to_other_document",
        lambda *_args, **_kwargs: False,
    )
    check = SimpleNamespace(id=4, status=CheckStatus.TRANSFERRED_ISSUED, last_action_document_id=None, type=CheckType.TRANSFERRED)

    class Query:
        def filter(self, *_args, **_kwargs):
            return self

        def first(self):
            return check

    class Db:
        def query(self, *_args, **_kwargs):
            return Query()

    document = SimpleNamespace(id=20, document_type="payment")
    link_allocated_checks(Db(), document, [{"transaction_type": "check", "check_id": 4, "amount": 10}])
    assert check.status == CheckStatus.TRANSFERRED_ISSUED
    assert check.last_action_document_id == 20


def test_link_allocated_checks_rejects_cleared(monkeypatch):
    monkeypatch.setattr(
        "app.services.check_allocation_service.check_linked_to_other_document",
        lambda *_args, **_kwargs: False,
    )
    check = SimpleNamespace(id=4, status=CheckStatus.CLEARED, last_action_document_id=None, type=CheckType.TRANSFERRED)

    class Query:
        def filter(self, *_args, **_kwargs):
            return self

        def first(self):
            return check

    class Db:
        def query(self, *_args, **_kwargs):
            return Query()

    with pytest.raises(ApiError) as exc:
        link_allocated_checks(
            Db(),
            SimpleNamespace(id=20, document_type="payment"),
            [{"transaction_type": "check", "check_id": 4, "amount": 10}],
        )
    assert exc.value.code == "CHECK_STATUS_INVALID"


def test_link_allocated_checks_rejects_reuse(monkeypatch):
    monkeypatch.setattr(
        "app.services.check_allocation_service.check_linked_to_other_document",
        lambda *_args, **_kwargs: True,
    )
    check = SimpleNamespace(
        id=4,
        status=CheckStatus.TRANSFERRED_ISSUED,
        last_action_document_id=None,
        type=CheckType.TRANSFERRED,
    )

    class Query:
        def filter(self, *_args, **_kwargs):
            return self

        def first(self):
            return check

    class Db:
        def query(self, *_args, **_kwargs):
            return Query()

    with pytest.raises(ApiError) as exc:
        link_allocated_checks(
            Db(),
            SimpleNamespace(id=21, document_type="payment"),
            [{"transaction_type": "check", "check_id": 4, "amount": 10}],
        )
    assert exc.value.code == "CHECK_ALREADY_LINKED"


def test_expense_allocation_marks_received_check_endorsed(monkeypatch):
    monkeypatch.setattr(
        "app.services.check_allocation_service.check_linked_to_other_document",
        lambda *_args, **_kwargs: False,
    )
    check = SimpleNamespace(
        id=8,
        status=CheckStatus.RECEIVED_ON_HAND,
        last_action_document_id=None,
        type=CheckType.RECEIVED,
    )

    class Query:
        def filter(self, *_args, **_kwargs):
            return self

        def first(self):
            return check

    class Db:
        def query(self, *_args, **_kwargs):
            return Query()

    link_allocated_checks(
        Db(),
        SimpleNamespace(id=30, document_type="expense"),
        [{"transaction_type": "check", "check_id": 8, "amount": 10}],
    )
    assert check.status == CheckStatus.ENDORSED
    assert check.last_action_document_id == 30
    assert check.current_holder_id is None


def test_link_allocated_checks_rejects_bounced(monkeypatch):
    monkeypatch.setattr(
        "app.services.check_allocation_service.check_linked_to_other_document",
        lambda *_args, **_kwargs: False,
    )
    check = SimpleNamespace(
        id=4,
        status=CheckStatus.BOUNCED,
        last_action_document_id=None,
        type=CheckType.RECEIVED,
    )

    class Query:
        def filter(self, *_args, **_kwargs):
            return self

        def first(self):
            return check

    class Db:
        def query(self, *_args, **_kwargs):
            return Query()

    with pytest.raises(ApiError) as exc:
        link_allocated_checks(
            Db(),
            SimpleNamespace(id=22, document_type="receipt"),
            [{"transaction_type": "check", "check_id": 4, "amount": 10}],
        )
    assert exc.value.code == "CHECK_STATUS_INVALID"


def test_default_check_action_date_moves_into_current_year(monkeypatch):
    from datetime import date
    from app.services import check_service

    fiscal_year = SimpleNamespace(start_date=date(2026, 3, 21), end_date=date(2027, 3, 20))
    monkeypatch.setattr(check_service, "_get_business_fiscal_year", lambda *_args, **_kwargs: fiscal_year)
    monkeypatch.setattr(check_service, "date", date)

    resolved = check_service._resolve_check_action_date(None, 1, date(2025, 12, 1), explicit=False)
    assert fiscal_year.start_date <= resolved <= fiscal_year.end_date

    with pytest.raises(ApiError) as exc:
        check_service._resolve_check_action_date(None, 1, date(2025, 12, 1), explicit=True)
    assert exc.value.code == "CHECK_DATE_OUTSIDE_FISCAL_YEAR"


def test_receipt_payment_voided_when_check_bounced():
    from app.services.check_allocation_service import receipt_payment_voided_by_check

    doc = SimpleNamespace(lines=[SimpleNamespace(check_id=9)])

    class Query:
        def filter(self, *_args, **_kwargs):
            return self

        def all(self):
            return [(CheckStatus.BOUNCED,)]

    class Db:
        def query(self, *_args, **_kwargs):
            return Query()

    assert receipt_payment_voided_by_check(Db(), doc) is True


def test_release_restores_received_check_spent_on_expense():
    check = SimpleNamespace(
        id=8,
        type=CheckType.RECEIVED,
        status=CheckStatus.ENDORSED,
        last_action_document_id=30,
        current_holder_type="PERSON",
        current_holder_id=4,
    )

    class Query:
        def join(self, *_args, **_kwargs):
            return self

        def filter(self, *_args, **_kwargs):
            return self

        def all(self):
            return [check]

    class Db:
        def query(self, *_args, **_kwargs):
            return Query()

    release_document_check_allocations(Db(), 30)
    assert check.status == CheckStatus.RECEIVED_ON_HAND
    assert check.last_action_document_id is None
    assert check.current_holder_id is None


def test_invoice_remaining_ignores_check_reversal_and_offset():
    reversal = _line(
        person_id=5,
        debit=Decimal("100"),
        credit=Decimal(0),
        extra_info={"invoice_id": 42, "is_check_person_reversal": True},
    )
    person = _line(
        person_id=5,
        debit=Decimal("100"),
        credit=Decimal(0),
        extra_info={"invoice_id": 42},
    )
    offset = _line(
        person_id=None,
        debit=Decimal(0),
        credit=Decimal("100"),
        extra_info={"is_check_allocation_offset": True, "transaction_type": "check"},
    )
    check_line = _line(
        person_id=None,
        check_id=4,
        debit=Decimal("100"),
        credit=Decimal(0),
        extra_info={"transaction_type": "check", "is_check_allocation": True},
    )
    doc = Document()
    doc.extra_info = {}
    doc.lines = [person, reversal, offset, check_line]
    assert _is_account_payment_line(offset) is False
    assert _is_account_payment_line(check_line) is True
    assert _sum_receipt_doc_payments_for_invoice(doc, 42, via_person_line=True) == Decimal("100")
