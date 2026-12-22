"""تسویه با چکِ از قبل ثبت‌شده: تخصیص بدون پاس بانکی و بدون دوباره‌کاری مانده شخص."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

from adapters.db.models.account import Account
from adapters.db.models.check import Check, CheckStatus, CheckType, HolderType
from adapters.db.models.document import Document
from adapters.db.models.document_line import DocumentLine
from app.core.responses import ApiError

PERSON_REVERSAL_FLAG = "is_check_person_reversal"
ALLOCATION_OFFSET_FLAG = "is_check_allocation_offset"
ALLOCATION_LINE_FLAG = "is_check_allocation"

OPEN_ALLOCATION_STATUSES = {
    CheckStatus.RECEIVED_ON_HAND,
    CheckStatus.TRANSFERRED_ISSUED,
}
VOID_SETTLEMENT_STATUSES = {
    CheckStatus.BOUNCED,
    CheckStatus.RETURNED,
}
BLOCKING_MUTATION_STATUSES = {
    CheckStatus.CLEARED,
    CheckStatus.DEPOSITED,
}


def _as_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or 0))
    except Exception:
        return Decimal(0)


def _line_flag(line: DocumentLine, flag: str) -> bool:
    extra = line.extra_info or {}
    return bool(extra.get(flag))


def is_check_transaction(account_line: Dict[str, Any]) -> bool:
    ttype = str(account_line.get("transaction_type") or "").strip().lower()
    return ttype in ("check", "check_expense") and bool(account_line.get("check_id"))


def check_settlement_total(account_lines: Iterable[Dict[str, Any]]) -> Decimal:
    total = Decimal(0)
    for line in account_lines or []:
        if is_check_transaction(line):
            total += _as_decimal(line.get("amount"))
    return total


def linked_checks_block_document_mutation(db: Session, document_id: int) -> bool:
    rows = (
        db.query(Check.status)
        .join(DocumentLine, DocumentLine.check_id == Check.id)
        .filter(DocumentLine.document_id == int(document_id))
        .all()
    )
    return any(status in BLOCKING_MUTATION_STATUSES for (status,) in rows)


def receipt_payment_voided_by_check(db: Session, document: Document) -> bool:
    """اگر چک سند برگشت یا عودت خورده باشد، آن دریافت/پرداخت دیگر فاکتور را تسویه نمی‌کند."""
    check_ids = {
        int(line.check_id)
        for line in (getattr(document, "lines", None) or [])
        if getattr(line, "check_id", None)
    }
    if not check_ids:
        return False
    rows = db.query(Check.status).filter(Check.id.in_(list(check_ids))).all()
    return any(status in VOID_SETTLEMENT_STATUSES for (status,) in rows)


def assert_check_action_allowed_with_allocation(db: Session, check_obj: Check, action: str) -> None:
    """عودت و برگشت چک پرداختنی تا وقتی سند تخصیص هست مجاز نیست. واگذاری بعد از دریافت مجاز است."""
    if not check_linked_to_other_document(db, int(check_obj.id)):
        return
    if action == "return":
        raise ApiError("CHECK_HAS_ACCOUNTING_DOCUMENTS", "CHECK_HAS_ACCOUNTING_DOCUMENTS", http_status=409)
    if action == "bounce" and check_obj.type == CheckType.TRANSFERRED:
        raise ApiError("CHECK_HAS_ACCOUNTING_DOCUMENTS", "CHECK_HAS_ACCOUNTING_DOCUMENTS", http_status=409)
    if action == "bounce" and check_obj.status not in (CheckStatus.DEPOSITED, CheckStatus.CLEARED):
        raise ApiError("CHECK_HAS_ACCOUNTING_DOCUMENTS", "CHECK_HAS_ACCOUNTING_DOCUMENTS", http_status=409)


def check_linked_to_other_document(db: Session, check_id: int, exclude_document_id: Optional[int] = None) -> bool:
    query = (
        db.query(DocumentLine.id)
        .join(Document, DocumentLine.document_id == Document.id)
        .filter(
            DocumentLine.check_id == int(check_id),
            Document.is_proforma == False,  # noqa: E712
            Document.document_type != "check",
        )
    )
    if exclude_document_id:
        query = query.filter(Document.id != int(exclude_document_id))
    return query.first() is not None


def release_document_check_allocations(db: Session, document_id: int) -> None:
    """با حذف یا ویرایش سند تخصیص، چک دریافتیِ واگذارشده را به وضعیت در دست برمی‌گرداند."""
    checks = (
        db.query(Check)
        .join(DocumentLine, DocumentLine.check_id == Check.id)
        .filter(DocumentLine.document_id == int(document_id))
        .all()
    )
    for check_obj in checks:
        if check_obj.last_action_document_id == int(document_id):
            check_obj.last_action_document_id = None
        if (
            check_obj.type == CheckType.RECEIVED
            and check_obj.status == CheckStatus.ENDORSED
            and check_obj.last_action_document_id is None
        ):
            check_obj.status = CheckStatus.RECEIVED_ON_HAND
            check_obj.current_holder_type = None
            check_obj.current_holder_id = None


def assert_document_balanced(db: Session, document: Document) -> None:
    db.flush()
    lines = db.query(DocumentLine).filter(DocumentLine.document_id == document.id).all()
    debit = sum((_as_decimal(line.debit) for line in lines), Decimal(0))
    credit = sum((_as_decimal(line.credit) for line in lines), Decimal(0))
    if abs(debit - credit) > Decimal("0.01"):
        raise ApiError("UNBALANCED_DOCUMENT", "UNBALANCED_DOCUMENT", http_status=400)


def link_allocated_checks(db: Session, document: Document, account_lines: Iterable[Dict[str, Any]]) -> None:
    """چک تخصیص‌شده در دریافت/پرداخت/هزینه پاس نمی‌شود؛ فقط به سند وصل می‌شود."""
    for account_line in account_lines or []:
        if not is_check_transaction(account_line):
            continue
        check_id = int(account_line.get("check_id"))
        check_obj = db.query(Check).filter(Check.id == check_id).first()
        if check_obj is None:
            raise ApiError("CHECK_NOT_FOUND", "CHECK_NOT_FOUND", http_status=404)
        if check_obj.status not in OPEN_ALLOCATION_STATUSES:
            raise ApiError("CHECK_STATUS_INVALID", "CHECK_STATUS_INVALID", http_status=409)
        if check_linked_to_other_document(db, check_id, exclude_document_id=int(document.id)):
            raise ApiError("CHECK_ALREADY_LINKED", "CHECK_ALREADY_LINKED", http_status=409)
        check_obj.last_action_document_id = document.id
        # هزینه با چک دریافتی اسناد دریافتنی را خارج می‌کند؛ سپردهٔ دوباره نباید ممکن باشد.
        if (
            check_obj.type == CheckType.RECEIVED
            and str(getattr(document, "document_type", "") or "") == "expense"
        ):
            check_obj.status = CheckStatus.ENDORSED
            check_obj.current_holder_type = HolderType.BUSINESS
            check_obj.current_holder_id = None


def add_receipt_payment_check_allocation_adjustments(
    db: Session,
    document: Document,
    *,
    is_receipt: bool,
    person_lines: List[Dict[str, Any]],
    account_lines: List[Dict[str, Any]],
    get_fixed_account,
    get_person_account,
    is_person_receivable: bool,
) -> None:
    """مانده شخصِ ثبت‌شده هنگام صدور چک را خنثی می‌کند و خط چک را در دفتر صفر نگه می‌دارد."""
    check_total = check_settlement_total(account_lines)
    if check_total <= 0:
        return

    remaining = check_total
    for person_line in person_lines or []:
        if remaining <= 0:
            break
        person_id = person_line.get("person_id")
        if not person_id:
            continue
        amount = _as_decimal(person_line.get("amount"))
        if amount <= 0:
            continue
        reverse_amount = amount if amount <= remaining else remaining
        remaining -= reverse_amount
        person_account = get_person_account(
            db,
            int(document.business_id),
            int(person_id),
            is_receivable=is_person_receivable,
        )
        # دریافت: خط شخص بستانکار است؛ برگشت بدهکار. پرداخت برعکس.
        db.add(
            DocumentLine(
                document_id=document.id,
                account_id=person_account.id,
                person_id=int(person_id),
                debit=reverse_amount if is_receipt else Decimal(0),
                credit=Decimal(0) if is_receipt else reverse_amount,
                description="خنثی‌سازی مانده شخص برای چک ثبت‌شده",
                extra_info={
                    PERSON_REVERSAL_FLAG: True,
                    "person_id": int(person_id),
                    "transaction_type": "check",
                },
            )
        )

    notes_code = "10403" if is_receipt else "20202"
    notes_account = get_fixed_account(db, notes_code)
    for account_line in account_lines or []:
        if not is_check_transaction(account_line):
            continue
        amount = _as_decimal(account_line.get("amount"))
        if amount <= 0:
            continue
        check_id = int(account_line.get("check_id"))
        # خط اصلی چک در دریافت بستانکار و در پرداخت بدهکار است؛ آفست طرف مقابل را می‌زند.
        db.add(
            DocumentLine(
                document_id=document.id,
                account_id=notes_account.id,
                check_id=None,
                debit=amount if is_receipt else Decimal(0),
                credit=Decimal(0) if is_receipt else amount,
                description="تخصیص چک ثبت‌شده بدون پاس بانکی",
                extra_info={
                    ALLOCATION_OFFSET_FLAG: True,
                    "transaction_type": "check",
                    "check_id": check_id,
                },
            )
        )


def mark_check_allocation_lines(db: Session, document_id: int) -> None:
    lines = (
        db.query(DocumentLine)
        .filter(
            DocumentLine.document_id == int(document_id),
            DocumentLine.check_id.isnot(None),
        )
        .all()
    )
    for line in lines:
        extra = dict(line.extra_info or {})
        extra[ALLOCATION_LINE_FLAG] = True
        line.extra_info = extra


def expense_check_counterparty_posting(
    db: Session,
    *,
    business_id: int,
    check_obj: Check,
    is_income: bool,
    get_fixed_account,
    get_person_account,
) -> tuple[Account, Optional[int], bool]:
    """
    هزینه با چک پرداختنیِ ثبت‌شده: بستانکار پرداختنی شخص.
    هزینه با چک دریافتی: بستانکار اسناد دریافتنی.
    خروجی: حساب، person_id، آیا خط بستانکار است.
    """
    if check_obj.type == CheckType.RECEIVED:
        return get_fixed_account(db, "10403"), None, True
    if is_income:
        return get_fixed_account(db, "20202"), None, False
    person_id = int(check_obj.person_id) if check_obj.person_id else None
    if person_id:
        return get_person_account(db, business_id, person_id, False), person_id, True
    return get_fixed_account(db, "20202"), None, True
