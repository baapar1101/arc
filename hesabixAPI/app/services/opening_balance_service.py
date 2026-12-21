from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from adapters.db.models.account import Account
from adapters.db.models.document import Document
from adapters.db.models.document_line import DocumentLine
from adapters.db.models.product import Product
from adapters.db.repositories.document_repository import DocumentRepository
from adapters.db.repositories.fiscal_year_repo import FiscalYearRepository
from app.core.responses import ApiError
from app.services.pnl_account_classification import is_pnl_temporary_gl_account


def _ensure_fiscal_year(db: Session, business_id: int, fiscal_year_id: Optional[int]) -> Tuple[int, date, date]:
    fy_repo = FiscalYearRepository(db)
    fiscal_year = None
    if fiscal_year_id:
        fiscal_year = fy_repo.get_by_id(int(fiscal_year_id))
        if not fiscal_year or int(fiscal_year.business_id) != int(business_id):
            raise ApiError("FISCAL_YEAR_NOT_FOUND", "FISCAL_YEAR_NOT_FOUND", http_status=404)
    else:
        fiscal_year = fy_repo.get_current_for_business(business_id)
        if not fiscal_year:
            raise ApiError("NO_CURRENT_FISCAL_YEAR", "NO_CURRENT_FISCAL_YEAR", http_status=400)
    return int(fiscal_year.id), fiscal_year.start_date, fiscal_year.end_date


_CLIENT_CANNOT_SET_EXTRA_INFO_KEYS = frozenset({"posted", "posted_by", "posted_at"})


def _norm_ob_amount(v: Any) -> Decimal:
    try:
        return Decimal(str(v or 0))
    except Exception:
        return Decimal(0)


def _validate_opening_balance_no_duplicate_refs(
    account_lines: List[Dict[str, Any]],
    inventory_lines: List[Dict[str, Any]],
) -> None:
    """
    جلوگیری از ثبت چند بار همان طرف سندِ وابسته به مرجع (بانک، صندوق، تنخواه، شخص، یا کالا در یک انبار).
    چند سطر متوالی با یک account_id خالص در «سایر حساب‌ها» مجاز است.
    """
    banks: set[int] = set()
    cash_regs: set[int] = set()
    petty_ids: set[int] = set()
    person_ids: set[int] = set()

    for ln in account_lines:
        debit = _norm_ob_amount(ln.get("debit"))
        credit = _norm_ob_amount(ln.get("credit"))
        if debit <= 0 and credit <= 0:
            continue

        if ln.get("bank_account_id") is not None:
            bid = int(ln["bank_account_id"])
            if bid in banks:
                raise ApiError("DUPLICATE_OPENING_BALANCE_BANK", "DUPLICATE_OPENING_BALANCE_BANK",
                    http_status=400,
                )
            banks.add(bid)
            continue
        if ln.get("cash_register_id") is not None:
            cid = int(ln["cash_register_id"])
            if cid in cash_regs:
                raise ApiError("DUPLICATE_OPENING_BALANCE_CASH_REGISTER", "DUPLICATE_OPENING_BALANCE_CASH_REGISTER",
                    http_status=400,
                )
            cash_regs.add(cid)
            continue
        if ln.get("petty_cash_id") is not None:
            pid = int(ln["petty_cash_id"])
            if pid in petty_ids:
                raise ApiError("DUPLICATE_OPENING_BALANCE_PETTY_CASH", "DUPLICATE_OPENING_BALANCE_PETTY_CASH",
                    http_status=400,
                )
            petty_ids.add(pid)
            continue
        if ln.get("person_id") is not None:
            pid = int(ln["person_id"])
            if pid in person_ids:
                raise ApiError("DUPLICATE_OPENING_BALANCE_PERSON", "DUPLICATE_OPENING_BALANCE_PERSON",
                    http_status=400,
                )
            person_ids.add(pid)
            continue

    prod_wh: set[Tuple[int, int]] = set()
    for inv in inventory_lines:
        qty = _norm_ob_amount(inv.get("quantity"))
        if qty <= 0:
            continue
        info = dict(inv.get("extra_info") or {})
        wid = info.get("warehouse_id")
        if wid is None:
            continue
        key = (int(inv.get("product_id")), int(wid))
        if key in prod_wh:
            raise ApiError("DUPLICATE_OPENING_BALANCE_PRODUCT_WAREHOUSE", "DUPLICATE_OPENING_BALANCE_PRODUCT_WAREHOUSE",
                http_status=400,
            )
        prod_wh.add(key)


def _coerce_document_date(raw: Any, fallback: date) -> date:
    if raw is None or raw == "":
        return fallback
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str):
        try:
            return datetime.fromisoformat(raw.split("T")[0]).date()
        except (TypeError, ValueError):
            raise ApiError("INVALID_DOCUMENT_DATE", "INVALID_DOCUMENT_DATE", http_status=400)
    raise ApiError("INVALID_DOCUMENT_DATE", "INVALID_DOCUMENT_DATE", http_status=400)


def _validate_opening_balance_permanent_accounts(db: Session, account_ids: List[Any]) -> None:
    """حساب‌های موقت سود و زیان (گروه ۴ تا ۷) نباید در تراز افتتاحیه بیایند."""
    ids: List[int] = []
    for raw in account_ids:
        try:
            account_id = int(raw)
        except (TypeError, ValueError):
            continue
        if account_id > 0:
            ids.append(account_id)
    if not ids:
        return
    accounts = db.query(Account).filter(Account.id.in_(sorted(set(ids)))).all()
    for account in accounts:
        if is_pnl_temporary_gl_account(account):
            raise ApiError(
                "OPENING_BALANCE_TEMPORARY_ACCOUNT",
                "OPENING_BALANCE_TEMPORARY_ACCOUNT",
                http_status=400,
            )


def _opening_balance_account_ids_from_payload(
    account_lines: List[Dict[str, Any]],
    inventory_account_id: Optional[Any],
    equity_account_id: Optional[Any],
) -> List[Any]:
    ids: List[Any] = [ln.get("account_id") for ln in account_lines]
    ids.append(inventory_account_id)
    ids.append(equity_account_id)
    return ids


def _validate_ob_document_date_in_fiscal_year(document_date: date, fy_start: date, fy_end: date) -> None:
    if document_date < fy_start or document_date > fy_end:
        raise ApiError("OPENING_BALANCE_DATE_OUTSIDE_FISCAL_YEAR", "OPENING_BALANCE_DATE_OUTSIDE_FISCAL_YEAR",
            http_status=400,
        )


def _find_existing_ob_document(
    db: Session,
    business_id: int,
    fiscal_year_id: int,
    *,
    for_update: bool = False,
) -> Optional[Document]:
    from sqlalchemy import and_
    query = (
        db.query(Document)
        .filter(
            and_(
                Document.business_id == int(business_id),
                Document.fiscal_year_id == int(fiscal_year_id),
                Document.document_type == "opening_balance",
            )
        )
        .order_by(Document.id.desc())
    )
    if for_update:
        query = query.with_for_update()
    return query.first()


# شارژ کیف‌پول / خرید افزونه سند دریافت سیستمی در سال جاری می‌سازد.
# آن سند قابل حذف نیست و نباید لغو نهایی‌سازی تراز افتتاحیه را قفل کند.
PLATFORM_WALLET_DOCUMENT_SOURCE = "wallet"


def _is_platform_wallet_document(extra_info: Any) -> bool:
    if not isinstance(extra_info, dict):
        return False
    return extra_info.get("source") == PLATFORM_WALLET_DOCUMENT_SOURCE


def count_operational_documents_blocking_opening_unpost(
    db: Session,
    business_id: int,
    fiscal_year_id: int,
) -> int:
    """تعداد اسناد عملیاتی همان سال، بدون افتتاحیه و بدون سند سیستمی کیف‌پول."""
    rows = (
        db.query(Document.extra_info)
        .filter(
            Document.business_id == int(business_id),
            Document.fiscal_year_id == int(fiscal_year_id),
            Document.document_type != "opening_balance",
        )
        .all()
    )
    return sum(1 for (extra,) in rows if not _is_platform_wallet_document(extra))


def _parse_warehouse_sync_request(data: Dict[str, Any]) -> Tuple[bool, str]:
    raw = data.get("sync_warehouse_documents")
    if raw is True:
        wants_sync = True
    elif isinstance(raw, str) and raw.strip().lower() in {"1", "true", "yes"}:
        wants_sync = True
    else:
        wants_sync = False
    status = str(data.get("warehouse_documents_status") or "posted").strip().lower()
    if status not in {"draft", "posted"}:
        raise ApiError(
            "INVALID_WAREHOUSE_DOCUMENT_STATUS",
            "INVALID_WAREHOUSE_DOCUMENT_STATUS",
            http_status=400,
        )
    return wants_sync, status


def _attach_opening_warehouse_documents(
    db: Session,
    business_id: int,
    result: Optional[Dict[str, Any]],
    warehouse_sync: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    if not result:
        return result
    doc_id = result.get("id")
    if doc_id is None:
        return result
    from app.services.opening_balance_warehouse_sync_service import (
        list_linked_opening_warehouse_documents,
    )

    result["warehouse_documents"] = list_linked_opening_warehouse_documents(
        db, business_id, int(doc_id)
    )
    if warehouse_sync is not None:
        result["warehouse_sync"] = warehouse_sync
    return result


def get_opening_balance(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int],
) -> Optional[Dict[str, Any]]:
    fy_id, _, _ = _ensure_fiscal_year(db, business_id, fiscal_year_id)
    existing = _find_existing_ob_document(db, business_id, fy_id)
    if not existing:
        return None
    repo = DocumentRepository(db)
    return _attach_opening_warehouse_documents(
        db, business_id, repo.to_dict_with_lines(existing)
    )


def _merge_opening_balance_extra_info(
    existing: Optional[Document],
    data: Dict[str, Any],
    inventory_lines: List[Dict[str, Any]],
    inventory_account_id: Optional[int],
    equity_account_id: Optional[int],
    auto_balance_to_equity: bool,
) -> Dict[str, Any]:
    """ادغام extra_info تا posted و سایر کلیدها با ذخیرهٔ ناقص از کلاینت از بین نروند."""
    merged: Dict[str, Any] = dict(existing.extra_info or {}) if existing else {}
    incoming = data.get("extra_info")
    if isinstance(incoming, dict):
        for k, v in incoming.items():
            if k in _CLIENT_CANNOT_SET_EXTRA_INFO_KEYS:
                continue
            merged[k] = v
    merged["auto_balance_to_equity"] = bool(auto_balance_to_equity)
    if inventory_account_id is not None:
        merged["inventory_account_id"] = int(inventory_account_id)
    elif not inventory_lines:
        merged.pop("inventory_account_id", None)
    if equity_account_id is not None:
        merged["equity_account_id"] = int(equity_account_id)
    return merged


def upsert_opening_balance(
    db: Session,
    business_id: int,
    user_id: int,
    data: Dict[str, Any],
    *,
    auto_commit: bool = True,
    return_details: bool = True,
) -> Dict[str, Any]:
    repo = DocumentRepository(db)
    fy_id, fy_start_date, fy_end_date = _ensure_fiscal_year(db, business_id, data.get("fiscal_year_id"))
    existing = _find_existing_ob_document(db, business_id, fy_id)
    if existing and (existing.extra_info or {}).get("posted") is True:
        raise ApiError("OPENING_BALANCE_POSTED", "OPENING_BALANCE_POSTED",
            http_status=409,
        )

    document_date = _coerce_document_date(data.get("document_date"), fy_start_date)
    _validate_ob_document_date_in_fiscal_year(document_date, fy_start_date, fy_end_date)
    currency_id = data.get("currency_id")
    if not currency_id:
        raise ApiError("CURRENCY_REQUIRED", "CURRENCY_REQUIRED", http_status=400)

    account_lines: List[Dict[str, Any]] = list(data.get("account_lines") or [])
    inventory_lines: List[Dict[str, Any]] = list(data.get("inventory_lines") or [])
    inventory_account_id: Optional[int] = data.get("inventory_account_id")
    auto_balance_to_equity: bool = bool(data.get("auto_balance_to_equity", False))
    equity_account_id: Optional[int] = data.get("equity_account_id")

    _validate_opening_balance_no_duplicate_refs(account_lines, inventory_lines)
    _validate_opening_balance_permanent_accounts(
        db,
        _opening_balance_account_ids_from_payload(
            account_lines, inventory_account_id, equity_account_id
        ),
    )

    # Build document lines
    lines: List[Dict[str, Any]] = []

    def _norm_amount(v: Any) -> Decimal:
        try:
            return Decimal(str(v or 0))
        except Exception:
            return Decimal(0)

    # 1) Account/person/bank/cash/petty-cash lines
    for ln in account_lines:
        debit = _norm_amount(ln.get("debit"))
        credit = _norm_amount(ln.get("credit"))
        if debit <= 0 and credit <= 0:
            continue
        lines.append(
            {
                "account_id": ln.get("account_id"),
                "person_id": ln.get("person_id"),
                "bank_account_id": ln.get("bank_account_id"),
                "cash_register_id": ln.get("cash_register_id"),
                "petty_cash_id": ln.get("petty_cash_id"),
                "debit": float(debit),
                "credit": float(credit),
                "description": ln.get("description"),
                "extra_info": ln.get("extra_info"),
            }
        )

    from app.services.variant_allocation_service import opening_allocations_in_main_units

    inventory_products = {
        row.id: row for row in db.query(Product).filter(
            Product.business_id == business_id,
            Product.id.in_({int(line.get("product_id") or 0) for line in inventory_lines}),
        )
    } if inventory_lines else {}
    # 2) Inventory lines (movement=in) + total valuation
    inventory_total_value = Decimal(0)
    for inv in inventory_lines:
        qty = _norm_amount(inv.get("quantity"))
        if qty <= 0:
            continue
        info = dict(inv.get("extra_info") or {})
        info.setdefault("movement", "in")
        if info.get("movement") != "in":
            info["movement"] = "in"
        if info.get("warehouse_id") is None:
            raise ApiError("WAREHOUSE_REQUIRED", "WAREHOUSE_REQUIRED",
                http_status=400,
            )
        cost_price = _norm_amount(info.get("cost_price"))
        if cost_price > 0:
            inventory_total_value += qty * cost_price
        allocations = inv.get("allocations")
        if isinstance(allocations, list) and allocations:
            info["allocations"] = allocations
        product = inventory_products.get(int(inv.get("product_id") or 0))
        if product is None:
            raise ApiError("PRODUCT_NOT_FOUND", "PRODUCT_NOT_FOUND", http_status=404)
        opening_allocations_in_main_units(db, business_id, product, qty, info, require_active=True)
        lines.append(
            {
                "product_id": int(inv.get("product_id")),
                "quantity": float(qty),
                "debit": 0.0,
                "credit": 0.0,
                "description": inv.get("description"),
                "extra_info": info,
            }
        )

    if inventory_lines:
        if not inventory_account_id:
            raise ApiError("INVENTORY_ACCOUNT_REQUIRED", "INVENTORY_ACCOUNT_REQUIRED",
                http_status=400,
            )
        if inventory_total_value > 0:
            lines.append(
                {
                    "account_id": int(inventory_account_id),
                    "debit": float(inventory_total_value),
                    "credit": 0.0,
                    "description": "موجودی ابتدای دوره",
                }
            )

    # Auto-balance difference to equity
    if auto_balance_to_equity:
        total_debit = sum(Decimal(str(line.get("debit", 0) or 0)) for line in lines)
        total_credit = sum(Decimal(str(line.get("credit", 0) or 0)) for line in lines)
        diff = (total_debit - total_credit).quantize(Decimal("0.01"))
        # هر اختلاف غیرصفر (حتی دقیقاً 0.01) را ببند — قبلاً فقط > 0.01 بود و با خطای اعشار validate می‌شکست
        if diff != 0:
            if not equity_account_id:
                raise ApiError("EQUITY_ACCOUNT_REQUIRED", "EQUITY_ACCOUNT_REQUIRED",
                    http_status=400,
                )
            if diff > 0:
                lines.append(
                    {
                        "account_id": int(equity_account_id),
                        "debit": 0.0,
                        "credit": float(diff),
                        "description": "بستن اختلاف تراز افتتاحیه",
                    }
                )
            else:
                lines.append(
                    {
                        "account_id": int(equity_account_id),
                        "debit": float(-diff),
                        "credit": 0.0,
                        "description": "بستن اختلاف تراز افتتاحیه",
                    }
                )

    # Validate balance
    is_valid, err = repo.validate_document_balance(lines, allow_zero_amount_product_lines=True)
    if not is_valid:
        raise ApiError("INVALID_DOCUMENT", err, http_status=400)

    extra_info = _merge_opening_balance_extra_info(
        existing,
        data,
        inventory_lines,
        inventory_account_id,
        equity_account_id,
        auto_balance_to_equity,
    )

    document_payload = {
        "code": (existing.code if existing and existing.code else repo.generate_document_code(business_id, "opening_balance")),
        "business_id": int(business_id),
        "fiscal_year_id": int(fy_id),
        "currency_id": int(currency_id),
        "created_by_user_id": int(user_id),
        "document_date": document_date,
        "document_type": "opening_balance",
        "is_proforma": False,
        "description": data.get("description"),
        "extra_info": extra_info,
        "lines": lines,
    }

    sync_warehouse, warehouse_status = _parse_warehouse_sync_request(data)
    previous_product_ids: set[int] = set()
    if existing is not None:
        previous_product_ids = {
            int(row.product_id)
            for row in db.query(DocumentLine.product_id).filter(
                DocumentLine.document_id == int(existing.id),
                DocumentLine.product_id.isnot(None),
            )
        }

    if existing:
        saved = repo.update_document(existing.id, document_payload, auto_commit=False)
        if not saved:
            raise ApiError("UPDATE_FAILED", "UPDATE_FAILED", http_status=500)
    else:
        saved = repo.create_document(document_payload, auto_commit=False)

    warehouse_sync: Optional[Dict[str, Any]] = None
    if sync_warehouse:
        from app.services.opening_balance_warehouse_sync_service import (
            classify_products_for_opening_warehouse_sync,
            sync_opening_balance_warehouse_documents,
        )

        new_product_ids = {
            int(inv.get("product_id"))
            for inv in inventory_lines
            if inv.get("product_id") is not None
        }
        affected = previous_product_ids | new_product_ids
        classified = classify_products_for_opening_warehouse_sync(
            db, business_id, affected, fiscal_year_id=int(fy_id)
        )
        eligible = classified["eligible"]
        skipped_products = classified["skipped"]
        if eligible:
            warehouse_sync = sync_opening_balance_warehouse_documents(
                db,
                business_id,
                user_id,
                int(saved.id),
                eligible,
                post_documents=(warehouse_status == "posted"),
            )
        else:
            warehouse_sync = {
                "receipts_created": 0,
                "issues_created": 0,
                "lines_created": 0,
                "unchanged_lines": 0,
                "posted": warehouse_status == "posted",
                "document_ids": [],
                "drafts_replaced": 0,
            }
        warehouse_sync["skipped_products"] = skipped_products

    if auto_commit:
        db.commit()
        db.refresh(saved)

    if return_details:
        return _attach_opening_warehouse_documents(
            db, business_id, repo.get_document_details(saved.id) or {}, warehouse_sync
        )
    result: Dict[str, Any] = {"id": int(saved.id)}
    if warehouse_sync is not None:
        result["warehouse_sync"] = warehouse_sync
    return result


def preview_opening_balance(
    db: Session,
    business_id: int,
    data: Dict[str, Any],
) -> Dict[str, Any]:
    """پیش‌نمایش تراز افتتاحیه بدون ذخیره"""
    repo = DocumentRepository(db)
    fy_id, fy_start_date, fy_end_date = _ensure_fiscal_year(db, business_id, data.get("fiscal_year_id"))

    document_date = _coerce_document_date(data.get("document_date"), fy_start_date)
    _validate_ob_document_date_in_fiscal_year(document_date, fy_start_date, fy_end_date)
    currency_id = data.get("currency_id")
    if not currency_id:
        raise ApiError("CURRENCY_REQUIRED", "CURRENCY_REQUIRED", http_status=400)

    account_lines: List[Dict[str, Any]] = list(data.get("account_lines") or [])
    inventory_lines: List[Dict[str, Any]] = list(data.get("inventory_lines") or [])
    inventory_account_id: Optional[int] = data.get("inventory_account_id")
    auto_balance_to_equity: bool = bool(data.get("auto_balance_to_equity", False))
    equity_account_id: Optional[int] = data.get("equity_account_id")

    _validate_opening_balance_no_duplicate_refs(account_lines, inventory_lines)
    _validate_opening_balance_permanent_accounts(
        db,
        _opening_balance_account_ids_from_payload(
            account_lines, inventory_account_id, equity_account_id
        ),
    )

    # Build document lines (بدون ذخیره)
    lines: List[Dict[str, Any]] = []

    def _norm_amount(v: Any) -> Decimal:
        try:
            return Decimal(str(v or 0))
        except Exception:
            return Decimal(0)

    # 1) Account/person/bank/cash/petty-cash lines
    for ln in account_lines:
        debit = _norm_amount(ln.get("debit"))
        credit = _norm_amount(ln.get("credit"))
        if debit <= 0 and credit <= 0:
            continue
        lines.append(
            {
                "account_id": ln.get("account_id"),
                "person_id": ln.get("person_id"),
                "bank_account_id": ln.get("bank_account_id"),
                "cash_register_id": ln.get("cash_register_id"),
                "petty_cash_id": ln.get("petty_cash_id"),
                "debit": float(debit),
                "credit": float(credit),
                "description": ln.get("description"),
                "extra_info": ln.get("extra_info"),
            }
        )

    # 2) Inventory lines (movement=in) + total valuation
    inventory_total_value = Decimal(0)
    for inv in inventory_lines:
        qty = _norm_amount(inv.get("quantity"))
        if qty <= 0:
            continue
        info = dict(inv.get("extra_info") or {})
        info.setdefault("movement", "in")
        if info.get("movement") != "in":
            info["movement"] = "in"
        if info.get("warehouse_id") is None:
            raise ApiError("WAREHOUSE_REQUIRED", "WAREHOUSE_REQUIRED",
                http_status=400,
            )
        cost_price = _norm_amount(info.get("cost_price"))
        if cost_price > 0:
            inventory_total_value += qty * cost_price
        allocations = inv.get("allocations")
        if isinstance(allocations, list) and allocations:
            info["allocations"] = allocations
        lines.append(
            {
                "product_id": int(inv.get("product_id")),
                "quantity": float(qty),
                "debit": 0.0,
                "credit": 0.0,
                "description": inv.get("description"),
                "extra_info": info,
            }
        )

    if inventory_lines:
        if not inventory_account_id:
            raise ApiError("INVENTORY_ACCOUNT_REQUIRED", "INVENTORY_ACCOUNT_REQUIRED",
                http_status=400,
            )
        if inventory_total_value > 0:
            lines.append(
                {
                    "account_id": int(inventory_account_id),
                    "debit": float(inventory_total_value),
                    "credit": 0.0,
                    "description": "موجودی ابتدای دوره",
                }
            )

    # Auto-balance difference to equity
    if auto_balance_to_equity:
        total_debit = sum(Decimal(str(line.get("debit", 0) or 0)) for line in lines)
        total_credit = sum(Decimal(str(line.get("credit", 0) or 0)) for line in lines)
        diff = (total_debit - total_credit).quantize(Decimal("0.01"))
        # هر اختلاف غیرصفر (حتی دقیقاً 0.01) را ببند — قبلاً فقط > 0.01 بود و با خطای اعشار validate می‌شکست
        if diff != 0:
            if not equity_account_id:
                raise ApiError("EQUITY_ACCOUNT_REQUIRED", "EQUITY_ACCOUNT_REQUIRED",
                    http_status=400,
                )
            if diff > 0:
                lines.append(
                    {
                        "account_id": int(equity_account_id),
                        "debit": 0.0,
                        "credit": float(diff),
                        "description": "بستن اختلاف تراز افتتاحیه",
                    }
                )
            else:
                lines.append(
                    {
                        "account_id": int(equity_account_id),
                        "debit": float(-diff),
                        "credit": 0.0,
                        "description": "بستن اختلاف تراز افتتاحیه",
                    }
                )

    # Validate balance
    is_valid, err = repo.validate_document_balance(lines, allow_zero_amount_product_lines=True)
    if not is_valid:
        raise ApiError("INVALID_DOCUMENT", err, http_status=400)

    # محاسبه مجموع‌ها
    total_debit = sum(float(line.get("debit", 0) or 0) for line in lines)
    total_credit = sum(float(line.get("credit", 0) or 0) for line in lines)

    return {
        "fiscal_year_id": fy_id,
        "document_date": document_date,
        "currency_id": currency_id,
        "lines": lines,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "balance_diff": total_debit - total_credit,
        "is_balanced": abs(total_debit - total_credit) <= 0.01,
        "lines_count": len(lines),
        "inventory_account_id": inventory_account_id,
        "equity_account_id": equity_account_id,
        "auto_balance_to_equity": auto_balance_to_equity,
    }


def post_opening_balance(
    db: Session,
    business_id: int,
    user_id: int,
    fiscal_year_id: Optional[int],
) -> Dict[str, Any]:
    """نهایی‌سازی در تراکنش فراخواننده؛ commit بر عهدهٔ caller است."""
    fy_id, _, _ = _ensure_fiscal_year(db, business_id, fiscal_year_id)
    existing = _find_existing_ob_document(db, business_id, fy_id)
    if not existing:
        raise ApiError("OPENING_BALANCE_NOT_FOUND", "OPENING_BALANCE_NOT_FOUND", http_status=404)

    if (existing.extra_info or {}).get("posted") is True:
        return DocumentRepository(db).to_dict_with_lines(existing)

    payload = {
        "extra_info": {**(existing.extra_info or {}), "posted": True, "posted_by": int(user_id)},
    }
    repo = DocumentRepository(db)
    updated = repo.update_document(existing.id, payload, auto_commit=False)
    if not updated:
        raise ApiError("POST_FAILED", "POST_FAILED", http_status=500)
    return repo.get_document_details(updated.id) or {}


def unpost_opening_balance(
    db: Session,
    business_id: int,
    user_id: int,
    fiscal_year_id: Optional[int],
    request: Any = None,
) -> Dict[str, Any]:
    """لغو نهایی‌سازی بدون commit؛ فقط وقتی در همان سال سند عملیاتی نباشد.

    سند سیستمی شارژ کیف‌پول (source=wallet) مانع نیست، چون با خرید افزونه ساخته
    می‌شود و کاربر نمی‌تواند آن را حذف کند.
    """
    fy_id, _, _ = _ensure_fiscal_year(db, business_id, fiscal_year_id)
    existing = _find_existing_ob_document(db, business_id, fy_id)
    if not existing:
        raise ApiError("OPENING_BALANCE_NOT_FOUND", "OPENING_BALANCE_NOT_FOUND", http_status=404)

    extra = dict(existing.extra_info or {})
    if extra.get("posted") is not True:
        return DocumentRepository(db).to_dict_with_lines(existing)

    other_count = count_operational_documents_blocking_opening_unpost(
        db, int(business_id), int(fy_id)
    )
    if other_count > 0:
        raise ApiError("OPENING_BALANCE_UNPOST_BLOCKED", "OPENING_BALANCE_UNPOST_BLOCKED",
            http_status=409,
        )

    extra["posted"] = False
    extra.pop("posted_by", None)

    repo = DocumentRepository(db)
    updated = repo.update_document(existing.id, {"extra_info": extra}, auto_commit=False)
    if not updated:
        raise ApiError("UNPOST_FAILED", "UNPOST_FAILED", http_status=500)

    try:
        from app.services.activity_log_service import log_activity

        log_activity(
            db,
            user_id=int(user_id),
            category="accounting",
            action="opening_balance_unpost",
            description="لغو نهایی‌سازی تراز افتتاحیه",
            business_id=int(business_id),
            entity_type="document",
            entity_id=int(existing.id),
            before_data={"posted": True},
            after_data={"posted": False},
            request=request,
        )
    except Exception:
        pass

    return repo.get_document_details(updated.id) or {}


def _require_posted_opening_balance(existing: Document) -> None:
    if (existing.extra_info or {}).get("posted") is not True:
        raise ApiError(
            "OPENING_BALANCE_NOT_POSTED",
            "ثبت رسیدهای جامانده انبار فقط برای تراز افتتاحیهٔ نهایی‌شده ممکن است",
            http_status=409,
        )


def preview_missing_opening_warehouse_receipts(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int],
) -> Dict[str, Any]:
    fy_id, _, _ = _ensure_fiscal_year(db, business_id, fiscal_year_id)
    existing = _find_existing_ob_document(db, business_id, fy_id)
    if not existing:
        raise ApiError("OPENING_BALANCE_NOT_FOUND", "OPENING_BALANCE_NOT_FOUND", http_status=404)
    from app.services.opening_balance_warehouse_sync_service import (
        preview_missing_opening_warehouse_receipts as preview_rows,
    )

    return preview_rows(db, business_id, int(existing.id))


def apply_missing_opening_warehouse_receipts(
    db: Session,
    business_id: int,
    user_id: int,
    fiscal_year_id: Optional[int],
    product_ids: Optional[List[int]] = None,
    *,
    auto_commit: bool = True,
    request: Any = None,
) -> Dict[str, Any]:
    fy_id, _, _ = _ensure_fiscal_year(db, business_id, fiscal_year_id)
    existing = _find_existing_ob_document(db, business_id, fy_id, for_update=True)
    if not existing:
        raise ApiError("OPENING_BALANCE_NOT_FOUND", "OPENING_BALANCE_NOT_FOUND", http_status=404)
    _require_posted_opening_balance(existing)

    from app.services.opening_balance_warehouse_sync_service import (
        apply_missing_opening_warehouse_receipts as apply_rows,
    )

    warehouse_sync = apply_rows(
        db,
        business_id,
        user_id,
        int(existing.id),
        product_ids,
    )
    try:
        from app.services.activity_log_service import log_activity

        log_activity(
            db,
            user_id=int(user_id),
            category="warehouse",
            action="opening_balance_missing_warehouse_receipts",
            description="ثبت رسیدهای جامانده انبار تراز افتتاحیه",
            business_id=int(business_id),
            entity_type="document",
            entity_id=int(existing.id),
            after_data={
                "applied_product_ids": warehouse_sync.get("applied_product_ids") or [],
                "document_ids": warehouse_sync.get("document_ids") or [],
            },
            request=request,
        )
    except Exception:
        pass

    if auto_commit:
        db.commit()
        db.refresh(existing)

    repo = DocumentRepository(db)
    return _attach_opening_warehouse_documents(
        db, business_id, repo.get_document_details(existing.id) or {}, warehouse_sync
    )

