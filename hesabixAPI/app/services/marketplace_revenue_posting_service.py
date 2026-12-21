import asyncio
from datetime import UTC, date, datetime, time, timedelta

import structlog
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from adapters.db.models.account import Account
from adapters.db.models.business import Business
from adapters.db.models.currency import Currency
from adapters.db.models.document import Document
from adapters.db.models.fiscal_year import FiscalYear
from adapters.db.models.marketplace import MarketplaceInvoice, MarketplaceOrder
from adapters.db.models.marketplace_revenue_posting import MarketplaceRevenuePosting
from adapters.db.models.user import User
from adapters.db.models.wallet import WalletTransaction
from adapters.db.session import SessionLocal
from app.core.cache import get_cache
from app.core.datetime_utils import utc_naive_to_aware, utc_now_aware
from app.core.i18n import apply_format, get_translator
from app.core.responses import ApiError
from app.core.settings import get_settings
from app.services.document_line_fx_service import stamp_document_lines_fx_base
from app.services.invoice_fx_revaluation import apply_fx_revaluation_to_invoice_extra

logger = structlog.get_logger(__name__)
SOURCE = "marketplace_plugin_revenue"
ACTOR_REFERRAL = "sys-marketplace-revenue-ledger"
_LOCK_NAMESPACE = 901238217
_ADMISSION_LOCK_NAMESPACE = 901238218
_DUE_STATES = ("pending", "waiting")
_PERIOD_CLOSED = "MARKETPLACE_PERIOD_CLOSED"
_REVIEW_CODES = {_PERIOD_CLOSED, "MARKETPLACE_TRANSFER_MISMATCH"}

_REASONS = {
    "MARKETPLACE_YEAR_UNAVAILABLE": ("سال مالی قابل ثبت برای تاریخ پرداخت وجود ندارد.", "No open fiscal year covers the payment date."),
    "MARKETPLACE_PERIOD_CLOSED": ("دورهٔ مالی تاریخ پرداخت بسته شده است.", "The fiscal period for the payment date is closed."),
    "MARKETPLACE_ACCOUNTS_INVALID": ("حساب کیف پول یا درآمد فروش پیدا نشد یا یکتا نیست.", "The wallet or sales revenue account is missing or ambiguous."),
    "MARKETPLACE_BASE_CURRENCY_REQUIRED": ("ارز پایهٔ کسب‌وکار مقصد تنظیم نشده است.", "The recipient has no base currency."),
    "MARKETPLACE_FX_REQUIRED": ("نرخ تبدیل معتبر برای تاریخ پرداخت در دسترس نیست.", "No valid exchange rate is available for the payment date."),
    "MARKETPLACE_TRANSFER_MISMATCH": ("اطلاعات سفارش و واریز نیاز به تطبیق دارد.", "The order and credit need reconciliation."),
    "MARKETPLACE_RECIPIENT_UNAVAILABLE": ("کسب‌وکار مقصد در دسترس نیست.", "The recipient business is unavailable."),
    "MARKETPLACE_ACTOR_UNAVAILABLE": ("شناسهٔ ثبت سیستمی در دسترس نیست.", "The system posting identity is unavailable."),
    "MARKETPLACE_POSTING_FAILED": ("ثبت سند با خطا روبه‌رو شده است.", "The accounting document could not be posted."),
}


def enqueue_marketplace_revenue(
    db: Session, order: MarketplaceOrder, credit_id: int | None, plugin_name: str
) -> datetime:
    if credit_id is None or order.revenue_business_id == order.business_id:
        return datetime.now(UTC)
    settings = get_settings()
    if not settings.marketplace_revenue_accounting_enabled:
        return datetime.now(UTC)
    recipient_ids = settings.marketplace_revenue_accounting_recipient_ids
    if recipient_ids and order.revenue_business_id not in recipient_ids:
        return datetime.now(UTC)
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock_shared(
            _ADMISSION_LOCK_NAMESPACE, order.revenue_business_id,
        )))
    paid_at = datetime.now(UTC)
    db.add(MarketplaceRevenuePosting(
        wallet_transaction_id=credit_id,
        order_id=order.id,
        business_id=order.revenue_business_id,
        currency_id=order.currency_id,
        plugin_name=plugin_name,
        amount=order.total_price,
        paid_at=paid_at,
        available_at=paid_at,
    ))
    return paid_at


def _lock_recipient_posting(db: Session, business_id: int, *, wait: bool) -> bool:
    if db.get_bind().dialect.name != "postgresql":
        return True
    if wait:
        db.execute(select(func.pg_advisory_xact_lock(_LOCK_NAMESPACE, business_id)))
        return True
    return bool(db.scalar(select(func.pg_try_advisory_xact_lock(_LOCK_NAMESPACE, business_id))))


def lock_marketplace_revenue_fiscal_transition(db: Session, business_id: int) -> None:
    _lock_recipient_posting(db, business_id, wait=True)


def _payment_period(start: date, end: date) -> tuple[datetime, datetime]:
    return (
        datetime.combine(start, time.min, tzinfo=UTC),
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC),
    )


def closing_posting_summary(db: Session, business_id: int, start: date, end: date) -> list[dict]:
    lower, upper = _payment_period(start, end)
    rows = db.execute(select(
        MarketplaceRevenuePosting.currency_id,
        Currency.code,
        func.count().label("count"),
        func.sum(MarketplaceRevenuePosting.amount).label("amount"),
        func.min(MarketplaceRevenuePosting.paid_at).label("oldest_paid_at"),
    ).join(Currency, Currency.id == MarketplaceRevenuePosting.currency_id).where(
        MarketplaceRevenuePosting.business_id == business_id,
        MarketplaceRevenuePosting.paid_at >= lower,
        MarketplaceRevenuePosting.paid_at < upper,
        MarketplaceRevenuePosting.status != "posted",
    ).group_by(MarketplaceRevenuePosting.currency_id, Currency.code)).all()
    return [
        {"currency_id": currency, "currency_code": code, "count": count,
         "amount": str(amount), "oldest_paid_at": oldest.isoformat()}
        for currency, code, count, amount, oldest in rows
    ]


def assert_marketplace_revenue_ready_to_close(
    db: Session, business_id: int, start: date, end: date, *, final: bool = False
) -> None:
    lock_marketplace_revenue_fiscal_transition(db, business_id)
    if final and db.get_bind().dialect.name == "postgresql":
        # Fence checkout only across the final check and the closing commit.
        db.execute(select(func.pg_advisory_xact_lock(_ADMISSION_LOCK_NAMESPACE, business_id)))
    pending = closing_posting_summary(db, business_id, start, end)
    if pending:
        raise ApiError(
            "MARKETPLACE_REVENUE_PENDING_AT_CLOSE",
            get_translator("fa").t(
                "marketplace_revenue_pending_at_close",
                "واریز فروش افزونهٔ ثبت‌نشده در این دوره وجود دارد. موارد باز را در کیف پول بررسی کنید.",
            ),
            http_status=409, details={"marketplace_revenue_pending": pending},
        )


def requeue_marketplace_revenue_for_reopened_year(db: Session, fiscal_year: FiscalYear) -> None:
    lower, upper = _payment_period(fiscal_year.start_date, fiscal_year.end_date)
    db.execute(update(MarketplaceRevenuePosting).where(
        MarketplaceRevenuePosting.business_id == fiscal_year.business_id,
        MarketplaceRevenuePosting.paid_at >= lower,
        MarketplaceRevenuePosting.paid_at < upper,
        MarketplaceRevenuePosting.status == "review",
        MarketplaceRevenuePosting.error_code == _PERIOD_CLOSED,
    ).values(status="pending", error_code=None, available_at=datetime.now(UTC)))


def _fiscal_year_for_payment(
    db: Session, business_id: int, doc_day: date, *, lock: bool = True
) -> FiscalYear | str:
    statement = select(FiscalYear).where(
        FiscalYear.business_id == business_id,
        FiscalYear.start_date <= doc_day,
        FiscalYear.end_date >= doc_day,
    )
    years = db.scalars(statement.with_for_update() if lock else statement).all()
    if years and db.scalar(select(Document.id).where(
        Document.business_id == business_id,
        Document.fiscal_year_id.in_(year.id for year in years),
        Document.document_type == "year_end_closing",
        Document.is_proforma.is_(False),
    ).limit(1)) is not None:
        return _PERIOD_CLOSED
    if len(years) != 1 or not years[0].is_last:
        return "MARKETPLACE_YEAR_UNAVAILABLE"
    return years[0]


def _matching_credit(db: Session, job: MarketplaceRevenuePosting) -> WalletTransaction | None:
    order = db.get(MarketplaceOrder, job.order_id)
    if order is None or order.status != "paid" or order.invoice_id is None:
        return None
    invoice = db.get(MarketplaceInvoice, order.invoice_id)
    debit = db.get(WalletTransaction, order.wallet_transaction_id) if order.wallet_transaction_id else None
    credit = db.get(WalletTransaction, job.wallet_transaction_id)
    invoice_paid_at = invoice.paid_at if invoice is not None else None
    invoice_paid_day = (
        utc_naive_to_aware(invoice_paid_at).date() if isinstance(invoice_paid_at, datetime) else invoice_paid_at
    )
    if (
        invoice is None or invoice.order_id != order.id or invoice.status != "paid"
        or invoice_paid_day != utc_naive_to_aware(job.paid_at).date()
        or invoice.business_id != order.business_id or invoice.currency_id != job.currency_id
        or debit is None or debit.type != "plugin_purchase" or debit.status != "succeeded"
        or debit.business_id != order.business_id or credit is None or credit.type != SOURCE
        or credit.status != "succeeded" or credit.business_id != job.business_id
        or credit.external_ref != str(order.id) or order.revenue_business_id != job.business_id
        or order.business_id == job.business_id or order.revenue_wallet_transaction_id != credit.id
        or order.currency_id != job.currency_id
        or not (credit.amount == debit.amount == order.total_price == invoice.total == job.amount > 0)
    ):
        return None
    return credit


def _post_receipt(db: Session, job: MarketplaceRevenuePosting) -> str | None:
    # Import locally because the wallet also reads posting statuses.
    from app.services.wallet_service import _create_simple_document

    credit = _matching_credit(db, job)
    if credit is None or credit.document_id is not None:
        return "MARKETPLACE_TRANSFER_MISMATCH"
    business = db.get(Business, job.business_id)
    if business is None or business.deleted_at is not None:
        return "MARKETPLACE_RECIPIENT_UNAVAILABLE"
    paid_at = utc_naive_to_aware(job.paid_at)
    doc_day = paid_at.date()
    fiscal_year = _fiscal_year_for_payment(db, job.business_id, doc_day)
    if isinstance(fiscal_year, str):
        return fiscal_year
    if not business.default_currency_id:
        return "MARKETPLACE_BASE_CURRENCY_REQUIRED"
    accounts = db.scalars(select(Account).where(
        Account.business_id.is_(None), Account.code.in_(("10205", "50001"))
    )).all()
    by_code = {account.code: account.id for account in accounts}
    if len(accounts) != 2 or set(by_code) != {"10205", "50001"}:
        return "MARKETPLACE_ACCOUNTS_INVALID"
    actor = db.scalar(select(User.id).where(
        User.referral_code == ACTOR_REFERRAL,
        User.is_active.is_(False),
        User.email.is_(None),
        User.mobile.is_(None),
    ))
    if actor is None:
        return "MARKETPLACE_ACTOR_UNAVAILABLE"
    extra_info = {
        "source": SOURCE, "locked": True, "marketplace_order_id": job.order_id,
        "marketplace_plugin_id": db.get(MarketplaceOrder, job.order_id).plugin_id,
        "wallet_transaction_id": credit.id, "payment_date_utc": doc_day.isoformat(),
    }
    try:
        extra_info = apply_fx_revaluation_to_invoice_extra(
            db, business, document_currency_id=job.currency_id, document_date=doc_day,
            extra_info=extra_info, data={}, user_can_select_fx_rate=False, registered_at_utc=paid_at,
        )
    except ApiError:
        return "MARKETPLACE_FX_REQUIRED"
    if extra_info["fx"].get("skipped"):
        return "MARKETPLACE_FX_REQUIRED"
    description = apply_format(
        get_translator("fa").t(
            "marketplace_revenue_receipt_description",
            "بابت فروش افزونهٔ {plugin_name}، سفارش {order_id}",
        ),
        plugin_name=job.plugin_name, order_id=job.order_id,
    )
    document = _create_simple_document(
        db, job.business_id, actor, "receipt", job.currency_id, doc_day, description,
        [
            {"account_id": by_code["10205"], "debit": job.amount, "description": description},
            {"account_id": by_code["50001"], "credit": job.amount, "description": description},
        ],
        fiscal_year=fiscal_year, extra_info=extra_info,
    )
    document.registered_at = utc_now_aware()
    if stamp_document_lines_fx_base(db, document, business=business, allow_infer=False) != 2:
        raise ValueError("Marketplace revenue lines could not be converted to the base currency")
    credit.document_id = document.id
    return None


def process_marketplace_revenue_once() -> bool:
    now = datetime.now(UTC)
    posted_business_id: int | None = None
    with SessionLocal.begin() as db:
        job = db.scalar(select(MarketplaceRevenuePosting).where(
            MarketplaceRevenuePosting.status.in_(_DUE_STATES),
            MarketplaceRevenuePosting.available_at <= now,
        ).order_by(
            MarketplaceRevenuePosting.available_at, MarketplaceRevenuePosting.wallet_transaction_id
        ).limit(1).with_for_update(skip_locked=True))
        if job is None:
            return False
        if not _lock_recipient_posting(db, job.business_id, wait=False):
            job.available_at = now + timedelta(seconds=5)
            return True
        try:
            with db.begin_nested():
                error = _post_receipt(db, job)
        except Exception:
            logger.exception("marketplace_revenue_posting_error", wallet_transaction_id=job.wallet_transaction_id)
            error = "MARKETPLACE_POSTING_FAILED"
        job.attempts += 1
        job.last_attempt_at = now
        job.error_code = error
        if error is None:
            job.status = "posted"
            posted_business_id = job.business_id
        elif error in _REVIEW_CODES:
            job.status = "review"
        else:
            job.status = "waiting"
            job.available_at = now + timedelta(minutes=min(360, 5 * 2 ** min(job.attempts - 1, 7)))
    if posted_business_id is not None:
        get_cache().invalidate_documents_by_business(posted_business_id)
    return True


def posting_status(job: MarketplaceRevenuePosting, locale: str) -> dict:
    tr = get_translator(locale)
    labels = {
        "pending": ("در انتظار ثبت سند", "Awaiting accounting document"),
        "waiting": ("در انتظار رسیدگی", "Awaiting attention"),
        "review": ("نیازمند تطبیق حسابدار", "Needs accountant review"),
        "posted": ("سند ثبت شد", "Accounting document posted"),
    }
    def translate(key, pair):
        return tr.t(key, pair[0] if tr.locale == "fa" else pair[1])

    return {
        "status": job.status,
        "status_label": translate(f"marketplace_revenue_status_{job.status}", labels[job.status]),
        "reason_code": job.error_code,
        "reason": translate(job.error_code, _REASONS[job.error_code]) if job.error_code else None,
        "last_attempt_at": job.last_attempt_at,
        "order_id": job.order_id,
    }


def marketplace_revenue_supports_retry(job: MarketplaceRevenuePosting) -> bool:
    return job.status == "waiting" or (job.status == "review" and job.error_code == _PERIOD_CLOSED)


def list_open_marketplace_revenue(
    db: Session, business_id: int, offset: int, limit: int, locale: str, *, may_retry: bool
) -> dict:
    job = MarketplaceRevenuePosting
    open_for_recipient = (job.business_id == business_id, job.status != "posted")
    summary = db.execute(select(
        job.currency_id, Currency.code, func.count(), func.sum(job.amount), func.min(job.paid_at),
    ).join(Currency, Currency.id == job.currency_id).where(*open_for_recipient).group_by(
        job.currency_id, Currency.code
    )).all()
    rows = db.scalars(select(job).where(*open_for_recipient).order_by(
        job.paid_at, job.wallet_transaction_id
    ).offset(offset).limit(limit)).all()
    return {
        "summary": [
            {"currency_id": currency_id, "currency_code": code, "count": count,
             "amount": str(amount), "oldest_paid_at": oldest}
            for currency_id, code, count, amount, oldest in summary
        ],
        "items": [
            {
                **posting_status(row, locale), "wallet_transaction_id": row.wallet_transaction_id,
                "can_retry": may_retry and marketplace_revenue_supports_retry(row),
                "plugin_name": row.plugin_name, "paid_at": row.paid_at,
                "amount": str(row.amount), "currency_id": row.currency_id,
            }
            for row in rows
        ],
    }


def retry_marketplace_revenue(db: Session, business_id: int, transaction_id: int) -> bool:
    job = db.scalar(select(MarketplaceRevenuePosting).where(
        MarketplaceRevenuePosting.business_id == business_id,
        MarketplaceRevenuePosting.wallet_transaction_id == transaction_id,
        MarketplaceRevenuePosting.status.in_(("waiting", "review")),
    ).with_for_update())
    if job is None or not marketplace_revenue_supports_retry(job):
        return False
    if job.status == "review":
        doc_day = utc_naive_to_aware(job.paid_at).date()
        if isinstance(_fiscal_year_for_payment(db, business_id, doc_day, lock=False), str):
            return False
        job.status = "pending"
        job.error_code = None
    job.available_at = datetime.now(UTC)
    return True


async def marketplace_revenue_posting_loop(interval_seconds: float = 2) -> None:
    while True:
        try:
            processed = await asyncio.to_thread(process_marketplace_revenue_once)
        except Exception:
            logger.exception("marketplace_revenue_posting_loop_failed")
            processed = False
        await asyncio.sleep(0 if processed else interval_seconds)
