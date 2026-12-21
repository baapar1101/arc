"""
سیاست امنیت مالی برای بکاپ/بازیابی tenant کسب‌وکار.

جداول لیست‌شده در بکاپ export نمی‌شوند و در restore/import درج نمی‌شوند.
اسناد آینه‌ای پول/سهمیه پلتفرم (کیف پول SaaS، پکیج‌ها، پیامک، AI، درآمدزایی سند)
از بکاپ tenant حذف می‌شوند تا دفتر کلون با موجودی صفر تناقض پیدا نکند.

پس از ایمپورت کسب‌وکار جدید، داده‌های مالی/اعتباری باقی‌مانده پاک و کیف‌پول صفر می‌شود.
در restore حالت replace، وضعیت زنده پلتفرم (کیف پول و entitlement) حفظ می‌شود.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Set

from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# نسخه metadata بکاپ (v1.3: اسناد آینه‌ای پلتفرم + entitlement درآمدزایی سند/مهارت AI)
BACKUP_SCHEMA_VERSION = "v1.3"

# جداولی که نباید در بکاپ tenant یا restore کسب‌وکار باشند
BACKUP_EXCLUDED_TABLES: frozenset[str] = frozenset({
    # کیف پول
    "wallet_accounts",
    "wallet_transactions",
    "wallet_payouts",
    "wallet_settings",
    # اشتراک و مصرف AI
    "user_ai_subscriptions",
    "ai_usage_logs",
    "ai_invoices",
    "ai_chat_sessions",
    "ai_voice_interactions",
    # ذخیره‌سازی ابری
    "business_storage_subscriptions",
    "storage_invoices",
    "storage_usage_transactions",
    # مارکت‌پلیس / پلاگین
    "business_plugins",
    "marketplace_orders",
    "marketplace_invoices",
    "marketplace_revenue_postings",
    # درآمدزایی اسناد (سهمیه پولی پلتفرم)
    "business_document_subscriptions",
    "document_usage_policies",
    "document_usage_charges",
    "document_usage_periods",
    "document_usage_cursors",
    # مهارت‌های پولی AI
    "ai_skill_purchases",
    "ai_skill_installs",
})

# extra_info.source اسناد آینه‌ای پول پلتفرم (حساب ۱۰۲۰۵ / شارژ سرویس حسابیکس)
PLATFORM_DOCUMENT_SOURCES: frozenset[str] = frozenset({
    "wallet",
    "storage_invoice",
    "document_monetization",
    "marketplace_plugin_revenue",
    "business_notification",
    "zohal_service",
})

# تراکنش کیف پول که سندش دفتر خود کسب‌وکار است (درگاه فروشنده، نه پول SaaS)
TENANT_WALLET_DOCUMENT_TX_TYPES: frozenset[str] = frozenset({
    "public_invoice_share_pay",
    "public_pay_link",
})

KEEP_LIVE_PLATFORM_STATE_IMPORT_MODES: frozenset[str] = frozenset({"replace"})


def is_backup_excluded_table(table_name: str) -> bool:
    return table_name in BACKUP_EXCLUDED_TABLES


def filter_restorable_table_names(table_names: Iterable[str]) -> List[str]:
    return [t for t in table_names if not is_backup_excluded_table(t)]


def _parse_document_extra_info(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def document_backup_source(extra_info: Any) -> str:
    extra = _parse_document_extra_info(extra_info)
    return str(extra.get("source") or "").strip().lower()


def is_platform_backup_document(row: Dict[str, Any] | None) -> bool:
    """سند آینه‌ای پول/سهمیه پلتفرم؛ نباید وارد بکاپ tenant شود."""
    if not row:
        return False
    source = document_backup_source(row.get("extra_info"))
    return source in PLATFORM_DOCUMENT_SOURCES


def is_tenant_wallet_document_tx_type(tx_type: Any) -> bool:
    return str(tx_type or "").strip() in TENANT_WALLET_DOCUMENT_TX_TYPES


def collect_platform_wallet_document_ids(
    wallet_tx_rows: Iterable[Dict[str, Any]] | None,
) -> Set[int]:
    ids: Set[int] = set()
    if not wallet_tx_rows:
        return ids
    for row in wallet_tx_rows:
        if is_tenant_wallet_document_tx_type(row.get("type")):
            continue
        doc_id = row.get("document_id")
        if doc_id is None:
            continue
        try:
            ids.add(int(doc_id))
        except (TypeError, ValueError):
            continue
    return ids


def filter_documents_for_backup(
    rows: Iterable[Dict[str, Any]],
    *,
    platform_wallet_document_ids: Iterable[int] | None = None,
) -> List[Dict[str, Any]]:
    skip_ids = {int(i) for i in (platform_wallet_document_ids or [])}
    kept: List[Dict[str, Any]] = []
    for row in rows:
        rid = row.get("id")
        if rid is not None:
            try:
                if int(rid) in skip_ids:
                    continue
            except (TypeError, ValueError):
                pass
        if is_platform_backup_document(row):
            continue
        kept.append(row)
    return kept


def should_skip_restore_row(table: str, rec: Dict[str, Any] | None) -> bool:
    if is_backup_excluded_table(table):
        return True
    if table == "documents" and is_platform_backup_document(rec or {}):
        return True
    return False


def keeps_live_platform_financial_state(import_mode: str | None) -> bool:
    return str(import_mode or "") in KEEP_LIVE_PLATFORM_STATE_IMPORT_MODES


def build_backup_metadata(
    *,
    business_id: int,
    table_names: Iterable[str],
    owner_id: Optional[int] = None,
    table_schemas: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    included = filter_restorable_table_names(table_names)
    meta: Dict[str, Any] = {
        "schema_version": BACKUP_SCHEMA_VERSION,
        "created_at": datetime.utcnow().isoformat(),
        "business_id": business_id,
        "tables": included,
        "financial_data_excluded": True,
        "platform_documents_excluded": True,
        "excluded_tables": sorted(BACKUP_EXCLUDED_TABLES),
        "platform_document_sources": sorted(PLATFORM_DOCUMENT_SOURCES),
    }
    if owner_id is not None:
        meta["owner_id"] = int(owner_id)
    if table_schemas:
        meta["table_schemas"] = table_schemas
    return meta


def resolve_backup_owner_id(
    metadata: Dict[str, Any],
    *,
    db: Optional[Session] = None,
    backup_business_row: Optional[Dict[str, Any]] = None,
) -> Optional[int]:
    """شناسه مالک را از metadata، ردیف businesses بکاپ، یا DB استخراج می‌کند."""
    owner = metadata.get("owner_id")
    if owner is not None:
        try:
            return int(owner)
        except (TypeError, ValueError):
            pass

    if backup_business_row:
        row_owner = backup_business_row.get("owner_id")
        if row_owner is not None:
            try:
                return int(row_owner)
            except (TypeError, ValueError):
                pass

    if db is not None:
        bid = metadata.get("business_id")
        if bid is not None:
            try:
                from adapters.db.models.business import Business

                biz = db.get(Business, int(bid))
                if biz is not None and getattr(biz, "owner_id", None) is not None:
                    return int(biz.owner_id)
            except (TypeError, ValueError):
                pass
    return None


def validate_backup_owner(
    metadata: Dict[str, Any],
    importing_user_id: int,
    *,
    db: Optional[Session] = None,
    backup_business_row: Optional[Dict[str, Any]] = None,
) -> None:
    """
    فقط مالک کسب‌وکار مبدأ می‌تواند بکاپ را import/restore کند.
    بکاپ v1 بدون owner_id: از businesses.jsonl یا DB؛ در غیر این صورت رد.
    """
    from app.core.responses import ApiError

    owner_id = resolve_backup_owner_id(
        metadata, db=db, backup_business_row=backup_business_row
    )
    if owner_id is None:
        raise ApiError("BACKUP_LEGACY_NOT_ALLOWED", "BACKUP_LEGACY_NOT_ALLOWED",
            http_status=400,
        )
    if int(owner_id) != int(importing_user_id):
        raise ApiError("BACKUP_OWNER_MISMATCH", "BACKUP_OWNER_MISMATCH",
            http_status=403,
        )


def compute_backup_checksum(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def _advisory_lock_keys(user_id: int, backup_checksum: str) -> tuple[int, int]:
    """دو کلید int32 برای pg_advisory_xact_lock."""
    digest = hashlib.sha256(f"{user_id}:{backup_checksum}".encode()).digest()
    k1 = int.from_bytes(digest[0:4], "big", signed=False) & 0x7FFFFFFF
    k2 = int.from_bytes(digest[4:8], "big", signed=False) & 0x7FFFFFFF
    return k1, k2


def acquire_backup_import_lock(db: Session, user_id: int, backup_checksum: str) -> None:
    """
    قفل تراکنشی PostgreSQL برای جلوگیری از import همزمان همان فایل.
    در صورت عدم پشتیبانی، فقط به assert/unique constraint تکیه می‌شود.
    """
    k1, k2 = _advisory_lock_keys(user_id, backup_checksum)
    try:
        db.execute(
            text("SELECT pg_advisory_xact_lock(:k1, :k2)"),
            {"k1": k1, "k2": k2},
        )
    except Exception as e:
        logger.warning(
            "pg_advisory_xact_lock unavailable user_id=%s: %s",
            user_id,
            e,
        )


def guard_new_business_import(
    db: Session,
    *,
    user_id: int,
    backup_checksum: str,
    import_mode: str,
) -> None:
    """قفل + بررسی تکرار قبل از ایجاد کسب‌وکار جدید."""
    if import_mode not in ("new_business", "legacy_api"):
        return
    acquire_backup_import_lock(db, user_id, backup_checksum)
    assert_backup_import_allowed(
        db,
        user_id=user_id,
        backup_checksum=backup_checksum,
        import_mode=import_mode,
    )


def assert_backup_import_allowed(
    db: Session,
    *,
    user_id: int,
    backup_checksum: str,
    import_mode: str,
) -> None:
    """قبل از ایجاد کسب‌وکار جدید: همان فایل نباید قبلاً import شده باشد."""
    from adapters.db.models.business_backup_import_log import BusinessBackupImportLog

    if import_mode not in ("new_business", "legacy_api"):
        return
    existing = (
        db.query(BusinessBackupImportLog)
        .filter(
            BusinessBackupImportLog.user_id == int(user_id),
            BusinessBackupImportLog.backup_checksum == backup_checksum,
            BusinessBackupImportLog.import_mode == import_mode,
        )
        .first()
    )
    if existing:
        from app.core.responses import ApiError

        raise ApiError("BACKUP_ALREADY_IMPORTED", "BACKUP_ALREADY_IMPORTED",
            http_status=409,
            details={"previous_target_business_id": existing.target_business_id},
        )


def register_backup_import(
    db: Session,
    *,
    user_id: int,
    backup_checksum: str,
    import_mode: str,
    source_business_id: Optional[int],
    target_business_id: int,
) -> None:
    """ثبت موفقیت‌آمیز ایمپورت new_business (با گارد IntegrityError)."""
    from adapters.db.models.business_backup_import_log import BusinessBackupImportLog

    if import_mode not in ("new_business", "legacy_api"):
        return
    try:
        db.add(
            BusinessBackupImportLog(
                user_id=int(user_id),
                backup_checksum=backup_checksum,
                import_mode=import_mode,
                source_business_id=source_business_id,
                target_business_id=int(target_business_id),
            )
        )
        db.flush()
    except IntegrityError:
        db.rollback()
        from app.core.responses import ApiError

        raise ApiError("BACKUP_ALREADY_IMPORTED", "BACKUP_ALREADY_IMPORTED",
            http_status=409,
        )


def load_platform_wallet_document_ids(db: Session, business_id: int) -> Set[int]:
    """شناسه اسنادی که به تراکنش پول پلتفرم وصل‌اند (نه پرداخت درگاه خود فروشنده)."""
    try:
        rows = db.execute(
            text(
                "SELECT document_id, type FROM wallet_transactions "
                "WHERE business_id = :bid AND document_id IS NOT NULL"
            ),
            {"bid": int(business_id)},
        ).all()
    except Exception as e:
        logger.warning(
            "load_platform_wallet_document_ids skipped business_id=%s: %s",
            business_id,
            e,
        )
        return set()
    return collect_platform_wallet_document_ids(
        [{"document_id": doc_id, "type": tx_type} for doc_id, tx_type in rows]
    )


def fetch_scoped_table_rows_for_backup(
    db: Session,
    table_name: str,
    business_id: int,
) -> List[Dict[str, Any]]:
    """ردیف‌های قابل‌بکاپ یک جدول tenant؛ اسناد آینه‌ای پلتفرم از documents حذف می‌شوند."""
    bid = int(business_id)
    if table_name == "businesses":
        stmt = text("SELECT * FROM businesses WHERE id = :bid")
        return [dict(r._mapping) for r in db.execute(stmt, {"bid": bid}).all()]
    stmt = text(f"SELECT * FROM {table_name} WHERE business_id = :bid")
    try:
        rows = [dict(r._mapping) for r in db.execute(stmt, {"bid": bid}).all()]
    except Exception:
        return []
    if table_name != "documents":
        return rows
    return filter_documents_for_backup(
        rows,
        platform_wallet_document_ids=load_platform_wallet_document_ids(db, bid),
    )


def delete_non_platform_documents_for_replace(conn: Any, business_id: int) -> None:
    """
    در replace اسناد عملیاتی tenant پاک می‌شوند؛ اسناد آینه‌ای پلتفرم زنده می‌مانند
    تا با کیف‌پول حفظ‌شده همان کسب‌وکار هم‌خوان بمانند.
    """
    bid = int(business_id)
    doc_rows = [
        dict(r._mapping)
        for r in conn.execute(
            text("SELECT id, extra_info FROM documents WHERE business_id = :bid"),
            {"bid": bid},
        ).all()
    ]
    keep: Set[int] = set()
    for row in doc_rows:
        if is_platform_backup_document(row):
            try:
                keep.add(int(row["id"]))
            except (TypeError, ValueError, KeyError):
                continue
    try:
        tx_rows = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT document_id, type FROM wallet_transactions "
                    "WHERE business_id = :bid AND document_id IS NOT NULL"
                ),
                {"bid": bid},
            ).all()
        ]
        keep.update(collect_platform_wallet_document_ids(tx_rows))
    except Exception as e:
        logger.warning(
            "replace preserve wallet-linked documents skipped business_id=%s: %s",
            bid,
            e,
        )
    if keep:
        stmt = text(
            "DELETE FROM documents WHERE business_id = :bid AND id NOT IN :keep_ids"
        ).bindparams(bindparam("keep_ids", expanding=True))
        conn.execute(stmt, {"bid": bid, "keep_ids": list(keep)})
        return
    conn.execute(text("DELETE FROM documents WHERE business_id = :bid"), {"bid": bid})


def load_existing_document_codes(conn: Any, business_id: int) -> Set[str]:
    rows = conn.execute(
        text("SELECT code FROM documents WHERE business_id = :bid"),
        {"bid": int(business_id)},
    ).all()
    return {str(code) for (code,) in rows if code is not None}


def purge_imported_platform_documents(db: Session, business_id: int) -> None:
    """حذف اسناد آینه‌ای پلتفرم که از بکاپ قدیمی وارد کسب‌وکار جدید شده‌اند."""
    from adapters.db.models.document import Document

    bid = int(business_id)
    docs = db.query(Document).filter(Document.business_id == bid).all()
    removed = 0
    for doc in docs:
        if is_platform_backup_document({"id": doc.id, "extra_info": doc.extra_info}):
            db.delete(doc)
            removed += 1
    if removed:
        logger.info(
            "purged imported platform documents business_id=%s count=%s",
            bid,
            removed,
        )
    db.flush()


def purge_excluded_financial_data(db: Session, business_id: int) -> None:
    """حذف داده‌های مالی/اعتباری tenant (ایمن‌سازی پس از restore یا بکاپ قدیمی)."""
    bid = int(business_id)
    for table in sorted(BACKUP_EXCLUDED_TABLES):
        try:
            db.execute(
                text(f'DELETE FROM "{table}" WHERE business_id = :bid'),
                {"bid": bid},
            )
        except Exception as e:
            logger.warning("purge excluded table %s for business %s: %s", table, bid, e)
    db.flush()


def reset_wallet_balances(db: Session, business_id: int) -> None:
    """حساب کیف‌پول با موجودی صفر (ایجاد در صورت نبود)."""
    from app.services.wallet_service import _ensure_wallet_account

    account = _ensure_wallet_account(db, int(business_id))
    account.available_balance = Decimal("0")
    account.pending_balance = Decimal("0")
    account.status = "active"
    db.flush()


def finalize_financial_state_after_restore(
    db: Session,
    business_id: int,
    *,
    import_mode: str = "new_business",
) -> None:
    """
    new_business / legacy_api: پاک‌سازی entitlementها + حذف اسناد آینه‌ای + کیف‌پول صفر.
    replace: وضعیت زنده پلتفرم دست نخورده می‌ماند.
    """
    if keeps_live_platform_financial_state(import_mode):
        logger.info(
            "restore replace keeps live platform financial state business_id=%s",
            business_id,
        )
        return
    purge_imported_platform_documents(db, business_id)
    purge_excluded_financial_data(db, business_id)
    reset_wallet_balances(db, business_id)
