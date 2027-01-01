from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple
from datetime import datetime, date, timedelta, timezone
from app.core.datetime_utils import utc_now, utc_now_aware, utc_naive_to_iso_z
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import logging
import re
from collections import defaultdict, deque

from sqlalchemy.orm import Session, aliased, selectinload
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import and_, or_, func, cast, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError

from adapters.db.models.document import Document
from adapters.db.models.document_line import DocumentLine
from adapters.db.models.account import Account
from adapters.db.models.currency import Currency
from adapters.db.models.bank_account import BankAccount
from adapters.db.models.cash_register import CashRegister
from adapters.db.models.petty_cash import PettyCash
from adapters.db.models.check import Check, CheckType
from adapters.db.models.user import User
from adapters.db.models.fiscal_year import FiscalYear
from adapters.db.models.person import Person
from adapters.db.models.product import Product
from adapters.db.models.invoice_item_line import InvoiceItemLine
from adapters.db.models.tax_unit import TaxUnit
from adapters.db.models.product_bom import ProductBOM, ProductBOMOutput
from adapters.db.models.business import Business
from app.core.calendar import CalendarConverter, CalendarType
from app.core.business_calendar import business_today
from app.core.responses import ApiError, success_response
from app.core.transaction_lock import acquire_transaction_lock
from app.services.document_monetization_service import ensure_document_policy_allows_creation
from app.services.credit_service import get_business_credit_settings
from app.services.invoice_adjustments_service import (
    SALES_RECEIVABLE_TOTAL_KEY,
    sales_receivable_total_from_totals,
    total_with_tax_from_totals_dict,
)
from app.services.invoice_line_total_guard import validate_invoice_line_totals
from app.services.invoice_unit_conversion_service import (
    INVENTORY_QUANTITY_UNIT_MAIN,
    extra_info_dict,
    inventory_price_to_main,
    inventory_quantity_to_main,
    price_main_to_line,
    quantity_line_to_main,
)
from app.services.invoice_profit_costing import (
    document_rate_to_base,
    inventory_line_unit_cost_main_base,
    stamp_sales_return_in_layer_costs,
)
from app.services.warehouse_ownership_service import validate_invoice_warehouse_ownership
import jdatetime
import io
import csv


logger = logging.getLogger(__name__)


def _format_quantity_for_user_message(value: Any) -> str:
    """نمایش تعداد/موجودی در پیام کاربر؛ اگر مقدار صحیح است بدون قسمت اعشاری."""
    try:
        d = Decimal(str(value))
    except Exception:
        return str(value)
    try:
        iv = d.to_integral_value(rounding=ROUND_HALF_UP)
        if d == iv:
            return str(int(iv))
    except Exception:
        pass
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s if s else "0"


def _validate_invoice_line_custom_attributes(db: Session, business_id: int, line: Dict[str, Any]) -> None:
    """اعتبارسنجی extra_info.line_custom_attributes نسبت به ویژگی‌های لینک‌شده به کالا."""
    from app.services.product_attribute_service import validate_custom_attributes

    product_id = line.get("product_id")
    if not product_id:
        return
    extra_info = line.get("extra_info") or {}
    attrs = extra_info.get("line_custom_attributes")
    if not attrs:
        return
    if not isinstance(attrs, dict):
        raise ApiError("INVALID_LINE_ATTRIBUTES", "INVALID_LINE_ATTRIBUTES", http_status=400)
    ok, err = validate_custom_attributes(db, business_id, int(product_id), attrs)
    if not ok:
        raise ApiError("INVALID_LINE_ATTRIBUTES", "INVALID_LINE_ATTRIBUTES", http_status=400)


def invalidate_invoices_cache(business_id: int, fiscal_year_id: Optional[int] = None, invoice_id: Optional[int] = None, document_type: Optional[str] = None, project_id: Optional[int] = None):
	"""
	حذف تمام کش‌های مربوط به لیست فاکتورها یک کسب‌وکار
	
	این تابع از چند روش استفاده می‌کند:
	1. Tag-based invalidation با set ردیس: حذف انتخابی بر اساس business_id, fiscal_year_id, document_type و project_id (بهینه‌تر)
	2. Pattern-based invalidation: حذف تمام کلیدهای invoices_search:* (fallback برای اطمینان)
	3. Redis Pub/Sub: انتشار پیام invalidation برای تمام instanceها
	
	Args:
		business_id: شناسه کسب‌وکار
		fiscal_year_id: شناسه سال مالی (اختیاری - بسیار مهم)
			- اگر None باشد، تمام کش‌های مربوط به business_id حذف می‌شوند
			- اگر مشخص باشد، فقط کش‌های مربوط به آن fiscal_year_id حذف می‌شوند
		invoice_id: شناسه فاکتور خاص (اختیاری)
		document_type: نوع فاکتور (invoice_sales, invoice_purchase, ...) (اختیاری)
		project_id: شناسه پروژه (اختیاری)
	"""
	from app.core.cache import get_cache
	cache = get_cache()
	if not cache.enabled:
		return
	
	try:
		# روش 1: استفاده از invalidate_invoices_by_business (بهینه‌ترین روش)
		deleted_count = cache.invalidate_invoices_by_business(business_id, fiscal_year_id, invoice_id, document_type, project_id)
		if deleted_count > 0:
			logger.info(f"Invalidated {deleted_count} cache keys for business_id {business_id}, fiscal_year_id {fiscal_year_id}, invoice_id {invoice_id}, document_type {document_type}, project_id {project_id}")
		
		# روش 2: حذف تمام کلیدهای invoices_search:* (fallback برای اطمینان کامل)
		pattern = f"invoices_search:{business_id}:*"
		deleted_pattern = cache.delete_pattern(pattern)
		if deleted_pattern > 0:
			logger.info(f"Invalidated {deleted_pattern} cache keys using pattern: {pattern}")
		
		# حذف کش فاکتور خاص اگر مشخص شده باشد
		if invoice_id:
			invoice_pattern = f"invoice:{business_id}:{invoice_id}*"
			deleted_invoice = cache.delete_pattern(invoice_pattern)
			if deleted_invoice > 0:
				logger.info(f"Invalidated {deleted_invoice} cache keys for invoice_id {invoice_id} using pattern: {invoice_pattern}")
		
		# روش 3: انتشار پیام invalidation از طریق Redis Pub/Sub
		invalidation_message = {
			"type": "invoices_cache_invalidation",
			"business_id": business_id,
			"fiscal_year_id": fiscal_year_id,
			"invoice_id": invoice_id,
			"document_type": document_type,
			"project_id": project_id,
			"timestamp": None
		}
		try:
			import time
			invalidation_message["timestamp"] = time.time()
			cache.publish_invalidation("cache_invalidation", invalidation_message)
			logger.info(f"Published invalidation message for business_id {business_id}, fiscal_year_id {fiscal_year_id}, invoice_id {invoice_id}")
		except Exception as pub_error:
			logger.warning(f"Error publishing invalidation message: {pub_error}")
	
	except Exception as e:
		# خطا در invalidate نباید مانع عملیات اصلی شود
		logger.warning(f"Error invalidating invoices cache for business_id {business_id}: {e}")


# Supported invoice types (Document.document_type)
INVOICE_SALES = "invoice_sales"
INVOICE_SALES_RETURN = "invoice_sales_return"
INVOICE_PURCHASE = "invoice_purchase"
INVOICE_PURCHASE_RETURN = "invoice_purchase_return"
INVOICE_DIRECT_CONSUMPTION = "invoice_direct_consumption"
INVOICE_PRODUCTION = "invoice_production"
INVOICE_WASTE = "invoice_waste"

SUPPORTED_INVOICE_TYPES = {
    INVOICE_SALES,
    INVOICE_SALES_RETURN,
    INVOICE_PURCHASE,
    INVOICE_PURCHASE_RETURN,
    INVOICE_DIRECT_CONSUMPTION,
    INVOICE_PRODUCTION,
    INVOICE_WASTE,
}

# اسنادی که اقلام کالا در invoice_item_lines نگه داشته می‌شود (نه DocumentLine.product_id)
_INVOICE_DOC_TYPES_WITH_ITEM_LINES = frozenset(SUPPORTED_INVOICE_TYPES)

ALLOWED_INVOICE_PROFIT_METHODS = {"automatic", "manual", "disabled"}
ALLOWED_INVOICE_PROFIT_BASIS = {
    "purchase_price",
    "cost_price",
    "average_cost",
    "fifo",
    "fifo_jbfn",
    "lifo",
    "weighted_average",
    "moving_weighted_average",
    "standard_cost",
    "actual_cost",
}
ALLOWED_INVOICE_PROFIT_TYPES = {"gross", "net", "both"}
ALLOWED_INVOICE_PROFIT_OVERHEAD_TYPES = {"none", "production_overhead", "all_overhead", "custom_percent"}

# کلیدهای لینک اسناد جانبی روی extra_info.links فاکتور
INVOICE_LINK_RECEIPT_PAYMENT_IDS = "receipt_payment_document_ids"
INVOICE_LINK_EXPENSE_INCOME_IDS = "expense_income_document_ids"
INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID = "quick_sale_change_payment_document_id"


def _strip_invoice_side_document_links_from_document(document: Document) -> None:
    """حذف لینک‌های دریافت/پرداخت و هزینه/درآمد از extra فاکتور (پیش‌فاکتور نباید این لینک‌ها را نگه دارد)."""
    extra = dict(document.extra_info or {})
    links = dict(extra.get("links") or {})
    links.pop(INVOICE_LINK_RECEIPT_PAYMENT_IDS, None)
    links.pop(INVOICE_LINK_EXPENSE_INCOME_IDS, None)
    links.pop(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID, None)
    extra["links"] = links
    document.extra_info = _normalize_document_extra_info_for_storage(extra)
    flag_modified(document, "extra_info")


def _delete_invoice_linked_side_documents(
    db: Session,
    *,
    receipt_payment_ids: List[Any],
    expense_income_ids: List[Any],
    change_payment_id: Any = None,
) -> None:
    """
    حذف اسناد دریافت/پرداخت و هزینه/درآمد پیوندخورده به فاکتور (بدون commit؛ در همان تراکنش caller).
    """
    if receipt_payment_ids:
        from app.services.receipt_payment_service import delete_receipt_payment

        for rid in receipt_payment_ids:
            if rid is None:
                continue
            delete_receipt_payment(db, int(rid), commit=False)
    if change_payment_id is not None:
        from app.services.receipt_payment_service import delete_receipt_payment

        delete_receipt_payment(db, int(change_payment_id), commit=False)
    if expense_income_ids:
        from app.services.expense_income_service import delete_expense_income

        for eid in expense_income_ids:
            if eid is None:
                continue
            delete_expense_income(db, int(eid), commit=False)


def _normalize_invoice_profit_method(value: Optional[str]) -> str:
    method = str(value or "automatic").strip().lower()
    if method not in ALLOWED_INVOICE_PROFIT_METHODS:
        return "automatic"
    return method


def _normalize_invoice_profit_basis(value: Optional[str]) -> str:
    basis = str(value or "purchase_price").strip().lower()
    if basis in ("wma", "moving_wavg", "mwa"):
        basis = "moving_weighted_average"
    if basis not in ALLOWED_INVOICE_PROFIT_BASIS:
        return "purchase_price"
    return basis


def _normalize_invoice_profit_type(value: Optional[str]) -> str:
    calc_type = str(value or "gross").strip().lower()
    if calc_type not in ALLOWED_INVOICE_PROFIT_TYPES:
        return "gross"
    return calc_type


def _normalize_invoice_profit_overhead_type(value: Optional[str]) -> str:
    overhead_type = str(value or "none").strip().lower()
    if overhead_type not in ALLOWED_INVOICE_PROFIT_OVERHEAD_TYPES:
        return "none"
    return overhead_type


ALLOWED_INVOICE_PROFIT_FIFO_SHORTAGE_MODES = frozenset({"perpetual_mixed", "average_purchase_on_shortage"})


def _normalize_invoice_profit_fifo_shortage_mode(value: Optional[str]) -> str:
    """
    سیاست هزینه‌گذاری وقتی لایه‌های FIFO/LIFO به اندازه خروج کفایت نکند.
    - perpetual_mixed: همان رفتار قبلی (باقی‌مانده با آخرین قیمت لایه؛ بدون لایه → صفر)
    - average_purchase_on_shortage: مقدار بدون لایه با میانگین خرید تا تاریخ سند
    """
    s = str(value or "perpetual_mixed").strip().lower()
    if s in ("avg", "average", "avg_shortage"):
        s = "average_purchase_on_shortage"
    if s not in ALLOWED_INVOICE_PROFIT_FIFO_SHORTAGE_MODES:
        return "perpetual_mixed"
    return s


def _distinct_product_ids_for_invoice(db: Session, document_id: int) -> List[int]:
    rows = (
        db.query(InvoiceItemLine.product_id)
        .filter(
            InvoiceItemLine.document_id == int(document_id),
            InvoiceItemLine.product_id.isnot(None),
        )
        .distinct()
        .all()
    )
    return [int(r[0]) for r in rows]


def _movement_sort_key(mv: Dict[str, Any]) -> Tuple[Any, Any, int, int]:
    """ترتیب زمانی حرکات؛ در یک روز ابتدا زمان ثبت سند، سپس شناسه سند، سپس خط فاکتور."""
    ra = mv.get("registered_at")
    if ra is None:
        ra = datetime.min.replace(tzinfo=timezone.utc)
    elif isinstance(ra, datetime):
        # Documents use timezone-aware timestamps, while warehouse documents
        # currently use naive UTC timestamps. Normalize both before comparison.
        if ra.tzinfo is None:
            ra = ra.replace(tzinfo=timezone.utc)
        else:
            ra = ra.astimezone(timezone.utc)
    else:
        try:
            ra = datetime.fromisoformat(str(ra).replace("Z", "+00:00"))
            if ra.tzinfo is None:
                ra = ra.replace(tzinfo=timezone.utc)
            else:
                ra = ra.astimezone(timezone.utc)
        except (TypeError, ValueError):
            ra = datetime.min.replace(tzinfo=timezone.utc)
    return (
        mv["document_date"],
        ra,
        int(mv["document_id"]),
        int(mv.get("invoice_item_line_id") or 0),
    )


def _apply_movement_to_layers(mv: Dict[str, Any], layers: deque, *, reverse: bool) -> None:
    """اعمال یک حرکت in/out روی لایه‌های هزینه (همان منطق FIFO/LIFO انبار دائمی)."""
    mv_type = mv.get("movement")
    qty = Decimal(str(mv.get("quantity") or 0))
    if qty <= 0:
        return

    if mv_type == "in":
        layer = {
            "qty": qty,
            "cost": Decimal(str(mv.get("cost_price") or 0)),
        }
        if reverse:
            layers.appendleft(layer)
        else:
            layers.append(layer)
        return

    if mv_type == "out":
        remain = qty
        while remain > 0 and layers:
            top = layers[0]
            take = min(remain, Decimal(str(top.get("qty") or 0)))
            top["qty"] = Decimal(str(top.get("qty") or 0)) - take
            remain -= take
            if top["qty"] <= 0:
                layers.popleft()


def _copy_cost_layers(layers: deque) -> deque:
    """کپی عمیق لایه‌ها برای محاسبه بهای تمام‌شده بدون تخریب وضعیت."""
    return deque(
        {"qty": Decimal(str(top.get("qty") or 0)), "cost": Decimal(str(top.get("cost") or 0))}
        for top in layers
    )


def _build_cost_layers_from_movements(
    movements: List[Dict[str, Any]],
    *,
    reverse: bool = False,
) -> deque:
    """
    ساخت لایه‌های هزینه از حرکات تاریخی واقعی (in/out).
    reverse=False => FIFO ، reverse=True => LIFO
    """
    sorted_movements = sorted(movements, key=_movement_sort_key)
    layers: deque = deque()
    for mv in sorted_movements:
        _apply_movement_to_layers(mv, layers, reverse=reverse)
    return layers


def _unit_cost_at_target_outbound_line(
    movements: List[Dict[str, Any]],
    quantity: Decimal,
    document_id: int,
    invoice_item_line_id: int,
    *,
    reverse: bool,
    fifo_shortage_mode: str = "perpetual_mixed",
    average_unit_for_shortage: Optional[Decimal] = None,
) -> Optional[Decimal]:
    """
    بهای تمام‌شده میانگین واحد برای «همان» ردیف خروج، بلافاصله قبل از اعمال آن خروج (FIFO/LIFO دائمی).
    اگر ردیف در حرکات نباشد یا خروج نباشد → None.
    """
    qty = Decimal(str(quantity or 0))
    if qty <= 0:
        return Decimal(0)

    sorted_movements = sorted(movements, key=_movement_sort_key)
    layers: deque = deque()
    target_mv: Optional[Dict[str, Any]] = None
    for mv in sorted_movements:
        if int(mv["document_id"]) == int(document_id) and int(mv.get("invoice_item_line_id") or 0) == int(
            invoice_item_line_id
        ):
            target_mv = mv
            break
        _apply_movement_to_layers(mv, layers, reverse=reverse)

    if target_mv is None or target_mv.get("movement") != "out":
        return None

    return _consume_cost_layers_for_quantity(
        _copy_cost_layers(layers),
        qty,
        fifo_shortage_mode=fifo_shortage_mode,
        average_unit_for_shortage=average_unit_for_shortage,
    )


def _consume_cost_layers_for_quantity(
    layers: deque,
    quantity: Decimal,
    *,
    fifo_shortage_mode: str = "perpetual_mixed",
    average_unit_for_shortage: Optional[Decimal] = None,
) -> Decimal:
    """
    مصرف تعداد موردنیاز از لایه‌ها و بازگرداندن هزینه هر واحد.
    در کمبود لایه: perpetual_mixed با آخرین هزینه لایه؛ اگر لایه‌ای نبود صفر.
    average_purchase_on_shortage: باقی‌مانده با average_unit_for_shortage (یا صفر اگر None).
    """
    qty = Decimal(str(quantity or 0))
    if qty <= 0:
        return Decimal(0)

    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    use_avg = sm == "average_purchase_on_shortage" and average_unit_for_shortage is not None
    av = Decimal(str(average_unit_for_shortage or 0)) if use_avg else None

    remain = qty
    total_cost = Decimal(0)
    last_cost = Decimal(0)
    used_any = False

    while remain > 0 and layers:
        top = layers[0]
        layer_qty = Decimal(str(top.get("qty") or 0))
        if layer_qty <= 0:
            layers.popleft()
            continue
        layer_cost = Decimal(str(top.get("cost") or 0))
        take = min(remain, layer_qty)
        total_cost += take * layer_cost
        top["qty"] = layer_qty - take
        remain -= take
        last_cost = layer_cost
        used_any = True
        if top["qty"] <= 0:
            layers.popleft()

    if remain > 0:
        if use_avg and av is not None:
            total_cost += remain * av
        elif used_any:
            total_cost += remain * last_cost

    return total_cost / qty if qty > 0 else Decimal(0)


def _wma_resolve_wac_zero_stock(
    last_wac: Optional[Decimal],
    *,
    use_avg_shortage: bool,
    average_unit_for_shortage: Optional[Decimal],
) -> Decimal:
    if use_avg_shortage and average_unit_for_shortage is not None:
        return Decimal(str(average_unit_for_shortage))
    if last_wac is not None:
        return Decimal(str(last_wac))
    return Decimal(0)


def _wma_apply_movement_to_running_state(
    state: Tuple[Decimal, Decimal, Optional[Decimal]],
    mv: Dict[str, Any],
    *,
    fifo_shortage_mode: str,
    average_unit_for_shortage: Optional[Decimal],
) -> Tuple[Decimal, Decimal, Optional[Decimal]]:
    """به‌روزرسانی موجودی دائمی میانگین موزون (مقدار، ارزش، آخرین WAC اعمال‌شده)."""
    q, v, last_wac = state
    qty = Decimal(str(mv.get("quantity") or 0))
    if qty <= 0:
        return (q, v, last_wac)

    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    use_avg = sm == "average_purchase_on_shortage" and average_unit_for_shortage is not None

    if mv.get("movement") == "in":
        unit_cost = Decimal(str(mv.get("cost_price") or 0))
        new_q = q + qty
        new_v = v + qty * unit_cost
        new_last = (new_v / new_q) if new_q > 0 else last_wac
        return (new_q, new_v, new_last)

    if mv.get("movement") == "out":
        if q > 0:
            wac = v / q
        else:
            wac = _wma_resolve_wac_zero_stock(
                last_wac,
                use_avg_shortage=use_avg,
                average_unit_for_shortage=average_unit_for_shortage,
            )
        cogs = qty * wac
        return (q - qty, v - cogs, wac)

    return (q, v, last_wac)


def _wma_total_cost_for_quantity_from_state(
    q: Decimal,
    v: Decimal,
    last_wac: Optional[Decimal],
    sell_qty: Decimal,
    *,
    fifo_shortage_mode: str,
    average_unit_for_shortage: Optional[Decimal],
) -> Decimal:
    """هزینه کل برای یک خروج به میزان sell_qty بلافاصله قبل از اعمال آن خروج."""
    sell_qty = Decimal(str(sell_qty or 0))
    if sell_qty <= 0:
        return Decimal(0)

    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    use_avg = sm == "average_purchase_on_shortage" and average_unit_for_shortage is not None

    if q >= sell_qty:
        if q > 0:
            wac = v / q
        else:
            wac = _wma_resolve_wac_zero_stock(
                last_wac,
                use_avg_shortage=use_avg,
                average_unit_for_shortage=average_unit_for_shortage,
            )
        return sell_qty * wac

    total = Decimal(0)
    if q > 0:
        wac = v / q
        total += q * wac
        short = sell_qty - q
        if short > 0:
            if use_avg and average_unit_for_shortage is not None:
                total += short * Decimal(str(average_unit_for_shortage))
            else:
                total += short * wac
        return total

    wac = _wma_resolve_wac_zero_stock(
        last_wac,
        use_avg_shortage=use_avg,
        average_unit_for_shortage=average_unit_for_shortage,
    )
    return sell_qty * wac


def _unit_wma_cost_at_target_outbound_line(
    movements: List[Dict[str, Any]],
    quantity: Decimal,
    document_id: int,
    invoice_item_line_id: int,
    *,
    fifo_shortage_mode: str = "perpetual_mixed",
    average_unit_for_shortage: Optional[Decimal] = None,
) -> Optional[Decimal]:
    """
    بهای تمام‌شده هر واحد برای همان ردیف خروج با میانگین موزون متحرک دائمی،
    بلافاصله قبل از اعمال آن خروج.
    """
    qty = Decimal(str(quantity or 0))
    if qty <= 0:
        return Decimal(0)

    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    sorted_movements = sorted(movements, key=_movement_sort_key)
    state: Tuple[Decimal, Decimal, Optional[Decimal]] = (Decimal(0), Decimal(0), None)

    for mv in sorted_movements:
        if int(mv["document_id"]) == int(document_id) and int(mv.get("invoice_item_line_id") or 0) == int(
            invoice_item_line_id
        ):
            if mv.get("movement") != "out":
                return None
            q, v, last_wac = state
            total = _wma_total_cost_for_quantity_from_state(
                q,
                v,
                last_wac,
                qty,
                fifo_shortage_mode=sm,
                average_unit_for_shortage=average_unit_for_shortage,
            )
            return total / qty if qty > 0 else Decimal(0)

        state = _wma_apply_movement_to_running_state(
            state,
            mv,
            fifo_shortage_mode=sm,
            average_unit_for_shortage=average_unit_for_shortage,
        )
    return None


# --- Inventory & Costing helpers ---
def _get_costing_method(data: Dict[str, Any]) -> str:
    try:
        method = ((data.get("extra_info") or {}).get("costing_method") or "average").strip().lower()
        if method not in ("average", "fifo"):
            method = "average"
        return method
    except Exception:
        return "average"


def _is_inventory_posting_enabled(data: Dict[str, Any]) -> bool:
    """خواندن فلگ ثبت اسناد انبار از extra_info. پیش‌فرض: فعال (True)."""
    try:
        extra = data.get("extra_info") or {}
        val = extra.get("post_inventory")
        if val is None:
            return True
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)):
            return bool(val)
        s = str(val).strip().lower()
        return s not in ("false", "0", "no", "off")
    except Exception:
        return True


def _int_or_none(val: Any) -> Optional[int]:
    if val is None:
        return None
    try:
        i = int(val)
        return i if i > 0 else None
    except (TypeError, ValueError):
        return None


def _invoice_line_has_resolvable_warehouse(line: Dict[str, Any], document_extra: Dict[str, Any]) -> bool:
    extra = dict(line.get("extra_info") or {})
    if _int_or_none(line.get("warehouse_id")) is not None or _int_or_none(extra.get("warehouse_id")) is not None:
        return True
    return _int_or_none(document_extra.get("warehouse_id")) is not None


def _apply_invoice_missing_line_warehouse_policy(
    db: Session,
    business_id: int,
    lines_input: List[Dict[str, Any]],
    document_extra_info: Dict[str, Any],
    is_proforma: bool,
    post_inventory_enabled: bool,
) -> None:
    """اگر ثبت انبار فعال باشد، برای کالاهای انبارداری بدون انبار، سیاست کسب‌وکار اعمال یا خطای راهنما داده می‌شود."""
    if is_proforma or not post_inventory_enabled:
        return
    from adapters.db.models.warehouse import Warehouse as _WarehouseModel

    biz = db.query(Business).filter(Business.id == int(business_id)).first()
    if not biz:
        return
    policy = str(getattr(biz, "invoice_missing_line_warehouse_policy", None) or "reject").strip().lower()
    if policy not in ("reject", "use_default_warehouse"):
        policy = "reject"
    default_wh = _int_or_none(getattr(biz, "invoice_default_warehouse_id", None))
    fill_header = bool(getattr(biz, "invoice_default_warehouse_fill_document_header", True))

    missing_rows: List[int] = []
    for idx, ln in enumerate(lines_input, start=1):
        pid = ln.get("product_id")
        if not pid:
            continue
        qty = Decimal(str(ln.get("quantity", 0) or 0))
        if qty <= 0:
            continue
        info = dict(ln.get("extra_info") or {})
        if not bool(info.get("inventory_tracked", True)):
            continue
        from app.services.fixed_asset_capital_purchase import invoice_line_skips_warehouse

        if invoice_line_skips_warehouse(info):
            continue
        if _invoice_line_has_resolvable_warehouse(ln, document_extra_info):
            continue
        missing_rows.append(idx)

    if not missing_rows:
        return

    if policy == "use_default_warehouse":
        if default_wh is None:
            raise ApiError("INVOICE_DEFAULT_WAREHOUSE_NOT_SET", "INVOICE_DEFAULT_WAREHOUSE_NOT_SET",
                http_status=400,
            )
        wh_row = (
            db.query(_WarehouseModel)
            .filter(
                _WarehouseModel.id == int(default_wh),
                _WarehouseModel.business_id == int(business_id),
            )
            .first()
        )
        if not wh_row:
            raise ApiError("INVOICE_DEFAULT_WAREHOUSE_INVALID", "INVOICE_DEFAULT_WAREHOUSE_INVALID",
                http_status=400,
            )
        for ln in lines_input:
            pid = ln.get("product_id")
            if not pid:
                continue
            qty = Decimal(str(ln.get("quantity", 0) or 0))
            if qty <= 0:
                continue
            info = dict(ln.get("extra_info") or {})
            if not bool(info.get("inventory_tracked", True)):
                continue
            if _invoice_line_has_resolvable_warehouse(ln, document_extra_info):
                continue
            info["warehouse_id"] = int(default_wh)
            ln["extra_info"] = info
        if fill_header and _int_or_none(document_extra_info.get("warehouse_id")) is None:
            document_extra_info["warehouse_id"] = int(default_wh)
        return

    rows_txt = "، ".join(str(x) for x in missing_rows[:15])
    more = f" و {len(missing_rows) - 15} ردیف دیگر" if len(missing_rows) > 15 else ""
    raise ApiError(
        "INVOICE_WAREHOUSE_LINE_REQUIRED",
        (
            f"برای ثبت یا به‌روزرسانی فاکتور با «ثبت انبار»، باید برای کالاهای انبارداری، ردیف‌های {rows_txt}{more} "
            "انبار در همان ردیف یا «انبار فاکتور» در سربرگ مشخص شود. "
            "فاکتور را ویرایش کرده و انبار را انتخاب کنید؛ یا در تنظیمات > اطلاعات کسب‌وکار، بخش «سیاست انبار برای ردیف‌های بدون انبار»، "
            "گزینه «استفاده از انبار پیش‌فرض» را با تعیین انبار پیش‌فرض فعال کنید."
        ),
        http_status=400,
        details={"rows": missing_rows, "policy": "reject"},
    )


def _normalize_invoice_warehouse_release_mode(value: Any) -> str:
    """none | draft | posted"""
    if value is None:
        return "draft"
    s = str(value).strip().lower()
    if s in ("none", "off", "no", "disabled"):
        return "none"
    if s in ("posted", "final", "confirmed"):
        return "posted"
    if s == "draft":
        return "draft"
    return "draft"


def _extra_invoice_flag_unset(extra: Dict[str, Any], key: str) -> bool:
    """کلید ارسال نشده یا مقدارش null باشد → از تنظیم کسب‌وکار پر شود."""
    return key not in extra or extra.get(key) is None


def _apply_business_defaults_invoice_warehouse(db: Session, business_id: int, data: Dict[str, Any]) -> None:
    """
    اگر کلاینت post_inventory یا auto_post_warehouse را نفرستد (یا null)،
    از فیلد invoice_warehouse_release_mode روی کسب‌وکار استفاده می‌شود.
    """
    from adapters.db.models.business import Business

    biz = db.query(Business).filter(Business.id == int(business_id)).first()
    mode = _normalize_invoice_warehouse_release_mode(
        getattr(biz, "invoice_warehouse_release_mode", None) if biz else "draft"
    )
    raw = data.get("extra_info")
    extra: Dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
    if _extra_invoice_flag_unset(extra, "post_inventory"):
        extra["post_inventory"] = mode != "none"
    if _extra_invoice_flag_unset(extra, "auto_post_warehouse"):
        extra["auto_post_warehouse"] = mode == "posted"
    data["extra_info"] = extra


def _remove_old_invoice_warehouse_documents(
    db: Session,
    business_id: int,
    invoice_document_id: int,
    warehouse_document_ids: List[int],
    user_id: int,
) -> Set[str]:
    """
    حذف حوالهٔ پیش‌نویس یا لغو حوالهٔ قطعی و ثبت معکوس بایگانی.
    شناسه‌ها از links فاکتور می‌آید؛ اگر source_document_id با فاکتور دیگری ست شده باشد رد می‌شود.
    (source_type قدیمی اجباری نیست تا حواله‌های قدیمی بدون متادیتای درست لغو شوند.)

    موجودی اسناد فاکتور از invoice_item_lines محاسبه می‌شود؛ پست معکوس کل حوالهٔ فاکتور
    هنگام ویرایش، برای خطوطی که تغییر نکرده‌اند کنترل موجودی کاذب ایجاد می‌کند. فقط کاهش
    واقعیِ رسیدهای قبلی کنترل می‌شود و وضعیت posted برای ساخت حوالهٔ جایگزین حفظ می‌گردد.
    """
    from adapters.db.models.warehouse_document import WarehouseDocument
    from adapters.db.models.warehouse_document_line import WarehouseDocumentLine
    from adapters.db.models.warehouse import Warehouse
    from app.services.warehouse_service import cancel_warehouse_document

    seen: set[int] = set()
    posted_document_types: Set[str] = set()
    posted_receipts: Dict[Tuple[int, int], Decimal] = defaultdict(Decimal)
    posted_documents: Dict[int, Any] = {}
    for raw_id in warehouse_document_ids:
        try:
            wid = int(raw_id)
        except (TypeError, ValueError):
            continue
        if wid in seen:
            continue
        seen.add(wid)
        wh = db.query(WarehouseDocument).filter(WarehouseDocument.id == wid).first()
        if not wh or int(wh.business_id) != int(business_id):
            continue
        if wh.source_document_id is not None and int(wh.source_document_id) != int(invoice_document_id):
            continue
        st = (wh.status or "").strip().lower()
        if st == "posted":
            posted_document_types.add(str(wh.doc_type or "").strip().lower())
            posted_documents[wid] = wh
        if st == "draft":
            db.query(WarehouseDocumentLine).filter(
                WarehouseDocumentLine.warehouse_document_id == wh.id
            ).delete(synchronize_session=False)
            db.delete(wh)
        # cancelled: بدون اقدام

    if posted_documents:
        receipt_product_ids = set()
        receipt_lines: List[Any] = []
        for line in db.query(WarehouseDocumentLine).filter(
            WarehouseDocumentLine.warehouse_document_id.in_(list(posted_documents))
        ).all():
            if str(line.movement or "").strip().lower() != "in" or line.warehouse_id is None:
                continue
            receipt_lines.append(line)
            receipt_product_ids.add(int(line.product_id))
        receipt_products = {
            int(row.id): row
            for row in db.query(Product).filter(
                Product.business_id == int(business_id),
                Product.id.in_(list(receipt_product_ids)),
            ).all()
        } if receipt_product_ids else {}
        for line in receipt_lines:
            key = (int(line.product_id), int(line.warehouse_id))
            posted_receipts[key] += inventory_quantity_to_main(
                line.quantity,
                receipt_products.get(int(line.product_id)),
                getattr(line, "extra_info", None),
                strict=False,
            )

        # The invoice lines have already been replaced by update_invoice. Compare the new
        # receipts with the old posted receipt lines and reject only reductions that would
        # leave stock negative. Unchanged receipt lines must not be treated as withdrawals.
        invoice = db.query(Document).filter(
            Document.id == int(invoice_document_id),
            Document.business_id == int(business_id),
        ).first()
        new_receipts: Dict[Tuple[int, int], Decimal] = defaultdict(Decimal)
        tracked_product_ids = {
            int(row.id)
            for row in db.query(Product.id).filter(
                Product.business_id == int(business_id),
                Product.track_inventory.is_(True),
                Product.id.in_({product_id for product_id, _ in posted_receipts}),
            ).all()
        }
        if invoice and not bool(invoice.is_proforma) and _is_inventory_posting_enabled(
            {"extra_info": invoice.extra_info or {}}
        ):
            invoice_warehouse_id = (invoice.extra_info or {}).get("warehouse_id")
            for line in db.query(InvoiceItemLine).filter(
                InvoiceItemLine.document_id == int(invoice_document_id)
            ).all():
                info = extra_info_dict(line.extra_info)
                from app.services.fixed_asset_capital_purchase import invoice_line_skips_warehouse

                if invoice_line_skips_warehouse(info):
                    continue
                if int(line.product_id) not in tracked_product_ids or info.get("inventory_tracked") is False:
                    continue
                movement = info.get("movement") or _movement_from_type(invoice.document_type)[0]
                warehouse_id = info.get("warehouse_id", invoice_warehouse_id)
                if movement != "in" or warehouse_id is None:
                    continue
                try:
                    key = (int(line.product_id), int(warehouse_id))
                except (TypeError, ValueError):
                    continue
                new_receipts[key] += inventory_quantity_to_main(
                    line.quantity,
                    receipt_products.get(int(line.product_id)),
                    info,
                    strict=False,
                )

        reductions = {
            key: quantity - new_receipts.get(key, Decimal(0))
            for key, quantity in posted_receipts.items()
            if quantity > new_receipts.get(key, Decimal(0))
        }
        if reductions and invoice:
            biz = db.query(Business).filter(Business.id == int(business_id)).first()
            reduction_lines = [
                {
                    "product_id": product_id,
                    "quantity": float(quantity),
                    "extra_info": {
                        "warehouse_id": warehouse_id,
                        "inventory_quantity_unit": INVENTORY_QUANTITY_UNIT_MAIN,
                    },
                }
                for (product_id, warehouse_id), quantity in reductions.items()
            if product_id in tracked_product_ids
            ]
            enforced_lines = filter_outgoing_lines_for_stock_enforcement(
                db,
                int(business_id),
                reduction_lines,
                allow_negative_for_bulk=bool(getattr(biz, "allow_negative_inventory_for_bulk", False)),
                allow_negative_for_unique=bool(getattr(biz, "allow_negative_inventory_for_unique", False)),
                warehouse_doc_type="issue",
                transfer_require_positive_stock=False,
            )
            enforced_keys = {
                (int(line["product_id"]), int((line.get("extra_info") or {}).get("warehouse_id")))
                for line in enforced_lines
            }
            product_ids = sorted({product_id for product_id, _ in enforced_keys})
            warehouse_ids = sorted({warehouse_id for _, warehouse_id in enforced_keys})
            product_labels = {
                int(row.id): (str(row.name or ""), str(row.code or ""), str(row.inventory_mode or "bulk"))
                for row in db.query(Product.id, Product.name, Product.code, Product.inventory_mode).filter(
                    Product.business_id == int(business_id), Product.id.in_(product_ids)
                ).all()
            } if product_ids else {}
            warehouse_labels = {
                int(row.id): str(row.name or "")
                for row in db.query(Warehouse.id, Warehouse.name).filter(
                    Warehouse.business_id == int(business_id), Warehouse.id.in_(warehouse_ids)
                ).all()
            } if warehouse_ids else {}
            shortages: List[Dict[str, Any]] = []
            stock_check_date = max(
                [invoice.document_date]
                + [
                    warehouse_document.document_date
                    for warehouse_document in posted_documents.values()
                    if warehouse_document.document_date is not None
                ]
            )
            for product_id, warehouse_id in sorted(enforced_keys):
                final_available = _compute_available_stock(
                    db,
                    int(business_id),
                    product_id,
                    warehouse_id,
                    stock_check_date,
                    exclude_warehouse_document_ids=list(posted_documents),
                )
                if final_available >= 0:
                    continue
                reduction = reductions[(product_id, warehouse_id)]
                name, code, mode = product_labels.get(product_id, ("", "", "bulk"))
                shortages.append({
                    "product_id": product_id,
                    "product_name": name or "کالا",
                    "product_code": code or None,
                    "warehouse_id": warehouse_id,
                    "warehouse_name": warehouse_labels.get(warehouse_id),
                    "inventory_mode": mode,
                    "available_quantity": float(final_available + reduction),
                    "requested_quantity": float(reduction),
                    "shortage_quantity": float(-final_available),
                })
            if shortages:
                raise ApiError("INSUFFICIENT_STOCK", "INSUFFICIENT_STOCK",
                    http_status=409,
                    details={"shortages": shortages},
                )

    for wid in posted_documents:
        # Invoice movement is represented by the current invoice lines. Seal the old
        # warehouse mirror instead of posting its full inverse; that inverse would remove
        # unchanged receipts and can fail when any part of them has since been sold.
        cancel_warehouse_document(db, business_id, wid, user_id, seal_reversal=True)
    db.flush()
    return posted_document_types


def _persisted_invoice_lines_for_warehouse(db: Session, document_id: int) -> List[Dict[str, Any]]:
    """
    اقلام ذخیره‌شده برای ساخت حواله؛ شامل invoice_item_line_id برای پیوند قطعی سود/حواله.
    """
    rows = (
        db.query(InvoiceItemLine)
        .filter(InvoiceItemLine.document_id == int(document_id))
        .order_by(InvoiceItemLine.id.asc())
        .all()
    )
    lines_for_wh: List[Dict[str, Any]] = []
    for row in rows:
        extra = dict(row.extra_info or {})
        lines_for_wh.append(
            {
                "product_id": row.product_id,
                "quantity": float(row.quantity),
                "description": row.description,
                "extra_info": extra,
                "invoice_item_line_id": int(row.id),
            }
        )
    return lines_for_wh


def _create_warehouse_documents_for_invoice(
    db: Session,
    business_id: int,
    document: Document,
    user_id: int,
    lines_input: List[Dict[str, Any]],
    invoice_type: str,
    *,
    stock_exclude_warehouse_document_ids: Optional[List[int]] = None,
    post_warehouse_document_types: Optional[Set[str]] = None,
) -> List[int]:
    """
    ایجاد حواله(های) انبار از روی فاکتور در صورت فعال بودن post_inventory.
    در صورت ایجاد حواله، extra_info.links.warehouse_document_ids روی سند فاکتور به‌روز می‌شود.
    از اقلام پایدار دیتابیس استفاده می‌شود تا شناسه ردیف فاکتور روی خط حواله ذخیره شود.

    پیش‌فاکتور: حواله ساخته نمی‌شود؛ حرکات موجودی گزارش‌ها از invoice_item_lines تنها برای اسناد قطعی
    محاسبه می‌شود و حوالهٔ وابسته به فاکتور در همان محاسبه حذف می‌شود تا دوبرابر نشود؛
    ثبت حوالهٔ قطعی برای پیش‌فاکتور موجودی را با گزارش ناسازگار می‌کرد.
    """
    if bool(getattr(document, "is_proforma", False)):
        return []
    if not bool((document.extra_info or {}).get("post_inventory", True)):
        return []
    from app.services.warehouse_service import (
        create_from_invoice,
        invoice_lines_have_trackable_inventory_products,
        post_warehouse_document,
    )
    from adapters.db.models.product_instance import ProductInstance

    lines_for_wh = _persisted_invoice_lines_for_warehouse(db, int(document.id))
    if not lines_for_wh:
        return []

    _stock_ex_wh: Optional[List[int]] = None
    if stock_exclude_warehouse_document_ids:
        _stock_ex_wh = sorted({int(x) for x in stock_exclude_warehouse_document_ids if x is not None})

    created_wh_ids: List[int] = []
    auto_post_warehouse = bool((document.extra_info or {}).get("auto_post_warehouse", False))
    forced_post_types = {
        str(value or "").strip().lower() for value in (post_warehouse_document_types or set())
    }

    def should_post(warehouse_doc_type: str) -> bool:
        return auto_post_warehouse or str(warehouse_doc_type or "").strip().lower() in forced_post_types

    if invoice_type == INVOICE_PRODUCTION:
        out_lines = [ln for ln in lines_for_wh if (ln.get("extra_info") or {}).get("movement") == "out"]
        in_lines = [ln for ln in lines_for_wh if (ln.get("extra_info") or {}).get("movement") == "in"]
        if out_lines and invoice_lines_have_trackable_inventory_products(db, business_id, out_lines):
            wh_issue = create_from_invoice(db, business_id, document, out_lines, "issue", user_id)
            created_wh_ids.append(int(wh_issue.id))
            if should_post("issue"):
                post_warehouse_document(
                    db, int(wh_issue.id), stock_exclude_warehouse_document_ids=_stock_ex_wh
                )
        if in_lines and invoice_lines_have_trackable_inventory_products(db, business_id, in_lines):
            wh_receipt = create_from_invoice(db, business_id, document, in_lines, "receipt", user_id)
            created_wh_ids.append(int(wh_receipt.id))
            if should_post("receipt"):
                post_warehouse_document(
                    db, int(wh_receipt.id), stock_exclude_warehouse_document_ids=_stock_ex_wh
                )
    elif invoice_lines_have_trackable_inventory_products(db, business_id, lines_for_wh):
        if invoice_type in {INVOICE_SALES, INVOICE_PURCHASE_RETURN, INVOICE_WASTE, INVOICE_DIRECT_CONSUMPTION}:
            wh_type = "issue"
        elif invoice_type in {INVOICE_PURCHASE, INVOICE_SALES_RETURN}:
            wh_type = "receipt"
        else:
            wh_type = "issue"
        wh = create_from_invoice(db, business_id, document, lines_for_wh, wh_type, user_id)
        created_wh_ids.append(int(wh.id))

        if should_post(wh_type):
            post_warehouse_document(
                db, int(wh.id), stock_exclude_warehouse_document_ids=_stock_ex_wh
            )

            if invoice_type == INVOICE_SALES:
                for line in lines_for_wh:
                    instance_id = (line.get("extra_info") or {}).get("instance_id")
                    if instance_id:
                        instance = db.query(ProductInstance).filter(
                            ProductInstance.id == int(instance_id),
                            ProductInstance.business_id == business_id,
                        ).first()
                        if instance:
                            instance.status = "sold"
                            instance.current_invoice_id = document.id
                            instance.warehouse_id = None
                            db.flush()

    if created_wh_ids:
        extra = dict(document.extra_info) if document.extra_info else {}
        links = dict((extra.get("links") or {}))
        links["warehouse_document_ids"] = created_wh_ids
        extra["links"] = links
        document.extra_info = _normalize_document_extra_info_for_storage(extra)
        flag_modified(document, "extra_info")
        db.flush()

    return created_wh_ids


def _build_product_tax_snapshot_map(
    db: Session,
    business_id: int,
    product_ids: List[int],
) -> Dict[int, Dict[str, Any]]:
    """
    تهیه اطلاعات مالیاتی کالا برای ذخیره در snapshot خطوط فاکتور.
    """
    if not product_ids:
        return {}
    unique_ids = list({int(pid) for pid in product_ids if pid})
    if not unique_ids:
        return {}
    rows = db.query(
        Product.id,
        Product.tax_code,
        Product.tax_unit_id,
        Product.main_unit,
    ).filter(
        Product.business_id == business_id,
        Product.id.in_(unique_ids),
    ).all()
    unit_ids = {row.tax_unit_id for row in rows if row.tax_unit_id}
    unit_map: Dict[int, Dict[str, Any]] = {}
    if unit_ids:
        units = db.query(TaxUnit.id, TaxUnit.code, TaxUnit.name).filter(TaxUnit.id.in_(unit_ids)).all()
        for unit in units:
            unit_map[int(unit.id)] = {"code": unit.code, "name": unit.name}
    result: Dict[int, Dict[str, Any]] = {}
    for row in rows:
        unit_info = unit_map.get(int(row.tax_unit_id)) if row.tax_unit_id else None
        result[int(row.id)] = {
            "tax_code": row.tax_code,
            "tax_unit_id": int(row.tax_unit_id) if row.tax_unit_id else None,
            "tax_unit_code": unit_info["code"] if unit_info else None,
            "tax_unit_name": unit_info["name"] if unit_info else None,
            "product_main_unit": row.main_unit,
        }
    return result


def refresh_invoice_line_tax_snapshots(db: Session, document: Document) -> int:
    """
    به‌روزرسانی snapshot مالیاتی خطوط فاکتور از اطلاعات فعلی کالا.

    فاکتور هنگام ثبت/ویرایش، وضعیت مالیاتی کالا را در extra_info هر ردیف ذخیره می‌کند.
    اگر بعداً کد مالیاتی کالا تکمیل شود، بدون ویرایش مجدد فاکتور snapshot قدیمی
    (بدون tax_code) باقی می‌ماند و ارسال به مودیان با خطا متوقف می‌شود.
    """
    lines = (
        db.query(InvoiceItemLine)
        .filter(InvoiceItemLine.document_id == document.id)
        .all()
    )
    if not lines:
        return 0

    product_ids = [int(line.product_id) for line in lines if line.product_id]
    tax_map = _build_product_tax_snapshot_map(db, int(document.business_id), product_ids)
    updated = 0
    for line in lines:
        if not line.product_id:
            continue
        tax_meta = tax_map.get(int(line.product_id))
        if not tax_meta:
            continue
        snapshot = {k: v for k, v in tax_meta.items() if v is not None}
        if not snapshot:
            continue
        snapshot["captured_at"] = datetime.utcnow().isoformat()
        info = dict(line.extra_info or {})
        info["tax_snapshot"] = snapshot
        line.extra_info = info
        flag_modified(line, "extra_info")
        updated += 1

    if updated:
        db.flush()
    return updated


def _iter_product_movements(
    db: Session,
    business_id: int,
    product_ids: List[int],
    warehouse_ids: Optional[List[int]],
    up_to_date: date,
    exclude_document_id: Optional[int] = None,
):
    """
    بازگرداندن حرکات موجودی (ورودی/خروجی) از اسناد قطعی تا تاریخ مشخص برای مجموعه کالا/انبار.
    خروجی به ترتیب زمان/شناسه سند مرتب می‌شود.

    منبع اصلی: جدول invoice_item_lines (اقلام فاکتور). برای اسناد قدیمی، در صورت نبود اقلام فاکتور،
    از DocumentLine.product_id استفاده می‌شود تا از شمارش دوبل برای اسناد فاکتور جلوگیری شود.
    """
    if not product_ids:
        return []
    # فقط کالاهای با کنترل موجودی را لحاظ کن
    tracked_rows = (
        db.query(
            Product.id,
            Product.track_inventory,
            Product.main_unit,
            Product.secondary_unit,
            Product.unit_conversion_factor,
        )
        .filter(
            Product.business_id == business_id,
            Product.id.in_(list({int(pid) for pid in product_ids})),
        )
        .all()
    )
    product_by_id = {int(row.id): row for row in tracked_rows if bool(row.track_inventory)}
    tracked_ids: List[int] = list(product_by_id)
    if not tracked_ids:
        return []

    movements: List[Dict[str, Any]] = []

    # 1) حرکات از invoice_item_lines (معماری فعلی)
    iil_q = (
        db.query(InvoiceItemLine, Document)
        .join(Document, Document.id == InvoiceItemLine.document_id)
        .filter(
            and_(
                Document.business_id == business_id,
                Document.is_proforma == False,  # noqa: E712
                Document.document_date <= up_to_date,
                InvoiceItemLine.product_id.in_(tracked_ids),
            )
        )
    )
    if exclude_document_id is not None:
        iil_q = iil_q.filter(Document.id != int(exclude_document_id))
    iil_rows = iil_q.order_by(
        Document.document_date.asc(),
        Document.registered_at.asc(),
        Document.id.asc(),
        InvoiceItemLine.id.asc(),
    ).all()

    from app.services.invoice_remittance_stock import load_posted_invoice_remittance_coverage

    remittance_coverage = load_posted_invoice_remittance_coverage(
        db,
        business_id,
        tracked_ids,
        as_of_date=up_to_date,
    )

    for line, doc in iil_rows:
        info = line.extra_info or {}
        from app.services.fixed_asset_capital_purchase import invoice_line_skips_inventory_kardex

        if invoice_line_skips_inventory_kardex(info):
            continue
        try:
            posted = info.get("inventory_posted")
            if posted is False:
                continue
        except Exception:
            pass
        from app.services.invoice_remittance_stock import (
            invoice_line_counts_toward_stock,
            resolve_invoice_line_warehouse_id,
        )

        cover = remittance_coverage.cover_for(
            invoice_item_line_id=int(line.id),
            document_id=int(doc.id),
            product_id=int(line.product_id),
        )
        if not invoice_line_counts_toward_stock(info, cover):
            continue
        movement = info.get("movement") or None
        wh_id = resolve_invoice_line_warehouse_id(info, cover)
        if movement is None:
            inv_move, _ = _movement_from_type(doc.document_type)
            movement = inv_move
        if warehouse_ids:
            if wh_id is None:
                continue
            if int(wh_id) not in warehouse_ids:
                continue
        if movement not in ("in", "out"):
            continue
        movement_product = product_by_id.get(int(line.product_id))
        qty = inventory_quantity_to_main(
            line.quantity, movement_product, info, strict=False
        )
        if qty <= 0:
            continue
        cost_price = None
        if info.get("cogs_amount") is not None and qty > 0 and movement == "out":
            try:
                cost_price = Decimal(str(info.get("cogs_amount"))) / qty
            except Exception:
                cost_price = None
        if cost_price is None and info.get("cost_price") is not None:
            cost_price = inventory_price_to_main(
                info.get("cost_price"), movement_product, info, strict=False
            )
        if cost_price is None and info.get("unit_price") is not None:
            cost_price = inventory_price_to_main(
                info.get("unit_price"), movement_product, info, strict=False
            )
        movements.append(
            {
                "document_id": doc.id,
                "document_date": doc.document_date,
                "registered_at": doc.registered_at,
                "product_id": int(line.product_id),
                "warehouse_id": wh_id,
                "movement": movement,
                "quantity": qty,
                "cost_price": cost_price,
                "invoice_item_line_id": int(line.id),
                "document_type": doc.document_type or "",
            }
        )

    # 2) legacy: DocumentLine با product_id (اسناد غیرفاکتور یا دادهٔ قدیمی)
    q = db.query(DocumentLine, Document).join(Document, Document.id == DocumentLine.document_id).filter(
        and_(
            Document.business_id == business_id,
            Document.is_proforma == False,  # noqa: E712
            Document.document_date <= up_to_date,
            DocumentLine.product_id.in_(tracked_ids),
        )
    )
    if exclude_document_id is not None:
        q = q.filter(Document.id != int(exclude_document_id))
    rows = q.order_by(
        Document.document_date.asc(),
        Document.registered_at.asc(),
        Document.id.asc(),
        DocumentLine.id.asc(),
    ).all()
    for line, doc in rows:
        doc_type = str(doc.document_type or "")
        if doc_type in _INVOICE_DOC_TYPES_WITH_ITEM_LINES:
            continue
        info = line.extra_info or {}
        try:
            posted = info.get("inventory_posted")
            if posted is False:
                continue
        except Exception:
            pass
        movement = (info.get("movement") or None)
        wh_id_raw = info.get("warehouse_id")
        wh_id: Optional[int]
        try:
            wh_id = int(wh_id_raw) if wh_id_raw is not None else None
        except Exception:
            wh_id = None
        if movement is None:
            inv_move, _ = _movement_from_type(doc.document_type)
            movement = inv_move
        if warehouse_ids:
            if wh_id is None:
                continue
            if int(wh_id) not in warehouse_ids:
                continue
        if movement not in ("in", "out"):
            continue
        movement_product = product_by_id.get(int(line.product_id))
        qty = inventory_quantity_to_main(
            line.quantity, movement_product, info, strict=False
        )
        if qty <= 0:
            continue
        cost_price = None
        if info.get("cogs_amount") is not None and qty > 0 and movement == "out":
            try:
                cost_price = Decimal(str(info.get("cogs_amount"))) / qty
            except Exception:
                cost_price = None
        if cost_price is None and info.get("cost_price") is not None:
            cost_price = inventory_price_to_main(
                info.get("cost_price"), movement_product, info, strict=False
            )
        if cost_price is None and info.get("unit_price") is not None:
            cost_price = inventory_price_to_main(
                info.get("unit_price"), movement_product, info, strict=False
            )
        movements.append(
            {
                "document_id": doc.id,
                "document_date": doc.document_date,
                "registered_at": doc.registered_at,
                "product_id": int(line.product_id),
                "warehouse_id": wh_id,
                "movement": movement,
                "quantity": qty,
                "cost_price": cost_price,
                "invoice_item_line_id": 0,
                "document_type": doc.document_type or "",
            }
        )

    movements.sort(key=_movement_sort_key)
    return movements


def _compute_available_stock(
    db: Session,
    business_id: int,
    product_id: int,
    warehouse_id: Optional[int],
    up_to_date: date,
    exclude_document_id: Optional[int] = None,
    *,
    exclude_invoice_source_document_id: Optional[int] = None,
    exclude_warehouse_document_ids: Optional[List[int]] = None,
) -> Decimal:
    movements = _iter_product_movements(
        db,
        business_id,
        [product_id],
        [int(warehouse_id)] if warehouse_id is not None else None,
        up_to_date,
        exclude_document_id,
    )
    bal = Decimal(0)
    for mv in movements:
        if warehouse_id is not None and mv.get("warehouse_id") is not None and int(mv["warehouse_id"]) != int(warehouse_id):
            continue
        if mv["movement"] == "in":
            bal += mv["quantity"]
        elif mv["movement"] == "out":
            bal -= mv["quantity"]
    
    # اضافه کردن حرکات از حواله‌های انبار (WarehouseDocumentLine)
    from adapters.db.models.warehouse_document import WarehouseDocument
    from adapters.db.models.warehouse_document_line import WarehouseDocumentLine
    
    wh_movements_query = db.query(WarehouseDocumentLine).join(
        WarehouseDocument,
        WarehouseDocument.id == WarehouseDocumentLine.warehouse_document_id
    ).filter(
        and_(
            WarehouseDocument.business_id == business_id,
            WarehouseDocument.status == "posted",
            WarehouseDocument.document_date <= up_to_date,
            WarehouseDocumentLine.product_id == product_id,
        )
    )
    
    if warehouse_id is not None:
        wh_movements_query = wh_movements_query.filter(
            WarehouseDocumentLine.warehouse_id == warehouse_id
        )

    # حواله‌های آینه‌ای فاکتور و تراز افتتاحیه قبلاً در خطوط سند مالی لحاظ
    # شده‌اند؛ شمردن دوبارهٔ خطوط این حواله‌ها موجودی را دو برابر می‌کند.
    _wh_src_doc = aliased(Document)
    wh_movements_query = wh_movements_query.outerjoin(
        _wh_src_doc,
        and_(
            WarehouseDocument.source_document_id == _wh_src_doc.id,
            _wh_src_doc.business_id == business_id,
        ),
    ).filter(
        ~or_(
            func.lower(func.coalesce(WarehouseDocument.source_type, "")).in_(("invoice", "opening_balance")),
            and_(
                WarehouseDocument.source_document_id.isnot(None),
                _wh_src_doc.id.isnot(None),
                _wh_src_doc.document_type.in_((*SUPPORTED_INVOICE_TYPES, "opening_balance")),
            ),
        )
    )

    if exclude_warehouse_document_ids:
        _xwh = sorted({int(x) for x in exclude_warehouse_document_ids if x is not None})
        if _xwh:
            wh_movements_query = wh_movements_query.filter(~WarehouseDocument.id.in_(_xwh))

    # هنگام پست مجدد حوالهٔ همان فاکتور، حرکات تمام حواله‌های قطعی با source_document_id = همان سند
    # از محاسبه حذف می‌شود (حواله لغو/دستی معمولاً به شناسه حواله دیگر اشاره می‌کند، نه فاکتور).
    if exclude_invoice_source_document_id is not None:
        inv_doc_id = int(exclude_invoice_source_document_id)
        if inv_doc_id:
            wh_movements_query = wh_movements_query.filter(
                or_(
                    WarehouseDocument.source_document_id.is_(None),
                    WarehouseDocument.source_document_id != inv_doc_id,
                )
            )

    wh_movements = wh_movements_query.with_entities(WarehouseDocumentLine, WarehouseDocument).all()
    stock_product = db.get(Product, int(product_id))
    for wh_mv, wh_doc in wh_movements:
        # حوالهٔ معکوس لغو: موجودی با cancelled شدن اصل اصلاح شده؛ شمارش مجدد دوبرابر می‌کند.
        # (شامل معکوس فاکتور و معکوس دستی/کالای هزینه-درآمد)
        if _warehouse_doc_is_cancel_reversal_of_cancelled(db, business_id, wh_doc):
            continue
        qty_main = inventory_quantity_to_main(
            wh_mv.quantity, stock_product, wh_mv.extra_info, strict=False
        )
        if wh_mv.movement == "in":
            bal += qty_main
        elif wh_mv.movement == "out":
            bal -= qty_main
    
    return bal


def get_financial_stock_bulk(
    db: Session,
    business_id: int,
    product_ids: List[int],
    as_of_date: Optional[date] = None,
    warehouse_id: Optional[int] = None,
) -> Dict[int, Decimal]:
    """
    محاسبه موجودی مالی برای لیستی از کالاها.
    بر اساس حرکات موجودی از اقلام فاکتور (invoice_item_lines) و در نبود آن از خطوط سند (DocumentLine).
    بازگشت: Dict[product_id, quantity]
    """
    if not product_ids:
        return {}
    
    if as_of_date is None:
        from app.core.business_calendar import effective_stock_as_of

        as_of_date = effective_stock_as_of(db, business_id)
    
    # دریافت حرکات از اسناد مالی
    movements = _iter_product_movements(
        db,
        business_id,
        product_ids,
        [warehouse_id] if warehouse_id is not None else None,
        as_of_date,
        exclude_document_id=None,
    )
    
    # محاسبه موجودی
    stock_dict: Dict[int, Decimal] = {}
    for mv in movements:
        pid = int(mv["product_id"])
        qty = Decimal(str(mv["quantity"] or 0))
        if qty <= 0:
            continue
        
        # اگر انبار مشخص شده، فقط حرکات همان انبار را لحاظ کن
        if warehouse_id is not None and mv.get("warehouse_id") is not None:
            if int(mv["warehouse_id"]) != int(warehouse_id):
                continue
        
        if pid not in stock_dict:
            stock_dict[pid] = Decimal(0)
        
        if mv["movement"] == "in":
            stock_dict[pid] += qty
        elif mv["movement"] == "out":
            stock_dict[pid] -= qty
    
    # برای کالاهایی که حرکتی نداشتند، مقدار 0 برگردان
    for pid in product_ids:
        if pid not in stock_dict:
            stock_dict[pid] = Decimal(0)
    
    return stock_dict


def collect_stock_shortages(
    db: Session,
    business_id: int,
    document_date: date,
    outgoing_lines: List[Dict[str, Any]],
    exclude_document_id: Optional[int] = None,
    *,
    exclude_invoice_source_document_id: Optional[int] = None,
    exclude_warehouse_document_ids: Optional[List[int]] = None,
    exclude_production_order_id: Optional[int] = None,
    include_production_reservations: bool = False,
    enforce_sellable: bool = False,
) -> List[Dict[str, Any]]:
    # تجمیع نیاز خروجی به تفکیک کالا/انبار
    pending_required: List[Tuple[int, Optional[int], Decimal, Dict[str, Any]]] = []
    for ln in outgoing_lines:
        pid = int(ln.get("product_id"))
        info = extra_info_dict(ln.get("extra_info"))
        wh_id = info.get("warehouse_id")
        qty = Decimal(str(ln.get("quantity", 0) or 0))
        pending_required.append((pid, int(wh_id) if wh_id is not None else None, qty, info))

    from adapters.db.models.warehouse import Warehouse

    pids = list({item[0] for item in pending_required})
    wh_ids_unique = sorted({int(item[1]) for item in pending_required if item[1] is not None})
    product_labels: Dict[int, Tuple[str, str]] = {}
    product_units: Dict[int, Any] = {}
    if pids:
        for row in (
            db.query(
                Product.id,
                Product.name,
                Product.code,
                Product.main_unit,
                Product.secondary_unit,
                Product.unit_conversion_factor,
                Product.inventory_mode,
                Product.variant_mode,
                Product.track_inventory,
                Product.track_expiry,
                Product.min_remaining_shelf_life_days,
            )
            .filter(Product.business_id == business_id, Product.id.in_(pids))
            .all()
        ):
            product_labels[int(row.id)] = (str(row.name or ""), str(row.code or ""))
            product_units[int(row.id)] = row
    warehouse_labels: Dict[int, str] = {}
    if wh_ids_unique:
        for row in (
            db.query(Warehouse.id, Warehouse.name)
            .filter(Warehouse.business_id == business_id, Warehouse.id.in_(wh_ids_unique))
            .all()
        ):
            warehouse_labels[int(row.id)] = str(row.name or "")

    from app.services.variant_inventory_service import (
        acquire_variant_stock_locks,
        compute_available_variant_stock,
        expand_outgoing_shortage_requirements,
    )

    required_variant, lock_keys = expand_outgoing_shortage_requirements(
        db, business_id, outgoing_lines, product_units
    )
    if lock_keys:
        acquire_variant_stock_locks(db, business_id, lock_keys)

    shortages: List[Dict[str, Any]] = []
    mode_map: Dict[int, str] = {}
    if pids:
        mode_map = {
            int(row.id): str(row.inventory_mode or "bulk")
            for row in db.query(Product.id, Product.inventory_mode)
            .filter(Product.business_id == business_id, Product.id.in_(pids))
            .all()
        }

    # همهٔ کسری‌ها یک‌جا برگردانده می‌شوند تا کاربر مجبور به چند بار ذخیره نباشد.
    for (pid, wh_id, variant_id), req in required_variant.items():
        if variant_id is not None:
            avail = compute_available_variant_stock(
                db,
                business_id,
                pid,
                wh_id,
                int(variant_id),
                document_date,
                exclude_document_id,
                exclude_invoice_source_document_id=exclude_invoice_source_document_id,
                exclude_warehouse_document_ids=exclude_warehouse_document_ids,
            )
        else:
            avail = _compute_available_stock(
                db,
                business_id,
                pid,
                wh_id,
                document_date,
                exclude_document_id,
                exclude_invoice_source_document_id=exclude_invoice_source_document_id,
                exclude_warehouse_document_ids=exclude_warehouse_document_ids,
            )
        # Production reservations affect only explicitly production-linked stock
        # checks. Keeping this opt-in preserves the established behavior of
        # sales, purchases, returns, waste, and direct-consumption invoices.
        if include_production_reservations and wh_id is not None:
            from adapters.db.models.production_order import ProductionOrder, ProductionOrderMaterial

            reserved_query = db.query(func.coalesce(func.sum(ProductionOrderMaterial.reserved_quantity), 0)).join(
                ProductionOrder, ProductionOrder.id == ProductionOrderMaterial.production_order_id
            ).filter(
                ProductionOrder.business_id == int(business_id),
                ProductionOrder.status.in_(("released", "in_progress")),
                ProductionOrderMaterial.product_id == int(pid),
                ProductionOrderMaterial.warehouse_id == int(wh_id),
            )
            if exclude_production_order_id is not None:
                reserved_query = reserved_query.filter(ProductionOrder.id != int(exclude_production_order_id))
            avail -= Decimal(str(reserved_query.scalar() or 0))
        product_row = product_units.get(pid)
        from app.services.inventory_lot_service import is_expiry_tracked_product, sellable_quantity

        allow_expired_line = any(
            extra_info_dict(ln.get("extra_info")).get("allow_expired_lot_sale")
            or extra_info_dict(ln.get("extra_info")).get("manager_confirm_expired")
            for ln in outgoing_lines
            if int(ln.get("product_id") or 0) == int(pid)
        )
        if (
            enforce_sellable
            and not allow_expired_line
            and product_row is not None
            and is_expiry_tracked_product(product_row)
        ):
            sellable = sellable_quantity(
                db,
                business_id,
                product_row,
                wh_id,
                document_date,
                exclude_document_id=exclude_document_id,
                variant_id=int(variant_id) if variant_id is not None else None,
                exclude_invoice_source_document_id=exclude_invoice_source_document_id,
                exclude_warehouse_document_ids=exclude_warehouse_document_ids,
            )
            if sellable < req:
                avail = sellable
        if avail < req:
            pname, pcode = product_labels.get(pid, ("", ""))
            shortages.append(
                {
                    "product_id": pid,
                    "variant_id": int(variant_id) if variant_id is not None else None,
                    "product_name": pname or "کالا",
                    "product_code": pcode or None,
                    "warehouse_id": wh_id,
                    "warehouse_name": warehouse_labels.get(int(wh_id), "") if wh_id else None,
                    "inventory_mode": mode_map.get(pid, "bulk"),
                    "available_quantity": float(avail),
                    "requested_quantity": float(req),
                    "shortage_quantity": float(req - avail),
                }
            )
    variant_ids = {row["variant_id"] for row in shortages if row["variant_id"] is not None}
    if variant_ids:
        from adapters.db.models.product_variant import ProductVariant

        titles = {
            int(row.id): row.display_title or row.code
            for row in db.query(ProductVariant).filter(
                ProductVariant.business_id == business_id,
                ProductVariant.id.in_(variant_ids),
            )
        }
        for row in shortages:
            if row["variant_id"] is not None:
                row["variant_title"] = titles.get(row["variant_id"])
    return shortages


def _persist_invoice_variant_allocations(
    db: Session,
    business_id: int,
    created_lines: List[tuple[InvoiceItemLine, Dict[str, Any]]],
) -> None:
    if not created_lines:
        return
    from app.services.variant_allocation_service import persist_invoice_allocations

    pids = {int(item.product_id) for item, _payload in created_lines if item.product_id}
    products = {
        int(row.id): row
        for row in db.query(Product).filter(
            Product.business_id == int(business_id),
            Product.id.in_(list(pids)),
        ).all()
    } if pids else {}
    for item, payload in created_lines:
        product = products.get(int(item.product_id))
        if not product:
            continue
        persist_invoice_allocations(db, int(business_id), item, product, payload)
    _persist_invoice_lot_allocations(db, business_id, created_lines, products)


def _apply_expired_sale_confirm_permission(
    invoice_type: str,
    lines_input: List[Dict[str, Any]],
    *,
    user_can_confirm_expired_sale: bool,
) -> None:
    """پرچم فروش منقضی را فقط برای پسماند یا کاربر مجاز نگه می‌دارد."""
    if invoice_type == INVOICE_WASTE or user_can_confirm_expired_sale:
        return
    for ln in lines_input:
        extra = ln.get("extra_info")
        if not isinstance(extra, dict):
            continue
        extra.pop("allow_expired_lot_sale", None)
        extra.pop("manager_confirm_expired", None)


def _invoice_line_movement(document: Document, extra: Dict[str, Any]) -> str:
    explicit = extra.get("movement")
    if explicit in ("in", "out"):
        return str(explicit)
    doc_type = str(document.document_type or "")
    if doc_type in (INVOICE_SALES, INVOICE_PURCHASE_RETURN, INVOICE_WASTE, INVOICE_DIRECT_CONSUMPTION):
        return "out"
    if doc_type in (INVOICE_PURCHASE, INVOICE_SALES_RETURN, "opening_balance"):
        return "in"
    return str(explicit or "out")


def _persist_invoice_lot_allocations(
    db: Session,
    business_id: int,
    created_lines: List[tuple[InvoiceItemLine, Dict[str, Any]]],
    products: Dict[int, Product],
) -> None:
    if not created_lines:
        return
    from app.services.inventory_lot_allocation_service import persist_invoice_lot_allocations

    doc_ids = {int(item.document_id) for item, _ in created_lines}
    docs = {
        int(d.id): d
        for d in db.query(Document).filter(Document.id.in_(list(doc_ids))).all()
    } if doc_ids else {}
    for item, payload in created_lines:
        product = products.get(int(item.product_id))
        if not product:
            continue
        document = docs.get(int(item.document_id))
        if document is None:
            continue
        extra = extra_info_dict(item.extra_info)
        payload_extra = extra_info_dict(payload.get("extra_info") if isinstance(payload, dict) else None)
        extra = {**payload_extra, **extra}
        movement = _invoice_line_movement(document, extra)
        wh_raw = extra.get("warehouse_id")
        try:
            warehouse_id = int(wh_raw) if wh_raw is not None else None
        except (TypeError, ValueError):
            warehouse_id = None
        if warehouse_id is None:
            header = extra_info_dict(document.extra_info)
            try:
                warehouse_id = int(header.get("warehouse_id")) if header.get("warehouse_id") is not None else None
            except (TypeError, ValueError):
                warehouse_id = None
        allow_confirm = bool(extra.get("allow_expired_lot_sale") or extra.get("manager_confirm_expired"))
        allow_unsellable = None
        restore_from_sales = False
        source_invoice_id = None
        doc_type = str(document.document_type or "")
        if doc_type == INVOICE_WASTE:
            allow_confirm = True
            allow_unsellable = True
        if doc_type == INVOICE_SALES_RETURN:
            restore_from_sales = True
            header = extra_info_dict(document.extra_info)
            source_raw = (
                extra.get("returned_from_invoice_id")
                or extra.get("source_invoice_id")
                or extra.get("copy_from_invoice_id")
                or header.get("returned_from_invoice_id")
                or header.get("source_invoice_id")
                or header.get("copy_from_invoice_id")
            )
            try:
                source_invoice_id = int(source_raw) if source_raw is not None else None
            except (TypeError, ValueError):
                source_invoice_id = None
        if doc_type == "opening_balance":
            extra["allow_undated_opening"] = True
            payload_extra["allow_undated_opening"] = True
            if isinstance(payload, dict):
                merged = dict(payload)
                extra_payload = extra_info_dict(merged.get("extra_info"))
                extra_payload["allow_undated_opening"] = True
                merged["extra_info"] = extra_payload
                payload = merged
        persist_invoice_lot_allocations(
            db,
            int(business_id),
            item,
            product,
            payload if isinstance(payload, dict) else {},
            movement=movement,
            warehouse_id=warehouse_id,
            document_date=document.document_date or business_today(business_id),
            allow_expired_confirm=allow_confirm,
            allow_unsellable=allow_unsellable,
            restore_from_sales=restore_from_sales,
            source_invoice_id=source_invoice_id,
        )


def _acquire_inventory_stock_locks(
	db: Session,
	business_id: int,
	outgoing_lines: List[Dict[str, Any]],
) -> None:
	"""Serialize outgoing stock checks across invoice and warehouse routes."""
	stock_lock_keys = sorted(
		{
			(
				int(line.get("product_id")),
				int((line.get("extra_info") or {}).get("warehouse_id")),
			)
			for line in outgoing_lines
			if line.get("product_id") is not None
			and (line.get("extra_info") or {}).get("warehouse_id") is not None
		}
	)
	for product_id, warehouse_id in stock_lock_keys:
		acquire_transaction_lock(
			db,
			f"inventory_stock:{business_id}:{warehouse_id}:{product_id}",
		)


def _ensure_stock_sufficient(
    db: Session,
    business_id: int,
    document_date: date,
    outgoing_lines: List[Dict[str, Any]],
    exclude_document_id: Optional[int] = None,
    *,
    exclude_invoice_source_document_id: Optional[int] = None,
    exclude_warehouse_document_ids: Optional[List[int]] = None,
    exclude_production_order_id: Optional[int] = None,
    include_production_reservations: bool = False,
) -> None:
    # قفل تا commit/rollback تراکنش caller نگه داشته می‌شود.
    _acquire_inventory_stock_locks(db, business_id, outgoing_lines)

    shortages = collect_stock_shortages(
        db,
        business_id,
        document_date,
        outgoing_lines,
        exclude_document_id,
        exclude_invoice_source_document_id=exclude_invoice_source_document_id,
        exclude_warehouse_document_ids=exclude_warehouse_document_ids,
        exclude_production_order_id=exclude_production_order_id,
        include_production_reservations=include_production_reservations,
    )
    if not shortages:
        return
    first = shortages[0]
    pname = first.get("product_name") or "کالا"
    pcode = first.get("product_code")
    p_disp = f"«{pname}»" + (f" (کد {pcode})" if pcode else f" (شناسه {first['product_id']})")
    wh_name = first.get("warehouse_name")
    wh_id = first.get("warehouse_id")
    wh_disp = f"«{wh_name}»" if wh_name else (f"انبار (شناسه {wh_id})" if wh_id else "—")
    suffix = f" و {len(shortages) - 1} کالای دیگر" if len(shortages) > 1 else ""
    err_code = "VARIANT_INSUFFICIENT_STOCK" if first.get("variant_id") else "INSUFFICIENT_STOCK"
    raise ApiError(
        err_code,
        f"موجودی کافی برای کالا {p_disp}{suffix} در انبار {wh_disp} موجود نیست.",
        http_status=409,
        details={"shortages": shortages},
    )


def _validate_outgoing_stock_before_invoice_commit(
    db: Session,
    business_id: int,
    document: Document,
    invoice_type: str,
    lines_input: List[Dict[str, Any]],
    data: Dict[str, Any],
) -> None:
    """
    اگر فاکتور با post_inventory و auto_post_warehouse ذخیره شود، قبل از commit همان کنترل کسری
    که در post_warehouse_document انجام می‌شود را اجرا می‌کند تا فاکتور بدون حواله قطعی ثبت نشود.
    """
    if document.is_proforma:
        return
    if not _is_inventory_posting_enabled(data):
        return
    if not bool((document.extra_info or {}).get("auto_post_warehouse", False)):
        return

    from app.services.warehouse_service import invoice_lines_have_trackable_inventory_products

    if invoice_type == INVOICE_PRODUCTION:
        lines_candidates = [ln for ln in lines_input if (ln.get("extra_info") or {}).get("movement") == "out"]
    elif invoice_type in {
        INVOICE_SALES,
        INVOICE_PURCHASE_RETURN,
        INVOICE_WASTE,
        INVOICE_DIRECT_CONSUMPTION,
    }:
        lines_candidates = list(lines_input)
    else:
        return

    if not lines_candidates:
        return
    if not invoice_lines_have_trackable_inventory_products(db, business_id, lines_candidates):
        return

    candidate_product_ids = {
        int(ln["product_id"])
        for ln in lines_candidates
        if ln.get("product_id") is not None
    }
    products_by_id = {
        int(product.id): product
        for product in db.query(Product)
        .filter(
            Product.business_id == business_id,
            Product.id.in_(candidate_product_ids),
        )
        .all()
    } if candidate_product_ids else {}

    inv_wh = (document.extra_info or {}).get("warehouse_id")
    try:
        inv_wh_int = int(inv_wh) if inv_wh is not None else None
    except (TypeError, ValueError):
        inv_wh_int = None

    outgoing_lines: List[Dict[str, Any]] = []
    for ln in lines_candidates:
        pid = ln.get("product_id")
        try:
            qty = Decimal(str(ln.get("quantity", 0) or 0))
        except Exception:
            qty = Decimal(0)
        if not pid or qty <= 0:
            continue
        product = products_by_id.get(int(pid))
        if not product or not getattr(product, "track_inventory", False):
            continue
        extra = extra_info_dict(ln.get("extra_info"))
        wh_raw = extra.get("warehouse_id")
        if wh_raw is None:
            wh_raw = inv_wh_int
        if wh_raw is None:
            raise ApiError("WAREHOUSE_REQUIRED", "WAREHOUSE_REQUIRED",
                http_status=400,
            )
        try:
            wh_id = int(wh_raw)
        except (TypeError, ValueError):
            raise ApiError("WAREHOUSE_REQUIRED", "WAREHOUSE_REQUIRED", http_status=400)
        from app.services.variant_allocation_service import parse_payload_allocations
        from app.services.inventory_lot_allocation_service import parse_payload_lot_allocations

        outgoing_lines.append(
            {
                "product_id": int(pid),
                "quantity": float(qty),
                "allocations": parse_payload_allocations(ln),
                "lot_allocations": parse_payload_lot_allocations(ln),
                "extra_info": {
                    "warehouse_id": wh_id,
                    "movement": "out",
                    "inventory_tracked": True,
                    "unit": extra.get("unit"),
                    "inventory_quantity_unit": extra.get("inventory_quantity_unit"),
                    "allow_expired_lot_sale": extra.get("allow_expired_lot_sale"),
                    "lot_allocations": extra.get("lot_allocations"),
                },
            }
        )

    if not outgoing_lines:
        return

    biz = db.query(Business).filter(Business.id == int(business_id)).first()
    allow_bulk = bool(getattr(biz, "allow_negative_inventory_for_bulk", False)) if biz else False
    allow_unique = bool(getattr(biz, "allow_negative_inventory_for_unique", False)) if biz else False
    transfer_strict = bool(getattr(biz, "warehouse_transfer_require_positive_stock", True)) if biz else True
    lines_to_check = filter_outgoing_lines_for_stock_enforcement(
        db,
        int(business_id),
        outgoing_lines,
        allow_negative_for_bulk=allow_bulk,
        allow_negative_for_unique=allow_unique,
        warehouse_doc_type="issue",
        transfer_require_positive_stock=transfer_strict,
    )
    if not lines_to_check:
        return
    # قفل مرتب‌شده در _ensure_stock_sufficient گرفته می‌شود تا همین مسیر
    # برای ثبت مستقیم حوالهٔ انبار نیز به کار رود.
    _acquire_inventory_stock_locks(db, business_id, lines_to_check)
    shortages = collect_stock_shortages(
        db, business_id, document.document_date, lines_to_check,
        # InvoiceItemLineهای سند جاری پیش از این کنترل flush شده‌اند. اگر خود سند
        # حذف نشود، مقدار فروش یک‌بار در موجودی قابل‌استفاده کسر و بار دوم به‌عنوان
        # مقدار موردنیاز مقایسه می‌شود (مثلاً موجودی ۱ برای فروش ۱ رد می‌شود).
        exclude_document_id=int(document.id),
        exclude_invoice_source_document_id=None,
        exclude_warehouse_document_ids=None,
        exclude_production_order_id=(document.extra_info or {}).get("production_order_id"),
        include_production_reservations=(
            getattr(document, "document_type", None) == INVOICE_PRODUCTION
            and (document.extra_info or {}).get("production_order_id") is not None
        ),
        enforce_sellable=str(getattr(document, "document_type", None) or "") in (
            INVOICE_SALES,
            INVOICE_PURCHASE_RETURN,
        ),
    )
    if not shortages:
        return

    override = (document.extra_info or {}).get("_stock_override")
    if isinstance(override, dict) and override.get("authorized") is True:
        unique = [s for s in shortages if _product_inventory_mode_is_unique(s.get("inventory_mode"))]
        if unique:
            raise ApiError("UNIQUE_STOCK_OVERRIDE_FORBIDDEN", "UNIQUE_STOCK_OVERRIDE_FORBIDDEN",
                http_status=409,
                details={"shortages": unique},
            )
        extra = dict(document.extra_info or {})
        override = dict(override)
        override["shortages"] = shortages
        extra["_stock_override"] = override
        document.extra_info = _normalize_document_extra_info_for_storage(extra)
        flag_modified(document, "extra_info")
        db.flush()
        return

    raise ApiError("INSUFFICIENT_STOCK", "INSUFFICIENT_STOCK",
        http_status=409,
        details={"shortages": shortages},
    )


def _product_inventory_mode_is_unique(inventory_mode: Optional[str]) -> bool:
    return (inventory_mode or "bulk").strip().lower() == "unique"


def filter_outgoing_lines_for_stock_enforcement(
    db: Session,
    business_id: int,
    outgoing_lines: List[Dict[str, Any]],
    *,
    allow_negative_for_bulk: bool,
    allow_negative_for_unique: bool,
    warehouse_doc_type: Optional[str],
    transfer_require_positive_stock: bool,
) -> List[Dict[str, Any]]:
    """
    خطوطی که باید با _ensure_stock_sufficient کنترل شوند.
    اگر transfer_require_positive_stock و نوع سند transfer باشد، همه خطوط برمی‌گردد (کنترل کامل).
    در غیر این صورت، خطوط کالاهایی که سیاست کسب‌وکار اجازه منفی می‌دهد از لیست حذف می‌شوند.
    """
    if not outgoing_lines:
        return []
    doc_type = (warehouse_doc_type or "").strip().lower()
    if doc_type == "transfer" and transfer_require_positive_stock:
        return list(outgoing_lines)

    product_ids: List[int] = []
    for ln in outgoing_lines:
        pid = ln.get("product_id")
        if pid is not None:
            try:
                product_ids.append(int(pid))
            except (TypeError, ValueError):
                continue
    if not product_ids:
        return list(outgoing_lines)

    rows = (
        db.query(Product.id, Product.inventory_mode)
        .filter(Product.business_id == int(business_id), Product.id.in_(list(set(product_ids))))
        .all()
    )
    mode_map: Dict[int, str] = {int(r.id): (r.inventory_mode or "bulk") for r in rows}

    filtered: List[Dict[str, Any]] = []
    for ln in outgoing_lines:
        pid_raw = ln.get("product_id")
        if pid_raw is None:
            filtered.append(ln)
            continue
        try:
            pid = int(pid_raw)
        except (TypeError, ValueError):
            filtered.append(ln)
            continue
        mode = mode_map.get(pid, "bulk")
        if _product_inventory_mode_is_unique(mode):
            if allow_negative_for_unique:
                continue
        else:
            if allow_negative_for_bulk:
                continue
        filtered.append(ln)
    return filtered


def _calculate_fifo_cogs_for_outgoing(
    db: Session,
    business_id: int,
    document_date: date,
    outgoing_lines: List[Dict[str, Any]],
    exclude_document_id: Optional[int] = None,
) -> List[Decimal]:
    """
    محاسبه COGS بر اساس FIFO برای لیست خطوط خروجی؛ خروجی به همان ترتیب ورودی است.
    هر خط باید شامل product_id, quantity و extra_info.warehouse_id باشد.
    """
    # گردآوری حرکات تاریخی همه کالاهای موردنیاز
    product_ids = list({int(ln.get("product_id")) for ln in outgoing_lines})
    movements = _iter_product_movements(db, business_id, product_ids, None, document_date, exclude_document_id)
    movements = sorted(movements, key=_movement_sort_key)
    # ساخت لایه‌های FIFO به تفکیک کالا/انبار
    from collections import defaultdict, deque
    layers: Dict[Tuple[int, Optional[int]], deque] = defaultdict(deque)
    for mv in movements:
        key = (int(mv["product_id"]), int(mv["warehouse_id"]) if mv.get("warehouse_id") is not None else None)
        if mv["movement"] == "in":
            cost_price = mv.get("cost_price") or Decimal(0)
            layers[key].append({"qty": Decimal(mv["quantity"]), "cost": Decimal(cost_price)})
        elif mv["movement"] == "out":
            remain = Decimal(mv["quantity"])
            while remain > 0 and layers[key]:
                top = layers[key][0]
                take = min(remain, top["qty"])
                top["qty"] -= take
                remain -= take
                if top["qty"] <= 0:
                    layers[key].popleft()
            # اگر خروجی تاریخی بیشتر از ورودی‌هاست، لایه‌ها منفی نشوند (کسری قبلی)
            if remain > 0:
                # اجازه کسری تاریخی: لایه منفی نمی‌سازیم، هزینه صفر می‌ماند
                pass

    # محاسبه هزینه برای خطوط فعلی
    results: List[Decimal] = []
    for ln in outgoing_lines:
        pid = int(ln.get("product_id"))
        qty = Decimal(str(ln.get("quantity", 0) or 0))
        info = ln.get("extra_info") or {}
        wh_id = int(info.get("warehouse_id")) if info.get("warehouse_id") is not None else None
        key = (pid, wh_id)
        cost_total = Decimal(0)
        remain = qty
        temp_stack = []
        # مصرف از لایه‌ها
        while remain > 0 and layers[key]:
            top = layers[key][0]
            take = min(remain, top["qty"])
            cost_total += take * Decimal(top["cost"] or 0)
            top["qty"] -= take
            remain -= take
            temp_stack.append((take, top))
            if top["qty"] <= 0:
                layers[key].popleft()
        if remain > 0:
            # اگر لایه کافی نبود، باقی‌مانده را با آخرین هزینه یا صفر حساب کنیم
            last_cost = Decimal(0)
            if temp_stack:
                last_cost = Decimal(temp_stack[-1][1]["cost"] or 0)
            cost_total += remain * last_cost
        results.append(cost_total)
    return results


def _parse_iso_date(dt: str | datetime | date) -> date:
    if isinstance(dt, date):
        return dt
    if isinstance(dt, datetime):
        return dt.date()

    dt_str = str(dt).strip()

    try:
        dt_str_clean = dt_str.replace('Z', '+00:00')
        parsed = datetime.fromisoformat(dt_str_clean)
        return parsed.date()
    except Exception:
        pass

    try:
        if len(dt_str) == 10 and dt_str.count('-') == 2:
            return datetime.strptime(dt_str, '%Y-%m-%d').date()
    except Exception:
        pass

    try:
        if len(dt_str) == 10 and dt_str.count('/') == 2:
            parts = dt_str.split('/')
            if len(parts) == 3:
                year, month, day = parts
                try:
                    year_int = int(year)
                    month_int = int(month)
                    day_int = int(day)
                    if year_int > 1500:
                        jalali_date = jdatetime.date(year_int, month_int, day_int)
                        gregorian_date = jalali_date.togregorian()
                        return gregorian_date
                    else:
                        return datetime.strptime(dt_str, '%Y/%m/%d').date()
                except (ValueError, jdatetime.JalaliDateError):
                    return datetime.strptime(dt_str, '%Y/%m/%d').date()
    except Exception:
        pass

    raise ApiError("INVALID_DATE", f"Invalid date format: {dt}", http_status=400)


def _get_current_fiscal_year(db: Session, business_id: int) -> FiscalYear:
    fiscal_year = db.query(FiscalYear).filter(
        and_(
            FiscalYear.business_id == business_id,
            FiscalYear.is_last == True,
        )
    ).first()
    if not fiscal_year:
        raise ApiError("NO_FISCAL_YEAR", "No active fiscal year found for this business", http_status=400)
    return fiscal_year


def _get_fixed_account_by_code(db: Session, account_code: str) -> Account:
    account = db.query(Account).filter(
        and_(
            Account.business_id == None,  # noqa: E711
            Account.code == str(account_code),
        )
    ).first()
    if not account:
        raise ApiError("ACCOUNT_NOT_FOUND", f"Account with code {account_code} not found", http_status=500)
    return account


def _get_person_control_account(db: Session, invoice_type: str | None = None) -> Account:
    # انتخاب حساب طرف‌شخص بر اساس نوع فاکتور
    # فروش/برگشت از فروش → دریافتنی ها 10401
    # خرید/برگشت از خرید → پرداختنی ها 20201 (پیش‌فرض)
    try:
        inv_type = (invoice_type or "").strip()
        if inv_type in {INVOICE_SALES, INVOICE_SALES_RETURN}:
            return _get_fixed_account_by_code(db, "10401")
        # سایر موارد (شامل خرید/برگشت از خرید)
        return _get_fixed_account_by_code(db, "20201")
    except Exception:
        # fallback امن
        return _get_fixed_account_by_code(db, "20201")


def _build_doc_code(prefix_base: str) -> str:
    today = datetime.now().date()
    prefix = f"{prefix_base}-{today.strftime('%Y%m%d')}"
    return prefix


def _extract_totals_from_lines(lines: List[Dict[str, Any]]) -> Dict[str, Decimal]:
    gross = Decimal(0)
    discount = Decimal(0)
    tax = Decimal(0)
    net = Decimal(0)

    for line in lines:
        info = line.get("extra_info") or {}
        qty = Decimal(str(line.get("quantity", 0) or 0))
        unit_price = Decimal(str(info.get("unit_price", 0) or 0))
        line_discount = Decimal(str(info.get("line_discount", 0) or 0))
        tax_amount = Decimal(str(info.get("tax_amount", 0) or 0))
        line_total = info.get("line_total")
        if line_total is None:
            line_total = (qty * unit_price) - line_discount + tax_amount
        else:
            line_total = Decimal(str(line_total))

        gross += (qty * unit_price)
        discount += line_discount
        tax += tax_amount
        net += line_total

    return {
        "gross": gross,
        "discount": discount,
        "tax": tax,
        "net": net,
    }


def _split_sales_gross_by_item_type(
    lines: List[Dict[str, Any]],
    total_gross: Decimal,
) -> Tuple[Decimal, Decimal]:
    """تفکیک مبلغ ناخالص فروش به کالا و خدمت بر اساس نوع محصول.

    کالای بدون کنترل موجودی همچنان فروش کالا است؛ فقط ``item_type=خدمت``.
    ``goods_gross + service_gross`` همیشه برابر ``total_gross`` می‌ماند.
    """
    from app.services.invoice_inventory_policy import invoice_line_is_service

    service_gross = Decimal(0)
    for line in lines:
        info = line.get("extra_info") or {}
        qty = Decimal(str(line.get("quantity", 0) or 0))
        unit_price = Decimal(str(info.get("unit_price", 0) or 0))
        if invoice_line_is_service(info):
            service_gross += qty * unit_price
    if service_gross < 0:
        service_gross = Decimal(0)
    if service_gross > total_gross:
        service_gross = total_gross
    return total_gross - service_gross, service_gross


def _add_sales_revenue_document_lines(
    db: Session,
    *,
    document_id: int,
    accounts: Dict[str, Account],
    lines_input: List[Dict[str, Any]],
    gross: Decimal,
) -> None:
    goods_gross, service_gross = _split_sales_gross_by_item_type(lines_input, gross)
    if goods_gross > 0:
        db.add(
            DocumentLine(
                document_id=document_id,
                account_id=accounts["revenue"].id,
                debit=Decimal(0),
                credit=goods_gross,
                description="فروش کالا (قبل از تخفیف)",
            )
        )
    if service_gross > 0:
        db.add(
            DocumentLine(
                document_id=document_id,
                account_id=accounts["sales_service"].id,
                debit=Decimal(0),
                credit=service_gross,
                description="فروش خدمات (قبل از تخفیف)",
            )
        )


def _add_sales_return_revenue_document_lines(
    db: Session,
    *,
    document_id: int,
    accounts: Dict[str, Account],
    lines_input: List[Dict[str, Any]],
    gross: Decimal,
) -> None:
    goods_gross, service_gross = _split_sales_gross_by_item_type(lines_input, gross)
    if goods_gross > 0:
        db.add(
            DocumentLine(
                document_id=document_id,
                account_id=accounts["sales_return"].id,
                debit=goods_gross,
                credit=Decimal(0),
                description="برگشت از فروش (قبل از تخفیف)",
            )
        )
    if service_gross > 0:
        db.add(
            DocumentLine(
                document_id=document_id,
                account_id=accounts["sales_service_return"].id,
                debit=service_gross,
                credit=Decimal(0),
                description="برگشت از فروش خدمات (قبل از تخفیف)",
            )
        )


def _apply_purchase_invoice_accounting(
    db: Session,
    *,
    business_id: int,
    document_id: int,
    purchase_mode: str,
    accounts: Dict[str, Account],
    lines_input: List[Dict[str, Any]],
    person_id: Optional[int],
    tax: Decimal,
    total_with_tax: Decimal,
    description: Optional[str],
    invoice_type: str,
    header_extra: Dict[str, Any],
) -> None:
    """ثبت خرید: موجودی/GRNI برای کالای دارای موجودی؛ خدمت به ۷۰۴۰۱؛ سطر سرمایه‌ای بدهکار ۱۰۷."""
    from app.services.fixed_asset_capital_purchase import split_purchase_debit_amounts
    from app.services.fixed_asset_service import add_capital_cost_document_lines
    from app.services.invoice_adjustments_service import add_adjustment_document_lines
    from app.services.purchase_accounting_service import add_purchase_invoice_debit_lines

    split = split_purchase_debit_amounts(lines_input)
    add_purchase_invoice_debit_lines(
        db,
        document_id=int(document_id),
        mode=purchase_mode,
        accounts=accounts,
        gross=split.inventory_gross,
        service_gross=split.service_gross,
    )
    add_capital_cost_document_lines(
        db,
        business_id=int(business_id),
        document_id=int(document_id),
        capital_net_by_class=split.capital_net_by_class,
    )
    purchase_disc = split.purchase_discount_gl_credit(header_extra)
    if purchase_disc > 0:
        db.add(
            DocumentLine(
                document_id=document_id,
                account_id=accounts["purchase_discount"].id,
                debit=Decimal(0),
                credit=purchase_disc,
                description="تخفیفات خرید",
            )
        )
    if tax > 0:
        db.add(
            DocumentLine(
                document_id=document_id,
                account_id=accounts["vat_in"].id,
                debit=tax,
                credit=Decimal(0),
                description="مالیات بر ارزش افزوده ورودی",
            )
        )
    if person_id:
        db.add(
            DocumentLine(
                document_id=document_id,
                account_id=accounts["person"].id,
                person_id=person_id,
                debit=Decimal(0),
                credit=total_with_tax,
                description=description,
                extra_info={"side": "person", "person_id": person_id},
            )
        )
    add_adjustment_document_lines(
        db,
        business_id=business_id,
        document_id=int(document_id),
        invoice_type=invoice_type,
        accounts=accounts,
        header_extra=header_extra,
    )


def _apply_purchase_return_inventory_credits(
    db: Session,
    *,
    document_id: int,
    purchase_mode: str,
    accounts: Dict[str, Account],
    lines_input: List[Dict[str, Any]],
) -> None:
    """برگشت خرید: موجودی/GRNI فقط برای کالای دارای موجودی؛ خدمت به ۷۰۴۰۱."""
    from app.services.fixed_asset_capital_purchase import split_purchase_debit_amounts
    from app.services.purchase_accounting_service import add_purchase_return_credit_lines

    split = split_purchase_debit_amounts(lines_input)
    add_purchase_return_credit_lines(
        db,
        document_id=int(document_id),
        mode=purchase_mode,
        accounts=accounts,
        gross=split.inventory_gross,
        service_gross=split.service_gross,
    )


def _canonicalize_quick_sale_line_amounts(lines: List[Dict[str, Any]]) -> None:
    """Rebuild monetary line fields used by quick sales from their inputs."""
    for line in lines:
        info = dict(line.get("extra_info") or {})
        try:
            qty = Decimal(str(line.get("quantity", 0) or 0))
            unit_price = Decimal(
                str(info.get("unit_price", line.get("unit_price", 0)) or 0)
            )
            discount_type = str(
                info.get("discount_type", line.get("discount_type", "percent"))
                or "percent"
            ).strip().lower()
            discount_value = Decimal(
                str(info.get("discount_value", line.get("discount_value", 0)) or 0)
            )
            tax_rate = Decimal(
                str(info.get("tax_rate", line.get("tax_rate", 0)) or 0)
            )
        except Exception as exc:
            raise ApiError("INVALID_QUICK_SALE_LINE_AMOUNT", "INVALID_QUICK_SALE_LINE_AMOUNT",
                http_status=400,
            ) from exc
        if qty <= 0 or unit_price < 0 or discount_value < 0 or tax_rate < 0:
            raise ApiError("INVALID_QUICK_SALE_LINE_AMOUNT", "INVALID_QUICK_SALE_LINE_AMOUNT",
                http_status=400,
            )
        gross = qty * unit_price
        if discount_type == "percent":
            if discount_value > 100:
                raise ApiError("INVALID_QUICK_SALE_LINE_DISCOUNT", "INVALID_QUICK_SALE_LINE_DISCOUNT",
                    http_status=400,
                )
            line_discount = gross * discount_value / Decimal(100)
        elif discount_type == "amount":
            line_discount = discount_value
        else:
            raise ApiError("INVALID_QUICK_SALE_LINE_DISCOUNT", "INVALID_QUICK_SALE_LINE_DISCOUNT",
                http_status=400,
            )
        if line_discount > gross:
            raise ApiError("INVALID_QUICK_SALE_LINE_DISCOUNT", "INVALID_QUICK_SALE_LINE_DISCOUNT",
                http_status=400,
            )
        taxable = gross - line_discount
        tax_amount = taxable * tax_rate / Decimal(100)
        info.update(
            {
                "unit_price": float(unit_price),
                "discount_type": discount_type,
                "discount_value": float(discount_value),
                "line_discount": float(line_discount),
                "tax_rate": float(tax_rate),
                "tax_amount": float(tax_amount),
                "line_total": float(taxable + tax_amount),
            }
        )
        line["extra_info"] = info


def _extract_cogs_total(lines: List[Dict[str, Any]]) -> Decimal:
    total = Decimal(0)
    for line in lines:
        info = line.get("extra_info") or {}
        # اگر خط برای انبار پست نشده، در COGS لحاظ نشود
        if info.get("inventory_posted") is False:
            continue
        qty = Decimal(str(line.get("quantity", 0) or 0))
        if info.get("cogs_amount") is not None:
            total += Decimal(str(info.get("cogs_amount")))
            continue
        cost_price = info.get("cost_price")
        if cost_price is not None:
            total += (qty * Decimal(str(cost_price)))
            continue
        # fallback: use unit_price as cost if nothing provided
        unit_price = info.get("unit_price")
        if unit_price is not None:
            total += (qty * Decimal(str(unit_price)))
    return total


def _sync_payload_cost_price_to_item_lines(
    created_invoice_lines: List[tuple[InvoiceItemLine, Dict[str, Any]]],
) -> None:
    """Copy stamped extra_info.cost_price from payload dicts onto persisted invoice lines."""
    for item_line, payload in created_invoice_lines:
        pextra = extra_info_dict(payload.get("extra_info") if isinstance(payload, dict) else None)
        if pextra.get("cost_price") is None:
            continue
        info = dict(item_line.extra_info or {})
        if info.get("cost_price") == pextra.get("cost_price"):
            continue
        info["cost_price"] = pextra.get("cost_price")
        item_line.extra_info = info
        flag_modified(item_line, "extra_info")


def _positive_decimal(value: Any) -> Optional[Decimal]:
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not number.is_finite() or number <= 0:
        return None
    return number


def _positive_production_unit_cost(extra_info: Any) -> Optional[Decimal]:
    """A zero production cost is treated as missing so the server can recompute it."""
    return _positive_decimal(extra_info_dict(extra_info).get("cost_price"))


def apply_production_output_unit_price_from_cost(
    extra_info: Dict[str, Any],
    quantity: Any,
) -> Dict[str, Any]:
    """Copy a computed finished-good cost onto a blank unit price and line total."""
    info = dict(extra_info or {})
    if str(info.get("movement") or "") != "in":
        return info
    cost = _positive_decimal(info.get("cost_price"))
    unit = _positive_decimal(info.get("unit_price"))
    if cost is None or unit is not None:
        return info
    info["unit_price"] = float(cost)
    if _positive_decimal(info.get("line_total")) is None:
        qty = Decimal(str(quantity or 0))
        discount = Decimal(str(info.get("line_discount") or 0))
        tax = Decimal(str(info.get("tax_amount") or 0))
        info["line_total"] = float(qty * cost - discount + tax)
    return info


def _fill_blank_production_output_prices(
    created_invoice_lines: List[tuple[InvoiceItemLine, Dict[str, Any]]],
) -> None:
    """Persist finished-good unit prices before warehouse receipts are built."""
    for item_line, payload in created_invoice_lines:
        persisted = extra_info_dict(item_line.extra_info)
        payload_info = extra_info_dict(payload.get("extra_info") if isinstance(payload, dict) else None)
        merged = dict(persisted)
        if payload_info.get("cost_price") is not None:
            merged["cost_price"] = payload_info.get("cost_price")
        if not merged.get("movement") and payload_info.get("movement"):
            merged["movement"] = payload_info.get("movement")
        filled = apply_production_output_unit_price_from_cost(merged, item_line.quantity)
        if filled != persisted:
            item_line.extra_info = filled
            flag_modified(item_line, "extra_info")
        if isinstance(payload, dict):
            payload["extra_info"] = filled


_PRODUCTION_POSTING_DESCRIPTIONS = {
    "production_wip_materials": "انتقال مواد اولیه به WIP",
    "production_raw_issue": "خروج مواد اولیه از موجودی",
    "production_wip_overhead": "هزینه عملیات تولید (انتقال به WIP)",
    "production_overhead": "هزینه عملیات/سربار تولید",
    "production_finished_in": "ورود محصول نهایی به موجودی",
    "production_wip_relief": "انتقال محصول نهایی از WIP",
    "production_variance_unfavorable": "انحراف نامساعد بهای تولید",
    "production_variance_favorable": "انحراف مساعد بهای تولید",
    "production_wip_variance": "انتقال انحراف بها از WIP",
}


def _try_plugin_production_posting(
    db: Session,
    document: Document,
    business_id: int,
    accounts: Dict[str, Account],
    header_extra: Optional[Dict[str, Any]],
    out_lines: List[Dict[str, Any]],
    in_lines: List[Dict[str, Any]],
    created_invoice_lines: List[tuple],
) -> bool:
    """اگر افزونه تولید پیشرفته برنامهٔ ثبت بدهد، همان را سند می‌زند و True برمی‌گرداند."""
    from app.services.advanced_production_posting import plan_production_posting

    output_qty = Decimal(0)
    product_id = None
    for line in in_lines:
        qty = Decimal(str(line.get("quantity", 0) or 0))
        if qty <= 0:
            continue
        output_qty += qty
        if product_id is None and line.get("product_id"):
            product_id = int(line["product_id"])
    materials = _extract_cogs_total_for_invoice(out_lines)
    try:
        operations = Decimal(str((header_extra or {}).get("production_operations_total", 0) or 0))
    except Exception:
        operations = Decimal(0)
    plan = plan_production_posting(
        db,
        int(business_id),
        header_extra,
        materials,
        operations,
        output_qty,
        product_id=product_id,
    )
    if plan is None:
        return False
    role_accounts = {
        "wip": plan["wip_account_id"] or accounts["wip"].id,
        "raw_inventory": accounts["inventory"].id,
        "overhead": accounts["production_overhead"].id,
        "finished": plan["finished_goods_account_id"] or accounts["inventory"].id,
        "variance": plan["variance_account_id"] or accounts["production_overhead"].id,
    }
    for spec in plan["journal"]:
        db.add(DocumentLine(
            document_id=document.id,
            account_id=role_accounts[spec["role"]],
            debit=spec["debit"],
            credit=spec["credit"],
            description=_PRODUCTION_POSTING_DESCRIPTIONS.get(spec["description_key"], spec["description_key"]),
            extra_info={"source": spec["description_key"], "advanced_production": True},
        ))
    if plan.get("unit_cost") is not None:
        for line in in_lines:
            qty = Decimal(str(line.get("quantity", 0) or 0))
            if qty <= 0:
                continue
            extra = dict(line.get("extra_info") or {})
            extra["cost_price"] = float(plan["unit_cost"])
            extra["advanced_production_costing_method"] = plan["costing_method"]
            line["extra_info"] = extra
        _sync_payload_cost_price_to_item_lines(created_invoice_lines)
        _fill_blank_production_output_prices(created_invoice_lines)
    return True


def _waste_expense_account_id(db: Session, business_id: int, accounts: Dict[str, Account]) -> int:
    from app.services.advanced_production_posting import choose_waste_expense_account, mapped_scrap_expense_account_id

    return choose_waste_expense_account(
        accounts["waste_expense"].id,
        mapped_scrap_expense_account_id(db, int(business_id)),
    )


def _extract_cogs_total_for_invoice(lines: List[Dict[str, Any]]) -> Decimal:
    """
    محاسبه COGS برای فاکتورها (بدون بررسی inventory_posted).
    برای مصرف مستقیم، ضایعات و تولید استفاده می‌شود.
    خدمت و کالای بدون موجودی موجودی کالا را بستانکار نمی‌کنند.
    """
    from app.services.invoice_inventory_policy import invoice_line_posts_to_inventory

    total = Decimal(0)
    for line in lines:
        info = line.get("extra_info") or {}
        qty = Decimal(str(line.get("quantity", 0) or 0))
        if qty <= 0:
            continue
        if not invoice_line_posts_to_inventory(info):
            continue

        # اولویت: cogs_amount > cost_price > unit_price
        if info.get("cogs_amount") is not None:
            total += Decimal(str(info.get("cogs_amount")))
            continue
        cost_price = info.get("cost_price")
        if cost_price is not None:
            total += (qty * Decimal(str(cost_price)))
            continue
        # fallback: use unit_price as cost if nothing provided
        unit_price = info.get("unit_price")
        if unit_price is not None:
            total += (qty * Decimal(str(unit_price)))
    return total


def _resolve_accounts_for_invoice(db: Session, data: Dict[str, Any]) -> Dict[str, Account]:
    # امکان override از extra_info.account_codes
    overrides = ((data.get("extra_info") or {}).get("account_codes") or {})
    invoice_type = str(data.get("invoice_type", "")).strip()

    def code(name: str, default_code: str) -> str:
        return str(overrides.get(name) or default_code)

    grni_default_code = "10107"
    business_id_raw = data.get("business_id")
    if invoice_type in (INVOICE_PURCHASE, INVOICE_PURCHASE_RETURN) and business_id_raw is not None:
        from app.services.purchase_accounting_service import (
            PURCHASE_ACCOUNTING_DIRECT,
            grni_account_code_for_mode,
            resolve_purchase_accounting_mode,
        )

        purchase_mode = resolve_purchase_accounting_mode(
            db,
            int(business_id_raw),
            extra_info=data.get("extra_info"),
        )
        if purchase_mode != PURCHASE_ACCOUNTING_DIRECT:
            grni_default_code = grni_account_code_for_mode(purchase_mode)

    return {
        # درآمد و برگشت فروش مطابق چارت سید:
        "revenue": _get_fixed_account_by_code(db, code("revenue", "50001")),
        "sales_service": _get_fixed_account_by_code(db, code("sales_service", "60101")),
        "sales_return": _get_fixed_account_by_code(db, code("sales_return", "50002")),
        "sales_service_return": _get_fixed_account_by_code(db, code("sales_service_return", "70402")),
        # تخفیفات فروش و خرید (به‌صورت مجزا)
        "sales_discount": _get_fixed_account_by_code(db, code("sales_discount", "50003")),
        "purchase_discount": _get_fixed_account_by_code(db, code("purchase_discount", "40003")),
        "purchase_service": _get_fixed_account_by_code(db, code("purchase_service", "70401")),
        # موجودی، GRNI و ساخته‌شده (در نبود حساب مجزا)
        "inventory": _get_fixed_account_by_code(db, code("inventory", "10102")),
        "inventory_finished": _get_fixed_account_by_code(db, code("inventory_finished", "10102")),
        "grni": _get_fixed_account_by_code(db, code("grni", grni_default_code)),
        # بهای تمام شده و VAT ها مطابق سید
        "cogs": _get_fixed_account_by_code(db, code("cogs", "40001")),
        "vat_out": _get_fixed_account_by_code(db, code("vat_out", "20101")),
        "vat_in": _get_fixed_account_by_code(db, code("vat_in", "10104")),
        # مصرف مستقیم و ضایعات
        "direct_consumption": _get_fixed_account_by_code(db, code("direct_consumption", "70406")),
        "wip": _get_fixed_account_by_code(db, code("wip", "10106")),
        "waste_expense": _get_fixed_account_by_code(db, code("waste_expense", "70407")),
        # هزینه عملیات/سربار تولید (برای انتقال به WIP در فاکتور تولید)
        "production_overhead": _get_fixed_account_by_code(db, code("production_overhead", "70408")),
        # حساب‌های فروش اقساطی
        "unearned_installment_profit": _get_fixed_account_by_code(db, code("unearned_installment_profit", "10405")),
        "installment_profit": _get_fixed_account_by_code(db, code("installment_profit", "60205")),
        # طرف‌شخص بر اساس نوع فاکتور
        "person": _get_person_control_account(db, invoice_type),
    }


def _calculate_seller_commission(
    db: Session,
    invoice_type: str,
    header_extra: Dict[str, Any],
    totals: Dict[str, Any],
) -> Tuple[int | None, Decimal]:
    """محاسبه پورسانت فروشنده/بازاریاب بر اساس تنظیمات شخص یا override در فاکتور.

    Returns: (seller_id, commission_amount)
    """
    try:
        ei = header_extra or {}
        seller_id_raw = ei.get("seller_id")
        seller_id: int | None = int(seller_id_raw) if seller_id_raw is not None else None
    except Exception:
        seller_id = None
    if not seller_id:
        return (None, Decimal(0))

    # مبنای محاسبه
    gross = Decimal(str((totals or {}).get("gross", 0)))
    discount = Decimal(str((totals or {}).get("discount", 0)))
    net = gross - discount

    # اگر در فاکتور override شده باشد، همان اعمال شود
    commission_cfg = ei.get("commission") if isinstance(ei.get("commission"), dict) else None
    if commission_cfg:
        value = Decimal(str(commission_cfg.get("value", 0))) if commission_cfg.get("value") is not None else Decimal(0)
        ctype = (commission_cfg.get("type") or "").strip().lower()
        if value <= 0:
            return (seller_id, Decimal(0))
        if ctype == "percentage":
            amount = (net * value) / Decimal(100)
            return (seller_id, amount)
        if ctype == "amount":
            return (seller_id, value)
        return (seller_id, Decimal(0))

    # در غیر اینصورت، از تنظیمات شخص استفاده می‌کنیم
    person = db.query(Person).filter(Person.id == seller_id).first()
    if not person:
        return (seller_id, Decimal(0))

    # اگر شخص اجازه‌ی ثبت پورسانت در سند فاکتور را نداده است، صفر برگردان
    try:
        if not bool(getattr(person, "commission_post_in_invoice_document", False)):
            return (seller_id, Decimal(0))
    except Exception:
        pass

    exclude_discounts = bool(getattr(person, "commission_exclude_discounts", False))
    base_amount = gross if exclude_discounts else net

    amount = Decimal(0)
    if invoice_type == INVOICE_SALES:
        percent = getattr(person, "commission_sale_percent", None)
        fixed = getattr(person, "commission_sales_amount", None)
    elif invoice_type == INVOICE_SALES_RETURN:
        percent = getattr(person, "commission_sales_return_percent", None)
        fixed = getattr(person, "commission_sales_return_amount", None)
    else:
        percent = None
        fixed = None

    if percent is not None:
        try:
            p = Decimal(str(percent))
            if p > 0:
                amount = (base_amount * p) / Decimal(100)
        except Exception:
            pass
    elif fixed is not None:
        try:
            f = Decimal(str(fixed))
            if f > 0:
                amount = f
        except Exception:
            pass

    return (seller_id, amount)


def _person_id_from_header(data: Dict[str, Any]) -> Optional[int]:
    """شخص فاکتور از extra_info یا ریشهٔ payload (قرارداد ابزار AI)."""
    try:
        ei = data.get("extra_info") if isinstance(data.get("extra_info"), dict) else {}
        for candidate in (
            (ei or {}).get("person_id"),
            data.get("person_id"),
            data.get("customer_id"),
            data.get("supplier_id"),
            (ei or {}).get("customer_id"),
        ):
            if candidate is None or candidate == "":
                continue
            parsed = int(candidate)
            if parsed > 0:
                return parsed
        return None
    except Exception:
        return None


def _resolve_and_validate_person_id(db: Session, business_id: int, person_id: Optional[int]) -> Optional[int]:
    """
    اگر person_id مقدار داشته باشد، وجود شخص در جدول persons و تعلق به همان business_id را بررسی می‌کند.
    در صورت نامعتبر بودن (حذف شده یا متعلق به کسب‌وکار دیگر) ApiError با کد 400 پرتاب می‌شود
    تا از خطای ForeignKeyViolation در document_lines جلوگیری شود.
    """
    if person_id is None or person_id <= 0:
        return None
    person = db.query(Person).filter(
        and_(Person.id == person_id, Person.business_id == business_id)
    ).first()
    if not person:
        raise ApiError("PERSON_NOT_FOUND_OR_WRONG_BUSINESS", "PERSON_NOT_FOUND_OR_WRONG_BUSINESS",
            http_status=400,
        )
    return int(person_id)


def _normalize_document_extra_info_for_storage(extra_info: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """نرمال‌سازی extra_info قبل از ذخیره در دیتابیس تا فیلدهای عددی (مثل person_id) به صورت int ذخیره شوند."""
    if not extra_info or not isinstance(extra_info, dict):
        return extra_info
    from copy import deepcopy
    out = deepcopy(extra_info)
    for key in ("person_id", "seller_id"):
        val = out.get(key)
        if val is not None:
            try:
                out[key] = int(val)
            except (TypeError, ValueError):
                pass
    dd_raw = out.get("due_date")
    if dd_raw is not None and str(dd_raw).strip():
        try:
            dd_s = str(dd_raw).replace("Z", "+00:00")
            if "T" in dd_s:
                dd_s = dd_s.split("T")[0]
            out["due_date"] = _parse_iso_date(dd_s).isoformat()
        except Exception:
            out.pop("due_date", None)
    links = out.get("links")
    if isinstance(links, dict):
        links = dict(links)
        for key in ("warehouse_document_ids", "receipt_payment_document_ids"):
            arr = links.get(key)
            if isinstance(arr, list):
                try:
                    links[key] = [int(x) for x in arr if x is not None]
                except (TypeError, ValueError):
                    pass
        out["links"] = links
    return out


def _movement_from_type(invoice_type: str) -> Tuple[Optional[str], Optional[str]]:
    # Returns (movement_for_goods, reverse_movement) hints. Not strictly used for accounting.
    if invoice_type == INVOICE_SALES:
        return ("out", None)
    if invoice_type == INVOICE_SALES_RETURN:
        return ("in", None)
    if invoice_type == INVOICE_PURCHASE:
        return ("in", None)
    if invoice_type == INVOICE_PURCHASE_RETURN:
        return ("out", None)
    if invoice_type in (INVOICE_DIRECT_CONSUMPTION, INVOICE_WASTE):
        return ("out", None)
    if invoice_type == INVOICE_PRODUCTION:
        # production has both out (materials) and in (finished)
        return (None, None)
    return (None, None)


def _resolve_invoice_type_from_payload(
    data: Dict[str, Any],
    *,
    fallback: Optional[str] = None,
) -> str:
    """نوع فاکتور را از payload (invoice_type) یا مقدار فعلی سند برمی‌گرداند."""
    requested = str(data.get("invoice_type") or "").strip()
    if requested in SUPPORTED_INVOICE_TYPES:
        return requested
    fb = str(fallback or "").strip()
    if fb in SUPPORTED_INVOICE_TYPES:
        return fb
    return requested or fb


def _stamp_movement_on_invoice_lines(invoice_type: str, lines_input: List[Dict[str, Any]]) -> None:
    """movement ردیف‌ها را با نوع فاکتور هم‌راستا می‌کند (به‌جز تولید که in/out صریح دارد)."""
    if invoice_type == INVOICE_PRODUCTION:
        return
    default_move, _ = _movement_from_type(invoice_type)
    if default_move not in ("in", "out"):
        return
    for ln in lines_input:
        info = dict(ln.get("extra_info") or {})
        info["movement"] = default_move
        ln["extra_info"] = info


def _extra_info_fields_incompatible_with_invoice_type(invoice_type: str) -> frozenset:
    incompatible: set[str] = set()
    if invoice_type not in (INVOICE_SALES, INVOICE_SALES_RETURN):
        incompatible.update({"installment_plan", "seller_id", "commission"})
    if invoice_type not in (INVOICE_SALES, INVOICE_PURCHASE):
        incompatible.update({"invoice_adjustments", "global_discount"})
    if invoice_type not in (INVOICE_PURCHASE, INVOICE_PURCHASE_RETURN):
        incompatible.add("purchase_accounting_mode")
    if invoice_type != INVOICE_SALES:
        incompatible.add("customer_club")
    return frozenset(incompatible)


def _sanitize_extra_info_for_invoice_type_change(
    extra: Dict[str, Any],
    new_invoice_type: str,
    old_invoice_type: str,
) -> Dict[str, Any]:
    if new_invoice_type == old_invoice_type:
        return extra
    ex = dict(extra)
    for key in _extra_info_fields_incompatible_with_invoice_type(new_invoice_type):
        ex.pop(key, None)
    return ex


def _warehouse_document_is_invoice_sourced(db: Session, business_id: int, wh_doc: Any) -> bool:
    from adapters.db.models.warehouse_document import WarehouseDocument as _WhDoc

    if not isinstance(wh_doc, _WhDoc):
        return False
    if str(getattr(wh_doc, "source_type", None) or "").strip().lower() == "invoice":
        return True
    src_doc_id = getattr(wh_doc, "source_document_id", None)
    if src_doc_id is None:
        return False
    row = (
        db.query(Document.document_type)
        .filter(Document.id == int(src_doc_id), Document.business_id == int(business_id))
        .first()
    )
    if row is None:
        return False
    return str(row[0] or "") in SUPPORTED_INVOICE_TYPES


def _warehouse_doc_cancels_invoice_sourced_wh(db: Session, business_id: int, wh_doc: Any) -> bool:
    from adapters.db.models.warehouse_document import WarehouseDocument

    ex = getattr(wh_doc, "extra_info", None) or {}
    if not isinstance(ex, dict):
        return False
    cancel_id = ex.get("cancels_warehouse_document_id")
    if cancel_id is None:
        return False
    try:
        cid = int(cancel_id)
    except (TypeError, ValueError):
        return False
    src = (
        db.query(WarehouseDocument)
        .filter(WarehouseDocument.id == cid, WarehouseDocument.business_id == int(business_id))
        .first()
    )
    if not src:
        return False
    return _warehouse_document_is_invoice_sourced(db, business_id, src)


def _warehouse_doc_is_cancel_reversal_of_cancelled(db: Session, business_id: int, wh_doc: Any) -> bool:
    """حوالهٔ معکوسِ لغو وقتی اصل cancelled است؛ موجودی با حذف اصل اصلاح شده و شمارش معکوس دوبرابر می‌کند."""
    from adapters.db.models.warehouse_document import WarehouseDocument

    ex = getattr(wh_doc, "extra_info", None) or {}
    if not isinstance(ex, dict):
        return False
    if ex.get("audit_only_reversal") or ex.get("stock_already_corrected_by_cancel"):
        return True
    cancel_id = ex.get("cancels_warehouse_document_id")
    if cancel_id is None:
        return False
    try:
        cid = int(cancel_id)
    except (TypeError, ValueError):
        return False
    src = (
        db.query(WarehouseDocument)
        .filter(WarehouseDocument.id == cid, WarehouseDocument.business_id == int(business_id))
        .first()
    )
    if not src:
        return False
    return (src.status or "").strip().lower() == "cancelled"


_INVENTORY_LEDGER_REFRESH_TYPES = frozenset({INVOICE_PURCHASE, INVOICE_PURCHASE_RETURN})


def _validate_production_invoice_lines(
    db: Session,
    business_id: int,
    lines_input: List[Dict[str, Any]],
    header_extra: Dict[str, Any],
    exclude_document_id: Optional[int] = None,
) -> None:
    """اعتبارسنجی ردیف‌ها و فرمول تولید برای فاکتور تولید."""
    has_out = False
    has_in = False

    for i, line in enumerate(lines_input, start=1):
        extra_info = line.get("extra_info") or {}
        movement = extra_info.get("movement")

        if movement is None or (movement != "in" and movement != "out"):
            raise ApiError("INVALID_PRODUCTION_LINE", "INVALID_PRODUCTION_LINE",
                http_status=400,
            )

        if movement == "out":
            has_out = True
        elif movement == "in":
            has_in = True

        pid = line.get("product_id")
        if pid:
            product = db.query(Product).filter(
                Product.id == int(pid), Product.business_id == int(business_id)
            ).first()
            from app.services.product_variant_service import is_variant_inventory_product

            if is_variant_inventory_product(product):
                raise ApiError("VARIANT_NOT_SUPPORTED_HERE", "VARIANT_NOT_SUPPORTED_HERE",
                    http_status=422,
                )

    if not has_out:
        raise ApiError("INVALID_PRODUCTION_INVOICE", "INVALID_PRODUCTION_INVOICE",
            http_status=400,
        )

    if not has_in:
        raise ApiError("INVALID_PRODUCTION_INVOICE", "INVALID_PRODUCTION_INVOICE",
            http_status=400,
        )

    bom_ids = header_extra.get("bom_ids")
    if not bom_ids or not isinstance(bom_ids, list) or len(bom_ids) == 0:
        raise ApiError("BOM_REQUIRED", "BOM_REQUIRED",
            http_status=400,
        )

    output_product_ids_in_invoice: set[int] = set()
    for line in lines_input:
        line_extra = line.get("extra_info") or {}
        if line_extra.get("movement") == "in":
            product_id = line.get("product_id")
            if product_id:
                output_product_ids_in_invoice.add(int(product_id))

    for bom_id in bom_ids:
        try:
            bom_id_int = int(bom_id)
        except (ValueError, TypeError):
            continue

        bom = db.get(ProductBOM, bom_id_int)
        if not bom or bom.business_id != business_id:
            continue

        bom_outputs = db.query(ProductBOMOutput).filter(ProductBOMOutput.bom_id == bom_id_int).all()

        if not bom_outputs:
            logger.warning(
                "فرمول تولید %s (کالا: %s) هیچ خروجی تعریف نشده است",
                bom_id_int,
                bom.product_id,
            )
            continue

        bom_product_in_outputs = any(
            output.output_product_id == bom.product_id for output in bom_outputs
        )
        if not bom_product_in_outputs:
            logger.warning(
                "کالای فرمول تولید %s (product_id: %s) در خروجی‌های فرمول تعریف نشده است.",
                bom_id_int,
                bom.product_id,
            )

        missing_outputs: List[str] = []
        for output in bom_outputs:
            if output.output_product_id not in output_product_ids_in_invoice:
                output_product = db.get(Product, output.output_product_id)
                product_name = output_product.name if output_product else f"کالا #{output.output_product_id}"
                missing_outputs.append(product_name)

        if missing_outputs:
            missing_names = "، ".join(missing_outputs)
            raise ApiError("MISSING_BOM_OUTPUTS", "MISSING_BOM_OUTPUTS"
                f"لطفاً همه خروجی‌های فرمول تولید را در فاکتور شامل کنید.",
                http_status=400,
            )

    production_order_id = header_extra.get("production_order_id")
    if production_order_id is None:
        return  # legacy production invoices remain supported
    try:
        production_order_id = int(production_order_id)
    except (TypeError, ValueError) as exc:
        raise ApiError("INVALID_PRODUCTION_ORDER", "INVALID_PRODUCTION_ORDER", http_status=400) from exc

    from adapters.db.models.production_order import ProductionOrder, ProductionOrderMaterial, ProductionOrderOutput

    acquire_transaction_lock(db, f"production_order:{business_id}:{production_order_id}")
    order = db.query(ProductionOrder).filter(
        ProductionOrder.id == production_order_id,
        ProductionOrder.business_id == int(business_id),
    ).with_for_update().first()
    if not order:
        raise ApiError("PRODUCTION_ORDER_NOT_FOUND", "PRODUCTION_ORDER_NOT_FOUND", http_status=404)
    if order.status != "in_progress":
        raise ApiError("PRODUCTION_ORDER_NOT_IN_PROGRESS", "PRODUCTION_ORDER_NOT_IN_PROGRESS", http_status=409)
    if int(order.bom_id) not in {int(value) for value in bom_ids if str(value).isdigit()}:
        raise ApiError("PRODUCTION_ORDER_BOM_MISMATCH", "PRODUCTION_ORDER_BOM_MISMATCH", http_status=409)

    planned_inputs: Dict[int, Decimal] = defaultdict(Decimal)
    planned_input_warehouses: Dict[int, set[int]] = defaultdict(set)
    for item in db.query(ProductionOrderMaterial).filter(ProductionOrderMaterial.production_order_id == order.id).all():
        planned_inputs[int(item.product_id)] += Decimal(str(item.planned_quantity or 0))
        planned_input_warehouses[int(item.product_id)].add(int(item.warehouse_id))
    planned_outputs: Dict[int, Decimal] = defaultdict(Decimal)
    order_outputs = db.query(ProductionOrderOutput).filter(ProductionOrderOutput.production_order_id == order.id).all()
    order_materials = db.query(ProductionOrderMaterial).filter(ProductionOrderMaterial.production_order_id == order.id).all()
    materials_by_id = {int(item.id): item for item in order_materials}
    outputs_by_id = {int(item.id): item for item in order_outputs}
    for item in order_outputs:
        planned_outputs[int(item.product_id)] += Decimal(str(item.planned_quantity or 0))

    already_used: Dict[Tuple[str, int], Decimal] = defaultdict(Decimal)
    already_used_by_row: Dict[Tuple[str, int], Decimal] = defaultdict(Decimal)
    linked_documents = db.query(Document).filter(
        Document.business_id == int(business_id),
        Document.document_type == INVOICE_PRODUCTION,
        Document.is_proforma.is_(False),
    ).all()
    for linked in linked_documents:
        if exclude_document_id is not None and int(linked.id) == int(exclude_document_id):
            continue
        linked_extra = linked.extra_info or {}
        try:
            linked_order_id = int(linked_extra.get("production_order_id"))
        except (TypeError, ValueError):
            continue
        if linked_order_id != production_order_id:
            continue
        for old_line in db.query(InvoiceItemLine).filter(InvoiceItemLine.document_id == linked.id).all():
            old_extra = old_line.extra_info or {}
            movement = old_extra.get("movement")
            if movement in ("in", "out"):
                already_used[(movement, int(old_line.product_id))] += Decimal(str(old_line.quantity or 0))
                row_key = "production_order_material_id" if movement == "out" else "production_order_output_id"
                try:
                    old_row_id = int(old_extra.get(row_key))
                    already_used_by_row[(movement, old_row_id)] += Decimal(str(old_line.quantity or 0))
                except (TypeError, ValueError):
                    pass

    requested: Dict[Tuple[str, int], Decimal] = defaultdict(Decimal)
    requested_by_row: Dict[Tuple[str, int], Decimal] = defaultdict(Decimal)
    for line in lines_input:
        line_extra = line.get("extra_info") or {}
        movement = line_extra.get("movement")
        product_id = line.get("product_id")
        row_key = "production_order_material_id" if movement == "out" else "production_order_output_id" if movement == "in" else None
        if row_key and line_extra.get(row_key) is not None:
            try:
                order_row = (materials_by_id if movement == "out" else outputs_by_id).get(int(line_extra[row_key]))
            except (TypeError, ValueError):
                order_row = None
            if order_row is None or int(order_row.product_id) != int(product_id or 0):
                raise ApiError("PRODUCTION_ORDER_LINE_MISMATCH", "PRODUCTION_ORDER_LINE_MISMATCH", http_status=409)
            if movement == "out" and line_extra.get("warehouse_id") is not None:
                try:
                    if int(line_extra["warehouse_id"]) != int(order_row.warehouse_id):
                        raise ApiError("PRODUCTION_MATERIAL_WAREHOUSE_MISMATCH", "PRODUCTION_MATERIAL_WAREHOUSE_MISMATCH", http_status=409)
                except (TypeError, ValueError) as exc:
                    raise ApiError("INVALID_PRODUCTION_WAREHOUSE", "INVALID_PRODUCTION_WAREHOUSE", http_status=400) from exc
            requested_by_row[(movement, int(order_row.id))] += Decimal(str(line.get("quantity", 0) or 0))
        if movement in ("in", "out") and product_id:
            requested[(movement, int(product_id))] += Decimal(str(line.get("quantity", 0) or 0))

    for (movement, product_id), quantity in requested.items():
        if movement == "out":
            planned = planned_inputs.get(product_id, Decimal("0"))
            if planned <= 0:
                raise ApiError("PRODUCTION_MATERIAL_NOT_PLANNED", "PRODUCTION_MATERIAL_NOT_PLANNED", http_status=409)
            previous = already_used[("out", product_id)]
            if previous + quantity > planned:
                raise ApiError("PRODUCTION_MATERIAL_OVER_ISSUE", "PRODUCTION_MATERIAL_OVER_ISSUE",
                    http_status=409,
                    details={"product_id": product_id, "planned_quantity": float(planned), "previous_quantity": float(previous), "requested_quantity": float(quantity)},
                )
        else:
            planned = planned_outputs.get(product_id, Decimal("0"))
            if planned <= 0:
                raise ApiError("PRODUCTION_OUTPUT_NOT_PLANNED", "PRODUCTION_OUTPUT_NOT_PLANNED", http_status=409)
            previous = already_used[("in", product_id)]
            if previous + quantity > planned:
                raise ApiError("PRODUCTION_OUTPUT_OVER_REPORT", "PRODUCTION_OUTPUT_OVER_REPORT",
                    http_status=409,
                    details={"product_id": product_id, "planned_quantity": float(planned), "previous_quantity": float(previous), "requested_quantity": float(quantity)},
                )

    for (movement, row_id), quantity in requested_by_row.items():
        row = (materials_by_id if movement == "out" else outputs_by_id)[row_id]
        planned = Decimal(str(row.planned_quantity or 0))
        previous = already_used_by_row[(movement, row_id)]
        if previous + quantity > planned:
            raise ApiError("PRODUCTION_ORDER_LINE_OVER_REPORT", "PRODUCTION_ORDER_LINE_OVER_REPORT",
                http_status=409,
                details={"production_order_line_id": row_id, "planned_quantity": float(planned), "previous_quantity": float(previous), "requested_quantity": float(quantity)},
            )

    for line in lines_input:
        extra = dict(line.get("extra_info") or {})
        movement = extra.get("movement")
        if movement == "out":
            product_id = int(line.get("product_id"))
            material_row_id = extra.get("production_order_material_id")
            if material_row_id is not None:
                try:
                    material_row = materials_by_id[int(material_row_id)]
                except (TypeError, ValueError, KeyError) as exc:
                    raise ApiError("PRODUCTION_ORDER_LINE_MISMATCH", "PRODUCTION_ORDER_LINE_MISMATCH", http_status=409) from exc
                raw_line_warehouse = extra.get("warehouse_id")
                if raw_line_warehouse is not None:
                    try:
                        if int(raw_line_warehouse) != int(material_row.warehouse_id):
                            raise ApiError("PRODUCTION_MATERIAL_WAREHOUSE_MISMATCH", "PRODUCTION_MATERIAL_WAREHOUSE_MISMATCH", http_status=409)
                    except (TypeError, ValueError) as exc:
                        raise ApiError("INVALID_PRODUCTION_WAREHOUSE", "INVALID_PRODUCTION_WAREHOUSE", http_status=400) from exc
                warehouse_id = int(material_row.warehouse_id)
            else:
                raw_warehouse = extra.get("warehouse_id", header_extra.get("warehouse_id"))
                if raw_warehouse is None:
                    allowed = planned_input_warehouses.get(product_id, set())
                    if len(allowed) == 1:
                        raw_warehouse = next(iter(allowed))
                    else:
                        raise ApiError("PRODUCTION_MATERIAL_WAREHOUSE_REQUIRED", "PRODUCTION_MATERIAL_WAREHOUSE_REQUIRED", http_status=409)
                try:
                    warehouse_id = int(raw_warehouse)
                except (TypeError, ValueError) as exc:
                    raise ApiError("INVALID_PRODUCTION_WAREHOUSE", "INVALID_PRODUCTION_WAREHOUSE", http_status=400) from exc
                allowed = planned_input_warehouses.get(product_id, set())
                if not allowed or warehouse_id not in allowed:
                    raise ApiError("PRODUCTION_MATERIAL_WAREHOUSE_MISMATCH", "PRODUCTION_MATERIAL_WAREHOUSE_MISMATCH", http_status=409)
            extra["warehouse_id"] = warehouse_id
        elif movement == "in":
            expected_warehouse_id = int(order.output_warehouse_id)
            raw_warehouse = extra.get("warehouse_id", header_extra.get("warehouse_id"))
            if raw_warehouse is not None:
                try:
                    if int(raw_warehouse) != expected_warehouse_id:
                        raise ApiError("PRODUCTION_OUTPUT_WAREHOUSE_MISMATCH", "PRODUCTION_OUTPUT_WAREHOUSE_MISMATCH", http_status=409)
                except (TypeError, ValueError) as exc:
                    raise ApiError("INVALID_PRODUCTION_WAREHOUSE", "INVALID_PRODUCTION_WAREHOUSE", http_status=400) from exc
            extra["warehouse_id"] = expected_warehouse_id
        extra["production_order_id"] = production_order_id
        line["extra_info"] = extra


def _attach_production_order_to_invoice_lines(lines_input: List[Dict[str, Any]], header_extra: Dict[str, Any]) -> None:
	"""Keep source-order identity on invoice lines so warehouse issue/receipt documents retain it."""
	order_id = header_extra.get("production_order_id")
	if order_id is None:
		return
	for line in lines_input:
		extra = dict(line.get("extra_info") or {})
		extra["production_order_id"] = int(order_id)
		line["extra_info"] = extra


def _strip_production_order_metadata(
	lines_input: List[Dict[str, Any]],
	header_extra: Dict[str, Any],
) -> Dict[str, Any]:
	"""Prevent production-order metadata from leaking into non-production invoices."""
	clean_header = dict(header_extra)
	for key in ("production_order_id", "production_operations_total", "bom_ids"):
		clean_header.pop(key, None)
	for line in lines_input:
		extra = dict(line.get("extra_info") or {})
		for key in (
			"production_order_id",
			"production_order_material_id",
			"production_order_output_id",
		):
			extra.pop(key, None)
		line["extra_info"] = extra
	return clean_header


def _parse_production_operations_total(value: Any) -> Optional[Decimal]:
	if value is None:
		return None
	try:
		amount = Decimal(str(value))
	except Exception as exc:
		raise ApiError("INVALID_PRODUCTION_OPERATIONS_COST", "INVALID_PRODUCTION_OPERATIONS_COST", http_status=400) from exc
	if not amount.is_finite() or amount < 0 or amount > Decimal("9999999999999999.99"):
		raise ApiError("INVALID_PRODUCTION_OPERATIONS_COST", "INVALID_PRODUCTION_OPERATIONS_COST", http_status=400)
	return amount


def _attach_production_order_lots_to_invoice_lines(
	db: Session,
	business_id: int,
	lines_input: List[Dict[str, Any]],
	header_extra: Dict[str, Any],
) -> None:
	"""Pass light lot codes from the manufacturing order onto invoice lines when present."""
	order_id = header_extra.get("production_order_id")
	if order_id is None:
		return
	from adapters.db.models.production_order import ProductionOrder, ProductionOrderMaterial, ProductionOrderOutput

	order = db.query(ProductionOrder).filter(
		ProductionOrder.id == int(order_id),
		ProductionOrder.business_id == int(business_id),
	).first()
	if not order:
		return
	material_rows = db.query(ProductionOrderMaterial).filter(ProductionOrderMaterial.production_order_id == order.id).all()
	output_rows = db.query(ProductionOrderOutput).filter(ProductionOrderOutput.production_order_id == order.id).all()
	from adapters.db.models.product import Product as ProductModel
	from app.services.inventory_lot_service import pick_unique_instances_fefo

	for line in lines_input:
		extra = dict(line.get("extra_info") or {})
		movement = extra.get("movement")
		pid = line.get("product_id")
		if not pid:
			continue
		pid = int(pid)
		product = (
			db.query(ProductModel)
			.filter(ProductModel.id == pid, ProductModel.business_id == int(business_id))
			.first()
		)
		is_unique = product is not None and str(getattr(product, "inventory_mode", None) or "bulk") == "unique"
		if extra.get("lot_code") and not is_unique:
			continue
		if movement == "out":
			rows = [row for row in material_rows if int(row.product_id) == pid]
			row_id = extra.get("production_order_material_id")
			warehouse_id = extra.get("warehouse_id", header_extra.get("warehouse_id"))
			if warehouse_id is not None:
				try:
					matches = [row for row in rows if int(row.warehouse_id) == int(warehouse_id)]
					if matches:
						rows = matches
				except (TypeError, ValueError):
					pass
		elif movement == "in":
			rows = [row for row in output_rows if int(row.product_id) == pid]
			row_id = extra.get("production_order_output_id")
		else:
			rows = []
			row_id = None
		if row_id is not None:
			try:
				rows = [row for row in rows if int(row.id) == int(row_id)]
			except (TypeError, ValueError):
				rows = []
		# Product-only fallback is safe only for a unique BOM/order line. With
		# duplicate lines, assigning a lot or standard cost to an arbitrary row
		# would corrupt traceability and valuation.
		row = rows[0] if len(rows) == 1 else None
		if is_unique:
			if movement == "out" and not (extra.get("selected_instance_ids") or extra.get("instance_ids")):
				stored = None
				if row is not None:
					stored = ((order.extra_info or {}).get("material_instance_ids") or {}).get(str(row.id))
				if stored:
					ids = [int(x) for x in stored]
				else:
					wh_id = extra.get("warehouse_id")
					if wh_id is None and row is not None:
						wh_id = getattr(row, "warehouse_id", None)
					ids = pick_unique_instances_fefo(
						db,
						int(business_id),
						product,
						int(wh_id) if wh_id is not None else None,
						line.get("quantity"),
						business_today(business_id),
					)
				extra["selected_instance_ids"] = ids
				extra["instance_ids"] = ids
			elif movement == "in" and row is not None:
				if row.lot_code and not extra.get("lot_code"):
					extra["lot_code"] = row.lot_code
				if getattr(row, "manufacturing_date", None) and not extra.get("manufacturing_date"):
					extra["manufacturing_date"] = row.manufacturing_date.isoformat()
				if getattr(row, "expiry_date", None) and not extra.get("expiry_date"):
					extra["expiry_date"] = row.expiry_date.isoformat()
			line["extra_info"] = extra
			continue
		if row and (row.lot_code or getattr(row, "manufacturing_date", None) or getattr(row, "expiry_date", None)):
			if row.lot_code:
				extra["lot_code"] = row.lot_code
			if getattr(row, "manufacturing_date", None):
				extra["manufacturing_date"] = row.manufacturing_date.isoformat()
			if getattr(row, "expiry_date", None):
				extra["expiry_date"] = row.expiry_date.isoformat()
			alloc = {
				"lot_code": extra.get("lot_code"),
				"manufacturing_date": extra.get("manufacturing_date"),
				"expiry_date": extra.get("expiry_date"),
				"quantity": line.get("quantity"),
			}
			extra["lot_allocations"] = [alloc]
			line["lot_allocations"] = [alloc]
			line["extra_info"] = extra
		if movement == "in" and extra.get("cost_price") is None and row is not None:
			std = Decimal(str(row.standard_unit_cost or 0))
			if std is not None and std > 0:
				extra["cost_price"] = float(std)
				extra["standard_cost"] = float(std)
				line["extra_info"] = extra


def _build_invoice_payment_account_line(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """ساخت یک خط حساب برای پرداخت فاکتور؛ مبالغ غیرمثبت نادیده گرفته می‌شوند."""
    amount = Decimal(str(p.get("amount", 0) or 0))
    if amount <= 0:
        return None
    transaction_type_value = p.get("transaction_type") or p.get("type")
    account_line: Dict[str, Any] = {
        "transaction_type": transaction_type_value,
        "amount": float(amount),
        "description": p.get("description"),
        "transaction_date": p.get("transaction_date"),
        "commission": p.get("commission"),
    }
    for key in (
        "bank_id",
        "bank_name",
        "cash_register_id",
        "cash_register_name",
        "petty_cash_id",
        "petty_cash_name",
        "check_id",
        "check_number",
        "person_id",
        "account_id",
        "product_id",
        "bank_account_id",
        "detail_type",
        "detail_name",
        "digipay_provider_id",
        "extra_info",
    ):
        if p.get(key) is not None:
            account_line[key] = p.get(key)
    return account_line


def _validate_invoice_payment_item_currency(
    db: Session,
    invoice_currency_id: int,
    payment_item: Dict[str, Any],
    invoice_type: str,
    *,
    business_id: Optional[int] = None,
    invoice: Optional[Document] = None,
    allow_cross_currency: bool = False,
) -> Optional[Dict[str, Any]]:
    """اعتبارسنجی ارز حساب پرداخت.

    اگر allow_cross_currency و MC: طرح تسویه بین‌ارزی برمی‌گرداند؛ وگرنه None.
    """
    from app.services.cross_currency_settlement_service import (
        get_payment_item_account_currency_id,
        resolve_cross_currency_payment_plan,
    )

    ttype = (payment_item.get("transaction_type") or payment_item.get("type") or "").strip().lower()
    if ttype == "person":
        ref_id = payment_item.get("person_id")
        if not ref_id:
            raise ApiError(
                "PAYMENT_PERSON_REQUIRED",
                "Payment person is required",
                http_status=400,
            )
        target_person = db.query(Person).filter(Person.id == int(ref_id)).first()
        if not target_person:
            raise ApiError("PAYMENT_ACCOUNT_NOT_FOUND", "PAYMENT_ACCOUNT_NOT_FOUND",
                http_status=404,
            )
        if business_id is not None and int(target_person.business_id) != int(business_id):
            raise ApiError(
                "PAYMENT_ACCOUNT_BUSINESS_MISMATCH",
                "Payment person does not belong to this business",
                http_status=400,
            )
        invoice_person_id = _person_id_from_header(
            {"extra_info": invoice.extra_info or {}}
        ) if invoice is not None else None
        if invoice_person_id and int(invoice_person_id) == int(ref_id):
            raise ApiError("PAYMENT_PERSON_SAME_AS_CUSTOMER", "PAYMENT_PERSON_SAME_AS_CUSTOMER",
                http_status=400,
            )
        return None

    if ttype not in ("bank", "cash_register", "petty_cash", "check"):
        return None

    pay_cur = get_payment_item_account_currency_id(db, payment_item)

    # مسیر بین‌ارزی
    if (
        allow_cross_currency
        and business_id is not None
        and invoice is not None
        and pay_cur is not None
        and int(pay_cur) != int(invoice_currency_id)
    ):
        plan = resolve_cross_currency_payment_plan(
            db,
            business_id=int(business_id),
            invoice=invoice,
            payment_item=payment_item,
        )
        # چک نوع چک همچنان اعمال شود
        if ttype == "check":
            ref_id = payment_item.get("check_id")
            if ref_id:
                chk = db.query(Check).filter(Check.id == int(ref_id)).first()
                if chk:
                    is_receipt_invoice = invoice_type in {INVOICE_SALES, INVOICE_PURCHASE_RETURN}
                    expected_check_type = CheckType.RECEIVED if is_receipt_invoice else CheckType.TRANSFERRED
                    if chk.type != expected_check_type:
                        check_type_name = "دریافتی" if chk.type == CheckType.RECEIVED else "پرداختی"
                        expected_type_name = "دریافتی" if expected_check_type == CheckType.RECEIVED else "پرداختی"
                        invoice_type_name = "فروش/برگشت از فروش" if is_receipt_invoice else "خرید/برگشت از خرید"
                        raise ApiError("CHECK_TYPE_MISMATCH_WITH_INVOICE", "CHECK_TYPE_MISMATCH_WITH_INVOICE",
                            http_status=400,
                        )
        return plan

    if ttype == "bank":
        ref_id = payment_item.get("bank_id")
        if ref_id:
            acct = db.query(BankAccount).filter(BankAccount.id == int(ref_id)).first()
            if not acct:
                raise ApiError("PAYMENT_ACCOUNT_NOT_FOUND", "PAYMENT_ACCOUNT_NOT_FOUND", http_status=404)
            if business_id is not None and int(acct.business_id) != int(business_id):
                raise ApiError(
                    "PAYMENT_ACCOUNT_BUSINESS_MISMATCH",
                    "Bank account does not belong to this business",
                    http_status=400,
                )
            if int(acct.currency_id) != invoice_currency_id:
                raise ApiError("PAYMENT_CURRENCY_MISMATCH", "PAYMENT_CURRENCY_MISMATCH",
                    http_status=400,
                )
    elif ttype == "cash_register":
        ref_id = payment_item.get("cash_register_id")
        if ref_id:
            acct = db.query(CashRegister).filter(CashRegister.id == int(ref_id)).first()
            if not acct:
                raise ApiError("PAYMENT_ACCOUNT_NOT_FOUND", "PAYMENT_ACCOUNT_NOT_FOUND", http_status=404)
            if business_id is not None and int(acct.business_id) != int(business_id):
                raise ApiError(
                    "PAYMENT_ACCOUNT_BUSINESS_MISMATCH",
                    "Cash register does not belong to this business",
                    http_status=400,
                )
            if int(acct.currency_id) != invoice_currency_id:
                raise ApiError("PAYMENT_CURRENCY_MISMATCH", "PAYMENT_CURRENCY_MISMATCH",
                    http_status=400,
                )
    elif ttype == "petty_cash":
        ref_id = payment_item.get("petty_cash_id")
        if ref_id:
            acct = db.query(PettyCash).filter(PettyCash.id == int(ref_id)).first()
            if not acct:
                raise ApiError("PAYMENT_ACCOUNT_NOT_FOUND", "PAYMENT_ACCOUNT_NOT_FOUND", http_status=404)
            if business_id is not None and int(acct.business_id) != int(business_id):
                raise ApiError(
                    "PAYMENT_ACCOUNT_BUSINESS_MISMATCH",
                    "Petty cash does not belong to this business",
                    http_status=400,
                )
            if int(acct.currency_id) != invoice_currency_id:
                raise ApiError("PAYMENT_CURRENCY_MISMATCH", "PAYMENT_CURRENCY_MISMATCH",
                    http_status=400,
                )
    elif ttype == "check":
        ref_id = payment_item.get("check_id")
        if not ref_id:
            return None
        chk = db.query(Check).filter(Check.id == int(ref_id)).first()
        if not chk:
            raise ApiError("PAYMENT_ACCOUNT_NOT_FOUND", "PAYMENT_ACCOUNT_NOT_FOUND", http_status=404)
        if business_id is not None and int(chk.business_id) != int(business_id):
            raise ApiError(
                "PAYMENT_ACCOUNT_BUSINESS_MISMATCH",
                "Check does not belong to this business",
                http_status=400,
            )
        if int(chk.currency_id) != invoice_currency_id:
            raise ApiError("PAYMENT_CURRENCY_MISMATCH", "PAYMENT_CURRENCY_MISMATCH",
                http_status=400,
            )

        is_receipt_invoice = invoice_type in {INVOICE_SALES, INVOICE_PURCHASE_RETURN}
        expected_check_type = CheckType.RECEIVED if is_receipt_invoice else CheckType.TRANSFERRED
        if chk.type != expected_check_type:
            check_type_name = "دریافتی" if chk.type == CheckType.RECEIVED else "پرداختی"
            expected_type_name = "دریافتی" if expected_check_type == CheckType.RECEIVED else "پرداختی"
            invoice_type_name = "فروش/برگشت از فروش" if is_receipt_invoice else "خرید/برگشت از خرید"
            raise ApiError("CHECK_TYPE_MISMATCH_WITH_INVOICE", "CHECK_TYPE_MISMATCH_WITH_INVOICE",
                http_status=400,
            )
    return None


def _create_receipt_payment_documents_for_invoice_payments(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    document: Document,
    person_id: int,
    payments: List[Dict[str, Any]],
    invoice_type: str,
) -> List[int]:
    """ایجاد یک سند دریافت/پرداخت جداگانه برای هر آیتم پرداخت فاکتور."""
    from app.services.receipt_payment_service import (
        create_receipt_payment,
        resolve_receipt_document_date_from_account_lines,
    )
    from app.services.cross_currency_settlement_service import (
        FX_GAIN_ACCOUNT_CODE,
        FX_LOSS_ACCOUNT_CODE,
        build_fx_settlement_extra,
    )
    from app.services.fx_rate_provider_service import business_is_multi_currency

    payment_docs: List[int] = []
    invoice_currency_id = int(document.currency_id)
    is_receipt = invoice_type in {INVOICE_SALES, INVOICE_PURCHASE_RETURN}
    person_is_receivable = invoice_type in {INVOICE_SALES, INVOICE_SALES_RETURN}
    allow_x = business_is_multi_currency(db, int(business_id))

    for p in payments:
        amount = Decimal(str(p.get("amount", 0) or 0))
        if amount <= 0:
            continue

        xplan = _validate_invoice_payment_item_currency(
            db,
            invoice_currency_id,
            p,
            invoice_type,
            business_id=business_id,
            invoice=document,
            allow_cross_currency=allow_x,
        )
        account_line = _build_invoice_payment_account_line(p)
        if not account_line:
            continue

        # تاریخ سند دریافت/پرداخت = تاریخ وقوع وجه، نه تاریخ فاکتور
        rp_document_date = resolve_receipt_document_date_from_account_lines(
            document.document_date,
            [account_line],
        )

        if xplan is None:
            # مسیر هم‌ارز (بدون تغییر رفتار)
            rp_data = {
                "document_type": "receipt" if is_receipt else "payment",
                "document_date": rp_document_date.isoformat(),
                "currency_id": document.currency_id,
                "description": f"تسویه مرتبط با فاکتور {document.code}",
                "person_lines": [{
                    "person_id": person_id,
                    "amount": float(amount),
                    "description": f"طرف حساب فاکتور {document.code}",
                }],
                "account_lines": [account_line],
                "extra_info": {
                    "source": "invoice",
                    "invoice_id": document.id,
                    "person_is_receivable": person_is_receivable,
                },
            }
        else:
            # مسیر بین‌ارزی (E2): سند همیشه به ارز پایه؛ مانده بومی حساب با account_currency_amount
            pay_cur = int(xplan["payment_currency_id"])
            base_id = int(xplan["base_currency_id"])
            doc_cur = int(xplan.get("document_currency_id") or base_id)
            fx_settlement = build_fx_settlement_extra(xplan)
            fx_diff = Decimal(str(xplan["fx_diff"]))
            person_amount = float(xplan["ar_base"])
            cash_base = float(xplan["cash_base"])
            payment_native = float(xplan["payment_amount"])
            extra_account_lines: List[Dict[str, Any]] = []

            if abs(fx_diff) > 0:
                if is_receipt:
                    if fx_diff > 0:
                        extra_account_lines.append({
                            "account_code": FX_LOSS_ACCOUNT_CODE,
                            "amount": float(fx_diff),
                            "description": "زیان تسعیر ارز تسویه فاکتور",
                            "side": "debit",
                        })
                    elif fx_diff < 0:
                        extra_account_lines.append({
                            "account_code": FX_GAIN_ACCOUNT_CODE,
                            "amount": float(-fx_diff),
                            "description": "سود تسعیر ارز تسویه فاکتور",
                            "side": "credit",
                        })
                else:
                    if fx_diff > 0:
                        extra_account_lines.append({
                            "account_code": FX_GAIN_ACCOUNT_CODE,
                            "amount": float(fx_diff),
                            "description": "سود تسعیر ارز تسویه فاکتور",
                            "side": "credit",
                        })
                    elif fx_diff < 0:
                        extra_account_lines.append({
                            "account_code": FX_LOSS_ACCOUNT_CODE,
                            "amount": float(-fx_diff),
                            "description": "زیان تسعیر ارز تسویه فاکتور",
                            "side": "debit",
                        })

            # مبلغ خط حساب = ارزش پایه؛ بومی در account_currency_amount
            account_line = {
                **account_line,
                "amount": cash_base,
                "account_currency_amount": payment_native,
                "account_currency_id": pay_cur,
            }

            person_line_extra = {
                "fx_settlement": fx_settlement,
                "side": "person",
                "person_id": person_id,
                "invoice_id": document.id,
                "invoice_code": document.code,
                "link_to_invoice": True,
            }
            rp_data = {
                "document_type": "receipt" if is_receipt else "payment",
                "document_date": rp_document_date.isoformat(),
                "currency_id": doc_cur,
                "description": f"تسویه بین‌ارزی فاکتور {document.code}",
                "person_lines": [{
                    "person_id": person_id,
                    "amount": float(person_amount),
                    "description": f"تسویه ارزی فاکتور {document.code}",
                    "extra_info": person_line_extra,
                }],
                "account_lines": [account_line],
                "fx_adjustment_lines": extra_account_lines,
                "extra_info": {
                    "source": "invoice",
                    "invoice_id": document.id,
                    "person_is_receivable": person_is_receivable,
                    "fx_settlement": fx_settlement,
                    "cross_currency": True,
                },
            }

        rp_doc = create_receipt_payment(
            db=db,
            business_id=business_id,
            user_id=user_id,
            data=rp_data,
            commit=False,
        )
        if isinstance(rp_doc, dict) and rp_doc.get("id"):
            payment_docs.append(int(rp_doc["id"]))
        else:
            raise ApiError("RECEIPT_PAYMENT_CREATE_FAILED", "RECEIPT_PAYMENT_CREATE_FAILED",
                http_status=500,
            )

    try:
        from app.services.digipay_service import link_purchases_from_invoice_payments

        link_purchases_from_invoice_payments(
            db, int(business_id), int(document.id), payment_docs, payments
        )
    except Exception:
        logger.exception("digipay invoice payment link failed invoice_id=%s", document.id)

    return payment_docs


def _quick_sale_customer_balance_meta(document: Document) -> Dict[str, Any]:
    extra = document.extra_info if isinstance(document.extra_info, dict) else {}
    raw = extra.get("quick_sale_customer_balance")
    return dict(raw) if isinstance(raw, dict) and raw.get("applied") is True else {}


def _quick_sale_payment_target(document: Document) -> Decimal:
    """Amount to collect after applying the customer's prior balance."""
    meta = _quick_sale_customer_balance_meta(document)
    if meta.get("payment_target") is not None:
        try:
            return max(Decimal(0), Decimal(str(meta["payment_target"])))
        except Exception:
            pass
    totals = (document.extra_info or {}).get("totals") or {}
    receivable = sales_receivable_total_from_totals(totals)
    return receivable if receivable is not None else Decimal(str(totals.get("net", 0) or 0))


def _adjust_quick_sale_invoice_paid(document: Document, total_paid: Decimal) -> Decimal:
    """Allocate receipts to prior debt first and prior credit to this invoice."""
    meta = _quick_sale_customer_balance_meta(document)
    if not meta:
        return total_paid
    try:
        prior_debt = max(Decimal(0), Decimal(str(meta.get("prior_debt_amount", 0) or 0)))
        credit_applied = max(Decimal(0), Decimal(str(meta.get("credit_applied_amount", 0) or 0)))
        totals = (document.extra_info or {}).get("totals") or {}
        invoice_total = sales_receivable_total_from_totals(totals)
        if invoice_total is None:
            invoice_total = Decimal(str(totals.get("net", 0) or 0))
    except Exception:
        return total_paid
    old_debt_settled = min(max(total_paid, Decimal(0)), prior_debt)
    return min(
        max(invoice_total, Decimal(0)),
        max(Decimal(0), total_paid - old_debt_settled) + credit_applied,
    )


def _normalize_quick_sale_customer_balance_application(
    db: Session,
    *,
    business_id: int,
    person_id: int,
    currency_id: int,
    document_date: date,
    fiscal_year_id: int,
    invoice_total: Decimal,
    header_extra: Dict[str, Any],
) -> Dict[str, Any]:
    request = header_extra.get("quick_sale_customer_balance")
    if not isinstance(request, dict) or request.get("apply") is not True:
        header_extra.pop("quick_sale_customer_balance", None)
        return header_extra

    try:
        requested_person_id = int(request.get("person_id"))
        requested_currency_id = int(request.get("currency_id"))
        expected_balance = Decimal(str(request.get("balance_before")))
    except Exception as exc:
        raise ApiError("QUICK_SALE_CUSTOMER_BALANCE_INVALID", "QUICK_SALE_CUSTOMER_BALANCE_INVALID",
            http_status=400,
        ) from exc
    if requested_person_id != int(person_id) or requested_currency_id != int(currency_id):
        raise ApiError("QUICK_SALE_CUSTOMER_BALANCE_MISMATCH", "QUICK_SALE_CUSTOMER_BALANCE_MISMATCH",
            http_status=400,
        )

    from adapters.db.models.quick_sales_settings import QuickSalesSetting

    quick_sales_settings = (
        db.query(QuickSalesSetting)
        .filter(QuickSalesSetting.business_id == int(business_id))
        .first()
    )
    if (
        quick_sales_settings is not None
        and quick_sales_settings.default_anonymous_customer_id is not None
        and int(quick_sales_settings.default_anonymous_customer_id) == int(person_id)
    ):
        raise ApiError("QUICK_SALE_ANONYMOUS_BALANCE_NOT_ALLOWED", "QUICK_SALE_ANONYMOUS_BALANCE_NOT_ALLOWED",
            http_status=400,
        )

    from app.services.quick_sales_service import get_quick_sales_customer_balance

    # مانده یک شخص/ارز باید تا پایان ثبت فاکتور ثابت بماند تا دو صندوق
    # نتوانند یک اعتبار قبلی را هم‌زمان در دو فروش مصرف کنند.
    acquire_transaction_lock(
        db,
        (
            "quick_sales_customer_balance:"
            f"{business_id}:{fiscal_year_id}:{person_id}:{currency_id}"
        ),
    )
    current = get_quick_sales_customer_balance(
        db,
        business_id=business_id,
        person_id=person_id,
        currency_id=currency_id,
        as_of_date=document_date,
        fiscal_year_id=fiscal_year_id,
    )
    current_balance = Decimal(str(current.get("balance", 0) or 0))
    decimal_places = max(0, int(current.get("decimal_places", 2) or 2))
    epsilon = Decimal(1).scaleb(-decimal_places) / Decimal(2)
    if abs(current_balance - expected_balance) > epsilon:
        raise ApiError("QUICK_SALE_CUSTOMER_BALANCE_CHANGED", "QUICK_SALE_CUSTOMER_BALANCE_CHANGED",
            http_status=409,
            details={
                "balance": float(current_balance),
                "status": current.get("status"),
                "currency_id": int(currency_id),
                "as_of_date": document_date.isoformat(),
            },
        )

    normalized_total = max(Decimal(0), invoice_total)
    prior_debt = max(Decimal(0), -current_balance)
    credit_applied = min(max(Decimal(0), current_balance), normalized_total)
    payment_target = max(Decimal(0), normalized_total + prior_debt - credit_applied)
    header_extra["quick_sale_customer_balance"] = {
        "applied": True,
        "person_id": int(person_id),
        "currency_id": int(currency_id),
        "as_of_date": document_date.isoformat(),
        "balance_before": float(current_balance),
        "status": current.get("status"),
        "prior_debt_amount": float(prior_debt),
        "credit_applied_amount": float(credit_applied),
        "payment_target": float(payment_target),
    }
    return header_extra


def _quick_sale_change_amount(document: Document, payments: List[Dict[str, Any]]) -> Decimal:
    """مبلغ اضافه‌دریافت نسبت به مبلغ قابل تسویه، به ارز خود فاکتور."""
    total = _quick_sale_payment_target(document)
    paid = Decimal(0)
    for item in payments:
        raw = item.get("settles_amount")
        if raw is None:
            raw = item.get("amount", 0)
        amount = Decimal(str(raw or 0))
        if amount > 0:
            paid += amount
    return max(Decimal(0), paid - total)


def _quick_sale_change_document_amount(document: Document) -> Decimal:
    """مبلغی که واقعاً از سند برگشت فروش سریع به مشتری پرداخت شده است."""
    extra = document.extra_info if isinstance(document.extra_info, dict) else {}
    raw = extra.get("returned_amount", extra.get("change_amount"))
    if raw is not None:
        try:
            return max(Decimal(0), Decimal(str(raw)))
        except Exception:
            pass
    return _sum_receipt_doc_account_payments(document)


def _create_quick_sale_change_payment(
    db: Session,
    *,
    business_id: int,
    user_id: int,
    document: Document,
    person_id: int,
    payments: List[Dict[str, Any]],
    change_request: Dict[str, Any] | None,
) -> int | None:
    """ثبت تعیین تکلیف اضافه‌دریافت فروش سریع در همان تراکنش فاکتور."""
    change_amount = _quick_sale_change_amount(document, payments)
    if change_amount <= Decimal("0.01"):
        return None
    request = dict(change_request) if isinstance(change_request, dict) else {}
    # ثبت بدون تعیین منبع برگشت برای مشتری مشخص، کل اضافه‌دریافت را
    # بستانکاری مشتری نگه می‌دارد. مشتری ناشناس پایین‌تر رد می‌شود.
    if not request:
        request = {
            "confirmed": True,
            "amount": change_amount,
            "credit_amount": change_amount,
            "allocations": [],
        }
    if request.get("confirmed") is not True and request.get("confirmed_returned") is not True:
        raise ApiError("QUICK_SALE_CHANGE_CONFIRMATION_REQUIRED", "QUICK_SALE_CHANGE_CONFIRMATION_REQUIRED",
            http_status=400,
        )
    requested_amount = Decimal(str(request.get("amount", 0) or 0))
    if abs(requested_amount - change_amount) > Decimal("0.01"):
        raise ApiError("QUICK_SALE_CHANGE_AMOUNT_MISMATCH", "QUICK_SALE_CHANGE_AMOUNT_MISMATCH",
            http_status=400,
        )

    allocations = request.get("allocations")
    # سازگاری با کلاینت قبلی: تمام مبلغ از یک صندوق برگردانده می‌شد.
    if not isinstance(allocations, list):
        allocations = []
        if request.get("cash_register_id") is not None:
            allocations.append({
                "source_type": "cash_register",
                "source_id": request.get("cash_register_id"),
                "amount": requested_amount,
            })
    if len(allocations) > 50:
        raise ApiError("QUICK_SALE_CHANGE_TOO_MANY_ALLOCATIONS", "QUICK_SALE_CHANGE_TOO_MANY_ALLOCATIONS",
            http_status=400,
        )

    try:
        credited_amount = Decimal(str(request.get("credit_amount", 0) or 0))
    except Exception as exc:
        raise ApiError("QUICK_SALE_CHANGE_CREDIT_INVALID", "QUICK_SALE_CHANGE_CREDIT_INVALID",
            http_status=400,
        ) from exc
    if credited_amount < 0:
        raise ApiError("QUICK_SALE_CHANGE_CREDIT_INVALID", "QUICK_SALE_CHANGE_CREDIT_INVALID",
            http_status=400,
        )

    normalized_allocations: List[Dict[str, Any]] = []
    returned_amount = Decimal(0)
    total_bank_commission = Decimal(0)
    for index, raw in enumerate(allocations):
        if not isinstance(raw, dict):
            raise ApiError("QUICK_SALE_CHANGE_ALLOCATION_INVALID", "QUICK_SALE_CHANGE_ALLOCATION_INVALID",
                http_status=400,
            )
        source_type = str(raw.get("source_type") or "").strip().lower()
        if source_type not in {"cash_register", "bank", "person"}:
            raise ApiError("QUICK_SALE_CHANGE_SOURCE_INVALID", "QUICK_SALE_CHANGE_SOURCE_INVALID",
                http_status=400,
            )
        try:
            source_id = int(raw.get("source_id"))
            amount = Decimal(str(raw.get("amount", 0) or 0))
            commission = Decimal(str(raw.get("commission", 0) or 0))
        except Exception as exc:
            raise ApiError("QUICK_SALE_CHANGE_ALLOCATION_INVALID", "QUICK_SALE_CHANGE_ALLOCATION_INVALID",
                http_status=400,
            ) from exc
        if source_id <= 0 or amount <= 0 or commission < 0:
            raise ApiError("QUICK_SALE_CHANGE_ALLOCATION_INVALID", "QUICK_SALE_CHANGE_ALLOCATION_INVALID",
                http_status=400,
            )
        if source_type != "bank" and commission > 0:
            raise ApiError("QUICK_SALE_CHANGE_COMMISSION_NOT_ALLOWED", "QUICK_SALE_CHANGE_COMMISSION_NOT_ALLOWED",
                http_status=400,
            )
        normalized_allocations.append({
            "source_type": source_type,
            "source_id": source_id,
            "amount": amount,
            "commission": commission,
        })
        returned_amount += amount
        total_bank_commission += commission

    if abs((returned_amount + credited_amount) - change_amount) > Decimal("0.01"):
        raise ApiError("QUICK_SALE_CHANGE_RESOLUTION_MISMATCH", "QUICK_SALE_CHANGE_RESOLUTION_MISMATCH",
            http_status=400,
        )

    if credited_amount > Decimal("0.01"):
        from adapters.db.models.quick_sales_settings import QuickSalesSetting

        settings = (
            db.query(QuickSalesSetting)
            .filter(QuickSalesSetting.business_id == int(business_id))
            .first()
        )
        anonymous_id = getattr(settings, "default_anonymous_customer_id", None)
        if anonymous_id is not None and int(anonymous_id) == int(person_id):
            raise ApiError("QUICK_SALE_CHANGE_ANONYMOUS_CREDIT_NOT_ALLOWED", "QUICK_SALE_CHANGE_ANONYMOUS_CREDIT_NOT_ALLOWED",
                http_status=400,
            )

    account_lines: List[Dict[str, Any]] = []
    resolution_rows: List[Dict[str, Any]] = []
    receivable_account: Account | None = None
    for allocation in normalized_allocations:
        source_type = allocation["source_type"]
        source_id = int(allocation["source_id"])
        amount = Decimal(allocation["amount"])
        commission = Decimal(allocation["commission"])
        if source_type == "cash_register":
            register = (
                db.query(CashRegister)
                .filter(
                    CashRegister.id == source_id,
                    CashRegister.business_id == int(business_id),
                    CashRegister.is_active == True,  # noqa: E712
                )
                .first()
            )
            if not register:
                raise ApiError("QUICK_SALE_CHANGE_CASH_REGISTER_NOT_FOUND", "QUICK_SALE_CHANGE_CASH_REGISTER_NOT_FOUND",
                    http_status=404,
                )
            if int(register.currency_id) != int(document.currency_id):
                raise ApiError("QUICK_SALE_CHANGE_CURRENCY_MISMATCH", "QUICK_SALE_CHANGE_CURRENCY_MISMATCH",
                    http_status=400,
                )
            account_lines.append({
                "transaction_type": "cash_register",
                "cash_register_id": source_id,
                "cash_register_name": register.name,
                "amount": float(amount),
                "transaction_date": document.document_date.isoformat(),
                "description": f"برگشت اضافه‌دریافت فاکتور {document.code}",
            })
            source_name = register.name
        elif source_type == "bank":
            bank = (
                db.query(BankAccount)
                .filter(
                    BankAccount.id == source_id,
                    BankAccount.business_id == int(business_id),
                    BankAccount.is_active == True,  # noqa: E712
                )
                .first()
            )
            if not bank:
                raise ApiError("QUICK_SALE_CHANGE_BANK_NOT_FOUND", "QUICK_SALE_CHANGE_BANK_NOT_FOUND",
                    http_status=404,
                )
            if int(bank.currency_id) != int(document.currency_id):
                raise ApiError("QUICK_SALE_CHANGE_CURRENCY_MISMATCH", "QUICK_SALE_CHANGE_CURRENCY_MISMATCH",
                    http_status=400,
                )
            account_lines.append({
                "transaction_type": "bank",
                "bank_id": source_id,
                "bank_name": bank.name,
                "amount": float(amount + commission),
                "transaction_date": document.document_date.isoformat(),
                "description": f"برگشت اضافه‌دریافت فاکتور {document.code}",
            })
            source_name = bank.name
        else:
            source_person = (
                db.query(Person)
                .filter(
                    Person.id == source_id,
                    Person.business_id == int(business_id),
                )
                .first()
            )
            if not source_person:
                raise ApiError("QUICK_SALE_CHANGE_PERSON_NOT_FOUND", "QUICK_SALE_CHANGE_PERSON_NOT_FOUND",
                    http_status=404,
                )
            if source_id == int(person_id):
                raise ApiError("QUICK_SALE_CHANGE_SOURCE_IS_CUSTOMER", "QUICK_SALE_CHANGE_SOURCE_IS_CUSTOMER",
                    http_status=400,
                )
            if receivable_account is None:
                receivable_account = (
                    db.query(Account)
                    .filter(Account.business_id.is_(None), Account.code == "10401")
                    .first()
                )
                if not receivable_account:
                    raise ApiError("ACCOUNT_NOT_FOUND", "ACCOUNT_NOT_FOUND",
                        http_status=500,
                    )
            account_lines.append({
                "transaction_type": "account",
                "account_id": int(receivable_account.id),
                "person_id": source_id,
                "detail_type": "person",
                "detail_name": source_person.alias_name,
                "amount": float(amount),
                "transaction_date": document.document_date.isoformat(),
                "description": f"برگشت وجه فاکتور {document.code} توسط شخص",
            })
            source_name = source_person.alias_name
        resolution_rows.append({
            "source_type": source_type,
            "source_id": source_id,
            "source_name": source_name,
            "amount": float(amount),
            "commission": float(commission),
        })

    if returned_amount <= Decimal("0.01"):
        return None

    from app.services.receipt_payment_service import create_receipt_payment

    rp = create_receipt_payment(
        db=db,
        business_id=int(business_id),
        user_id=int(user_id),
        commit=False,
        data={
            "document_type": "payment",
            "document_date": document.document_date.isoformat(),
            "currency_id": int(document.currency_id),
            "description": f"برگشت اضافه‌دریافت فروش سریع فاکتور {document.code}",
            "person_lines": [{
                "person_id": int(person_id),
                "amount": float(returned_amount),
                "description": f"وجه برگشتی فاکتور {document.code}",
                "extra_info": {"invoice_id": int(document.id)},
            }],
            "account_lines": account_lines,
            "fx_adjustment_lines": ([{
                "account_code": "70902",
                "side": "debit",
                "amount": float(total_bank_commission),
                "description": "کارمزد خدمات بانکی برگشت وجه فروش سریع",
            }] if total_bank_commission > 0 else []),
            "extra_info": {
                "source": "quick_sale_change",
                "invoice_id": int(document.id),
                "person_is_receivable": True,
                "gross_received": float(
                    sum(
                        (
                            max(
                                Decimal(0),
                                Decimal(
                                    str(
                                        item.get("settles_amount")
                                        if item.get("settles_amount") is not None
                                        else item.get("amount", 0)
                                    )
                                ),
                            )
                            for item in payments
                        ),
                        Decimal(0),
                    )
                ),
                "overpayment_amount": float(change_amount),
                "change_amount": float(returned_amount),
                "returned_amount": float(returned_amount),
                "credited_amount": float(credited_amount),
                "bank_commission": float(total_bank_commission),
                "allocations": resolution_rows,
            },
        },
    )
    if not isinstance(rp, dict) or not rp.get("id"):
        raise ApiError("QUICK_SALE_CHANGE_CREATE_FAILED", "QUICK_SALE_CHANGE_CREATE_FAILED",
            http_status=500,
        )
    return int(rp["id"])


def _sum_receipt_payment_amounts_for_invoice(
    db: Session,
    business_id: int,
    invoice_id: int,
    receipt_payment_ids: List[int],
) -> Decimal:
    """جمع مبالغ تسویه‌شدهٔ فاکتور از اسناد دریافت/پرداخت پیوندی."""
    total = Decimal(0)
    for rp_id in receipt_payment_ids:
        rp_doc = (
            db.query(Document)
            .filter(Document.id == int(rp_id), Document.business_id == int(business_id))
            .first()
        )
        if not rp_doc:
            continue
        from app.services.check_allocation_service import receipt_payment_voided_by_check
        if receipt_payment_voided_by_check(db, rp_doc):
            continue
        via_person = _sum_receipt_doc_payments_for_invoice(rp_doc, int(invoice_id), via_person_line=True)
        if via_person > 0:
            total += via_person
        else:
            total += _sum_receipt_doc_payments_for_invoice(rp_doc, int(invoice_id), via_person_line=False)
    return total


def _previous_sales_ar_effect_for_update(
    db: Session,
    business_id: int,
    document: Document,
    *,
    old_document_type: str,
    was_proforma: bool,
    linked_receipt_payment_ids: List[int],
) -> Decimal:
    """
    اثر قبلی فاکتور فروش قطعی روی ماندهٔ دریافتنی شخص (برای جلوگیری از شمارش دوبل در ویرایش).
    """
    if was_proforma or old_document_type != INVOICE_SALES:
        return Decimal(0)
    from app.services.invoice_adjustments_service import total_with_tax_from_totals_dict

    old_totals = dict((document.extra_info or {}).get("totals") or {})
    try:
        old_total_with_tax = total_with_tax_from_totals_dict(old_totals)
    except Exception:
        old_total_with_tax = Decimal(0)
    old_paid = _sum_receipt_payment_amounts_for_invoice(
        db,
        int(business_id),
        int(document.id),
        linked_receipt_payment_ids,
    )
    effect = old_total_with_tax - old_paid
    return effect if effect > 0 else Decimal(0)


def _validate_and_apply_sales_credit_checks(
    db: Session,
    business_id: int,
    fiscal_year: Optional[FiscalYear],
    person_id: Optional[int],
    totals: Dict[str, Any],
    header_extra: Dict[str, Any],
    data: Dict[str, Any],
    *,
    previous_ar_effect: Decimal = Decimal(0),
) -> Dict[str, Any]:
    """
    کنترل سقف اعتبار و مسدودی اقساط معوق برای فاکتور فروش.
    previous_ar_effect: اثر AR قبلی همین سند در ویرایش (برای کسر از ماندهٔ فعلی).
    """
    if not person_id:
        return header_extra

    from adapters.db.models.person import Person as _PersonModel
    from adapters.db.models.business import Business as _BusinessModel
    from app.services.invoice_adjustments_service import total_with_tax_from_totals_dict
    from app.services.person_service import calculate_person_balance

    person_obj = db.query(_PersonModel).filter(_PersonModel.id == int(person_id)).first()
    business_obj = db.query(_BusinessModel).filter(_BusinessModel.id == int(business_id)).first()

    check_enabled = None
    credit_limit_val = None
    if person_obj:
        check_enabled = getattr(person_obj, "credit_check_enabled", None)
        credit_limit_val = getattr(person_obj, "credit_limit", None)
    if check_enabled is None and business_obj:
        check_enabled = bool(getattr(business_obj, "check_credit_enabled_by_default", False))
    if credit_limit_val is None and business_obj:
        credit_limit_val = getattr(business_obj, "default_credit_limit", None)

    if not check_enabled or credit_limit_val is None:
        return header_extra

    bal, _status = calculate_person_balance(
        db, int(person_id), fiscal_year_id=fiscal_year.id if fiscal_year else None
    )
    current_debt = Decimal(0)
    try:
        if bal is not None:
            bdec = Decimal(str(bal))
            current_debt = (-bdec) if bdec < 0 else Decimal(0)
    except Exception:
        current_debt = Decimal(0)

    total_with_tax = total_with_tax_from_totals_dict(totals)
    planned_paid = Decimal(0)
    try:
        for p in data.get("payments") or []:
            amt = Decimal(str(p.get("amount", 0) or 0))
            if amt > 0:
                planned_paid += amt
    except Exception:
        planned_paid = Decimal(0)

    invoice_effect = total_with_tax - planned_paid
    if invoice_effect < 0:
        invoice_effect = Decimal(0)

    adjusted_current = current_debt - previous_ar_effect
    if adjusted_current < 0:
        adjusted_current = Decimal(0)
    new_debt = adjusted_current + invoice_effect

    limit_dec = Decimal(str(credit_limit_val))
    ignore_flag = bool((data.get("extra_info") or {}).get("ignore_credit_check", False))
    ex_out = dict(header_extra)

    if new_debt > limit_dec:
        if not ignore_flag:
            raise ApiError("CREDIT_LIMIT_EXCEEDED", "CREDIT_LIMIT_EXCEEDED"
                f"اثر فاکتور: {float(invoice_effect):.2f}، سقف: {float(limit_dec):.2f}",
                http_status=400,
            )
        warns = list(ex_out.get("warnings") or [])
        warns.append({
            "code": "CREDIT_LIMIT_EXCEEDED",
            "message": "اعتبار مشتری از سقف عبور کرده است اما نادیده گرفته شد",
            "current_debt": float(adjusted_current),
            "invoice_effect": float(invoice_effect),
            "new_debt": float(new_debt),
            "limit": float(limit_dec),
        })
        ex_out["warnings"] = warns

    credit_cfg = get_business_credit_settings(db, business_id)
    auto_block_days_raw = credit_cfg.get("auto_block_after_days")
    auto_block_days = int(auto_block_days_raw) if auto_block_days_raw is not None else None
    if auto_block_days and auto_block_days > 0:
        inst_data = search_installments(
            db=db,
            business_id=business_id,
            query={"person_id": int(person_id), "status": "overdue"},
            disable_pagination=True,
        )
        max_overdue = 0
        for it in inst_data.get("items", []):
            od = int(it.get("overdue_days") or 0)
            if od > max_overdue:
                max_overdue = od
        if max_overdue > auto_block_days:
            if not ignore_flag:
                raise ApiError("CREDIT_AUTO_BLOCKED", "CREDIT_AUTO_BLOCKED",
                    http_status=400,
                )
            warns = list(ex_out.get("warnings") or [])
            warns.append({
                "code": "CREDIT_AUTO_BLOCKED_OVERRIDDEN",
                "message": "به دلیل اقساط معوق، حساب به صورت خودکار باید مسدود می‌شد اما نادیده گرفته شد",
                "auto_block_after_days": auto_block_days,
                "max_overdue_days": max_overdue,
            })
            ex_out["warnings"] = warns

    return ex_out


def _clear_invoice_linked_receipt_payments(
    db: Session,
    business_id: int,
    invoice_id: int,
    document: Document,
) -> None:
    """حذف اسناد دریافت/پرداخت پیوندی و پاک‌سازی لینک‌ها."""
    from app.services.receipt_payment_service import delete_receipt_payment

    extra_info = document.extra_info or {}
    linked_ids = _get_receipt_payment_ids_linked_to_invoice(
        db, int(business_id), int(invoice_id), extra_info=extra_info
    )
    for rp_id in linked_ids:
        delete_receipt_payment(db, int(rp_id), commit=False)
    extra = dict(document.extra_info) if document.extra_info else {}
    links = dict(extra.get("links") or {})
    change_payment_id = links.get(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID)
    if change_payment_id is not None:
        delete_receipt_payment(db, int(change_payment_id), commit=False)
    links.pop(INVOICE_LINK_RECEIPT_PAYMENT_IDS, None)
    links.pop(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID, None)
    extra["links"] = links
    document.extra_info = _normalize_document_extra_info_for_storage(extra)
    flag_modified(document, "extra_info")


def _refresh_inventory_chain_ledgers_if_needed(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int],
    inv_type: str,
    old_document_type: str,
    product_ids: List[int],
    *,
    is_proforma: bool,
) -> None:
    """هم‌رسانی FIFO/COGS پس از تغییرات روی فاکتورهای خرید یا خروج از آن‌ها."""
    if is_proforma:
        return
    if inv_type not in _INVENTORY_LEDGER_REFRESH_TYPES and old_document_type not in _INVENTORY_LEDGER_REFRESH_TYPES:
        return
    ids = sorted({int(x) for x in product_ids if x is not None})
    if not ids:
        return
    from app.services.invoice_profit_ledger_service import refresh_sales_ledgers_after_inventory_invoice_change

    refresh_sales_ledgers_after_inventory_invoice_change(
        db,
        int(business_id),
        ids,
        fiscal_year_id=fiscal_year_id,
    )


def _compute_installment_plan(
    total_with_tax: Decimal,
    header_extra: Dict[str, Any],
    document_date: date,
) -> Tuple[Optional[Dict[str, Any]], Decimal]:
    """
    ساخت طرح اقساط ساده (MVP) بر اساس ورودی فاکتور.
    ورودی مورد انتظار در extra_info.installment_plan:
      {
        "down_payment": number,
        "num_installments": int,
        "first_due_date": "YYYY-MM-DD",
        "period_days": int,              // اختیاری؛ پیش‌فرض 30
        "period": "monthly" | "days",    // اختیاری؛ اگر monthly باشد 30 روزه در نظر می‌گیرد
        "interest_total": number,        // اختیاری؛ اگر نبود از interest_rate محاسبه می‌شود
        "interest_rate": number,         // درصد کل دوره (نه سالانه) - اختیاری
        "method": "flat"                 // اختیاری
      }
    خروجی: (plan_dict | None, total_interest)
    """
    try:
        plan_input = (header_extra or {}).get("installment_plan")
        if not isinstance(plan_input, dict):
            return (None, Decimal(0))
        # اگر برنامه دستی ارسال شده باشد، همان را مبنا قرار بده
        provided_schedule = plan_input.get("schedule")
        if isinstance(provided_schedule, list) and len(provided_schedule) > 0:
            # نرمال‌سازی مقادیر و محاسبه جمع‌ها
            schedule: List[Dict[str, Any]] = []
            total_interest = Decimal(0)
            principal_total = Decimal(0)
            for idx, it in enumerate(provided_schedule):
                try:
                    due = _parse_iso_date(it.get("due_date") or document_date.isoformat())
                except Exception:
                    due = document_date
                principal = Decimal(str(it.get("principal", 0) or 0))
                interest = Decimal(str(it.get("interest", 0) or 0))
                total = Decimal(str(it.get("total", 0) or (principal + interest)))
                paid_dec = Decimal(str(it.get("paid_amount", 0) or 0))
                if paid_dec - total > Decimal("0.05"):
                    raise ApiError("INVALID_INSTALLMENT_PLAN", "INVALID_INSTALLMENT_PLAN",
                        http_status=422,
                    )
                principal_total += principal
                total_interest += interest
                schedule.append({
                    "seq": int(it.get("seq") or (idx + 1)),
                    "due_date": due.isoformat(),
                    "principal": float(principal),
                    "interest": float(interest),
                    "total": float(total),
                    "status": it.get("status") or "pending",
                    "paid_amount": float(paid_dec),
                })
            down_payment = Decimal(str(plan_input.get("down_payment", 0) or 0))
            # ولیدیشن پایه: جمع اصل اقساط + پیش‌پرداخت با مبلغ فاکتور (با مالیات) هم‌خوان باشد
            tolerance = Decimal("1")
            target = (total_with_tax - down_payment).max(Decimal(0))
            if (principal_total - target).copy_abs() > tolerance:
                raise ApiError(
                    "INVALID_INSTALLMENT_PLAN",
                    f"installment principal total ({float(principal_total)}) does not match invoice amount ({float(target)})",
                    http_status=422,
                )
            plan_dict: Dict[str, Any] = {
                "method": plan_input.get("method") or "flat",
                "down_payment": float(down_payment),
                "num_installments": len(schedule),
                "first_due_date": schedule[0]["due_date"],
                "period_days": int(plan_input.get("period_days") or 30),
                "principal_total": float(principal_total),
                "interest_total": float(total_interest),
                "schedule": schedule,
            }
            return (plan_dict, total_interest)
        num_installments = int(plan_input.get("num_installments") or 0)
        if num_installments <= 0:
            return (None, Decimal(0))
        down_payment = Decimal(str(plan_input.get("down_payment", 0) or 0))
        if down_payment < 0:
            down_payment = Decimal(0)
        principal_total = total_with_tax - down_payment
        if principal_total < 0:
            principal_total = Decimal(0)
        # محاسبه سود کل
        total_interest = plan_input.get("interest_total")
        if total_interest is not None:
            total_interest = Decimal(str(total_interest))
            if total_interest < 0:
                total_interest = Decimal(0)
        else:
            rate = Decimal(str(plan_input.get("interest_rate", 0) or 0))
            total_interest = (principal_total * rate) / Decimal(100) if rate > 0 else Decimal(0)
        # زمان‌بندی
        fd_raw = plan_input.get("first_due_date") or document_date.isoformat()
        first_due_date = _parse_iso_date(fd_raw)
        period_days = plan_input.get("period_days")
        if period_days is None:
            period = str(plan_input.get("period", "monthly")).strip().lower()
            period_days = 30 if period == "monthly" else 30
        try:
            period_days = int(period_days)
            if period_days <= 0:
                period_days = 30
        except Exception:
            period_days = 30
        # اقلام برنامه
        per_principal = (principal_total / num_installments) if num_installments > 0 else Decimal(0)
        per_interest = (total_interest / num_installments) if num_installments > 0 else Decimal(0)
        schedule: List[Dict[str, Any]] = []
        for i in range(num_installments):
            due = first_due_date + timedelta(days=period_days * i)
            item = {
                "seq": i + 1,
                "due_date": due.isoformat(),
                "principal": float(per_principal),
                "interest": float(per_interest),
                "total": float(per_principal + per_interest),
                "status": "pending",
                "paid_amount": 0.0,
            }
            schedule.append(item)
        plan_dict: Dict[str, Any] = {
            "method": plan_input.get("method") or "flat",
            "down_payment": float(down_payment),
            "num_installments": num_installments,
            "first_due_date": first_due_date.isoformat(),
            "period_days": period_days,
            "principal_total": float(principal_total),
            "interest_total": float(total_interest),
            "schedule": schedule,
        }
        return (plan_dict, total_interest)
    except ApiError:
        raise
    except Exception:
        # در صورت خطای غیرمنتظره، طرح نادیده گرفته می‌شود تا فاکتور قابل ثبت باشد
        return (None, Decimal(0))


def _build_invoice_code(db: Session, business_id: int, invoice_type: str) -> str:
    # INV-YYYYMMDD-NNNN (type agnostic); can be extended per-type later
    prefix = _build_doc_code("INV")
    last_doc = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.code.like(f"{prefix}-%"),
        )
    ).order_by(Document.code.desc()).first()

    if last_doc:
        try:
            last_num = int(last_doc.code.split("-")[-1])
            next_num = last_num + 1
        except Exception:
            next_num = 1
    else:
        next_num = 1
    return f"{prefix}-{next_num:04d}"


def _normalize_unique_instance_ids(extra_info: Dict[str, Any]) -> Dict[str, Any]:
    """یکسان‌سازی instance_id تکی فروش سریع با selected_instance_ids فاکتور."""
    ids: List[int] = []
    seen: Set[int] = set()
    candidates: List[Any] = []
    for key in ("selected_instance_ids", "instance_ids"):
        raw = extra_info.get(key)
        if isinstance(raw, list):
            candidates.extend(raw)
    one = extra_info.get("instance_id")
    if one is not None:
        candidates.append(one)
    for raw in candidates:
        try:
            iid = int(raw)
        except (TypeError, ValueError):
            continue
        if iid in seen:
            continue
        seen.add(iid)
        ids.append(iid)
    if ids:
        extra_info["selected_instance_ids"] = ids
        extra_info["instance_ids"] = ids
        extra_info["instance_id"] = ids[0]
    return extra_info


def _validate_selected_instances(
    db: Session,
    business_id: int,
    product_id: int,
    selected_instance_ids: List[Any],
    quantity: int,
    invoice_type: str,
    allow_expired_confirm: bool = False,
    document_date: Optional[date] = None,
) -> None:
    """
    اعتبارسنجی selected_instance_ids برای کالاهای یونیک در فاکتور.
    
    این تابع فقط برای فاکتورهای فروش و برگشت از خرید معنا دارد (چون حواله خارج دارند).
    """
    from adapters.db.models.product_instance import ProductInstance
    
    # فقط برای فاکتورهای فروش و برگشت از خرید
    if invoice_type not in (INVOICE_SALES, INVOICE_PURCHASE_RETURN):
        return
    
    if not selected_instance_ids or not isinstance(selected_instance_ids, list):
        return
    
    # بررسی محصول
    product = db.query(Product).filter(
        and_(Product.id == product_id, Product.business_id == business_id)
    ).first()
    if not product:
        raise ApiError("PRODUCT_NOT_FOUND", f"Product {product_id} not found", http_status=404)
    
    # بررسی اینکه کالا یونیک است
    if product.inventory_mode != "unique":
        raise ApiError("NOT_UNIQUE_PRODUCT", "NOT_UNIQUE_PRODUCT",
            http_status=400
        )
    
    # بررسی تعداد - باید دقیقاً برابر quantity باشد
    instance_count = len(selected_instance_ids)
    if instance_count != quantity:
        raise ApiError("INSTANCE_COUNT_MISMATCH", "INSTANCE_COUNT_MISMATCH",
            http_status=400
        )
    
    # بررسی تکرار در لیست
    unique_ids = set()
    for inst_id in selected_instance_ids:
        try:
            inst_id_int = int(inst_id)
            if inst_id_int in unique_ids:
                raise ApiError("DUPLICATE_INSTANCE", "DUPLICATE_INSTANCE",
                    http_status=400
                )
            unique_ids.add(inst_id_int)
        except (ValueError, TypeError):
            raise ApiError("INVALID_INSTANCE_ID", "INVALID_INSTANCE_ID",
                http_status=400
            )
    
    # بررسی دسترس بودن همه instance ها
    for inst_id_int in unique_ids:
        instance = db.query(ProductInstance).filter(
            and_(
                ProductInstance.id == inst_id_int,
                ProductInstance.business_id == business_id,
                ProductInstance.product_id == product_id,
                ProductInstance.status == "available",
            )
        ).first()
        
        if not instance:
            raise ApiError("INSTANCE_NOT_AVAILABLE", "INSTANCE_NOT_AVAILABLE",
                http_status=404
            )
        from app.core.business_calendar import business_today
        from app.services.inventory_lot_service import (
            EXPIRED_SALE_CONFIRM,
            is_expiry_tracked_product,
            is_instance_sellable,
        )

        if is_expiry_tracked_product(product):
            as_of = document_date or business_today(business_id)
            if not is_instance_sellable(instance, product, as_of):
                policy = str(getattr(product, "expired_sale_policy", None) or "block")
                if policy != EXPIRED_SALE_CONFIRM or not allow_expired_confirm:
                    raise ApiError("EXPIRED_INSTANCE_BLOCKED", "EXPIRED_INSTANCE_BLOCKED",
                        http_status=409,
                        details={"instance_id": inst_id_int},
                    )


def _ensure_unique_sales_return_instances(
    db: Session,
    business_id: int,
    product_id: int,
    extra_info: Dict[str, Any],
    quantity: int,
    invoice_type: str,
    *,
    source_invoice_id: Optional[int] = None,
    document_date: Optional[date] = None,
) -> Dict[str, Any]:
    """برگشت کالای یونیک را روی همان واحدهای فروخته‌شده ثبت می‌کند."""
    if invoice_type != INVOICE_SALES_RETURN:
        return extra_info
    product = db.query(Product).filter(
        and_(Product.id == int(product_id), Product.business_id == int(business_id))
    ).first()
    if product is None or str(product.inventory_mode or "bulk") != "unique":
        return extra_info

    from adapters.db.models.product_instance import ProductInstance

    raw_ids = extra_info.get("selected_instance_ids") or extra_info.get("returned_from_instance_ids")
    ids: List[int] = []
    if isinstance(raw_ids, list):
        for raw in raw_ids:
            try:
                parsed = int(raw)
            except (TypeError, ValueError) as exc:
                raise ApiError("INVALID_INSTANCE_ID", "INVALID_INSTANCE_ID", http_status=400) from exc
            if parsed in ids:
                raise ApiError("DUPLICATE_INSTANCE", "DUPLICATE_INSTANCE", http_status=400)
            ids.append(parsed)

    qty = int(quantity)
    if qty <= 0:
        return extra_info

    if not ids:
        src = source_invoice_id or extra_info.get("returned_from_invoice_id") or extra_info.get("source_invoice_id") or extra_info.get("copy_from_invoice_id")
        try:
            src = int(src) if src is not None else None
        except (TypeError, ValueError):
            src = None
        sold_q = db.query(ProductInstance).filter(
            ProductInstance.business_id == int(business_id),
            ProductInstance.product_id == int(product_id),
            ProductInstance.status == "sold",
        )
        if src is not None:
            sourced = sold_q.filter(ProductInstance.current_invoice_id == int(src)).order_by(ProductInstance.id.asc()).all()
            if len(sourced) >= qty:
                ids = [int(row.id) for row in sourced[:qty]]
        if not ids:
            fallback = sold_q.order_by(
                ProductInstance.last_movement_date.desc().nullslast(),
                ProductInstance.id.desc(),
            ).limit(qty).all()
            ids = [int(row.id) for row in fallback]

    if len(ids) != qty:
        raise ApiError("UNIQUE_RETURN_INSTANCES_REQUIRED", "UNIQUE_RETURN_INSTANCES_REQUIRED",
            http_status=422,
            details={"product_id": int(product_id), "required": qty, "selected": len(ids)},
        )

    warehouse_id = extra_info.get("warehouse_id")
    try:
        warehouse_id = int(warehouse_id) if warehouse_id is not None else None
    except (TypeError, ValueError):
        warehouse_id = None
    from app.services.warehouse_service import _restore_sold_unique_instances

    _restore_sold_unique_instances(
        db,
        int(business_id),
        int(product_id),
        ids,
        warehouse_id,
        document_date or business_today(business_id),
        f"کالای {product.name}",
    )
    extra_info["selected_instance_ids"] = ids
    extra_info["returned_from_instance_ids"] = ids
    extra_info["instance_ids"] = ids
    return extra_info


# ==================== توابع محاسبه سود فاکتور ====================

def _empty_profit_response() -> Dict[str, Any]:
    """پاسخ خالی برای سود"""
    return {
        "gross_profit": 0.0,
        "net_profit": 0.0,
        "gross_profit_percent": 0.0,
        "net_profit_percent": 0.0,
        "total_profit": 0.0,
        "total_profit_percent": 0.0,
        "total_overhead": 0.0,
        "total_cost": 0.0,
        "total_sales": 0.0,
        "line_profits": []
    }


def _calculate_average_purchase_cost(
    db: Session,
    business_id: int,
    product_id: int,
    as_of_date: date
) -> Decimal:
    """میانگین قیمت خرید تا تاریخ سند، به واحد اصلی و ارز پایه."""
    purchase_lines = (
        db.query(InvoiceItemLine, Document)
        .join(Document, Document.id == InvoiceItemLine.document_id)
        .filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_PURCHASE,
            Document.document_date <= as_of_date,
                Document.is_proforma == False,  # noqa: E712
            InvoiceItemLine.product_id == product_id
        )
        )
        .all()
    )
    
    total_cost = Decimal(0)
    total_qty = Decimal(0)
    
    from app.services.fixed_asset_capital_purchase import invoice_line_skips_inventory_kardex

    avg_product = db.get(Product, int(product_id))
    business = db.get(Business, int(business_id))
    rate_cache: Dict[int, Decimal] = {}
    for line, doc in purchase_lines:
        extra_info = extra_info_dict(line.extra_info)
        if invoice_line_skips_inventory_kardex(extra_info):
            continue
        qty = inventory_quantity_to_main(line.quantity, avg_product, extra_info, strict=False)
        if qty <= 0:
            continue
        rate = document_rate_to_base(db, doc, business=business, cache=rate_cache)
        cost_per_unit = inventory_line_unit_cost_main_base(
            avg_product,
            extra_info,
            line.quantity,
            document_type=str(doc.document_type or ""),
            fx_rate=rate,
            movement="in",
        )
        if cost_per_unit is None:
            cost_per_unit = Decimal(0)
        total_cost += qty * cost_per_unit
        total_qty += qty
    
    if total_qty > 0:
        return total_cost / total_qty
    return Decimal(0)


def warehouse_inbound_layer_unit_cost_raw(info: Dict[str, Any]) -> Any:
    """بهای ورود انبار: خرید متفرقه ``unit_cost`` دارد، موجودی افتتاحیه ``cost_price``."""
    extra = extra_info_dict(info)
    return extra.get("unit_cost") or extra.get("cost_price") or 0


def _iter_profit_movements_from_invoice_lines(
    db: Session,
    business_id: int,
    product_id: int,
    as_of_date: date,
    warehouse_id: Optional[int] = None,
    *,
    include_untracked: bool = False,
    normalize_quantity_to_main: bool = False,
) -> List[Dict[str, Any]]:
    """
    حرکات کالا برای محاسبه هزینه سود (FIFO/LIFO) از روی اقلام فاکتور.
    این مسیر مستقل از جدول DocumentLine است و با معماری جدید invoice_item_lines سازگار است.
    """
    rows = (
        db.query(InvoiceItemLine, Document)
        .join(Document, Document.id == InvoiceItemLine.document_id)
        .filter(
            and_(
                Document.business_id == int(business_id),
                Document.is_proforma == False,  # noqa: E712
                Document.document_date <= as_of_date,
                InvoiceItemLine.product_id == int(product_id),
            )
        )
        .order_by(
            Document.document_date.asc(),
            Document.registered_at.asc(),
            Document.id.asc(),
            InvoiceItemLine.id.asc(),
        )
        .all()
    )
    movements: List[Dict[str, Any]] = []
    from app.services.fixed_asset_capital_purchase import invoice_line_skips_inventory_kardex

    movement_product = db.get(Product, int(product_id))
    business = db.get(Business, int(business_id))
    rate_cache: Dict[int, Decimal] = {}
    from app.services.woo_return_source_service import return_quantity_main

    from app.services.invoice_remittance_stock import (
        invoice_line_counts_toward_stock,
        load_posted_invoice_remittance_coverage,
        resolve_invoice_line_warehouse_id,
    )

    remittance_coverage = load_posted_invoice_remittance_coverage(
        db,
        business_id,
        [int(product_id)],
        as_of_date=as_of_date,
    )

    for line, doc in rows:
        info = extra_info_dict(line.extra_info)
        if invoice_line_skips_inventory_kardex(info):
            continue
        cover = remittance_coverage.cover_for(
            invoice_item_line_id=int(line.id),
            document_id=int(doc.id),
            product_id=int(product_id),
        )
        if not include_untracked and not invoice_line_counts_toward_stock(info, cover):
            continue
        movement = (info.get("movement") or None)
        if movement is None:
            movement, _ = _movement_from_type(doc.document_type)
        if movement not in ("in", "out"):
            continue
        qty = return_quantity_main(doc, line.id) or inventory_quantity_to_main(
            line.quantity, movement_product, info, strict=False
        )
        if qty <= 0:
            continue
        wh_id = resolve_invoice_line_warehouse_id(info, cover)
        if warehouse_id is not None:
            if wh_id is None or int(wh_id) != int(warehouse_id):
                continue
        rate = document_rate_to_base(db, doc, business=business, cache=rate_cache)
        cost_price = inventory_line_unit_cost_main_base(
            movement_product,
            info,
            line.quantity,
            document_type=str(doc.document_type or ""),
            fx_rate=rate,
            movement=movement,
        )
        movements.append(
            {
                "document_id": int(doc.id),
                "document_date": doc.document_date,
                "registered_at": doc.registered_at,
                "document_type": str(doc.document_type or ""),
                "product_id": int(product_id),
                "warehouse_id": wh_id,
                "movement": movement,
                "quantity": qty,
                "cost_price": cost_price,
                "invoice_item_line_id": int(line.id),
            }
        )
    # ورودهای خرید کالای متفرقه و موجودی افتتاحیه فقط در اسناد انبار ثبت می‌شوند؛
    # آن‌ها را هم به لایه‌های FIFO اضافه می‌کنیم. ورود/خروج‌های خود فاکتور از
    # invoice_item_lines آمده‌اند و نباید از اسناد انبار دوباره شمرده شوند.
    from adapters.db.models.warehouse_document import WarehouseDocument
    from adapters.db.models.warehouse_document_line import WarehouseDocumentLine

    warehouse_rows = (
        db.query(WarehouseDocumentLine, WarehouseDocument)
        .join(
            WarehouseDocument,
            WarehouseDocument.id == WarehouseDocumentLine.warehouse_document_id,
        )
        .filter(
            WarehouseDocument.business_id == int(business_id),
            WarehouseDocument.status == "posted",
            WarehouseDocument.source_type.in_(
                ["goods_expense_income", "opening_balance"]
            ),
            WarehouseDocument.document_date <= as_of_date,
            WarehouseDocumentLine.product_id == int(product_id),
            WarehouseDocumentLine.movement == "in",
        )
        .all()
    )
    for line, doc in warehouse_rows:
        if warehouse_id is not None and int(line.warehouse_id or 0) != int(warehouse_id):
            continue
        info = extra_info_dict(line.extra_info)
        qty_main = inventory_quantity_to_main(
            line.quantity, movement_product, info, strict=False
        )
        movements.append(
            {
                "document_id": -int(doc.id),
                "document_date": doc.document_date,
                "registered_at": doc.created_at,
                "document_type": "goods_income",
                "product_id": int(product_id),
                "warehouse_id": int(line.warehouse_id) if line.warehouse_id else None,
                "movement": "in",
                "quantity": qty_main,
                "cost_price": inventory_price_to_main(
                    warehouse_inbound_layer_unit_cost_raw(info),
                    movement_product,
                    info,
                    strict=False,
                ),
                "invoice_item_line_id": -int(line.id),
            }
        )
    movements.sort(
        key=lambda mv: (
            mv.get("document_date"),
            str(mv.get("registered_at") or ""),
            int(mv.get("document_id") or 0),
            int(mv.get("invoice_item_line_id") or 0),
        )
    )
    return movements


def _find_profit_movement_index_for_line(
    movements: List[Dict[str, Any]], invoice_item_line_id: int
) -> Optional[int]:
    for idx, mv in enumerate(movements):
        if int(mv.get("invoice_item_line_id") or 0) == int(invoice_item_line_id):
            return idx
    return None


def _historical_sale_line_unit_cost(
    db: Session,
    business_id: int,
    product_id: int,
    warehouse_id_wh: Optional[int],
    *,
    normalized_basis: str,
    fifo_sm: str,
    invoice_item_line_id: int,
    sale_document_date: date,
) -> Decimal:
    """
    بهای تمام‌شدهٔ واحدی که برای همان ردیف خروجی فاکتور فروش، در تاریخ فروش تشخیص داده شده (COGS تاریخی).
    """
    ln = db.query(InvoiceItemLine).filter(InvoiceItemLine.id == int(invoice_item_line_id)).first()
    product = db.query(Product).filter(Product.id == int(product_id)).first()
    if not ln or not product:
        return Decimal(0)

    nb = _normalize_invoice_profit_basis(normalized_basis)

    extra_info = extra_info_dict(ln.extra_info)
    qty = inventory_quantity_to_main(ln.quantity, product, extra_info, strict=False)

    if nb == "purchase_price":
        from app.services.invoice_purchase_price_snapshot_service import (
            purchase_price_unit_cost_base_from_snapshot,
        )

        biz = db.get(Business, int(business_id))
        policy = getattr(biz, "invoice_profit_missing_purchase_price_policy", "zero_cost") if biz else "zero_cost"
        unit_cost_line = purchase_price_unit_cost_base_from_snapshot(
            ln,
            missing_policy=policy,
            allow_legacy_ledger=True,
            expected_base_currency_id=(
                int(biz.default_currency_id)
                if biz and biz.default_currency_id is not None
                else None
            ),
        )
        snapshot_factor = getattr(ln, "purchase_price_snapshot_factor", None)
        if snapshot_factor is not None:
            return unit_cost_line * Decimal(str(snapshot_factor))
        from app.services.invoice_unit_conversion_service import price_line_to_main

        return price_line_to_main(unit_cost_line, product, extra_info.get("unit"))

    if nb == "cost_price":
        if extra_info.get("cost_price") is not None:
            return inventory_price_to_main(
                extra_info.get("cost_price"), product, extra_info, strict=False
            )
        from app.services.invoice_purchase_price_snapshot_service import (
            resolve_catalog_purchase_price_main_base,
        )
        catalog_main, _src = resolve_catalog_purchase_price_main_base(
            db, business_id, product, sale_document_date
        )
        return catalog_main if catalog_main is not None else Decimal(0)

    if nb == "actual_cost":
        if extra_info.get("cost_price") is not None:
            return inventory_price_to_main(
                extra_info.get("cost_price"), product, extra_info, strict=False
            )
        if extra_info.get("cogs_amount") is not None and qty > 0:
            sale_doc = db.get(Document, int(ln.document_id)) if ln.document_id else None
            rate = document_rate_to_base(db, sale_doc) if sale_doc is not None else Decimal(1)
            return (Decimal(str(extra_info.get("cogs_amount"))) / qty) * rate
        from app.services.invoice_purchase_price_snapshot_service import (
            resolve_catalog_purchase_price_main_base,
        )
        catalog_main, _src = resolve_catalog_purchase_price_main_base(
            db, business_id, product, sale_document_date
        )
        return catalog_main if catalog_main is not None else Decimal(0)

    if nb == "average_cost":
        return _calculate_average_purchase_cost(db, business_id, product.id, sale_document_date)

    if nb == "fifo":
        return _calculate_fifo_cost(
            db,
            business_id,
            product.id,
            qty,
            sale_document_date,
            warehouse_id_wh,
            document_id=getattr(ln, "document_id", None),
            invoice_item_line_id=int(ln.id),
            fifo_shortage_mode=fifo_sm,
        )

    if nb == "fifo_jbfn":
        return _calculate_fifo_jbfn_cost(
            db,
            business_id,
            product.id,
            qty,
            sale_document_date,
            warehouse_id_wh,
            document_id=getattr(ln, "document_id", None),
            invoice_item_line_id=int(ln.id),
            fifo_shortage_mode=fifo_sm,
        )

    if nb == "lifo":
        return _calculate_lifo_cost(
            db,
            business_id,
            product.id,
            qty,
            sale_document_date,
            warehouse_id_wh,
            document_id=getattr(ln, "document_id", None),
            invoice_item_line_id=int(ln.id),
            fifo_shortage_mode=fifo_sm,
        )

    if nb == "moving_weighted_average":
        return _calculate_moving_weighted_average_cost(
            db,
            business_id,
            product.id,
            qty,
            sale_document_date,
            warehouse_id_wh,
            document_id=getattr(ln, "document_id", None),
            invoice_item_line_id=int(ln.id),
            fifo_shortage_mode=fifo_sm,
        )

    if nb == "weighted_average":
        return _calculate_weighted_average_cost(db, business_id, product.id, sale_document_date)

    if nb == "standard_cost":
        if extra_info.get("standard_cost") is not None:
            return Decimal(str(extra_info.get("standard_cost")))
        from app.services.invoice_purchase_price_snapshot_service import (
            resolve_catalog_purchase_price_main_base,
        )
        catalog_main, _src = resolve_catalog_purchase_price_main_base(
            db, business_id, product, sale_document_date
        )
        return catalog_main if catalog_main is not None else Decimal(0)

    from app.services.invoice_purchase_price_snapshot_service import (
        resolve_catalog_purchase_price_main_base,
    )
    catalog_main, _src = resolve_catalog_purchase_price_main_base(
        db, business_id, product, sale_document_date
    )
    return catalog_main if catalog_main is not None else Decimal(0)


def _movement_warehouse_matches(a: Any, b: Any) -> bool:
    try:
        ai = int(a) if a is not None else None
    except Exception:
        ai = None
    try:
        bi = int(b) if b is not None else None
    except Exception:
        bi = None
    return ai == bi


def _subtract_return_qty_from_sale_out_avail(
    movements: List[Dict[str, Any]],
    avail: Dict[int, Decimal],
    *,
    qty_to_return_from_stock: Decimal,
    start_backward_from_idx: Optional[int],
) -> None:
    """کاهش سهم قابل قبول ماندهٔ خروج‌های فروش به‌محض برگشت وارده پیش از بازگشت فعلی (فقط موجودی مجازی، نه سود)."""
    need = Decimal(str(qty_to_return_from_stock or 0))
    if need <= 0:
        return
    j = int(start_backward_from_idx) - 1
    while need > 0 and j >= 0:
        mv = movements[j]
        dt = mv.get("document_type") or ""
        if mv.get("movement") != "out" or dt != INVOICE_SALES:
            j -= 1
            continue
        rem = Decimal(str(avail.get(j, Decimal(0)) or 0))
        if rem <= 0:
            j -= 1
            continue
        take = min(need, rem)
        avail[j] = rem - take
        need -= take
        if avail[j] <= 0:
            j -= 1


def _restoration_unit_cost_sales_return_match_prior_sales(
    db: Session,
    business_id: int,
    product_id: int,
    warehouse_wh: Optional[int],
    *,
    normalized_basis: str,
    fifo_sm: str,
    restoration_qty: Decimal,
    movements: List[Dict[str, Any]],
    return_mv_idx: int,
    return_document_as_of_date: date,
    prior_adjust_end_idx_exclusive: Optional[int],
    fallback_line: Optional[Any] = None,
    missing_purchase_price_policy: str = "zero_cost",
) -> Decimal:
    """
    واحد بازگشت جریمهٔ COGS برای برگشت از فروش: تخصیص LIFO نسبت به مقادیر باقی‌ماندهٔ
    از خروجی‌های فروش قبلی قبل از تاریخ/ردیف برگشت (با بازپخش برگشت‌های پیشین روی موجودی مجازی)،
    سپس میانگین وزنی تاریخی بهای هر «خروجی فروش» که از همان سناریوی COGS زمانِ فروش بازسازی می‌شود.
    در شکافی که خروجی فروش کافی نباشد: میانگین خرید تا تاریخ بازگشت.
    """
    qty_need = Decimal(str(restoration_qty or 0))
    if qty_need <= 0:
        return Decimal(0)

    avail: Dict[int, Decimal] = {}
    for j, mv in enumerate(movements):
        dt = mv.get("document_type") or ""
        if mv.get("movement") != "out" or dt != INVOICE_SALES:
            continue
        mq = Decimal(str(mv.get("quantity") or 0))
        if mq > 0:
            avail[int(j)] = mq

    if prior_adjust_end_idx_exclusive is None:
        prior_adjust_end_idx_exclusive = int(return_mv_idx)

    # بازپخش بازگشت‌های فروشِ پیش از این خط با همان کالا/انبار؛ روی سهم ماندهٔ خروج‌های فروش تأثیر می‌گذارد
    for k in range(0, prior_adjust_end_idx_exclusive):
        k_mv = movements[k]
        k_dt = k_mv.get("document_type") or ""
        if (
            int(k_mv.get("product_id") or 0) != int(product_id)
            or not _movement_warehouse_matches(k_mv.get("warehouse_id"), warehouse_wh)
        ):
            continue
        if k_mv.get("movement") != "in" or k_dt != INVOICE_SALES_RETURN:
            continue
        qk = Decimal(str(k_mv.get("quantity") or 0))
        if qk > 0:
            _subtract_return_qty_from_sale_out_avail(movements, avail, qty_to_return_from_stock=qk, start_backward_from_idx=k)

    sum_cost = Decimal(0)
    qty_left = qty_need

    j = int(return_mv_idx) - 1
    while qty_left > 0 and j >= 0:
        mv = movements[j]
        dt = mv.get("document_type") or ""
        if mv.get("movement") != "out" or dt != INVOICE_SALES:
            j -= 1
            continue
        rem_sale = Decimal(str(avail.get(int(j), Decimal(0)) or 0))
        if rem_sale <= 0:
            j -= 1
            continue
        take = min(qty_left, rem_sale)
        line_id_sale = int(mv["invoice_item_line_id"])
        sale_date = mv["document_date"]
        mw = mv.get("warehouse_id")
        wh_line: Optional[int] = None
        try:
            wh_line = int(mw) if mw is not None else None
        except Exception:
            wh_line = None
        u = _historical_sale_line_unit_cost(
            db,
            business_id,
            product_id,
            wh_line,
            normalized_basis=normalized_basis,
            fifo_sm=fifo_sm,
            invoice_item_line_id=line_id_sale,
            sale_document_date=sale_date,
        )
        sum_cost += take * u
        qty_left -= take
        j -= 1

    if qty_left > 0:
        if _normalize_invoice_profit_basis(normalized_basis) == "purchase_price":
            from app.services.invoice_purchase_price_snapshot_service import (
                resolve_missing_purchase_price_unit_cost,
            )

            fallback_line_unit = resolve_missing_purchase_price_unit_cost(
                fallback_line,
                missing_purchase_price_policy,
            )
            from app.services.invoice_unit_conversion_service import price_line_to_main

            fallback_product = db.get(Product, int(product_id))
            fallback_info = dict(getattr(fallback_line, "extra_info", None) or {})
            fallback = (
                price_line_to_main(
                    fallback_line_unit,
                    fallback_product,
                    fallback_info.get("unit"),
                )
                if fallback_product is not None
                else fallback_line_unit
            )
        else:
            fallback = _calculate_average_purchase_cost(
                db, business_id, product_id, return_document_as_of_date
            )
        sum_cost += qty_left * fallback
        qty_left = Decimal(0)

    return sum_cost / qty_need if qty_need > 0 else Decimal(0)


def _calculate_fifo_cost(
    db: Session,
    business_id: int,
    product_id: int,
    quantity: Decimal,
    as_of_date: date,
    warehouse_id: Optional[int] = None,
    *,
    document_id: Optional[int] = None,
    invoice_item_line_id: Optional[int] = None,
    fifo_shortage_mode: str = "perpetual_mixed",
) -> Decimal:
    """
    بهای تمام‌شده میانگین واحد با FIFO دائمی برای همان ردیف فاکتور (بلافاصله پیش از خروج این ردیف).
    ترتیب حرکات: تاریخ سند، سپس registered_at، سپس شناسه سند، سپس خط فاکتور.
    بدون شناسه ردیف، از میانگین خریدهای تاریخی تا تاریخ سند استفاده می‌شود.
    """
    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    movements = _iter_profit_movements_from_invoice_lines(
        db=db,
        business_id=business_id,
        product_id=product_id,
        as_of_date=as_of_date,
        warehouse_id=warehouse_id,
    )
    stamp_sales_return_in_layer_costs(movements, reverse=False)
    qty = Decimal(str(quantity or 0))
    if document_id is not None and invoice_item_line_id is not None:
        avg_for_short: Optional[Decimal] = None
        if sm == "average_purchase_on_shortage":
            avg_for_short = _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)
        unit = _unit_cost_at_target_outbound_line(
            movements,
            qty,
            int(document_id),
            int(invoice_item_line_id),
            reverse=False,
            fifo_shortage_mode=sm,
            average_unit_for_shortage=avg_for_short,
        )
        if unit is not None:
            return unit
    # ردیف در زنجیره انبار نیست یا شناسه ناقص است → تحلیلی امن
    return _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)


def _jbfn_resolve_shortage_tail(
    need: Decimal,
    *,
    fifo_shortage_mode: str,
    average_unit_for_shortage: Optional[Decimal],
    last_cost_used: Decimal,
    used_any_layer_or_borrow: bool,
) -> Decimal:
    """هزینهٔ باقی‌مانده در کسِ جی‌بی‌اف‌ان پس از پایان لایه‌ها و ورودهای آیندهٔ قابل‌دسترس."""
    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    need = Decimal(str(need or 0))
    if need <= 0:
        return Decimal(0)
    use_avg = sm == "average_purchase_on_shortage" and average_unit_for_shortage is not None
    if use_avg:
        av = Decimal(str(average_unit_for_shortage))
        return need * av
    if used_any_layer_or_borrow:
        return need * Decimal(str(last_cost_used))
    # همان منطق _consume_cost_layers برای «بدون لایه»: باقی‌مانده صفر می‌ماند
    return Decimal(0)


def _unit_cost_fifo_jbfn_at_target_outbound_line(
    movements: List[Dict[str, Any]],
    quantity: Decimal,
    document_id: int,
    invoice_item_line_id: int,
    *,
    fifo_shortage_mode: str = "perpetual_mixed",
    average_unit_for_shortage: Optional[Decimal] = None,
) -> Optional[Decimal]:
    """
    FIFO با تأمین کسری از ورودهای زمان‌بلاتر تا تاریخ سند (JBFN):
    هر خروج ابتدا از لایه‌های انباشتهٔ گذشته، سپس از ورودهای بعدی به‌ترتیب زمان
    (با پیش‌تخصیص به همان اندازه) مصرف می‌کند؛ اگر هنوز کسری مانَد، مانند کمبود FIFO
    عمل می‌شود.

    پیش‌تخصیص روی هر ردیف ورود تضمین می‌کند چند خروج پشت سر هم بتوانند از یک خرید
    یا چند خریدِ بعدتر سهم ببرند؛ هنگام رسید به آن ورود، فقط ماندهٔ فیزیکی به لایه اضافه می‌شود.
    """
    qty_param = Decimal(str(quantity or 0))
    if qty_param <= 0:
        return Decimal(0)

    sorted_movements = sorted(movements, key=_movement_sort_key)
    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    avg_for_short: Optional[Decimal] = None
    if sm == "average_purchase_on_shortage" and average_unit_for_shortage is not None:
        avg_for_short = Decimal(str(average_unit_for_shortage))

    layers: deque = deque()
    prealloc: Dict[int, Decimal] = defaultdict(lambda: Decimal(0))

    for idx, mv in enumerate(sorted_movements):
        mv_type = mv.get("movement")
        mq = Decimal(str(mv.get("quantity") or 0))
        if mq <= 0:
            continue

        if mv_type == "in":
            cp = Decimal(str(mv.get("cost_price") or 0))
            rem_in = mq - prealloc[idx]
            if rem_in > 0:
                layers.append({"qty": rem_in, "cost": cp})
            continue

        if mv_type != "out":
            continue

        need = mq
        total_cost = Decimal(0)
        last_c = Decimal(0)
        used_any = False

        while need > 0 and layers:
            top = layers[0]
            lq = Decimal(str(top.get("qty") or 0))
            lc = Decimal(str(top.get("cost") or 0))
            if lq <= 0:
                layers.popleft()
                continue
            take = min(need, lq)
            total_cost += take * lc
            last_c = lc
            used_any = True
            top["qty"] = lq - take
            need -= take
            if top["qty"] <= 0:
                layers.popleft()

        j = idx + 1
        while need > 0 and j < len(sorted_movements):
            fut = sorted_movements[j]
            if fut.get("movement") == "in":
                fut_qty = Decimal(str(fut.get("quantity") or 0))
                avail = fut_qty - prealloc[j]
                if avail > 0:
                    take = min(need, avail)
                    c = Decimal(str(fut.get("cost_price") or 0))
                    total_cost += take * c
                    last_c = c
                    used_any = True
                    prealloc[j] += take
                    need -= take
            j += 1

        if need > 0:
            total_cost += _jbfn_resolve_shortage_tail(
                need,
                fifo_shortage_mode=sm,
                average_unit_for_shortage=avg_for_short,
                last_cost_used=last_c,
                used_any_layer_or_borrow=used_any,
            )

        if int(mv["document_id"]) == int(document_id) and int(mv.get("invoice_item_line_id") or 0) == int(
            invoice_item_line_id
        ):
            return total_cost / mq if mq > 0 else Decimal(0)

    return None


def _calculate_fifo_jbfn_cost(
    db: Session,
    business_id: int,
    product_id: int,
    quantity: Decimal,
    as_of_date: date,
    warehouse_id: Optional[int] = None,
    *,
    document_id: Optional[int] = None,
    invoice_item_line_id: Optional[int] = None,
    fifo_shortage_mode: str = "perpetual_mixed",
) -> Decimal:
    """
    مانند FIFO دائمی، با این تفاوت که برای کسری، ورودهای ثبت‌شده بعد از همان تاریخ/زنجیره
    (تا تاریخ سند) به ترتیب زمان مانند پیش‌خور به لایه اضافه می‌شوند، سپس در نهایت
    مانده با همان fifo_shortage_mode جبران می‌گردد.
    """
    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    movements = _iter_profit_movements_from_invoice_lines(
        db=db,
        business_id=business_id,
        product_id=product_id,
        as_of_date=as_of_date,
        warehouse_id=warehouse_id,
    )
    stamp_sales_return_in_layer_costs(movements, reverse=False)
    qty = Decimal(str(quantity or 0))
    if document_id is not None and invoice_item_line_id is not None:
        avg_for_short: Optional[Decimal] = None
        if sm == "average_purchase_on_shortage":
            avg_for_short = _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)
        unit = _unit_cost_fifo_jbfn_at_target_outbound_line(
            movements,
            qty,
            int(document_id),
            int(invoice_item_line_id),
            fifo_shortage_mode=sm,
            average_unit_for_shortage=avg_for_short,
        )
        if unit is not None:
            return unit
    return _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)


def _calculate_lifo_cost(
    db: Session,
    business_id: int,
    product_id: int,
    quantity: Decimal,
    as_of_date: date,
    warehouse_id: Optional[int] = None,
    *,
    document_id: Optional[int] = None,
    invoice_item_line_id: Optional[int] = None,
    fifo_shortage_mode: str = "perpetual_mixed",
) -> Decimal:
    """
    بهای تمام‌شده میانگین واحد با LIFO دائمی برای همان ردیف فاکتور.
    بدون شناسه ردیف، از میانگین خریدهای تاریخی تا تاریخ سند استفاده می‌شود.
    """
    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    movements = _iter_profit_movements_from_invoice_lines(
        db=db,
        business_id=business_id,
        product_id=product_id,
        as_of_date=as_of_date,
        warehouse_id=warehouse_id,
    )
    stamp_sales_return_in_layer_costs(movements, reverse=True)
    qty = Decimal(str(quantity or 0))
    if document_id is not None and invoice_item_line_id is not None:
        avg_for_short: Optional[Decimal] = None
        if sm == "average_purchase_on_shortage":
            avg_for_short = _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)
        unit = _unit_cost_at_target_outbound_line(
            movements,
            qty,
            int(document_id),
            int(invoice_item_line_id),
            reverse=True,
            fifo_shortage_mode=sm,
            average_unit_for_shortage=avg_for_short,
        )
        if unit is not None:
            return unit
    return _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)


def _calculate_moving_weighted_average_cost(
    db: Session,
    business_id: int,
    product_id: int,
    quantity: Decimal,
    as_of_date: date,
    warehouse_id: Optional[int] = None,
    *,
    document_id: Optional[int] = None,
    invoice_item_line_id: Optional[int] = None,
    fifo_shortage_mode: str = "perpetual_mixed",
) -> Decimal:
    """
    بهای تمام‌شده میانگین موزون متحرک (دائمی) برای همان ردیف فاکتور، بلافاصله پیش از آن خروج.
    بدون شناسه ردیف، از میانگین خریدهای تاریخی تا تاریخ سند استفاده می‌شود.
    """
    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    movements = _iter_profit_movements_from_invoice_lines(
        db=db,
        business_id=business_id,
        product_id=product_id,
        as_of_date=as_of_date,
        warehouse_id=warehouse_id,
    )
    stamp_sales_return_in_layer_costs(movements, wma=True)
    qty = Decimal(str(quantity or 0))
    if document_id is not None and invoice_item_line_id is not None:
        avg_for_short: Optional[Decimal] = None
        if sm == "average_purchase_on_shortage":
            avg_for_short = _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)
        unit = _unit_wma_cost_at_target_outbound_line(
            movements,
            qty,
            int(document_id),
            int(invoice_item_line_id),
            fifo_shortage_mode=sm,
            average_unit_for_shortage=avg_for_short,
        )
        if unit is not None:
            return unit
    return _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)


def _calculate_weighted_average_cost(
    db: Session,
    business_id: int,
    product_id: int,
    as_of_date: date
) -> Decimal:
    """
    محاسبه میانگین وزنی قیمت خرید
    (همان _calculate_average_purchase_cost)
    """
    return _calculate_average_purchase_cost(db, business_id, product_id, as_of_date)


def _invoice_line_qty_main(product: Product, line: Any) -> Decimal:
    extra = extra_info_dict(getattr(line, "extra_info", None))
    return inventory_quantity_to_main(getattr(line, "quantity", 0), product, extra, strict=False)


def _main_cost_to_line_unit(cost_main: Decimal, product: Product, line: Any) -> Decimal:
    extra = extra_info_dict(getattr(line, "extra_info", None))
    return price_main_to_line(cost_main, product, extra.get("unit"), strict=False)


def _base_purchase_as_line_unit(
    product: Product,
    line: Any,
    db: Optional[Session] = None,
    business_id: Optional[int] = None,
    as_of_date: Optional[date] = None,
) -> Decimal:
    extra = extra_info_dict(getattr(line, "extra_info", None))
    from app.services.invoice_purchase_price_snapshot_service import (
        resolve_catalog_purchase_price_main_base,
    )

    main, _source = resolve_catalog_purchase_price_main_base(
        db, business_id, product, as_of_date
    )
    if main is None:
        main = Decimal(0)
    return price_main_to_line(main, product, extra.get("unit"), strict=False)


def _last_production_inbound_unit_cost_main(
    db: Session,
    business_id: int,
    product: Product,
    as_of_date: date,
) -> Decimal:
    """Latest posted production receipt cost for a finished good, in main unit and base currency."""
    rows = (
        db.query(InvoiceItemLine, Document)
        .join(Document, Document.id == InvoiceItemLine.document_id)
        .filter(
            and_(
                Document.business_id == business_id,
                Document.document_type == INVOICE_PRODUCTION,
                Document.document_date <= as_of_date,
                Document.is_proforma == False,  # noqa: E712
                InvoiceItemLine.product_id == product.id,
            )
        )
        .order_by(Document.document_date.desc(), Document.id.desc(), InvoiceItemLine.id.desc())
        .all()
    )
    rate_cache: Dict[int, Decimal] = {}
    business = db.get(Business, int(business_id))
    for line, doc in rows:
        info = extra_info_dict(line.extra_info)
        if str(info.get("movement") or "") != "in":
            continue
        rate = document_rate_to_base(db, doc, business=business, cache=rate_cache)
        cost = inventory_line_unit_cost_main_base(
            product,
            info,
            line.quantity,
            document_type=str(doc.document_type or ""),
            fx_rate=rate,
            movement="in",
        )
        if cost is not None and cost > 0:
            return cost
    return Decimal(0)


def _inventory_unit_cost_when_purchase_price_is_zero(
    db: Session,
    business_id: int,
    product: Product,
    item_line: Any,
    document_date: date,
    warehouse_id: Any,
    *,
    document_id: Optional[int] = None,
    fifo_shortage_mode: str = "perpetual_mixed",
) -> Decimal:
    """When catalog purchase price is zero, use inventory or production cost if it exists."""
    extra_info = extra_info_dict(getattr(item_line, "extra_info", None))
    qty_main = inventory_quantity_to_main(
        getattr(item_line, "quantity", 0),
        product,
        extra_info,
        strict=False,
    )
    if qty_main <= 0:
        qty_main = Decimal(1)
    wh: Optional[int] = None
    raw_wh = warehouse_id if warehouse_id not in (None, "") else extra_info.get("warehouse_id")
    if raw_wh not in (None, ""):
        try:
            wh = int(raw_wh)
        except (TypeError, ValueError):
            wh = None
    line_id = getattr(item_line, "id", None)
    doc_id = document_id or getattr(item_line, "document_id", None)
    unit_main = Decimal(0)
    if doc_id is not None and line_id is not None:
        try:
            unit_main = _calculate_fifo_cost(
                db,
                business_id,
                int(product.id),
                qty_main,
                document_date,
                wh,
                document_id=int(doc_id),
                invoice_item_line_id=int(line_id),
                fifo_shortage_mode=fifo_shortage_mode,
            )
        except Exception:
            logger.warning(
                "inventory cost fallback failed for product %s line %s",
                getattr(product, "id", None),
                line_id,
                exc_info=True,
            )
            unit_main = Decimal(0)
    if unit_main <= 0:
        unit_main = _last_production_inbound_unit_cost_main(
            db, business_id, product, document_date
        )
    if unit_main <= 0:
        return Decimal(0)
    return _main_cost_to_line_unit(unit_main, product, item_line)


def _replace_zero_sales_purchase_snapshots_with_inventory_cost(
    db: Session,
    document: Document,
) -> int:
    """Store inventory cost on sales snapshots when the catalog purchase price is zero."""
    if document.is_proforma or document.document_type != INVOICE_SALES:
        return 0
    business = db.get(Business, int(document.business_id))
    if not business or str(business.invoice_profit_calculation_basis or "purchase_price") != "purchase_price":
        return 0
    lines = (
        db.query(InvoiceItemLine)
        .filter(InvoiceItemLine.document_id == int(document.id))
        .order_by(InvoiceItemLine.id.asc())
        .all()
    )
    product_ids = [int(line.product_id) for line in lines if line.product_id]
    if not product_ids:
        return 0
    products = {
        int(product.id): product
        for product in db.query(Product).filter(
            Product.business_id == int(document.business_id),
            Product.id.in_(product_ids),
        ).all()
    }
    replaced = 0
    for line in lines:
        snapshot = getattr(line, "purchase_price_snapshot_unit_cost_base", None)
        if snapshot is not None and Decimal(str(snapshot)) > 0:
            continue
        product = products.get(int(line.product_id)) if line.product_id else None
        if product is None:
            continue
        extra_info = extra_info_dict(line.extra_info)
        cost = _inventory_unit_cost_when_purchase_price_is_zero(
            db,
            int(document.business_id),
            product,
            line,
            document.document_date,
            extra_info.get("warehouse_id"),
            document_id=int(document.id),
            fifo_shortage_mode=getattr(business, "invoice_profit_fifo_shortage_mode", None) or "perpetual_mixed",
        )
        if cost <= 0:
            continue
        line.purchase_price_snapshot_unit_cost_base = cost
        line.purchase_price_snapshot_source = "inventory_cost_fallback"
        replaced += 1
    if replaced:
        db.flush()
    return replaced


def _get_cost_per_unit_by_basis(
    db: Session,
    business_id: int,
    product: Product,
    line: Any,
    calculation_basis: str,
    document_date: date,
    warehouse_id: Optional[int] = None,
    *,
    fifo_shortage_mode: str = "perpetual_mixed",
    document_fx_rate: Optional[Decimal] = None,
) -> Decimal:
    """
    محاسبه هزینه هر واحد بر اساس مبنای انتخاب شده
    """
    extra_info = extra_info_dict(line.extra_info)
    normalized_basis = _normalize_invoice_profit_basis(calculation_basis)
    sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    qty_main = _invoice_line_qty_main(product, line)
    catalog_kwargs = dict(db=db, business_id=business_id, as_of_date=document_date)
    
    if normalized_basis == "purchase_price":
        from app.services.invoice_purchase_price_snapshot_service import (
            purchase_price_unit_cost_base_from_snapshot,
        )

        biz = db.get(Business, int(business_id))
        policy = getattr(biz, "invoice_profit_missing_purchase_price_policy", "zero_cost") if biz else "zero_cost"
        cost = purchase_price_unit_cost_base_from_snapshot(
            line,
            missing_policy=policy,
            allow_legacy_ledger=True,
            expected_base_currency_id=(
                int(biz.default_currency_id)
                if biz and biz.default_currency_id is not None
                else None
            ),
        )
        if cost <= 0:
            inventory_cost = _inventory_unit_cost_when_purchase_price_is_zero(
                db,
                business_id,
                product,
                line,
                document_date,
                warehouse_id,
                fifo_shortage_mode=sm,
            )
            if inventory_cost > 0:
                return inventory_cost
        return cost
    
    elif normalized_basis == "cost_price":
        if extra_info.get("cost_price") is not None:
            # قرارداد: extra_info.cost_price روی ردیف فروش به ارز پایه و واحد ردیف است.
            return Decimal(str(extra_info.get("cost_price")))
        return _base_purchase_as_line_unit(product, line, **catalog_kwargs)
    
    elif normalized_basis == "actual_cost":
        if extra_info.get("cost_price") is not None:
            return Decimal(str(extra_info.get("cost_price")))
        if extra_info.get("cogs_amount") is not None and line.quantity > 0:
            unit_doc = Decimal(str(extra_info.get("cogs_amount"))) / Decimal(str(line.quantity))
            rate = document_fx_rate if document_fx_rate is not None and document_fx_rate > 0 else Decimal(1)
            return unit_doc * rate
        return _base_purchase_as_line_unit(product, line, **catalog_kwargs)
    
    elif normalized_basis == "average_cost":
        return _main_cost_to_line_unit(
            _calculate_average_purchase_cost(db, business_id, product.id, document_date),
            product,
            line,
        )
    
    elif normalized_basis == "fifo":
        _doc_id = getattr(line, "document_id", None)
        _line_id = getattr(line, "id", None)
        return _main_cost_to_line_unit(
            _calculate_fifo_cost(
                db,
                business_id,
                product.id,
                qty_main,
                document_date,
                warehouse_id,
                document_id=int(_doc_id) if _doc_id is not None else None,
                invoice_item_line_id=int(_line_id) if _line_id is not None else None,
                fifo_shortage_mode=sm,
            ),
            product,
            line,
        )

    elif normalized_basis == "fifo_jbfn":
        _doc_id = getattr(line, "document_id", None)
        _line_id = getattr(line, "id", None)
        return _main_cost_to_line_unit(
            _calculate_fifo_jbfn_cost(
                db,
                business_id,
                product.id,
                qty_main,
                document_date,
                warehouse_id,
                document_id=int(_doc_id) if _doc_id is not None else None,
                invoice_item_line_id=int(_line_id) if _line_id is not None else None,
                fifo_shortage_mode=sm,
            ),
            product,
            line,
        )

    elif normalized_basis == "lifo":
        _doc_id = getattr(line, "document_id", None)
        _line_id = getattr(line, "id", None)
        return _main_cost_to_line_unit(
            _calculate_lifo_cost(
                db,
                business_id,
                product.id,
                qty_main,
                document_date,
                warehouse_id,
                document_id=int(_doc_id) if _doc_id is not None else None,
                invoice_item_line_id=int(_line_id) if _line_id is not None else None,
                fifo_shortage_mode=sm,
            ),
            product,
            line,
        )

    elif normalized_basis == "moving_weighted_average":
        _doc_id = getattr(line, "document_id", None)
        _line_id = getattr(line, "id", None)
        return _main_cost_to_line_unit(
            _calculate_moving_weighted_average_cost(
                db,
                business_id,
                product.id,
                qty_main,
                document_date,
                warehouse_id,
                document_id=int(_doc_id) if _doc_id is not None else None,
                invoice_item_line_id=int(_line_id) if _line_id is not None else None,
                fifo_shortage_mode=sm,
            ),
            product,
            line,
        )
    
    elif normalized_basis == "weighted_average":
        return _main_cost_to_line_unit(
            _calculate_weighted_average_cost(db, business_id, product.id, document_date),
            product,
            line,
        )
    
    elif normalized_basis == "standard_cost":
        if extra_info.get("standard_cost") is not None:
            return Decimal(str(extra_info.get("standard_cost")))
        return _base_purchase_as_line_unit(product, line, **catalog_kwargs)
    
    else:
        return _base_purchase_as_line_unit(product, line, **catalog_kwargs)


def _calculate_overhead_cost(
    db: Session,
    business_id: int,
    document_id: int,
    total_cost: Decimal,
    overhead_type: str,
    overhead_percent: Optional[Decimal] = None
) -> Decimal:
    """
    محاسبه هزینه‌های سربار
    """
    if overhead_type == "none":
        return Decimal(0)
    
    elif overhead_type in ("custom_percent", "all_overhead"):
        if overhead_percent is None or overhead_percent <= 0:
            return Decimal(0)
        return total_cost * (overhead_percent / Decimal(100))

    elif overhead_type == "production_overhead":
        document = db.query(Document).filter(Document.id == document_id).first()
        if document and document.document_type == "invoice_production":
            extra_info = document.extra_info or {}
            operations_total = Decimal(str(extra_info.get("production_operations_total", 0) or 0))
            return operations_total
        return Decimal(0)

    return Decimal(0)


def _invoice_profit_line_sale_cost_per_unit(
    db: Session,
    business_id: int,
    product: Product,
    item_line: Any,
    qty: Decimal,
    normalized_basis: str,
    document_date: date,
    warehouse_id: Any,
    document_id_hdr: int,
    fifo_sm: str,
    *,
    missing_purchase_price_policy: str = "zero_cost",
    allow_current_purchase_price_preview: bool = False,
    expected_base_currency_id: int | None = None,
    document_fx_rate: Optional[Decimal] = None,
) -> Decimal:
    """بهای هر واحد در ردیف فاکتور فروش یا خدمت (مسیر عمومی)، بدون منطق خاص بازگشت کالای ورودی."""
    extra_info = extra_info_dict(item_line.extra_info)
    qty_main = inventory_quantity_to_main(qty, product, extra_info, strict=False)

    if normalized_basis == "purchase_price":
        from app.services.invoice_purchase_price_snapshot_service import (
            preview_purchase_price_unit_cost_base,
            purchase_price_unit_cost_base_from_snapshot,
        )

        if allow_current_purchase_price_preview:
            cost = preview_purchase_price_unit_cost_base(
                product,
                item_line,
                missing_policy=missing_purchase_price_policy,
                db=db,
                business_id=business_id,
                as_of=document_date,
            )
        else:
            cost = purchase_price_unit_cost_base_from_snapshot(
                item_line,
                missing_policy=missing_purchase_price_policy,
                allow_legacy_ledger=True,
                expected_base_currency_id=expected_base_currency_id,
            )
        if cost <= 0:
            inventory_cost = _inventory_unit_cost_when_purchase_price_is_zero(
                db,
                business_id,
                product,
                item_line,
                document_date,
                warehouse_id,
                document_id=document_id_hdr,
                fifo_shortage_mode=fifo_sm,
            )
            if inventory_cost > 0:
                return inventory_cost
        return cost

    catalog_kwargs = dict(db=db, business_id=business_id, as_of_date=document_date)
    if normalized_basis == "cost_price":
        if extra_info.get("cost_price") is not None:
            return Decimal(str(extra_info.get("cost_price")))
        return _base_purchase_as_line_unit(product, item_line, **catalog_kwargs)

    if normalized_basis == "actual_cost":
        if extra_info.get("cost_price") is not None:
            return Decimal(str(extra_info.get("cost_price")))
        if extra_info.get("cogs_amount") is not None and qty > 0:
            unit_doc = Decimal(str(extra_info.get("cogs_amount"))) / qty
            rate = document_fx_rate if document_fx_rate is not None and document_fx_rate > 0 else Decimal(1)
            return unit_doc * rate
        return _base_purchase_as_line_unit(product, item_line, **catalog_kwargs)

    if normalized_basis == "average_cost":
        return _main_cost_to_line_unit(
            _calculate_average_purchase_cost(db, business_id, product.id, document_date),
            product,
            item_line,
        )

    if normalized_basis == "fifo":
        return _main_cost_to_line_unit(
            _calculate_fifo_cost(
                db,
                business_id,
                product.id,
                qty_main,
                document_date,
                warehouse_id,
                document_id=document_id_hdr,
                invoice_item_line_id=int(item_line.id),
                fifo_shortage_mode=fifo_sm,
            ),
            product,
            item_line,
        )

    if normalized_basis == "fifo_jbfn":
        return _main_cost_to_line_unit(
            _calculate_fifo_jbfn_cost(
                db,
                business_id,
                product.id,
                qty_main,
                document_date,
                warehouse_id,
                document_id=document_id_hdr,
                invoice_item_line_id=int(item_line.id),
                fifo_shortage_mode=fifo_sm,
            ),
            product,
            item_line,
        )

    if normalized_basis == "lifo":
        return _main_cost_to_line_unit(
            _calculate_lifo_cost(
                db,
                business_id,
                product.id,
                qty_main,
                document_date,
                warehouse_id,
                document_id=document_id_hdr,
                invoice_item_line_id=int(item_line.id),
                fifo_shortage_mode=fifo_sm,
            ),
            product,
            item_line,
        )

    if normalized_basis == "moving_weighted_average":
        return _main_cost_to_line_unit(
            _calculate_moving_weighted_average_cost(
                db,
                business_id,
                product.id,
                qty_main,
                document_date,
                warehouse_id,
                document_id=document_id_hdr,
                invoice_item_line_id=int(item_line.id),
                fifo_shortage_mode=fifo_sm,
            ),
            product,
            item_line,
        )

    if normalized_basis == "weighted_average":
        return _main_cost_to_line_unit(
            _calculate_weighted_average_cost(db, business_id, product.id, document_date),
            product,
            item_line,
        )

    if normalized_basis == "standard_cost":
        if extra_info.get("standard_cost") is not None:
            return Decimal(str(extra_info.get("standard_cost")))
        return _base_purchase_as_line_unit(product, item_line, **catalog_kwargs)

    return _base_purchase_as_line_unit(product, item_line, **catalog_kwargs)


def _invoice_line_net_before_global_discount(item_line: Any) -> Decimal:
    extra_info = item_line.extra_info or {}
    qty = Decimal(str(item_line.quantity or 0))
    unit_price = Decimal(str(extra_info.get("unit_price", 0) or 0))
    line_discount = Decimal(str(extra_info.get("line_discount", 0) or 0))
    return qty * unit_price - line_discount


def _document_global_discount_amount_for_profit(document: Document, item_lines: List[Any]) -> Decimal:
    """مبلغ تخفیف کلی؛ اولویت با global_discount.amount، وگرنه totals.discount − جمع تخفیف ردیفی."""
    extra = document.extra_info or {}
    gd = extra.get("global_discount")
    if isinstance(gd, dict) and gd.get("amount") is not None:
        try:
            v = Decimal(str(gd.get("amount")))
            if v > 0:
                return v
        except Exception:
            pass
    totals = dict(extra.get("totals") or {})
    try:
        tot_disc = Decimal(str(totals.get("discount", 0) or 0))
    except Exception:
        tot_disc = Decimal(0)
    sum_line_disc = Decimal(0)
    for ln in item_lines:
        try:
            sum_line_disc += Decimal(str((ln.extra_info or {}).get("line_discount", 0) or 0))
        except Exception:
            pass
    cand = tot_disc - sum_line_disc
    return cand if cand > 0 else Decimal(0)


def _document_adjustments_net_for_profit(document: Document) -> Decimal:
    extras = document.extra_info or {}
    rows = extras.get("invoice_adjustments")
    if isinstance(rows, list):
        total = Decimal(0)
        for row in rows:
            if not isinstance(row, dict) or row.get("exclude_from_profit"):
                continue
            try:
                amount = Decimal(str(row.get("amount", 0) or 0))
            except Exception:
                continue
            if amount <= 0:
                continue
            kind = str(row.get("kind") or "addition").strip().lower()
            total += amount if kind == "addition" else -amount
        return total
    totals = dict(extras.get("totals") or {})
    try:
        return Decimal(str(totals.get("adjustments_net", 0) or 0))
    except Exception:
        return Decimal(0)


def _allocate_global_discount_to_lines(
    item_lines: List[Any],
    global_discount_amount: Decimal,
    *,
    is_sales_return: bool,
) -> Dict[int, Decimal]:
    """شناسهٔ خط فاکتور → سهم تخفیف کلی از آن خط (متناسب با زیرجمع قبل از تخفیف کلی)."""
    out: Dict[int, Decimal] = {}
    if global_discount_amount <= 0 or not item_lines:
        return out

    nets = [_invoice_line_net_before_global_discount(ln) for ln in item_lines]
    if is_sales_return:
        weights = [max(Decimal(0), abs(n)) for n in nets]
    else:
        weights = [max(Decimal(0), n) for n in nets]
    wsum = sum(weights)
    n_lines = len(item_lines)

    def _emit_equal() -> Dict[int, Decimal]:
        if n_lines <= 0:
            return {}
        per_mid = (global_discount_amount / Decimal(n_lines)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        acc = Decimal(0)
        eqmap: Dict[int, Decimal] = {}
        for i, ln in enumerate(item_lines):
            lid = int(ln.id)
            if i == n_lines - 1:
                eqmap[lid] = global_discount_amount - acc
            else:
                eqmap[lid] = per_mid
                acc += per_mid
        return eqmap

    if wsum <= 0:
        return _emit_equal()

    allocated = Decimal(0)
    for i, ln in enumerate(item_lines):
        lid = int(ln.id)
        if i == n_lines - 1:
            out[lid] = global_discount_amount - allocated
        else:
            share = (global_discount_amount * (weights[i] / wsum)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            out[lid] = share
            allocated += share
    return out


def _calculate_invoice_profit(
    db: Session,
    business_id: int,
    document_id: int,
    calculation_method: str = "automatic",
    calculation_basis: str = "purchase_price",
    include_overhead: bool = False,
    overhead_type: str = "none",
    overhead_percent: Optional[Decimal] = None,
    calculation_type: str = "gross",
    *,
    fifo_shortage_mode: Optional[str] = None,
) -> Dict[str, Any]:
    """
    محاسبه سود فاکتور با پشتیبانی از روش‌های مختلف و هزینه‌های سربار
    """
    normalized_method = _normalize_invoice_profit_method(calculation_method)
    normalized_basis = _normalize_invoice_profit_basis(calculation_basis)
    normalized_type = _normalize_invoice_profit_type(calculation_type)
    normalized_overhead_type = _normalize_invoice_profit_overhead_type(overhead_type)
    fifo_sm = _normalize_invoice_profit_fifo_shortage_mode(fifo_shortage_mode)
    # اگر محاسبه سود غیرفعال است
    if normalized_method == "disabled":
        return _empty_profit_response()
    
    # دریافت فاکتور
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document or not document.document_type.startswith("invoice"):
        return _empty_profit_response()
    
    # فقط برای فاکتورهای فروش و تولید محاسبه می‌شود
    if document.document_type not in ["invoice_sales", "invoice_sales_return", "invoice_production"]:
        return _empty_profit_response()

    business = db.get(Business, int(business_id))
    if not business or business.default_currency_id is None:
        raise ApiError("BASE_CURRENCY_REQUIRED", "BASE_CURRENCY_REQUIRED",
            http_status=409,
        )
    from app.services.document_line_fx_service import resolve_document_fx_rate

    profit_fx_rate, _profit_fx_source = resolve_document_fx_rate(
        db,
        document,
        business=business,
        allow_infer=True,
        fallback_one_on_missing=False,
    )
    if profit_fx_rate is None or profit_fx_rate <= 0:
        raise ApiError("INVOICE_FX_RATE_REQUIRED_FOR_PROFIT", "INVOICE_FX_RATE_REQUIRED_FOR_PROFIT",
            http_status=409,
        )
    missing_purchase_price_policy = getattr(
        business, "invoice_profit_missing_purchase_price_policy", "zero_cost"
    )
    
    total_gross_profit = Decimal(0)
    total_net_profit = Decimal(0)
    total_sales = Decimal(0)
    total_cost = Decimal(0)
    line_profits = []
    adjustments_net_total = Decimal(0)
    total_overhead = Decimal(0)

    # برای فاکتور تولید
    if document.document_type == "invoice_production":
        lines = db.query(InvoiceItemLine).filter(InvoiceItemLine.document_id == document_id).all()
        out_lines = [ln for ln in lines if (ln.extra_info or {}).get("movement") == "out"]
        in_lines = [ln for ln in lines if (ln.extra_info or {}).get("movement") == "in"]

        total_materials_cost = Decimal(0)
        for line in out_lines:
            if not line.product_id:
                continue
            product = db.query(Product).filter(Product.id == line.product_id).first()
            if not product:
                continue

            qty = Decimal(str(line.quantity or 0))
            line_extra = line.extra_info or {}
            line_warehouse_id = line_extra.get("warehouse_id")
            cost_per_unit = _get_cost_per_unit_by_basis(
                db, business_id, product, line, normalized_basis,
                document.document_date, line_warehouse_id,
                fifo_shortage_mode=fifo_sm,
                document_fx_rate=profit_fx_rate,
            )
            total_materials_cost += qty * cost_per_unit

        extra_info = document.extra_info or {}
        operations_total = Decimal(str(extra_info.get("production_operations_total", 0) or 0)) * profit_fx_rate

        total_production_cost = total_materials_cost + operations_total

        out_specs: List[Dict[str, Any]] = []
        for line in in_lines:
            qty = Decimal(str(line.quantity or 0))
            line_extra = line.extra_info or {}
            unit_price = Decimal(str(line_extra.get("unit_price", 0) or 0))
            product = None
            if line.product_id:
                product = db.query(Product).filter(Product.id == line.product_id).first()
            if unit_price <= 0:
                production_cost = _positive_decimal(line_extra.get("cost_price"))
                if production_cost is not None:
                    unit_price = production_cost
                elif product is not None:
                    # base_sales_price در ارز پایه است؛ unit_price پاسخ باید در ارز سند بماند.
                    unit_price = Decimal(str(product.base_sales_price or 0)) / profit_fx_rate
            sales_amt_document = qty * unit_price
            sales_amt = sales_amt_document * profit_fx_rate
            pname = (product.name if product else None) or (line.description or "").strip() or "—"
            pcode = product.code if product else None
            pid_i = int(product.id) if product else (int(line.product_id) if line.product_id else None)
            qty_main = _invoice_line_qty_main(product, line) if product is not None else qty
            out_specs.append({
                "line": line,
                "qty": qty,
                "qty_main": qty_main,
                "unit_price": unit_price,
                "unit_price_base": unit_price * profit_fx_rate,
                "sales_amount_document": sales_amt_document,
                "sales_amount": sales_amt,
                "product_code": pcode,
                "product_name": pname,
                "product_id": pid_i,
            })

        weight_sum = sum(s["sales_amount"] for s in out_specs)
        qty_main_sum = sum((s.get("qty_main") or Decimal(0)) for s in out_specs)
        n_out = len(out_specs)

        for spec in out_specs:
            line = spec["line"]
            qty = spec["qty"]
            unit_price = spec["unit_price"]
            sales_amount = spec["sales_amount"]
            if weight_sum > 0:
                line_cost = total_production_cost * (sales_amount / weight_sum)
            elif qty_main_sum > 0:
                line_cost = total_production_cost * (spec["qty_main"] / qty_main_sum)
            elif n_out > 0:
                line_cost = total_production_cost / Decimal(n_out)
            else:
                line_cost = Decimal(0)

            line_gross_profit = sales_amount - line_cost
            line_gross_profit_percent = (
                (line_gross_profit / sales_amount * Decimal(100)) if sales_amount > 0 else Decimal(0)
            )

            total_gross_profit += line_gross_profit
            total_sales += sales_amount

            line_profits.append({
                "line_id": line.id,
                "product_id": spec["product_id"],
                "product_code": spec["product_code"],
                "product_name": spec["product_name"],
                "quantity": float(qty),
                "unit_price": float(unit_price),
                "unit_price_base": float(spec["unit_price_base"]),
                "sales_amount_document": float(spec["sales_amount_document"]),
                "cost_per_unit": float(line_cost / qty) if qty > 0 else 0,
                "sales_amount": float(sales_amount),
                "total_cost": float(line_cost),
                "gross_profit": float(line_gross_profit),
                "gross_profit_percent": float(line_gross_profit_percent),
                "net_profit": float(line_gross_profit),
                "net_profit_percent": float(line_gross_profit_percent),
                "overhead": 0.0,
            })

        if include_overhead and normalized_overhead_type != "production_overhead":
            total_overhead = _calculate_overhead_cost(
                db, business_id, document.id, total_production_cost,
                normalized_overhead_type, overhead_percent
            )

        total_net_profit = total_gross_profit - total_overhead

    # برای فاکتورهای فروش
    elif document.document_type in ["invoice_sales", "invoice_sales_return"]:
        is_sales_return = document.document_type == INVOICE_SALES_RETURN
        item_lines = (
            db.query(InvoiceItemLine)
            .filter(InvoiceItemLine.document_id == document_id)
            .order_by(InvoiceItemLine.id.asc())
            .all()
        )

        mv_cache: Dict[str, List[Dict[str, Any]]] = {}

        def _mv_list_pid_wh(pid_v: int, wh_key: Optional[int]) -> List[Dict[str, Any]]:
            cache_k = f"{int(pid_v)}:{'' if wh_key is None else int(wh_key)}"
            if cache_k not in mv_cache:
                mv_cache[cache_k] = _iter_profit_movements_from_invoice_lines(
                    db,
                    business_id,
                    int(pid_v),
                    document.document_date,
                    warehouse_id=wh_key,
                    include_untracked=(normalized_basis == "purchase_price"),
                    normalize_quantity_to_main=(normalized_basis == "purchase_price"),
                )
            return mv_cache[cache_k]

        gd_amt = _document_global_discount_amount_for_profit(document, item_lines)
        gd_alloc = _allocate_global_discount_to_lines(item_lines, gd_amt, is_sales_return=is_sales_return)
        adjustments_net_total = _document_adjustments_net_for_profit(document) * profit_fx_rate

        profit_rows: List[Dict[str, Any]] = []

        from app.services.invoice_inventory_policy import (
            invoice_line_posts_to_inventory,
            _is_service_item_type,
        )

        for item_line in item_lines:
            extra_info = item_line.extra_info or {}
            qty = Decimal(str(item_line.quantity or 0))
            unit_price = Decimal(str(extra_info.get("unit_price", 0) or 0))
            line_discount = Decimal(str(extra_info.get("line_discount", 0) or 0))
            warehouse_id = extra_info.get("warehouse_id")
            inv_tracked_ok = extra_info.get("inventory_tracked", True)

            try:
                wh_iter = int(warehouse_id) if warehouse_id is not None else None
            except Exception:
                wh_iter = None

            raw_net_sales = (qty * unit_price) - line_discount
            alloc_g = gd_alloc.get(int(item_line.id), Decimal(0))
            raw_after_global = raw_net_sales - alloc_g

            if is_sales_return:
                if raw_after_global > 0:
                    sales_amount_document = -raw_after_global
                else:
                    sales_amount_document = raw_after_global
            else:
                sales_amount_document = raw_after_global
            sales_amount = sales_amount_document * profit_fx_rate

            product = None
            if item_line.product_id:
                product = db.query(Product).filter(Product.id == item_line.product_id).first()

            mv_hint, _inv_pair = _movement_from_type(document.document_type)
            ex_mv = extra_info.get("movement")
            ex_mv_norm: Optional[str] = None
            if isinstance(ex_mv, str):
                el = ex_mv.strip().lower()
                if el in ("in", "out"):
                    ex_mv_norm = el
            effective_move = ex_mv_norm if ex_mv_norm in ("in", "out") else mv_hint

            cost_per_unit = Decimal(0)
            total_line_cost = Decimal(0)
            line_gross_profit = Decimal(0)

            if product:
                posts_inventory = invoice_line_posts_to_inventory(extra_info, product)
                inbound_return_goods = (
                    bool(is_sales_return)
                    and (effective_move == "in")
                    and posts_inventory
                    and (inv_tracked_ok is not False or normalized_basis == "purchase_price")
                )

                if not posts_inventory:
                    is_service = _is_service_item_type(extra_info.get("item_type")) or (
                        _is_service_item_type(getattr(product, "item_type", None))
                    )
                    # کالای بدون کنترل موجودی به انبار نمی‌رود، ولی مبنای «قیمت خرید»
                    # باید همان قیمت خرید کارت کالا را بخواند؛ وگرنه سود = کل فروش می‌شود.
                    if normalized_basis == "purchase_price" and not is_service:
                        cost_per_unit = _invoice_profit_line_sale_cost_per_unit(
                            db,
                            business_id,
                            product,
                            item_line,
                            qty,
                            normalized_basis,
                            document.document_date,
                            warehouse_id,
                            int(document.id),
                            fifo_sm,
                            missing_purchase_price_policy=missing_purchase_price_policy,
                            allow_current_purchase_price_preview=(
                                bool(document.is_proforma)
                                or getattr(item_line, "purchase_price_snapshot_unit_cost_base", None) is None
                            ),
                            expected_base_currency_id=int(business.default_currency_id),
                            document_fx_rate=profit_fx_rate,
                        )
                        total_line_cost = qty * cost_per_unit
                        if is_sales_return:
                            line_gross_profit = sales_amount + total_line_cost
                        else:
                            line_gross_profit = sales_amount - total_line_cost
                    else:
                        cost_per_unit = Decimal(0)
                        total_line_cost = Decimal(0)
                        line_gross_profit = sales_amount
                elif inbound_return_goods:
                    cp_raw = extra_info.get("cost_price")
                    if cp_raw is not None and normalized_basis != "purchase_price":
                        cost_per_unit = Decimal(str(cp_raw))
                    else:
                        mvl = _mv_list_pid_wh(product.id, wh_iter)
                        idx_ln = _find_profit_movement_index_for_line(mvl, int(item_line.id))
                        if idx_ln is not None:
                            from app.services.woo_return_source_service import return_quantity_main

                            posted_return_qty = return_quantity_main(document, item_line.id)
                            restoration_qty_for_match = posted_return_qty or quantity_line_to_main(
                                qty,
                                product,
                                extra_info.get("unit"),
                                strict=False,
                            )
                            cost_per_unit = _restoration_unit_cost_sales_return_match_prior_sales(
                                db,
                                business_id,
                                int(product.id),
                                wh_iter,
                                normalized_basis=normalized_basis,
                                fifo_sm=fifo_sm,
                                restoration_qty=restoration_qty_for_match,
                                movements=mvl,
                                return_mv_idx=int(idx_ln),
                                return_document_as_of_date=document.document_date,
                                prior_adjust_end_idx_exclusive=int(idx_ln),
                                fallback_line=item_line,
                                missing_purchase_price_policy=missing_purchase_price_policy,
                            )
                            if posted_return_qty is not None:
                                cost_per_unit = cost_per_unit * posted_return_qty / qty
                            else:
                                cost_per_unit = price_main_to_line(
                                    cost_per_unit, product, extra_info.get("unit"), strict=False,
                                )
                        else:
                            if normalized_basis == "purchase_price":
                                from app.services.invoice_purchase_price_snapshot_service import (
                                    resolve_missing_purchase_price_unit_cost,
                                )

                                cost_per_unit = resolve_missing_purchase_price_unit_cost(
                                    item_line,
                                    missing_purchase_price_policy,
                                )
                            else:
                                cost_per_unit = _main_cost_to_line_unit(
                                    _calculate_average_purchase_cost(
                                        db, business_id, product.id, document.document_date
                                    ),
                                    product,
                                    item_line,
                                )
                    total_line_cost = qty * cost_per_unit
                    line_gross_profit = sales_amount + total_line_cost
                else:
                    cost_per_unit = _invoice_profit_line_sale_cost_per_unit(
                        db,
                        business_id,
                        product,
                        item_line,
                        qty,
                        normalized_basis,
                        document.document_date,
                        warehouse_id,
                        int(document.id),
                        fifo_sm,
                        missing_purchase_price_policy=missing_purchase_price_policy,
                        allow_current_purchase_price_preview=bool(document.is_proforma),
                        expected_base_currency_id=int(business.default_currency_id),
                        document_fx_rate=profit_fx_rate,
                    )
                    total_line_cost = qty * cost_per_unit
                    line_gross_profit = sales_amount - total_line_cost
            else:
                line_gross_profit = sales_amount

            denom_row = (
                abs(sales_amount)
                if sales_amount != Decimal(0)
                else (abs(total_line_cost) if total_line_cost != Decimal(0) else Decimal(0))
            )
            line_gross_profit_percent = (
                (line_gross_profit / denom_row * Decimal(100)) if denom_row != Decimal(0) else Decimal(0)
            )

            pname = (product.name if product else None) or (item_line.description or "").strip() or "—"
            pcode = product.code if product else None
            pid_disp = int(product.id) if product else (int(item_line.product_id) if item_line.product_id else None)

            profit_rows.append({
                "line_id": item_line.id,
                "product_id": pid_disp,
                "product_code": pcode,
                "product_name": pname,
                "quantity": float(qty),
                "unit_price": float(unit_price),
                "unit_price_base": float(unit_price * profit_fx_rate),
                "sales_amount_document": float(sales_amount_document),
                "cost_per_unit": float(cost_per_unit),
                "sales_amount": sales_amount,
                "total_line_cost": total_line_cost,
                "line_gross_profit": line_gross_profit,
                "line_gross_profit_percent": line_gross_profit_percent,
                "denom_row": denom_row,
            })

        total_gross_from_lines = sum(pr["line_gross_profit"] for pr in profit_rows)
        total_gross_profit = total_gross_from_lines + adjustments_net_total
        total_sales = sum(pr["sales_amount"] for pr in profit_rows)
        total_cost = sum(pr["total_line_cost"] for pr in profit_rows)

        total_overhead = Decimal(0)
        if include_overhead:
            total_overhead = _calculate_overhead_cost(
                db, business_id, document_id, total_cost,
                normalized_overhead_type, overhead_percent
            )

        n_rows = len(profit_rows)
        for pr in profit_rows:
            tlc = pr["total_line_cost"]
            if include_overhead and total_overhead > 0:
                if total_cost > 0:
                    line_overhead = total_overhead * (tlc / total_cost)
                elif n_rows > 0:
                    line_overhead = total_overhead / Decimal(n_rows)
                else:
                    line_overhead = Decimal(0)
            else:
                line_overhead = Decimal(0)

            lg = pr["line_gross_profit"]
            line_net_profit = lg - line_overhead
            denom_row = pr["denom_row"]
            line_net_profit_percent = (
                (line_net_profit / denom_row * Decimal(100)) if denom_row != Decimal(0) else Decimal(0)
            )

            line_profits.append({
                "line_id": pr["line_id"],
                "product_id": pr["product_id"],
                "product_code": pr["product_code"],
                "product_name": pr["product_name"],
                "quantity": pr["quantity"],
                "unit_price": pr["unit_price"],
                "unit_price_base": pr["unit_price_base"],
                "sales_amount_document": pr["sales_amount_document"],
                "cost_per_unit": pr["cost_per_unit"],
                "sales_amount": float(pr["sales_amount"]),
                "total_cost": float(tlc),
                "gross_profit": float(lg),
                "net_profit": float(line_net_profit),
                "gross_profit_percent": float(pr["line_gross_profit_percent"]),
                "net_profit_percent": float(line_net_profit_percent),
                "overhead": float(line_overhead),
            })

        total_net_profit = total_gross_profit - total_overhead

    if document.document_type == INVOICE_PRODUCTION:
        total_cost = sum(
            Decimal(str(lp.get("total_cost", 0) or 0)) for lp in line_profits
        )

    # محاسبه درصد سود
    revenue_basis = total_sales + adjustments_net_total
    denom_total = abs(revenue_basis) if revenue_basis != Decimal(0) else Decimal(0)
    gross_profit_percent = (
        (total_gross_profit / denom_total * Decimal(100)) if denom_total != Decimal(0) else Decimal(0)
    )
    net_profit_percent = (
        (total_net_profit / denom_total * Decimal(100)) if denom_total != Decimal(0) else Decimal(0)
    )
    
    # ساخت response
    result = {
        "total_overhead": float(total_overhead),
        "total_cost": float(total_cost),
        "total_sales": float(total_sales),
        "line_profits": line_profits,
        "profit_currency_id": int(business.default_currency_id),
        "document_currency_id": int(document.currency_id) if document.currency_id else None,
        "document_to_base_rate": float(profit_fx_rate),
    }
    
    if normalized_type in ["gross", "both"]:
        result["gross_profit"] = float(total_gross_profit)
        result["gross_profit_percent"] = float(gross_profit_percent)
    
    if normalized_type in ["net", "both"]:
        result["net_profit"] = float(total_net_profit)
        result["net_profit_percent"] = float(net_profit_percent)
    
    # برای سازگاری با کد قدیم
    if normalized_type == "gross":
        result["total_profit"] = result["gross_profit"]
        result["total_profit_percent"] = result["gross_profit_percent"]
    elif normalized_type == "net":
        result["total_profit"] = result["net_profit"]
        result["total_profit_percent"] = result["net_profit_percent"]
    
    return result


def _woo_invoice_create_operation(
    db: Session, business_id: int, data: Dict[str, Any]
) -> tuple[dict[str, str] | None, dict[str, Any] | None]:
    if "woo_create_key" not in data:
        return None, None
    key = data["woo_create_key"]
    extra = data.get("extra_info") or {}
    if not isinstance(extra, dict):
        extra = {}
    order_id = extra.get("wc_order_id")
    if (
        not isinstance(key, str)
        or not re.fullmatch(r"[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}", key)
        or data.get("invoice_type") != "invoice_sales"
        or extra.get("source") != "woocommerce"
        or type(order_id) is not int
        or order_id < 1
        or extra.get("quick_sale")
    ):
        raise ApiError("INVALID_WOO_CREATE_KEY", "INVALID_WOO_CREATE_KEY", http_status=422
        )
    fingerprint = hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()
    operation = {"key": key, "fingerprint": fingerprint}
    acquire_transaction_lock(db, f"woo_invoice_create:{business_id}:{key}")
    matches = db.query(Document).filter(
        Document.business_id == business_id,
        Document.developer_settings["woo_invoice_create"]["key"].as_string() == key,
    ).limit(2).all()
    if not matches:
        return operation, None
    if len(matches) != 1 or matches[0].developer_settings["woo_invoice_create"] != operation:
        raise ApiError("WOO_CREATE_KEY_REUSED", "WOO_CREATE_KEY_REUSED", http_status=409
        )
    invoice = matches[0]
    return operation, {
        "id": invoice.id,
        "code": invoice.code,
        "document_type": invoice.document_type,
        "woo_create_replayed": True,
    }



def create_invoice(
    db: Session,
    business_id: int,
    user_id: int,
    data: Dict[str, Any],
    user_can_select_fx_rate: bool = False,
    user_can_change_invoice_unit_price: bool = True,
    user_can_confirm_expired_sale: bool = False,
    *,
    commit: bool = True,
    skip_post_commit_hooks: bool = False,
    lightweight_response: bool = False,
) -> Dict[str, Any]:
    logger.info("=== شروع ایجاد فاکتور ===")

    invoice_type = str(data.get("invoice_type", "")).strip()
    if invoice_type not in SUPPORTED_INVOICE_TYPES:
        raise ApiError("INVALID_INVOICE_TYPE", "INVALID_INVOICE_TYPE", http_status=400)

    woo_operation, replay = _woo_invoice_create_operation(db, business_id, data)
    if replay is not None:
        if commit:
            db.rollback()  # Release the transaction lock before the next bulk item.
        return replay

    document_date = _parse_iso_date(data.get("document_date", datetime.now()))
    currency_id = data.get("currency_id")
    if not currency_id:
        raise ApiError("CURRENCY_REQUIRED", "CURRENCY_REQUIRED", http_status=400)
    currency = db.query(Currency).filter(Currency.id == int(currency_id)).first()
    if not currency:
        raise ApiError("CURRENCY_NOT_FOUND", "CURRENCY_NOT_FOUND", http_status=404)

    fiscal_year = _get_current_fiscal_year(db, business_id)
    _apply_business_defaults_invoice_warehouse(db, business_id, data)

    lines_input: List[Dict[str, Any]] = list(data.get("lines") or [])
    if not isinstance(lines_input, list) or len(lines_input) == 0:
        raise ApiError("LINES_REQUIRED", "LINES_REQUIRED", http_status=400)
    from app.services.woo_return_source_service import STOCK_KEY, prepare_woo_return_stock

    woo_return_stock = prepare_woo_return_stock(db, business_id, data, lines_input, invoice_type)
    validate_invoice_line_totals(
        data, lines_input, currency, db=db, business_id=business_id, invoice_type=invoice_type,
        prepare_discount_lines=(
            _canonicalize_quick_sale_line_amounts
            if extra_info_dict(data.get("extra_info")).get("quick_sale") is True else None
        ),
    )
    _apply_expired_sale_confirm_permission(
        invoice_type,
        lines_input,
        user_can_confirm_expired_sale=user_can_confirm_expired_sale,
    )

    # اعتبارسنجی ویژه برای فاکتور تولید
    if invoice_type == INVOICE_PRODUCTION:
        raw_header_extra_check = data.get("extra_info")
        header_extra_check = dict(raw_header_extra_check) if isinstance(raw_header_extra_check, dict) else {}
        # اگر سفارش تولید لینک شده و هزینه عملیات خالی باشد، استاندارد باقیماندهٔ سفارش را پیشنهاد بده.
        order_id_hint = header_extra_check.get("production_order_id")
        ops_hint = _parse_production_operations_total(header_extra_check.get("production_operations_total"))
        if order_id_hint is not None and (ops_hint is None or ops_hint <= 0):
            try:
                order_id_hint = int(order_id_hint)
            except (TypeError, ValueError):
                order_id_hint = None  # The production-order validator returns the precise API error below.
        if order_id_hint is not None and (ops_hint is None or ops_hint <= 0):
            from adapters.db.models.production_order import ProductionOrder
            from app.services.production_order_service import suggested_operations_total_for_order

            linked_order = db.query(ProductionOrder).filter(
                ProductionOrder.id == order_id_hint,
                ProductionOrder.business_id == int(business_id),
            ).first()
            if linked_order:
                primary_output_qty = sum(
                    (Decimal(str(line.get("quantity", 0) or 0)) for line in lines_input
                     if (line.get("extra_info") or {}).get("movement") == "in"
                     and int(line.get("product_id") or 0) == int(linked_order.product_id)),
                    Decimal("0"),
                )
                suggested = suggested_operations_total_for_order(
                    db, business_id, order_id_hint, primary_output_qty
                )
                header_extra_check["production_operations_total"] = float(suggested)
                data["extra_info"] = header_extra_check
        _validate_production_invoice_lines(db, business_id, lines_input, header_extra_check)
        _attach_production_order_to_invoice_lines(lines_input, header_extra_check)
        _attach_production_order_lots_to_invoice_lines(db, business_id, lines_input, header_extra_check)

    _stamp_movement_on_invoice_lines(invoice_type, lines_input)

    # Basic person requirement for AR/AP invoices
    person_id = _person_id_from_header(data)
    if invoice_type in {INVOICE_SALES, INVOICE_SALES_RETURN, INVOICE_PURCHASE, INVOICE_PURCHASE_RETURN} and not person_id:
        raise ApiError("PERSON_REQUIRED", "PERSON_REQUIRED", http_status=400)

    # جمع‌ها: تخفیف کلی (در صورت وجود) سپس totals از extra_info یا خطوط
    raw_extra = data.get("extra_info")
    header_extra: Dict[str, Any] = dict(raw_extra) if isinstance(raw_extra, dict) else {}
    if invoice_type == INVOICE_PRODUCTION and header_extra.get("production_order_id") is not None:
        header_extra["production_order_id"] = int(header_extra["production_order_id"])
    if person_id and header_extra.get("person_id") is None:
        header_extra["person_id"] = int(person_id)
    dd_top = data.get("due_date")
    if dd_top is not None and str(dd_top).strip():
        try:
            ds = str(dd_top).replace("Z", "+00:00")
            if "T" in ds:
                ds = ds.split("T")[0]
            header_extra["due_date"] = _parse_iso_date(ds).isoformat()
        except Exception:
            pass
    data["extra_info"] = header_extra
    if header_extra.get("quick_sale") is True:
        _canonicalize_quick_sale_line_amounts(lines_input)
    global_discount_applied = False
    try:
        from app.services.invoice_global_discount_service import apply_global_discount_to_invoice_payload

        global_discount_applied = apply_global_discount_to_invoice_payload(
            db, business_id, invoice_type, lines_input, data
        )
    except ApiError:
        raise
    except Exception:
        logger.exception("invoice_global_discount_failed")
        raise ApiError("GLOBAL_DISCOUNT_ERROR", "GLOBAL_DISCOUNT_ERROR",
            http_status=400,
        )
    header_extra = dict(data.get("extra_info") or {})
    # جمع کلاینت مرجع ثبت حسابداری نیست. سرویس تخفیف کلی، در صورت وجود،
    # totals را از ردیف‌ها ساخته است؛ در سایر حالت‌ها نیز مستقیماً از ردیف‌ها
    # محاسبه می‌کنیم.
    if global_discount_applied:
        totals = dict(header_extra.get("totals") or {})
    else:
        totals = _extract_totals_from_lines(lines_input)
    header_extra["totals"] = totals
    data["extra_info"] = header_extra

    try:
        from app.services.customer_club_service import maybe_apply_loyalty_redemption_to_invoice_payload

        club_discount_applied = maybe_apply_loyalty_redemption_to_invoice_payload(
            db,
            business_id,
            invoice_type,
            bool(data.get("is_proforma", False)),
            int(person_id) if person_id else None,
            totals,
            header_extra,
            data,
            user_id,
            invoice_lines=lines_input,
        )
    except ApiError:
        raise

    try:
        from app.services.invoice_adjustments_service import merge_invoice_adjustments_into_header_extra

        merge_invoice_adjustments_into_header_extra(db, business_id, invoice_type, header_extra)
        data["extra_info"] = header_extra
    except ApiError:
        raise

    header_extra = dict(data.get("extra_info") or {})
    totals = dict(header_extra.get("totals") or {})
    total_with_tax = total_with_tax_from_totals_dict(totals)

    if (
        invoice_type == INVOICE_SALES
        and not bool(data.get("is_proforma", False))
        and person_id
        and header_extra.get("quick_sale") is True
    ):
        header_extra = _normalize_quick_sale_customer_balance_application(
            db,
            business_id=business_id,
            person_id=int(person_id),
            currency_id=int(currency_id),
            document_date=document_date,
            fiscal_year_id=int(fiscal_year.id),
            invoice_total=total_with_tax if club_discount_applied else Decimal(str(totals.get("net", 0) or 0)),
            header_extra=header_extra,
        )
        data["extra_info"] = header_extra

    # Inventory posting is decoupled; no stock validation here
    post_inventory: bool = _is_inventory_posting_enabled(data)
    movement_hint, _ = _movement_from_type(invoice_type)

    # --- اعتبارسنجی اعتبار مشتری (قبل از ایجاد سند) ---
    is_proforma_req = bool(data.get("is_proforma", False))
    if not is_proforma_req and invoice_type == INVOICE_SALES and person_id:
        header_extra = _validate_and_apply_sales_credit_checks(
            db,
            business_id,
            fiscal_year,
            int(person_id),
            totals,
            header_extra,
            data,
            previous_ar_effect=Decimal(0),
        )
        data["extra_info"] = header_extra

    # Resolve inventory tracking per product and annotate lines
    all_product_ids = [int(ln.get("product_id")) for ln in lines_input if ln.get("product_id")]
    track_map: Dict[int, bool] = {}
    item_type_map: Dict[int, Any] = {}
    if all_product_ids:
        for pid, tracked, item_type in db.query(
            Product.id, Product.track_inventory, Product.item_type
        ).filter(
            Product.business_id == business_id,
            Product.id.in_(all_product_ids),
        ).all():
            track_map[int(pid)] = bool(tracked)
            item_type_map[int(pid)] = item_type

    product_tax_map = _build_product_tax_snapshot_map(db, business_id, all_product_ids)

    for ln in lines_input:
        pid = ln.get("product_id")
        if not pid:
            continue
        info = dict(ln.get("extra_info") or {})
        info["inventory_tracked"] = bool(track_map.get(int(pid), False))
        item_type = item_type_map.get(int(pid))
        if item_type is not None:
            info["item_type"] = getattr(item_type, "value", item_type)
        tax_meta = product_tax_map.get(int(pid))
        if tax_meta:
            snapshot = {k: v for k, v in tax_meta.items() if v is not None}
            snapshot["captured_at"] = datetime.utcnow().isoformat()
            info["tax_snapshot"] = snapshot
        ln["extra_info"] = info
    from app.services.fixed_asset_service import prepare_invoice_capital_lines

    validate_invoice_warehouse_ownership(db, business_id, header_extra, lines_input)
    prepare_invoice_capital_lines(db, business_id, invoice_type, lines_input)
    _apply_invoice_missing_line_warehouse_policy(
        db,
        business_id,
        lines_input,
        header_extra,
        is_proforma_req,
        post_inventory,
    )
    # انبار از فاکتور جدا شده است؛ انتخاب انبار در فاکتور اجباری نیست

    # Costing method (only for tracked products)
    costing_method = _get_costing_method(data)
    # COGS دفتر کل در invoice_cogs_gl_service هم‌رسانی می‌شود (پس از ثبت فاکتور یا پست حواله).

    gross = Decimal(str(totals["gross"]))
    discount = Decimal(str(totals["discount"]))
    net = gross - discount
    tax = Decimal(str(totals["tax"]))
    ensure_document_policy_allows_creation(
        db,
        business_id,
        document_type=invoice_type,
        document_date=document_date,
        amount=abs(total_with_tax),
    )

    # Enrich extra_info (نرمال‌سازی person_id و سایر فیلدهای عددی برای ذخیره یکسان در دیتابیس)
    new_extra_info = _normalize_document_extra_info_for_storage(dict(header_extra)) or {}
    new_extra_info["totals"] = {
        "gross": float(Decimal(str(totals["gross"]))),
        "discount": float(Decimal(str(totals["discount"]))),
        "tax": float(Decimal(str(totals["tax"]))),
        "net": float(Decimal(str(totals["net"]))),
        "adjustments_net": float(Decimal(str(totals.get("adjustments_net", 0)))),
        "adjustments_tax": float(Decimal(str(totals.get("adjustments_tax", 0)))),
    }

    if club_discount_applied:
        new_extra_info["totals"][SALES_RECEIVABLE_TOTAL_KEY] = str(total_with_tax)

    from app.services.invoice_fx_revaluation import apply_fx_revaluation_to_invoice_extra

    business_for_fx = db.get(Business, business_id)
    if business_for_fx is not None:
        try:
            new_extra_info = apply_fx_revaluation_to_invoice_extra(
                db,
                business_for_fx,
                document_currency_id=int(currency_id),
                document_date=document_date,
                extra_info=new_extra_info,
                data=data,
                user_can_select_fx_rate=user_can_select_fx_rate,
                registered_at_utc=datetime.now(timezone.utc),
            )
        except ApiError:
            raise
        except Exception:
            logger.exception("invoice_fx_revaluation apply failed (create)")
            raise ApiError("FX_REVALUATION_ERROR", "FX_REVALUATION_ERROR", http_status=400)
        new_extra_info = _normalize_document_extra_info_for_storage(new_extra_info) or new_extra_info

    if invoice_type in (INVOICE_PURCHASE, INVOICE_PURCHASE_RETURN):
        from app.services.purchase_accounting_service import stamp_purchase_accounting_mode_on_extra_info

        new_extra_info = stamp_purchase_accounting_mode_on_extra_info(db, business_id, new_extra_info)

    # Create document با کنترل رقابت در شماره‌گذاری (خودکار) یا ثبت شماره دستی
    from app.services.document_numbering_service import generate_document_code

    document: Optional[Document] = None
    max_code_attempts = 5

    # دریافت project_id (اختیاری)؛ فروش سریع و ووکامرس از تنظیم کانال پر می‌شوند
    project_id = resolve_invoice_project_id(db, business_id, data, header_extra)

    requested_code = str(data.get("code") or "").strip()
    code_reservation_id = str(data.get("code_reservation_id") or "").strip() or None

    if requested_code:
        if not re.match(r"^[A-Za-z0-9_-]+$", requested_code):
            raise ApiError("INVALID_DOCUMENT_CODE", "INVALID_DOCUMENT_CODE",
                http_status=400,
            )
        candidate_manual = Document(
            business_id=business_id,
            fiscal_year_id=fiscal_year.id,
            code=requested_code,
            document_type=invoice_type,
            document_date=document_date,
            currency_id=int(currency_id),
            created_by_user_id=user_id,
            registered_at=utc_now_aware(),
            is_proforma=bool(data.get("is_proforma", False)),
            description=data.get("description"),
            extra_info=new_extra_info,
            project_id=project_id,
        )
        try:
            with db.begin_nested():
                db.add(candidate_manual)
                db.flush()
        except IntegrityError as exc:
            msg = str(getattr(exc.orig, "args", exc))
            if "uq_documents_business_code" in msg or "Duplicate entry" in msg:
                raise ApiError("DUPLICATE_DOCUMENT_CODE", "DUPLICATE_DOCUMENT_CODE",
                    http_status=400,
                )
            raise
        document = candidate_manual

    if not document and code_reservation_id:
        from app.services.document_code_reservation_service import (
            mark_reservation_used,
            validate_reservation_for_invoice_create,
        )

        reserved_document = validate_reservation_for_invoice_create(
            db,
            business_id=business_id,
            user_id=user_id,
            reservation_id=code_reservation_id,
            invoice_type=invoice_type,
            document_date=document_date,
        )
        candidate_reserved = Document(
            business_id=business_id,
            fiscal_year_id=fiscal_year.id,
            code=reserved_document.code,
            document_type=invoice_type,
            document_date=document_date,
            currency_id=int(currency_id),
            created_by_user_id=user_id,
            registered_at=utc_now_aware(),
            is_proforma=bool(data.get("is_proforma", False)),
            description=data.get("description"),
            extra_info=new_extra_info,
            project_id=project_id,
        )
        try:
            with db.begin_nested():
                db.add(candidate_reserved)
                db.flush()
                mark_reservation_used(db, reserved_document)
        except IntegrityError as exc:
            msg = str(getattr(exc.orig, "args", exc))
            if "uq_documents_business_code" in msg or "Duplicate entry" in msg:
                raise ApiError("DUPLICATE_DOCUMENT_CODE", "DUPLICATE_DOCUMENT_CODE",
                    http_status=409,
                )
            raise
        document = candidate_reserved

    if not document:
        for attempt in range(max_code_attempts):
            doc_code = generate_document_code(db, business_id, invoice_type, document_date)
            candidate = Document(
                business_id=business_id,
                fiscal_year_id=fiscal_year.id,
                code=doc_code,
                document_type=invoice_type,
                document_date=document_date,
                currency_id=int(currency_id),
                created_by_user_id=user_id,
                registered_at=utc_now_aware(),
                is_proforma=bool(data.get("is_proforma", False)),
                description=data.get("description"),
                extra_info=new_extra_info,
                project_id=project_id,
            )
            try:
                with db.begin_nested():
                    db.add(candidate)
                    db.flush()
            except IntegrityError as exc:
                # اگر به دلیل تکرار کد شکست خورد، دوباره تلاش کن
                msg = str(getattr(exc.orig, "args", exc))
                if "uq_documents_business_code" in msg or "Duplicate entry" in msg:
                    continue
                raise
            else:
                document = candidate
                break

        if not document:
            raise ApiError("DOCUMENT_CODE_RACE", "DOCUMENT_CODE_RACE",
                http_status=409,
            )

    if woo_operation is not None:
        document.developer_settings = {"woo_invoice_create": woo_operation}

    from app.services.invoice_line_unit_price_guard import validate_invoice_lines_unit_price_policy

    validate_invoice_lines_unit_price_policy(
        db,
        business_id,
        invoice_type,
        int(currency_id),
        lines_input,
        user_can_change_invoice_unit_price,
    )

    # ذخیره اقلام فاکتور در جدول مجزا (invoice_item_lines)
    created_invoice_lines: List[tuple[InvoiceItemLine, Dict[str, Any]]] = []
    for line in lines_input:
        product_id = line.get("product_id")
        qty = Decimal(str(line.get("quantity", 0) or 0))
        if not product_id or qty <= 0:
            raise ApiError("INVALID_LINE", "INVALID_LINE", http_status=400)
        extra_info = dict(line.get("extra_info") or {})
        from app.services.fixed_asset_capital_purchase import is_capital_invoice_line

        if not is_capital_invoice_line(extra_info):
            extra_info.pop("inventory_posted", None)

        extra_info = _ensure_unique_sales_return_instances(
            db,
            business_id,
            int(product_id),
            extra_info,
            int(qty),
            invoice_type,
            source_invoice_id=(extra_info_dict(document.extra_info).get("returned_from_invoice_id")
                               or extra_info_dict(document.extra_info).get("copy_from_invoice_id")),
            document_date=document.document_date,
        )
        extra_info = _normalize_unique_instance_ids(extra_info)
        line["extra_info"] = extra_info

        # اعتبارسنجی selected_instance_ids برای کالاهای یونیک
        selected_instance_ids = extra_info.get("selected_instance_ids")
        if selected_instance_ids:
            _validate_selected_instances(
                db,
                business_id,
                int(product_id),
                selected_instance_ids,
                int(qty),
                invoice_type,
                allow_expired_confirm=bool(
                    extra_info.get("allow_expired_lot_sale") or extra_info.get("manager_confirm_expired")
                ),
                document_date=document.document_date,
            )

        _validate_invoice_line_custom_attributes(db, business_id, line)

        item_line = InvoiceItemLine(
            document_id=document.id,
            product_id=int(product_id),
            quantity=qty,
            description=line.get("description"),
            extra_info=extra_info,
        )
        db.add(item_line)
        created_invoice_lines.append((item_line, line))
    db.flush()
    _persist_invoice_variant_allocations(db, business_id, created_invoice_lines)
    if woo_return_stock:
        document.developer_settings = {
            **(document.developer_settings or {}),
            STOCK_KEY: {str(created_invoice_lines[index][0].id): stock for index, stock in woo_return_stock.items()},
        }

    # Accounting lines for finalized invoices (COGS/Inventory در invoice_cogs_gl_service ثبت می‌شود)
    if not document.is_proforma:
        from app.services.invoice_adjustments_service import add_adjustment_document_lines

        accounts = _resolve_accounts_for_invoice(
            db,
            {**data, "invoice_type": invoice_type, "business_id": business_id, "extra_info": document.extra_info},
        )
        _adj_extra = dict(document.extra_info or {})
        _purchase_mode = (_adj_extra.get("purchase_accounting_mode") or "").strip()

        # COGS/Inventory در invoice_cogs_gl_service ثبت می‌شود

        # Sales
        if invoice_type == INVOICE_SALES:
            if person_id:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["person"].id,
                    person_id=person_id,
                    debit=total_with_tax,
                    credit=Decimal(0),
                    description=data.get("description"),
                    extra_info={"side": "person", "person_id": person_id},
                ))
            _add_sales_revenue_document_lines(
                db,
                document_id=int(document.id),
                accounts=accounts,
                lines_input=lines_input,
                gross=gross,
            )
            # تخفیفات فروش به‌صورت مستقل
            if discount > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["sales_discount"].id,
                    debit=discount,
                    credit=Decimal(0),
                    description="تخفیفات فروش",
                ))
            if tax > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["vat_out"].id,
                    debit=Decimal(0),
                    credit=tax,
                    description="مالیات بر ارزش افزوده خروجی",
                ))
            add_adjustment_document_lines(
                db,
                business_id=business_id,
                document_id=int(document.id),
                invoice_type=invoice_type,
                accounts=accounts,
                header_extra=_adj_extra,
            )
            # --- فروش اقساطی (ثبت سود تحقق‌نیافته و افزایش AR) ---
            plan_dict, total_interest = _compute_installment_plan(total_with_tax, header_extra, document_date)
            if plan_dict:
                # در همه حالات طرح روی سند ذخیره می‌شود
                extra = document.extra_info or {}
                extra["installment_plan"] = plan_dict
                document.extra_info = _normalize_document_extra_info_for_storage(extra)
                # اگر سود اقساط مثبت باشد، ثبت‌های حسابداری سود اعمال می‌شود
                if total_interest > 0:
                    # افزایش بدهکار دریافتنی به میزان سود کل اقساط
                    if person_id:
                        db.add(DocumentLine(
                            document_id=document.id,
                            account_id=accounts["person"].id,
                            person_id=person_id,
                            debit=total_interest,
                            credit=Decimal(0),
                            description="سود کل اقساط افزوده به دریافتنی",
                            extra_info={"installment": True, "side": "person", "person_id": person_id},
                        ))
                    # بستانکار سود تحقق‌نیافته
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["unearned_installment_profit"].id,
                        debit=Decimal(0),
                        credit=total_interest,
                        description="سود تحقق‌نیافته فروش اقساطی",
                        extra_info={"installment": True},
                    ))


        # Sales Return
        elif invoice_type == INVOICE_SALES_RETURN:
            if person_id:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["person"].id,
                    person_id=person_id,
                    debit=Decimal(0),
                    credit=total_with_tax,
                    description=data.get("description"),
                    extra_info={"side": "person", "person_id": person_id},
                ))
            _add_sales_return_revenue_document_lines(
                db,
                document_id=int(document.id),
                accounts=accounts,
                lines_input=lines_input,
                gross=gross,
            )
            # برگشت تخفیفات فروش
            if discount > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["sales_discount"].id,
                    debit=Decimal(0),
                    credit=discount,
                    description="برگشت تخفیفات فروش",
                ))
            if tax > 0:
                # تعدیل VAT خروجی فاکتور فروش
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["vat_out"].id,
                    debit=tax,
                    credit=Decimal(0),
                    description="تعدیل VAT برگشت از فروش",
                ))
            # ورود موجودی/تعدیل COGS در پست حواله انجام می‌شود

        # Purchase
        elif invoice_type == INVOICE_PURCHASE:
            _apply_purchase_invoice_accounting(
                db,
                business_id=business_id,
                document_id=int(document.id),
                purchase_mode=_purchase_mode,
                accounts=accounts,
                lines_input=lines_input,
                person_id=person_id,
                tax=tax,
                total_with_tax=total_with_tax,
                description=data.get("description"),
                invoice_type=invoice_type,
                header_extra=_adj_extra,
            )

        # Purchase Return
        elif invoice_type == INVOICE_PURCHASE_RETURN:
            _apply_purchase_return_inventory_credits(
                db,
                document_id=int(document.id),
                purchase_mode=_purchase_mode,
                accounts=accounts,
                lines_input=lines_input,
            )
            # برگشت تخفیفات خرید
            if discount > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["purchase_discount"].id,
                    debit=discount,
                    credit=Decimal(0),
                    description="برگشت تخفیفات خرید",
                ))
            # تعدیل VAT ورودی
            if tax > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["vat_in"].id,
                    debit=Decimal(0),
                    credit=tax,
                    description="تعدیل VAT ورودی برگشت خرید",
                ))
            # طرف‌شخص (کاهش بدهی)
            if person_id:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["person"].id,
                    person_id=person_id,
                    debit=total_with_tax,
                    credit=Decimal(0),
                    description=data.get("description"),
                    extra_info={"side": "person", "person_id": person_id},
                ))

        # Direct consumption / Waste / Production
        elif invoice_type in (INVOICE_DIRECT_CONSUMPTION, INVOICE_WASTE, INVOICE_PRODUCTION):
            # برای این انواع، ثبت‌های موجودی و بهای تمام‌شده در فاکتور انجام می‌شود
            # (نه فقط در پست حواله)
            
            if invoice_type == INVOICE_DIRECT_CONSUMPTION:
                # محاسبه COGS برای مصرف مستقیم
                total_cogs = _extract_cogs_total_for_invoice(lines_input)
                
                if total_cogs > 0:
                    # بدهکار: هزینه مصرف مستقیم
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["direct_consumption"].id,
                        debit=total_cogs,
                        credit=Decimal(0),
                        description="هزینه مصرف مستقیم کالا",
                    ))
                    
                    # بستانکار: موجودی کالا
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["inventory"].id,
                        debit=Decimal(0),
                        credit=total_cogs,
                        description="خروج کالا از موجودی (مصرف مستقیم)",
                    ))
            
            elif invoice_type == INVOICE_WASTE:
                # محاسبه COGS برای ضایعات
                total_cogs = _extract_cogs_total_for_invoice(lines_input)
                
                if total_cogs > 0:
                    # بدهکار: هزینه ضایعات
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=_waste_expense_account_id(db, int(business_id), accounts),
                        debit=total_cogs,
                        credit=Decimal(0),
                        description="هزینه کسری و ضایعات کالا",
                    ))
                    
                    # بستانکار: موجودی کالا
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["inventory"].id,
                        debit=Decimal(0),
                        credit=total_cogs,
                        description="خروج کالا از موجودی (ضایعات)",
                    ))
            
            elif invoice_type == INVOICE_PRODUCTION:
                # جداسازی خطوط ورودی و خروجی
                out_lines = [ln for ln in lines_input if (ln.get("extra_info") or {}).get("movement") == "out"]
                in_lines = [ln for ln in lines_input if (ln.get("extra_info") or {}).get("movement") == "in"]
                posting_header = header_extra
                if _try_plugin_production_posting(
                    db, document, int(business_id), accounts, header_extra, out_lines, in_lines, created_invoice_lines
                ):
                    out_lines = []
                    in_lines = []
                    posting_header = {}
                
                # محاسبه COGS برای مواد اولیه (خروج)
                total_materials_cost = _extract_cogs_total_for_invoice(out_lines)

                # هزینه عملیات/سربار تولید (در صورت ارسال از UI)
                try:
                    operations_total = Decimal(str((posting_header or {}).get("production_operations_total", 0) or 0))
                except Exception:
                    operations_total = Decimal(0)
                
                # محاسبه مجموع هزینه تمام‌شده (مواد اولیه + هزینه عملیات)
                total_production_cost = total_materials_cost + operations_total
                
                # محاسبه مجموع تعداد محصولات نهایی برای توزیع هزینه
                total_output_quantity = Decimal(0)
                for line in in_lines:
                    qty = Decimal(str(line.get("quantity", 0) or 0))
                    if qty > 0:
                        total_output_quantity += qty
                
                # محاسبه هزینه محصول نهایی (ورود)
                # ابتدا بررسی می‌کنیم که آیا cost_price دستی ارسال شده است یا نه
                total_finished_cost = Decimal(0)
                total_manual_cost = Decimal(0)  # مجموع هزینه‌های دستی
                remaining_quantity = Decimal(0)  # مجموع تعداد محصولاتی که cost_price دستی ندارند
                
                # مرحله 1: محاسبه هزینه‌های دستی (cost_price از extra_info)
                for line in in_lines:
                    extra_info = line.get("extra_info") or {}
                    qty = Decimal(str(line.get("quantity", 0) or 0))
                    if qty <= 0:
                        continue
                    
                    if _positive_production_unit_cost(extra_info) is not None:
                        # استفاده از cost_price دستی
                        cost_line = qty * _positive_production_unit_cost(extra_info)
                        total_manual_cost += cost_line
                        total_finished_cost += cost_line
                    else:
                        # این خط نیاز به محاسبه خودکار دارد
                        remaining_quantity += qty
                
                # مرحله 2: محاسبه خودکار برای خطوطی که cost_price ندارند
                if remaining_quantity > 0:
                    remaining_cost = total_production_cost - total_manual_cost
                    if remaining_cost < 0:
                        remaining_cost = Decimal(0)
                    cost_per_unit = remaining_cost / remaining_quantity if remaining_quantity > 0 else Decimal(0)
                    
                    for line in in_lines:
                        extra_info = dict(line.get("extra_info") or {})
                        qty = Decimal(str(line.get("quantity", 0) or 0))
                        if qty > 0 and _positive_production_unit_cost(extra_info) is None:
                            cost_line = qty * cost_per_unit
                            total_finished_cost += cost_line
                            extra_info["cost_price"] = float(cost_per_unit)
                            line["extra_info"] = extra_info
                
                # مرحله 3: اعتبارسنجی توازن WIP
                # اگر همه خطوط cost_price دستی دارند، باید بررسی کنیم که توازن برقرار است
                if remaining_quantity == 0 and total_output_quantity > 0:
                    # همه خطوط cost_price دستی دارند
                    total_wip_debit = total_materials_cost + operations_total
                    total_wip_credit = total_finished_cost
                    balance_diff = abs(total_wip_debit - total_wip_credit)
                    tolerance = Decimal("0.01")
                    
                    if balance_diff > tolerance:
                        # توازن برقرار نیست، باید cost_price را اصلاح کنیم
                        # محاسبه خودکار بر اساس کل هزینه و تعداد کل
                        cost_per_unit = total_production_cost / total_output_quantity if total_output_quantity > 0 else Decimal(0)
                        total_finished_cost = Decimal(0)
                        for line in in_lines:
                            qty = Decimal(str(line.get("quantity", 0) or 0))
                            if qty > 0:
                                total_finished_cost += qty * cost_per_unit
                                extra_info = dict(line.get("extra_info") or {})
                                extra_info["cost_price"] = float(cost_per_unit)
                                line["extra_info"] = extra_info
                
                # اعتبارسنجی نهایی توازن WIP
                total_wip_debit = total_materials_cost + operations_total
                total_wip_credit = total_finished_cost
                balance_diff = abs(total_wip_debit - total_wip_credit)
                tolerance = Decimal("0.01")
                
                if balance_diff > tolerance:
                    # اگر هنوز توازن برقرار نیست، خطا می‌دهیم
                    raise ApiError("PRODUCTION_COST_MISMATCH", "PRODUCTION_COST_MISMATCH",
                        http_status=400
                    )
                
                # ثبت حسابداری برای مواد اولیه (خروج)
                if total_materials_cost > 0:
                    # بدهکار: WIP
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["wip"].id,
                        debit=total_materials_cost,
                        credit=Decimal(0),
                        description="انتقال مواد اولیه به WIP",
                    ))
                    
                    # بستانکار: موجودی کالا
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["inventory"].id,
                        debit=Decimal(0),
                        credit=total_materials_cost,
                        description="خروج مواد اولیه از موجودی",
                    ))

                # ثبت حسابداری هزینه عملیات/سربار تولید: بدهکار WIP / بستانکار حساب سربار
                if operations_total > 0:
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["wip"].id,
                        debit=operations_total,
                        credit=Decimal(0),
                        description="هزینه عملیات تولید (انتقال به WIP)",
                        extra_info={"source": "production_operations"},
                    ))
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["production_overhead"].id,
                        debit=Decimal(0),
                        credit=operations_total,
                        description="هزینه عملیات/سربار تولید",
                        extra_info={"source": "production_operations"},
                    ))
                
                # ثبت حسابداری برای محصول نهایی (ورود)
                if total_finished_cost > 0:
                    # بدهکار: موجودی کالا
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["inventory"].id,
                        debit=total_finished_cost,
                        credit=Decimal(0),
                        description="ورود محصول نهایی به موجودی",
                    ))
                    
                    # بستانکار: WIP
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["wip"].id,
                        debit=Decimal(0),
                        credit=total_finished_cost,
                        description="انتقال محصول نهایی از WIP",
                    ))
                _sync_payload_cost_price_to_item_lines(created_invoice_lines)
                _fill_blank_production_output_prices(created_invoice_lines)

        # --- پورسانت فروشنده/بازاریاب (تکمیلی پس از ثبت خطوط انواع فاکتور) ---
        if invoice_type in (INVOICE_SALES, INVOICE_SALES_RETURN):
            seller_id, commission_amount = _calculate_seller_commission(db, invoice_type, header_extra, totals)
            if seller_id and commission_amount > 0:
                commission_expense = _get_fixed_account_by_code(db, "70702")
                seller_payable = _get_fixed_account_by_code(db, "20201")
                if invoice_type == INVOICE_SALES:
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=commission_expense.id,
                        debit=commission_amount,
                        credit=Decimal(0),
                        description="هزینه پورسانت فروش",
                    ))
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=seller_payable.id,
                        person_id=int(seller_id),
                        debit=Decimal(0),
                        credit=commission_amount,
                        description="بابت پورسانت فروشنده/بازاریاب",
                        extra_info={"seller_id": int(seller_id)},
                    ))
                else:
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=seller_payable.id,
                        person_id=int(seller_id),
                        debit=commission_amount,
                        credit=Decimal(0),
                        description="تعدیل پورسانت فروشنده بابت برگشت از فروش",
                        extra_info={"seller_id": int(seller_id)},
                    ))
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=commission_expense.id,
                        debit=Decimal(0),
                        credit=commission_amount,
                        description="تعدیل هزینه پورسانت",
                    ))

    # snapshot قیمت خرید فروش/مصرف تولید قبل از هر محاسبه ledger یا تغییر بعدی قیمت کالا
    if not document.is_proforma:
        db.flush()
        from app.services.invoice_purchase_price_snapshot_service import (
            stamp_document_purchase_price_snapshots,
        )

        stamp_document_purchase_price_snapshots(db, document, overwrite=False)
        _replace_zero_sales_purchase_snapshots_with_inventory_cost(db, document)

    # همگام‌سازی قیمت پایه کالا (ارز پیش‌فرض کسب‌وکار) از فاکتور قطعی
    # Session با autoflush=False است؛ بدون flush، کوئری invoice_item_lines خالی می‌ماند.
    if not document.is_proforma:
        db.flush()
        from adapters.db.models.business import Business as _BizForPriceSync
        _biz_ps = db.query(_BizForPriceSync).filter(_BizForPriceSync.id == business_id).first()
        if _biz_ps:
            from app.services.invoice_product_price_sync_service import apply_invoice_product_price_sync
            apply_invoice_product_price_sync(db, _biz_ps, document, invoice_type)

    if not document.is_proforma:
        try:
            from app.services.customer_club_service import commit_loyalty_redemption_for_sales_invoice

            commit_loyalty_redemption_for_sales_invoice(db, document, user_id)
        except ApiError:
            raise

    # برچسب‌های فاکتور (همان تراکنش)
    if data.get("tag_ids") is not None:
        from app.services.invoice_tag_service import replace_document_invoice_tags

        replace_document_invoice_tags(db, business_id, int(document.id), data.get("tag_ids"))

    _validate_outgoing_stock_before_invoice_commit(
        db, business_id, document, invoice_type, lines_input, data
    )

    # یک تراکنش واحد تا پایان: فاکتور + تراکنش دریافت/پرداخت (فقط غیرپیش‌فاکتور) + حواله + ثبت‌های وابسته
    db.flush()
    db.refresh(document)

    # Optional: create receipt/payment document(s) — فقط برای فاکتور قطعی
    payment_docs: List[int] = []
    payments = data.get("payments") or []

    # بررسی تنظیمات auto_create_payment_document برای فروش سریع
    extra_info_all = data.get("extra_info") or {}
    auto_create_payment_doc = extra_info_all.get("auto_create_payment_document", True)
    is_quick_sale = extra_info_all.get("quick_sale", False)

    if not document.is_proforma and payments and isinstance(payments, list):
        if person_id:
            if is_quick_sale and not auto_create_payment_doc:
                logger.info(
                    "Skipping auto-create payment document for quick sale invoice %s "
                    "(auto_create_payment_document is False)",
                    document.id,
                )
            else:
                payment_docs = _create_receipt_payment_documents_for_invoice_payments(
                    db,
                    business_id=business_id,
                    user_id=user_id,
                    document=document,
                    person_id=int(person_id),
                    payments=payments,
                    invoice_type=invoice_type,
                )

    change_payment_id: int | None = None
    if (
        not document.is_proforma
        and is_quick_sale
        and invoice_type == INVOICE_SALES
        and payments
        and isinstance(payments, list)
        and person_id
    ):
        change_payment_id = _create_quick_sale_change_payment(
            db,
            business_id=business_id,
            user_id=user_id,
            document=document,
            person_id=int(person_id),
            payments=payments,
            change_request=extra_info_all.get("quick_sale_change"),
        )

    if payment_docs or change_payment_id:
        logger.info(
            "Linking payment docs to invoice %s: receipts=%s change=%s",
            document.id,
            payment_docs,
            change_payment_id,
        )
        db.add(document)
        extra = dict(document.extra_info) if document.extra_info else {}
        links = dict(extra.get("links", {}))
        if payment_docs:
            links[INVOICE_LINK_RECEIPT_PAYMENT_IDS] = payment_docs
        if change_payment_id:
            links[INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID] = change_payment_id
        extra["links"] = links
        document.extra_info = _normalize_document_extra_info_for_storage(extra)
        flag_modified(document, "extra_info")
        db.flush()
    elif payments and isinstance(payments, list) and payments:
        logger.debug(f"No payment_docs for invoice {document.id}; payments payload present: {payments}")

    if invoice_type == INVOICE_PURCHASE and not document.is_proforma:
        from app.services.fixed_asset_service import sync_capital_assets_from_purchase_invoice

        sync_capital_assets_from_purchase_invoice(db, business_id, document, user_id)

    # ایجاد حواله انبار در صورت نیاز (همان منطق در _create_warehouse_documents_for_invoice)
    try:
        created_wh_ids = _create_warehouse_documents_for_invoice(
            db, business_id, document, user_id, lines_input, invoice_type
        )
        if created_wh_ids:
            db.flush()
        if invoice_type == INVOICE_SALES:
            from app.services.inventory_discrepancy_service import create_case_for_invoice

            create_case_for_invoice(
                db,
                business_id=business_id,
                document=document,
                user_id=user_id,
                warehouse_document_ids=created_wh_ids,
            )
    except ApiError:
        raise
    except Exception as ex:
        logger.exception(f"Failed to create warehouse document for invoice {document.id}: {ex}")
        raise ApiError("WAREHOUSE_SYNC_FAILED", "WAREHOUSE_SYNC_FAILED",
            http_status=409,
        ) from ex

    # شناسایی سود قطعی دفتر وقتی مبنا «فاکتور» است (حواله جداگانه مسیر خود را دارد)
    if not document.is_proforma:
        from app.services.invoice_profit_ledger_service import on_sales_invoice_document_finalized

        on_sales_invoice_document_finalized(db, int(document.id))
        try:
            from app.services.customer_club_service import sync_customer_club_for_invoice

            sync_customer_club_for_invoice(db, int(document.id))
        except Exception as club_ex:
            logger.warning(
                "customer_club sync on create failed doc_id=%s err=%s",
                document.id,
                club_ex,
                exc_info=True,
            )
        db.flush()

    # پس از خرید/برگشت از خرید: هم‌رسانی ledger فاکتورهای فروش/تولید همان کالاها (FIFO به‌روز)
    if not document.is_proforma:
        _refresh_inventory_chain_ledgers_if_needed(
            db,
            business_id,
            int(document.fiscal_year_id) if document.fiscal_year_id else None,
            invoice_type,
            invoice_type,
            _distinct_product_ids_for_invoice(db, int(document.id)),
            is_proforma=False,
        )
        db.flush()

    # P2.5: قفل مبالغ پایه روی خطوط پس از تکمیل همه ثبت‌های حسابداری فاکتور
    try:
        from app.services.document_line_fx_service import stamp_document_lines_fx_base

        stamp_document_lines_fx_base(
            db,
            document,
            business=db.get(Business, int(business_id)),
            only_missing=False,
            allow_infer=True,
        )
        db.flush()
    except Exception:
        logger.exception("stamp_document_lines_fx_base failed (create) doc_id=%s", getattr(document, "id", None))
        raise ApiError("FX_BASE_STAMP_ERROR", "FX_BASE_STAMP_ERROR", http_status=400)

    if (
        not document.is_proforma
        and invoice_type == INVOICE_PRODUCTION
        and (document.extra_info or {}).get("production_order_id") is not None
    ):
        try:
            from app.services.production_order_service import refresh_production_order_actual_costs

            refresh_production_order_actual_costs(
                db,
                business_id,
                int((document.extra_info or {})["production_order_id"]),
            )
        except ApiError:
            raise
        except Exception as cost_ex:
            logger.exception(
                "production order costing refresh failed doc_id=%s err=%s",
                document.id,
                cost_ex,
            )
            raise ApiError("PRODUCTION_COSTING_REFRESH_FAILED", "PRODUCTION_COSTING_REFRESH_FAILED",
                http_status=409,
            ) from cost_ex

    if commit:
        db.commit()
        db.refresh(document)
    else:
        db.flush()

    if skip_post_commit_hooks or not commit:
        return success_response(
            message="Invoice created",
            data={"id": document.id, "code": document.code, "document_type": document.document_type},
        )

    # فراخوانی workflow triggers برای فاکتور ایجاد شده
    try:
        from app.services.workflow.workflow_trigger_service import (
            build_invoice_trigger_enrichment,
            trigger_invoice_created,
        )
        _inv_extra = build_invoice_trigger_enrichment(db, document)
        trigger_invoice_created(
            db=db,
            business_id=business_id,
            invoice_id=document.id,
            invoice_type=invoice_type,
            total_amount=float(total_with_tax),
            user_id=user_id,
            extra_fields=_inv_extra,
        )
    except Exception as e:
        # عدم موفقیت در trigger نباید مانع بازگشت فاکتور شود
        logger.warning(f"Failed to trigger workflows for invoice {document.id}: {e}")

    # فروش سریع فقط شناسه و شماره فاکتور را مصرف می‌کند. ساخت پاسخ کامل در این
    # مسیر دوباره محاسبه تحلیلی سود، اطلاعات خطوط و محدودیت‌های مالیاتی را اجرا
    # می‌کرد؛ محاسبهٔ لازم برای ثبت دفتر پیش‌تر در تراکنش انجام شده است.
    if lightweight_response:
        result = {
            "id": document.id,
            "code": document.code,
            "document_type": document.document_type,
        }
    else:
        result = invoice_document_to_dict(db, document)
    
    # Invalidate cache بعد از ایجاد موفق فاکتور
    invalidate_invoices_cache(
        business_id=business_id,
        fiscal_year_id=document.fiscal_year_id,
        invoice_id=document.id,
        document_type=document.document_type,
        project_id=document.project_id
    )
    
    # همچنین اسناد عمومی را هم invalidate کن (چون فاکتورها از Document ارث‌بری دارند)
    from app.services.document_service import invalidate_documents_cache
    invalidate_documents_cache(
        business_id=business_id,
        fiscal_year_id=document.fiscal_year_id,
        document_id=document.id,
        document_type=document.document_type
    )
    if payment_docs:
        for _pid in payment_docs:
            _rp = db.query(Document).filter(Document.id == int(_pid)).first()
            if _rp:
                invalidate_documents_cache(
                    business_id=business_id,
                    fiscal_year_id=_rp.fiscal_year_id,
                    document_id=_rp.id,
                    document_type=_rp.document_type,
                )

    # اگر expense/income باشد، cache آن را هم invalidate کن
    if document.document_type in ['expense', 'income']:
        from app.services.expense_income_service import invalidate_expense_income_cache
        invalidate_expense_income_cache(
            business_id=business_id,
            fiscal_year_id=document.fiscal_year_id,
            document_id=document.id
        )
    
    return result


_INVOICE_BODY_EXTRA_KEYS = (
    "person_id",
    "seller_id",
    "customer_id",
    "supplier_id",
    "invoice_adjustments",
    "global_discount",
    "installment_plan",
    "purchase_accounting_mode",
    "post_inventory",
    "auto_post_warehouse",
    "quick_sale",
    "customer_club",
    "production_order_id",
    "production_operations_total",
)
_LINE_BODY_EXTRA_KEYS = (
    "unit_price",
    "line_discount",
    "tax_amount",
    "discount_type",
    "discount_value",
    "tax_rate",
    "unit",
    "warehouse_id",
    "fixed_asset",
    "fixed_asset_class_id",
    "fixed_asset_location_id",
    "fixed_asset_custodian_person_id",
    "fixed_asset_salvage",
    "fixed_asset_useful_life_months",
    "fixed_asset_declining_annual_rate",
    "fixed_asset_name",
    "fixed_asset_commission_date",
    "selected_instance_ids",
    "returned_from_instance_ids",
    "inventory_tracked",
    "capitalization",
)
_LINE_BODY_IGNORE_EXTRA_KEYS = frozenset(
    {
        "fixed_asset_id",
        "line_total",
        "movement",
        "tax_snapshot",
        "inventory_posted",
        "unit_price_source",
    }
)
_LINE_BODY_OPTIONAL_EXTRA_KEYS = frozenset(
    {
        "discount_type",
        "discount_value",
        "tax_rate",
        "unit",
        "inventory_tracked",
    }
)


def _require_active_business_project(db: Session, business_id: int, project_id: int) -> int:
    from adapters.db.models.project import Project

    project = db.query(Project).filter(
        and_(
            Project.id == int(project_id),
            Project.business_id == int(business_id),
            Project.is_active == True,
        )
    ).first()
    if not project:
        raise ApiError("PROJECT_NOT_FOUND", "PROJECT_NOT_FOUND", http_status=404)
    return int(project.id)


def resolve_invoice_project_id(
    db: Session,
    business_id: int,
    data: Dict[str, Any],
    header_extra: Optional[Dict[str, Any]] = None,
) -> Optional[int]:
    """Explicit project_id wins; otherwise POS/Woo channel defaults."""
    extra = extra_info_dict(header_extra if header_extra is not None else data.get("extra_info"))
    explicit = _canonical_optional_int(data.get("project_id"))
    if explicit is not None:
        return _require_active_business_project(db, business_id, explicit)

    channel_id: Optional[int] = None
    if extra.get("quick_sale") is True:
        from adapters.db.models.quick_sales_settings import QuickSalesSetting

        settings = (
            db.query(QuickSalesSetting)
            .filter(QuickSalesSetting.business_id == int(business_id))
            .first()
        )
        channel_id = _canonical_optional_int(getattr(settings, "default_project_id", None) if settings else None)
    elif str(extra.get("source") or "") == "woocommerce":
        from app.services.woocommerce_integration_service import get_saved_default_project_id

        channel_id = get_saved_default_project_id(db, int(business_id))
    if channel_id is None:
        return None
    from adapters.db.models.project import Project

    project = db.query(Project).filter(
        and_(
            Project.id == int(channel_id),
            Project.business_id == int(business_id),
            Project.is_active == True,
        )
    ).first()
    return int(project.id) if project else None


def _canonical_optional_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _canonical_amount(value: Any) -> Optional[str]:
    if value is None or value == "":
        return None
    try:
        quantized = Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        text = str(value).strip()
        return text or None
    return format(quantized, "f")


def _canonical_jsonish(value: Any) -> Any:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for key in sorted(value.keys(), key=lambda item: str(item)):
            canonical = _canonical_jsonish(value[key])
            if canonical is None:
                continue
            out[str(key)] = canonical
        return out or None
    if isinstance(value, (list, tuple)):
        items = [_canonical_jsonish(item) for item in value]
        return items or None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float, Decimal)):
        return _canonical_amount(value)
    text = str(value).strip()
    return text or None


def _picked_extra(extra: Any, keys: Tuple[str, ...]) -> Dict[str, Any]:
    info = extra_info_dict(extra)
    picked: Dict[str, Any] = {}
    for key in keys:
        if key in info:
            picked[key] = info[key]
    return picked


def _invoice_line_parts(line: Any) -> Tuple[Optional[int], Optional[str], Optional[str], Dict[str, Any]]:
    if isinstance(line, dict):
        product_id = line.get("product_id")
        quantity = line.get("quantity")
        description = line.get("description")
        extra = extra_info_dict(line.get("extra_info"))
    else:
        product_id = getattr(line, "product_id", None)
        quantity = getattr(line, "quantity", None)
        description = getattr(line, "description", None)
        extra = extra_info_dict(getattr(line, "extra_info", None))
    extra_part = _picked_extra(extra, _LINE_BODY_EXTRA_KEYS)
    for key, value in extra.items():
        key_name = str(key)
        if key_name in _LINE_BODY_IGNORE_EXTRA_KEYS:
            continue
        if key_name.startswith("fixed_asset"):
            extra_part[key_name] = value
    desc = str(description).strip() if description is not None else ""
    return (
        _canonical_optional_int(product_id),
        _canonical_amount(quantity),
        desc or None,
        extra_part,
    )


def _invoice_line_extras_equal(existing_extra: Dict[str, Any], incoming_extra: Dict[str, Any]) -> bool:
    keys = set(existing_extra) | set(incoming_extra)
    for key in keys:
        if key in _LINE_BODY_OPTIONAL_EXTRA_KEYS and (key not in existing_extra or key not in incoming_extra):
            continue
        if _canonical_jsonish(existing_extra.get(key)) != _canonical_jsonish(incoming_extra.get(key)):
            return False
    return True


def _invoice_lines_economically_equal(existing_lines: List[Any], incoming_lines: List[Any]) -> bool:
    if len(existing_lines) != len(incoming_lines):
        return False
    for old, new in zip(existing_lines, incoming_lines):
        old_pid, old_qty, old_desc, old_extra = _invoice_line_parts(old)
        new_pid, new_qty, new_desc, new_extra = _invoice_line_parts(new)
        if (old_pid, old_qty, old_desc) != (new_pid, new_qty, new_desc):
            return False
        if not _invoice_line_extras_equal(old_extra, new_extra):
            return False
    return True


def _normalize_invoice_body_extra(extra: Any) -> Dict[str, Any]:
    picked = _picked_extra(extra, _INVOICE_BODY_EXTRA_KEYS)
    if "post_inventory" not in picked:
        picked["post_inventory"] = True
    if "auto_post_warehouse" not in picked:
        picked["auto_post_warehouse"] = False
    return picked


def _invoice_extra_body_equal(existing_extra: Any, incoming_extra: Any) -> bool:
    return _canonical_jsonish(_normalize_invoice_body_extra(existing_extra)) == _canonical_jsonish(
        _normalize_invoice_body_extra(incoming_extra)
    )


def _invoice_payload_preserves_invoice_body(
    db: Session,
    document: Document,
    data: Dict[str, Any],
    *,
    inv_type: str,
    old_document_type: str,
) -> bool:
    """True اگر payload بدنهٔ فاکتور (اقلام، بها، طرف‌حساب، نوع) را عوض نکند."""
    if inv_type != old_document_type:
        return False
    if "is_proforma" in data and bool(data.get("is_proforma")) != bool(document.is_proforma):
        return False
    if data.get("document_date") not in (None, ""):
        if _parse_iso_date(data.get("document_date")) != _parse_iso_date(document.document_date):
            return False
    if data.get("currency_id") not in (None, ""):
        if _canonical_optional_int(data.get("currency_id")) != _canonical_optional_int(document.currency_id):
            return False
    if "code" in data and str(data.get("code") or "").strip() != str(document.code or "").strip():
        return False
    if "project_id" in data and _canonical_optional_int(data.get("project_id")) != _canonical_optional_int(
        document.project_id
    ):
        return False
    if "description" in data:
        incoming_desc = str(data.get("description") or "").strip() or None
        current_desc = str(document.description or "").strip() or None
        if incoming_desc != current_desc:
            return False
    if data.get("fx_rate_id") not in (None, ""):
        extra = extra_info_dict(document.extra_info)
        fx = extra.get("fx") if isinstance(extra.get("fx"), dict) else {}
        current_fx_id = fx.get("rate_row_id") if fx.get("mode") == "selected" else None
        if _canonical_optional_int(data.get("fx_rate_id")) != _canonical_optional_int(current_fx_id):
            return False
    if isinstance(data.get("extra_info"), dict) and not _invoice_extra_body_equal(
        document.extra_info, data.get("extra_info")
    ):
        return False
    if "lines" in data:
        existing_lines = (
            db.query(InvoiceItemLine)
            .filter(InvoiceItemLine.document_id == document.id)
            .order_by(InvoiceItemLine.id.asc())
            .all()
        )
        incoming_lines = list(data.get("lines") or [])
        if not _invoice_lines_economically_equal(existing_lines, incoming_lines):
            return False
    return True


def _woo_posted_issue_update(
    db: Session, document: Document, data: Dict[str, Any], invoice_type: str,
) -> Optional[bool]:
    """True preserves a proven posted issue. False runs the normal stock rewrite."""
    extra = extra_info_dict(document.extra_info)
    if (
        document.document_type != INVOICE_SALES
        or invoice_type != INVOICE_SALES
        or document.is_proforma
        or extra.get("source") != "woocommerce"
        or "lines" not in data
    ):
        return None

    from adapters.db.models.product_variant_allocation import (
        InvoiceItemLineVariantAllocation, WarehouseLineVariantAllocation,
    )
    from adapters.db.models.warehouse_document import WarehouseDocument
    from adapters.db.models.warehouse_document_line import WarehouseDocumentLine
    from app.services.variant_allocation_service import _normalized_items, parse_payload_allocations

    old_lines = db.query(InvoiceItemLine).filter_by(document_id=document.id).all()
    fiscal_allocations = {
        row.id: row
        for row in db.query(InvoiceItemLineVariantAllocation)
        .filter(InvoiceItemLineVariantAllocation.invoice_item_line_id.in_([line.id for line in old_lines]))
        .all()
    }
    issues = (
        db.query(WarehouseDocumentLine, WarehouseLineVariantAllocation)
        .join(WarehouseDocument, WarehouseDocument.id == WarehouseDocumentLine.warehouse_document_id)
        .outerjoin(
            WarehouseLineVariantAllocation,
            WarehouseLineVariantAllocation.warehouse_document_line_id == WarehouseDocumentLine.id,
        )
        .filter(
            WarehouseDocument.business_id == document.business_id,
            WarehouseDocument.source_type == "invoice",
            WarehouseDocument.source_document_id == document.id,
            WarehouseDocument.status == "posted",
            WarehouseDocument.doc_type == "issue",
            WarehouseDocumentLine.movement == "out",
        )
        .all()
    )
    if not issues or not (fiscal_allocations or any(allocation for _, allocation in issues)):
        return None

    def ambiguous() -> ApiError:
        return ApiError("WOO_POSTED_ISSUE_SOURCE_AMBIGUOUS", "WOO_POSTED_ISSUE_SOURCE_AMBIGUOUS",
            http_status=409,
        )

    def index_by_item(lines):
        indexed = {}
        for line in lines:
            if line is None or (not isinstance(line, dict) and not isinstance(line, InvoiceItemLine)):
                raise ambiguous()
            info = extra_info_dict(line.get("extra_info") if isinstance(line, dict) else line.extra_info)
            item_id = _canonical_optional_int(info.get("wc_item_id"))
            if item_id is None and info.get("wc_line_kind") in {"shipping", "fee"}:
                identity = (info["wc_line_kind"], info.get("wc_fee_label"))
            elif item_id is not None and item_id > 0:
                identity = ("item", item_id)
            else:
                raise ambiguous()
            if identity in indexed:
                raise ambiguous()
            indexed[identity] = line
        return indexed

    old_by_item = index_by_item(old_lines)
    new_by_item = index_by_item(list(data.get("lines") or []))
    incoming_header = extra_info_dict(data.get("extra_info"))
    same_woo_order = (
        extra.get("wc_order_id") is not None
        and incoming_header.get("source") == "woocommerce"
        and incoming_header.get("wc_order_id") == extra.get("wc_order_id")
    )
    allocation_by_line: Dict[int, list[Any]] = defaultdict(list)
    for row in fiscal_allocations.values():
        allocation_by_line[row.invoice_item_line_id].append(row)

    old_by_id = {line.id: line for line in old_lines}
    covered = set()
    quantities_by_issue: Dict[int, Decimal] = defaultdict(Decimal)
    issue_quantities = {}
    for issue, allocation in issues:
        line_id = _canonical_optional_int(extra_info_dict(issue.extra_info).get("invoice_item_line_id"))
        if allocation is None:
            if line_id in allocation_by_line or line_id is None:
                raise ambiguous()
            continue
        original = fiscal_allocations.get(allocation.source_document_allocation_id)
        if (
            original is None
            or original.invoice_item_line_id != line_id
            or original.business_id != document.business_id
            or allocation.business_id != document.business_id
            or old_by_id[line_id].product_id != issue.product_id
            or (extra_info_dict(old_by_id[line_id].extra_info).get("warehouse_id") is not None
                and _canonical_optional_int(old_by_id[line_id].extra_info.get("warehouse_id")) != issue.warehouse_id)
            or original.product_id != issue.product_id
            or allocation.product_id != issue.product_id
            or allocation.variant_id != original.variant_id
            or allocation.quantity <= 0
        ):
            raise ambiguous()
        covered.add(original.id)
        quantities_by_issue[issue.id] += allocation.quantity
        issue_quantities[issue.id] = issue.quantity
    if covered != fiscal_allocations.keys() or quantities_by_issue != issue_quantities:
        raise ambiguous()

    if old_by_item.keys() != new_by_item.keys():
        return False

    ordered_old = []
    ordered_new = []
    money_changed = False
    for key, previous in old_by_item.items():
        incoming = new_by_item[key]
        old_info = extra_info_dict(previous.extra_info)
        new_info = extra_info_dict(incoming.get("extra_info"))
        raw_qty = incoming.get("quantity")
        try:
            qty = Decimal(str(raw_qty))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ambiguous() from exc
        if not qty.is_finite() or qty <= 0:
            raise ambiguous()
        if (
            _canonical_optional_int(incoming.get("product_id")) != previous.product_id
            or qty != previous.quantity
            or _canonical_optional_int(new_info.get("warehouse_id")) != _canonical_optional_int(old_info.get("warehouse_id"))
            or _canonical_optional_int(incoming.get("warehouse_location_id", new_info.get("warehouse_location_id")))
                != _canonical_optional_int(old_info.get("warehouse_location_id"))
            or new_info.get("movement", "out") != old_info.get("movement", "out")
            or sorted(
                (vid, amount, _canonical_amount(price))
                for vid, amount, price in _normalized_items(parse_payload_allocations(incoming))
            ) != sorted(
                (row.variant_id, row.quantity, _canonical_amount(row.unit_price))
                for row in allocation_by_line[previous.id]
            )
        ):
            return False
        if allocation_by_line[previous.id]:
            if any(
                not old_info.get(field) or new_info.get(field) != old_info[field]
                for field in ("wc_product_id", "wc_variation_id")
            ):
                raise ambiguous()
            # The Woo mapper historically sent 'عدد' even for a sale saved in 'main'.
            if not old_info.get("unit"):
                raise ambiguous()
            if new_info.get("unit") != old_info["unit"] and not (
                same_woo_order and new_info.get("unit") == "عدد"
            ):
                raise ambiguous()
            incoming = {**incoming, "extra_info": {**new_info, "unit": old_info["unit"]}}
        try:
            money_changed |= any(
                Decimal(str(new_info.get(field) or 0)) != Decimal(str(old_info.get(field) or 0))
                for field in ("unit_price", "line_discount", "tax_amount")
            )
        except InvalidOperation as exc:
            raise ApiError("INVALID_LINE", "INVALID_LINE", http_status=422) from exc
        ordered_old.append(previous)
        ordered_new.append(incoming)

    # Only a header description, tags and payments may change without recomputing the invoice.
    header = dict(data)
    header.pop("description", None)
    header.pop("lines")
    if isinstance(header.get("extra_info"), dict):
        supplied = dict(header["extra_info"])
        if any(
            _canonical_jsonish(value) != _canonical_jsonish(extra.get(key))
            for key, value in supplied.items()
            if key not in {"totals", "ignore_credit_check", *_INVOICE_BODY_EXTRA_KEYS}
        ):
            raise ambiguous()
        header["extra_info"] = {**extra, **supplied}
    if (
        header.keys() - {
            "invoice_type", "document_date", "currency_id", "is_proforma", "code", "project_id",
            "fx_rate_id", "extra_info", "payments", "tag_ids",
        }
        or not _invoice_payload_preserves_invoice_body(
            db, document, header, inv_type=invoice_type, old_document_type=document.document_type,
        )
        or money_changed
        or not _invoice_lines_economically_equal(ordered_old, ordered_new)
    ):
        raise ApiError("WOO_POSTED_ISSUE_REWRITE_REQUIRED", "WOO_POSTED_ISSUE_REWRITE_REQUIRED",
            http_status=409,
        )

    validate_invoice_line_totals(
        data, ordered_new, db.get(Currency, document.currency_id),
        db=db, business_id=document.business_id, invoice_type=invoice_type,
    )
    return True



def _sync_invoice_linked_payments(
    db: Session,
    *,
    document: Document,
    user_id: int,
    invoice_type: str,
    old_document_type: str,
    data: Dict[str, Any],
    old_change_payment_id: Any,
) -> List[int]:
    """جایگزینی اسناد دریافت/پرداخت پیوندی فاکتور؛ بدنهٔ فاکتور را دست نمی‌زند."""
    payment_docs: List[int] = []
    invoice_type_changed = invoice_type != old_document_type
    payments_provided = "payments" in data and isinstance(data.get("payments"), list)
    payments = list(data["payments"]) if payments_provided else []

    if invoice_type_changed and not document.is_proforma and not payments_provided:
        _clear_invoice_linked_receipt_payments(
            db,
            int(document.business_id),
            int(document.id),
            document,
        )
        return payment_docs

    if payments_provided and not document.is_proforma:
        from app.services.receipt_payment_service import delete_receipt_payment

        header_extra_pm = document.extra_info or {}
        person_id_pm = _person_id_from_header({"extra_info": header_extra_pm})

        old_receipt_payment_ids = _get_receipt_payment_ids_linked_to_invoice(
            db,
            document.business_id,
            int(document.id),
            extra_info=header_extra_pm,
        )

        has_positive_payment = any(
            Decimal(str(p.get("amount", 0) or 0)) > 0 for p in payments
        )
        if payments and has_positive_payment:
            person_id_pm = _resolve_and_validate_person_id(db, document.business_id, person_id_pm)
            if not person_id_pm:
                raise ApiError("PERSON_REQUIRED", "PERSON_REQUIRED",
                    http_status=400,
                )

        for old_rp_id in old_receipt_payment_ids:
            delete_receipt_payment(db, int(old_rp_id), commit=False)
        if old_change_payment_id is not None:
            delete_receipt_payment(db, int(old_change_payment_id), commit=False)

        extra = dict(document.extra_info) if document.extra_info else {}
        links = dict(extra.get("links", {}))
        links.pop(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID, None)
        extra["links"] = links
        document.extra_info = _normalize_document_extra_info_for_storage(extra)
        flag_modified(document, "extra_info")

        if not payments:
            extra = dict(document.extra_info) if document.extra_info else {}
            links = dict(extra.get("links", {}))
            links.pop(INVOICE_LINK_RECEIPT_PAYMENT_IDS, None)
            extra["links"] = links
            document.extra_info = _normalize_document_extra_info_for_storage(extra)
            flag_modified(document, "extra_info")
        else:
            payment_docs = _create_receipt_payment_documents_for_invoice_payments(
                db,
                business_id=int(document.business_id),
                user_id=user_id,
                document=document,
                person_id=int(person_id_pm),
                payments=payments,
                invoice_type=invoice_type,
            )
            if payment_docs:
                extra = dict(document.extra_info) if document.extra_info else {}
                links = dict(extra.get("links", {}))
                links[INVOICE_LINK_RECEIPT_PAYMENT_IDS] = payment_docs
                extra["links"] = links
                document.extra_info = _normalize_document_extra_info_for_storage(extra)
                flag_modified(document, "extra_info")
            else:
                extra = dict(document.extra_info) if document.extra_info else {}
                links = dict(extra.get("links", {}))
                links.pop(INVOICE_LINK_RECEIPT_PAYMENT_IDS, None)
                extra["links"] = links
                document.extra_info = _normalize_document_extra_info_for_storage(extra)
                flag_modified(document, "extra_info")

        is_quick_sale_pm = bool((document.extra_info or {}).get("quick_sale", False))
        if payments and invoice_type == INVOICE_SALES and is_quick_sale_pm and person_id_pm:
            change_amount = _quick_sale_change_amount(document, payments)
            if change_amount <= Decimal("0.01"):
                extra = dict(document.extra_info) if document.extra_info else {}
                extra.pop("quick_sale_change", None)
                document.extra_info = _normalize_document_extra_info_for_storage(extra)
                flag_modified(document, "extra_info")
            change_payment_id = _create_quick_sale_change_payment(
                db,
                business_id=int(document.business_id),
                user_id=user_id,
                document=document,
                person_id=int(person_id_pm),
                payments=payments,
                change_request=(document.extra_info or {}).get("quick_sale_change"),
            )
            if change_payment_id:
                extra = dict(document.extra_info) if document.extra_info else {}
                links = dict(extra.get("links", {}))
                links[INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID] = change_payment_id
                extra["links"] = links
                document.extra_info = _normalize_document_extra_info_for_storage(extra)
                flag_modified(document, "extra_info")
    return payment_docs


def _apply_invoice_payments_only_update(
    db: Session,
    *,
    document: Document,
    user_id: int,
    data: Dict[str, Any],
    inv_type: str,
    old_document_type: str,
    old_change_payment_id: Any,
) -> Dict[str, Any]:
    """ذخیرهٔ تراکنش‌های فاکتور بدون حذف/بازایجاد اقلام، سند حسابداری و کارت دارایی."""
    logger.info(
        "invoice %s payments-only update; skipping line rewrite",
        document.id,
    )
    _sync_invoice_linked_payments(
        db,
        document=document,
        user_id=user_id,
        invoice_type=inv_type,
        old_document_type=old_document_type,
        data=data,
        old_change_payment_id=old_change_payment_id,
    )
    if "tag_ids" in data:
        from app.services.invoice_tag_service import replace_document_invoice_tags

        replace_document_invoice_tags(
            db, int(document.business_id), int(document.id), data.get("tag_ids")
        )
    db.commit()
    db.refresh(document)
    result = invoice_document_to_dict(db, document)
    invalidate_invoices_cache(
        business_id=document.business_id,
        fiscal_year_id=document.fiscal_year_id,
        invoice_id=document.id,
        document_type=document.document_type,
        project_id=document.project_id,
    )
    from app.services.document_service import invalidate_documents_cache

    invalidate_documents_cache(
        business_id=document.business_id,
        fiscal_year_id=document.fiscal_year_id,
        document_type=document.document_type,
    )
    try:
        from app.services.workflow.workflow_trigger_service import trigger_invoice_updated

        trigger_invoice_updated(
            db=db,
            business_id=int(document.business_id),
            document=document,
            user_id=user_id,
        )
    except Exception as wfe:
        logger.warning("invoice.updated workflow trigger failed: %s", wfe, exc_info=True)
    return result


def _restore_procurement_receipt_stock_flags(
    created_invoice_lines: List[tuple[InvoiceItemLine, Dict[str, Any]]],
    preserved: List[Dict[str, Any]],
) -> None:
    """کالایی که با رسید سفارش موجودی گرفته، بعد از ویرایش فاکتور دوباره وارد کاردکس نمی‌شود."""
    flagged_products = {int(row["product_id"]) for row in preserved if not row.get("skip")}
    skipped_products = {int(row["product_id"]) for row in preserved if row.get("skip")}
    order_line_by_product: Dict[int, Any] = {}
    for row in preserved:
        if row.get("order_line_id") is not None:
            order_line_by_product.setdefault(int(row["product_id"]), row["order_line_id"])
    for item_line, payload in created_invoice_lines:
        payload_info = extra_info_dict(payload.get("extra_info") if isinstance(payload, dict) else None)
        info = dict(item_line.extra_info or {})
        stocked = bool(info.get("procurement_stocked_on_receipt") or payload_info.get("procurement_stocked_on_receipt"))
        if int(item_line.product_id) in flagged_products:
            stocked = True
        skip = (not stocked) and bool(
            info.get("procurement_skip_inventory")
            or payload_info.get("procurement_skip_inventory")
            or int(item_line.product_id) in skipped_products
        )
        if skip:
            info["procurement_skip_inventory"] = True
            info["inventory_posted"] = False
        elif stocked:
            info["procurement_stocked_on_receipt"] = True
            info["inventory_posted"] = False
        else:
            continue
        if info.get("procurement_order_line_id") is None:
            remembered = payload_info.get("procurement_order_line_id") or order_line_by_product.get(int(item_line.product_id))
            if remembered is not None:
                info["procurement_order_line_id"] = remembered
        item_line.extra_info = info
        try:
            from sqlalchemy import inspect as sa_inspect

            sa_inspect(item_line)
        except Exception:
            continue
        flag_modified(item_line, "extra_info")


def update_invoice(
    db: Session,
    document_id: int,
    user_id: int,
    data: Dict[str, Any],
    user_can_select_fx_rate: bool = False,
    user_can_change_invoice_unit_price: bool = True,
    user_can_confirm_expired_sale: bool = False,
) -> Dict[str, Any]:
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document or document.document_type not in SUPPORTED_INVOICE_TYPES:
        raise ApiError("DOCUMENT_NOT_FOUND", "DOCUMENT_NOT_FOUND", http_status=404)

    is_purchase = document.document_type == INVOICE_PURCHASE
    if is_purchase or (
        document.document_type == INVOICE_SALES and (document.extra_info or {}).get("source") == "woocommerce"
    ):
        # Purchase receipt posting takes the same source lock before writing stock or GRNI.
        document = db.query(Document).filter_by(id=document_id).with_for_update(
            key_share=is_purchase,
        ).populate_existing().first()
        if document is None or document.document_type not in SUPPORTED_INVOICE_TYPES:
            raise ApiError("DOCUMENT_NOT_FOUND", "DOCUMENT_NOT_FOUND", http_status=404)

    from app.services.woo_return_source_service import STOCK_KEY

    if (
        document.document_type == INVOICE_SALES_RETURN
        and (document.developer_settings or {}).get(STOCK_KEY)
        and any(key not in {"payments", "tag_ids"} for key in data)
    ):
        raise ApiError("WOO_RETURN_STOCK_REWRITE_REQUIRED", "WOO_RETURN_STOCK_REWRITE_REQUIRED",
            http_status=409,
        )

    _pre_links_wh = (document.extra_info or {}).get("links") or {}
    _old_warehouse_document_ids = list(_pre_links_wh.get("warehouse_document_ids") or [])
    _old_is_proforma = bool(document.is_proforma)
    _old_receipt_payment_ids = list(_pre_links_wh.get(INVOICE_LINK_RECEIPT_PAYMENT_IDS) or [])
    _old_expense_income_ids = list(_pre_links_wh.get(INVOICE_LINK_EXPENSE_INCOME_IDS) or [])
    _old_change_payment_id = _pre_links_wh.get(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID)

    # Only editable in current fiscal year
    fiscal_year = (
        db.query(FiscalYear).filter(FiscalYear.id == document.fiscal_year_id).first()
    )
    try:
        if fiscal_year is not None and getattr(fiscal_year, "is_last", False) is not True:
            raise ApiError("FISCAL_YEAR_LOCKED", "FISCAL_YEAR_LOCKED", http_status=409)
    except ApiError:
        raise
    except Exception:
        pass

    _old_document_type = str(document.document_type or "")
    _old_production_order_id: Optional[int] = None
    if _old_document_type == INVOICE_PRODUCTION:
        try:
            raw_old_order_id = (document.extra_info or {}).get("production_order_id")
            _old_production_order_id = int(raw_old_order_id) if raw_old_order_id is not None else None
        except (TypeError, ValueError):
            raise ApiError("INVALID_PRODUCTION_ORDER", "INVALID_PRODUCTION_ORDER", http_status=409)
    inv_type = _resolve_invoice_type_from_payload(data, fallback=_old_document_type)
    if inv_type not in SUPPORTED_INVOICE_TYPES:
        raise ApiError("INVALID_INVOICE_TYPE", "INVALID_INVOICE_TYPE", http_status=400)
    _new_production_order_id: Optional[int] = None
    if inv_type == INVOICE_PRODUCTION:
        proposed_extra = data.get("extra_info")
        if not isinstance(proposed_extra, dict):
            proposed_extra = document.extra_info or {}
        raw_new_order_id = proposed_extra.get("production_order_id")
        if raw_new_order_id is not None:
            try:
                _new_production_order_id = int(raw_new_order_id)
            except (TypeError, ValueError) as exc:
                raise ApiError("INVALID_PRODUCTION_ORDER", "INVALID_PRODUCTION_ORDER", http_status=400) from exc
    # Serialize order-link changes in stable order so concurrent edits/invoices
    # cannot race their usage limits or deadlock while switching orders.
    for linked_order_id in sorted({
        order_id for order_id in (_old_production_order_id, _new_production_order_id)
        if order_id is not None
    }):
        acquire_transaction_lock(
            db, f"production_order:{int(document.business_id)}:{linked_order_id}"
        )
    if inv_type != _old_document_type:
        from app.services.tax_reference_service import validate_invoice_type_change_for_tax

        validate_invoice_type_change_for_tax(document, _old_document_type, inv_type)
    data["invoice_type"] = inv_type

    from app.services.woo_proforma_service import prepare_woo_proforma_finalization

    data = prepare_woo_proforma_finalization(db, document, data, inv_type)
    business_id = int(document.business_id)
    validate_invoice_warehouse_ownership(
        db, business_id, data.get("extra_info"), data.get("lines") or []
    )
    preserve_issue = _woo_posted_issue_update(db, document, data, inv_type)
    if preserve_issue and isinstance(data.get("description"), str):
        document.description = data["description"]
    preserve_body = preserve_issue
    if preserve_body is None:
        preserve_body = _invoice_payload_preserves_invoice_body(
            db,
            document,
            data,
            inv_type=inv_type,
            old_document_type=_old_document_type,
        )
    if preserve_body:
        return _apply_invoice_payments_only_update(
            db,
            document=document,
            user_id=user_id,
            data=data,
            inv_type=inv_type,
            old_document_type=_old_document_type,
            old_change_payment_id=_old_change_payment_id,
        )

    # Later steps may fill extra_info from the existing document.
    input_extra = data.get("extra_info")
    has_input_totals = isinstance(input_extra, dict) and bool(input_extra.get("totals"))

    # Update header
    document_date = _parse_iso_date(data.get("document_date", document.document_date))
    currency_id = data.get("currency_id", document.currency_id)
    if not currency_id:
        raise ApiError("CURRENCY_REQUIRED", "CURRENCY_REQUIRED", http_status=400)
    currency = db.query(Currency).filter(Currency.id == int(currency_id)).first()
    if not currency:
        raise ApiError("CURRENCY_NOT_FOUND", "CURRENCY_NOT_FOUND", http_status=404)

    discount_input = data
    if not isinstance(data.get("extra_info"), dict):
        discount_input = {
            **data,
            "extra_info": _sanitize_extra_info_for_invoice_type_change(
                document.extra_info or {}, inv_type, _old_document_type,
            ),
        }
    validate_invoice_line_totals(
        discount_input, data.get("lines") or [], currency,
        db=db, business_id=int(document.business_id), invoice_type=inv_type,
    )
    if inv_type != _old_document_type:
        document.document_type = inv_type
    document.document_date = document_date
    document.currency_id = int(currency_id)
    # به‌روزرسانی وضعیت پیش‌فاکتور
    if "is_proforma" in data:
        _new_is_proforma = bool(data.get("is_proforma", False))
        if _new_is_proforma != _old_is_proforma:
            from app.services.tax_reference_service import validate_invoice_proforma_change_for_tax

            validate_invoice_proforma_change_for_tax(
                document,
                old_is_proforma=_old_is_proforma,
                new_is_proforma=_new_is_proforma,
            )
        document.is_proforma = _new_is_proforma
    # به‌روزرسانی پروژه
    if "project_id" in data:
        project_id = data.get("project_id")
        if project_id:
            from adapters.db.models.project import Project
            project = db.query(Project).filter(
                and_(Project.id == project_id, Project.business_id == document.business_id, Project.is_active == True)
            ).first()
            if not project:
                raise ApiError("PROJECT_NOT_FOUND", "PROJECT_NOT_FOUND", http_status=404)
        document.project_id = project_id
    if isinstance(data.get("extra_info"), dict) or data.get("extra_info") is None:
        # merge extra_info: ابتدا old_extra را کپی کن، سپس new_extra را merge کن
        old_extra = dict(document.extra_info) if document.extra_info else {}
        new_extra = dict(data.get("extra_info") or {})
        dd_top = data.get("due_date")
        if dd_top is not None and str(dd_top).strip():
            try:
                ds = str(dd_top).replace("Z", "+00:00")
                if "T" in ds:
                    ds = ds.split("T")[0]
                new_extra["due_date"] = _parse_iso_date(ds).isoformat()
            except Exception:
                pass
        # merge کردن: new_extra فیلدهای old_extra را override می‌کند؛ نرمال‌سازی برای ذخیره یکسان
        header_for_storage = {**old_extra, **new_extra}
        incoming_totals = header_for_storage.get("totals")
        if isinstance(incoming_totals, dict) and SALES_RECEIVABLE_TOTAL_KEY in incoming_totals:
            header_for_storage["totals"] = {
                key: value for key, value in incoming_totals.items()
                if key != SALES_RECEIVABLE_TOTAL_KEY
            }
        merged_extra = _normalize_document_extra_info_for_storage(header_for_storage)
        if inv_type != _old_document_type:
            merged_extra = _sanitize_extra_info_for_invoice_type_change(
                merged_extra, inv_type, _old_document_type
            )
        document.extra_info = merged_extra
    # پیش‌فاکتور: با برگشت از قطعی، اسناد دریافت/پرداخت و هزینه/درآمد پیوندی حذف می‌شوند؛ لینک‌ها از extra حذف می‌گردد
    if not _old_is_proforma and document.is_proforma:
        _delete_invoice_linked_side_documents(
            db,
            receipt_payment_ids=_old_receipt_payment_ids,
            expense_income_ids=_old_expense_income_ids,
            change_payment_id=_old_change_payment_id,
        )
    if document.is_proforma:
        _strip_invoice_side_document_links_from_document(document)
    if isinstance(data.get("description"), str) or data.get("description") is None:
        if data.get("description") is not None:
            document.description = data.get("description")

    if "code" in data:
        new_code = str(data.get("code") or "").strip()
        if not new_code:
            raise ApiError("CODE_REQUIRED", "CODE_REQUIRED", http_status=400)
        if not re.match(r"^[A-Za-z0-9_-]+$", new_code):
            raise ApiError("INVALID_DOCUMENT_CODE", "INVALID_DOCUMENT_CODE",
                http_status=400,
            )
        if new_code != (document.code or ""):
            dup = (
                db.query(Document)
                .filter(
                    Document.business_id == document.business_id,
                    Document.code == new_code,
                    Document.id != document.id,
                )
                .first()
            )
            if dup:
                raise ApiError("DUPLICATE_DOCUMENT_CODE", "DUPLICATE_DOCUMENT_CODE",
                    http_status=400,
                )
            document.code = new_code

    # آزادسازی instance های قبلی این فاکتور (برای کالاهای یونیک)
    # قبل از حذف سطرها، instance های sold شده توسط این فاکتور را به حالت available برمی‌گردانیم
    from adapters.db.models.product_instance import ProductInstance
    try:
        old_invoice_lines = db.query(InvoiceItemLine).filter(
            InvoiceItemLine.document_id == document.id
        ).all()
        
        for old_line in old_invoice_lines:
            if old_line.extra_info:
                selected_ids = old_line.extra_info.get("selected_instance_ids")
                if selected_ids and isinstance(selected_ids, list):
                    # آزاد کردن instance هایی که به این فاکتور اختصاص داده شده بودند
                    db.query(ProductInstance).filter(
                        and_(
                            ProductInstance.id.in_([int(x) for x in selected_ids]),
                            ProductInstance.business_id == document.business_id,
                            ProductInstance.current_invoice_id == document.id,
                        )
                    ).update(
                        {
                            "status": "available",
                            "current_invoice_id": None,
                        },
                        synchronize_session=False
                    )
        if _old_document_type == INVOICE_SALES_RETURN:
            for old_line in old_invoice_lines:
                extra_old = extra_info_dict(old_line.extra_info)
                returned_ids = extra_old.get("selected_instance_ids") or extra_old.get("returned_from_instance_ids")
                if returned_ids and isinstance(returned_ids, list):
                    db.query(ProductInstance).filter(
                        and_(
                            ProductInstance.id.in_([int(x) for x in returned_ids]),
                            ProductInstance.business_id == document.business_id,
                            ProductInstance.product_id == old_line.product_id,
                            ProductInstance.status == "available",
                        )
                    ).update(
                        {"status": "sold", "warehouse_id": None},
                        synchronize_session=False,
                    )
        db.flush()
    except Exception as e:
        # اگر خطایی رخ داد، فقط log می‌کنیم و ادامه می‌دهیم
        logger.warning(f"Failed to release instances for invoice {document.id}: {e}")
    
    _old_invoice_product_ids = _distinct_product_ids_for_invoice(db, int(document.id))
    _previous_sales_ar_effect = _previous_sales_ar_effect_for_update(
        db,
        int(document.business_id),
        document,
        old_document_type=_old_document_type,
        was_proforma=_old_is_proforma,
        linked_receipt_payment_ids=_old_receipt_payment_ids,
    )

    # Recreate lines: حذف سطرهای حسابداری و اقلام فاکتور و بازایجاد
    from app.services.fixed_asset_service import assert_invoice_capital_assets_rebuildable

    assert_invoice_capital_assets_rebuildable(db, int(document.business_id), int(document.id))
    _procurement_receipt_stock = []
    for old_line in db.query(InvoiceItemLine).filter(InvoiceItemLine.document_id == document.id).all():
        old_info = dict(old_line.extra_info or {})
        if old_info.get("procurement_stocked_on_receipt") or old_info.get("procurement_skip_inventory"):
            _procurement_receipt_stock.append(
                {
                    "product_id": int(old_line.product_id),
                    "order_line_id": old_info.get("procurement_order_line_id"),
                    "skip": bool(old_info.get("procurement_skip_inventory")) and not old_info.get("procurement_stocked_on_receipt"),
                }
            )
    db.query(DocumentLine).filter(DocumentLine.document_id == document.id).delete(synchronize_session=False)
    db.query(InvoiceItemLine).filter(InvoiceItemLine.document_id == document.id).delete(synchronize_session=False)

    lines_input: List[Dict[str, Any]] = list(data.get("lines") or [])
    if not lines_input:
        raise ApiError("LINES_REQUIRED", "LINES_REQUIRED", http_status=400)
    _apply_expired_sale_confirm_permission(
        inv_type,
        lines_input,
        user_can_confirm_expired_sale=user_can_confirm_expired_sale,
    )

    if inv_type == INVOICE_PRODUCTION:
        prod_extra = dict(data.get("extra_info") or document.extra_info or {})
        explicit_operations_total = (
            isinstance(data.get("extra_info"), dict)
            and "production_operations_total" in data["extra_info"]
        )
        operations_total = _parse_production_operations_total(
            prod_extra.get("production_operations_total")
        )
        if (
            _new_production_order_id == _old_production_order_id
            and not explicit_operations_total
            and (document.extra_info or {}).get("production_operations_total") is not None
        ):
            operations_total = _parse_production_operations_total(
                (document.extra_info or {}).get("production_operations_total")
            )
            prod_extra["production_operations_total"] = float(operations_total or 0)
        if (
            _new_production_order_id is not None
            and not explicit_operations_total
            and (
                _new_production_order_id != _old_production_order_id
                or operations_total is None
                or operations_total <= 0
            )
        ):
            from adapters.db.models.production_order import ProductionOrder
            from app.services.production_order_service import suggested_operations_total_for_order

            linked_order = db.query(ProductionOrder).filter(
                ProductionOrder.id == _new_production_order_id,
                ProductionOrder.business_id == int(document.business_id),
            ).first()
            if linked_order:
                primary_output_qty = sum(
                    (Decimal(str(line.get("quantity", 0) or 0)) for line in lines_input
                     if (line.get("extra_info") or {}).get("movement") == "in"
                     and int(line.get("product_id") or 0) == int(linked_order.product_id)),
                    Decimal("0"),
                )
                operations_total = suggested_operations_total_for_order(
                    db,
                    int(document.business_id),
                    _new_production_order_id,
                    primary_output_qty,
                )
                prod_extra["production_operations_total"] = float(operations_total)
                data["extra_info"] = prod_extra
        _validate_production_invoice_lines(
            db, int(document.business_id), lines_input, prod_extra, exclude_document_id=int(document.id)
        )
        _attach_production_order_to_invoice_lines(lines_input, prod_extra)
        _attach_production_order_lots_to_invoice_lines(
            db, int(document.business_id), lines_input, prod_extra
        )
    else:
        non_production_extra = data.get("extra_info")
        if not isinstance(non_production_extra, dict):
            non_production_extra = document.extra_info or {}
        data["extra_info"] = _strip_production_order_metadata(
            lines_input,
            non_production_extra,
        )

    _stamp_movement_on_invoice_lines(inv_type, lines_input)

    # Inventory decoupled from invoices
    movement_hint, _ = _movement_from_type(inv_type)

    # Resolve and annotate inventory tracking for all lines
    all_product_ids = [int(ln.get("product_id")) for ln in lines_input if ln.get("product_id")]
    track_map: Dict[int, bool] = {}
    item_type_map: Dict[int, Any] = {}
    if all_product_ids:
        for pid, tracked, item_type in db.query(
            Product.id, Product.track_inventory, Product.item_type
        ).filter(
            Product.business_id == document.business_id,
            Product.id.in_(all_product_ids),
        ).all():
            track_map[int(pid)] = bool(tracked)
            item_type_map[int(pid)] = item_type
    product_tax_map = _build_product_tax_snapshot_map(db, document.business_id, all_product_ids)

    for ln in lines_input:
        pid = ln.get("product_id")
        if not pid:
            continue
        info = dict(ln.get("extra_info") or {})
        info["inventory_tracked"] = bool(track_map.get(int(pid), False))
        item_type = item_type_map.get(int(pid))
        if item_type is not None:
            info["item_type"] = getattr(item_type, "value", item_type)
        tax_meta = product_tax_map.get(int(pid))
        if tax_meta:
            snapshot = {k: v for k, v in tax_meta.items() if v is not None}
            snapshot["captured_at"] = datetime.utcnow().isoformat()
            info["tax_snapshot"] = snapshot
        ln["extra_info"] = info
    from app.services.fixed_asset_service import prepare_invoice_capital_lines

    prepare_invoice_capital_lines(
        db,
        int(document.business_id),
        inv_type,
        lines_input,
        existing_invoice_id=int(document.id),
    )
    _doc_ex_work = dict(document.extra_info or {})
    # A full rewrite can inherit a legacy header or derive new references from production data.
    validate_invoice_warehouse_ownership(db, business_id, _doc_ex_work, lines_input)
    _apply_invoice_missing_line_warehouse_policy(
        db,
        int(document.business_id),
        lines_input,
        _doc_ex_work,
        bool(document.is_proforma),
        _is_inventory_posting_enabled({"extra_info": _doc_ex_work}),
    )
    document.extra_info = _normalize_document_extra_info_for_storage(_doc_ex_work)
    flag_modified(document, "extra_info")
    if isinstance(data.get("extra_info"), dict) and _int_or_none(_doc_ex_work.get("warehouse_id")) is not None:
        de = dict(data["extra_info"])
        if _int_or_none(de.get("warehouse_id")) is None:
            de["warehouse_id"] = _doc_ex_work.get("warehouse_id")
            data["extra_info"] = de
    # انتخاب انبار در مرحله فاکتور الزامی نیست

    try:
        from app.services.invoice_global_discount_service import apply_global_discount_to_invoice_payload

        global_discount_applied = apply_global_discount_to_invoice_payload(
            db, int(document.business_id), inv_type, lines_input, data
        )
    except ApiError:
        raise
    except Exception:
        logger.exception("invoice_global_discount_failed_update")
        raise ApiError("GLOBAL_DISCOUNT_ERROR", "GLOBAL_DISCOUNT_ERROR",
            http_status=400,
        )

    from app.services.invoice_line_unit_price_guard import validate_invoice_lines_unit_price_policy

    validate_invoice_lines_unit_price_policy(
        db,
        int(document.business_id),
        inv_type,
        int(currency_id),
        lines_input,
        user_can_change_invoice_unit_price,
    )

    if not document.is_proforma and inv_type in {
        INVOICE_SALES,
        INVOICE_SALES_RETURN,
        INVOICE_PURCHASE,
        INVOICE_PURCHASE_RETURN,
    }:
        person_id_required = _person_id_from_header(
            {"extra_info": document.extra_info or {}, **(data or {})}
        )
        if not person_id_required:
            raise ApiError("PERSON_REQUIRED", "PERSON_REQUIRED",
                http_status=400,
            )

    header_for_costing = data if data else {"extra_info": document.extra_info}
    post_inventory_update: bool = _is_inventory_posting_enabled(header_for_costing)

    created_invoice_lines: List[tuple[InvoiceItemLine, Dict[str, Any]]] = []
    for line in lines_input:
        product_id = line.get("product_id")
        qty = Decimal(str(line.get("quantity", 0) or 0))
        if not product_id or qty <= 0:
            raise ApiError("INVALID_LINE", "INVALID_LINE", http_status=400)
        extra_info = dict(line.get("extra_info") or {})
        extra_info = _ensure_unique_sales_return_instances(
            db,
            int(document.business_id),
            int(product_id),
            extra_info,
            int(qty),
            inv_type,
            source_invoice_id=(extra_info_dict(document.extra_info).get("returned_from_invoice_id")
                               or extra_info_dict(document.extra_info).get("copy_from_invoice_id")),
            document_date=document.document_date,
        )
        extra_info = _normalize_unique_instance_ids(extra_info)
        line["extra_info"] = extra_info

        # اعتبارسنجی selected_instance_ids برای کالاهای یونیک
        selected_instance_ids = extra_info.get("selected_instance_ids")
        if selected_instance_ids:
            _validate_selected_instances(
                db,
                document.business_id,
                int(product_id),
                selected_instance_ids,
                int(qty),
                inv_type,
                allow_expired_confirm=bool(
                    extra_info.get("allow_expired_lot_sale") or extra_info.get("manager_confirm_expired")
                ),
                document_date=document.document_date,
            )

        _validate_invoice_line_custom_attributes(db, document.business_id, line)

        item_line = InvoiceItemLine(
            document_id=document.id,
            product_id=int(product_id),
            quantity=qty,
            description=line.get("description"),
            extra_info=extra_info,
        )
        db.add(item_line)
        created_invoice_lines.append((item_line, line))
    db.flush()
    _restore_procurement_receipt_stock_flags(created_invoice_lines, _procurement_receipt_stock)
    db.flush()
    _persist_invoice_variant_allocations(db, int(document.business_id), created_invoice_lines)

    # Accounting lines if finalized
    if not document.is_proforma:
        header_extra = dict(data.get("extra_info") or document.extra_info or {})
        if inv_type in (INVOICE_PURCHASE, INVOICE_PURCHASE_RETURN):
            from app.services.purchase_accounting_service import stamp_purchase_accounting_mode_on_extra_info

            header_extra = stamp_purchase_accounting_mode_on_extra_info(
                db, int(document.business_id), header_extra
            )
        header_for_accounts: Dict[str, Any] = {
            "invoice_type": inv_type,
            "business_id": int(document.business_id),
            "extra_info": header_extra,
            **(data or {}),
        }
        accounts = _resolve_accounts_for_invoice(db, header_for_accounts)
        totals = {}
        if global_discount_applied or has_input_totals:
            totals = dict(header_extra.get("totals") or {})
        if not totals:
            totals = _extract_totals_from_lines(lines_input)
        header_extra["totals"] = totals
        if data.get("loyalty_redemption_points") is None:
            cc_prev = dict(header_extra.get("customer_club") or {})
            cc_prev.pop("redeem_points_requested", None)
            cc_prev.pop("redeem_discount_amount", None)
            if cc_prev:
                header_extra["customer_club"] = cc_prev
            else:
                header_extra.pop("customer_club", None)
        try:
            from app.services.customer_club_service import maybe_apply_loyalty_redemption_to_invoice_payload

            pid_for_club = _person_id_from_header({"extra_info": header_extra})
            club_discount_applied = maybe_apply_loyalty_redemption_to_invoice_payload(
                db,
                int(document.business_id),
                inv_type,
                bool(document.is_proforma),
                int(pid_for_club) if pid_for_club else None,
                totals,
                header_extra,
                data,
                user_id,
                invoice_lines=lines_input,
                document_id=int(document.id),
            )
        except ApiError:
            raise
        from app.services.invoice_adjustments_service import (
            merge_invoice_adjustments_into_header_extra,
            add_adjustment_document_lines,
        )

        merge_invoice_adjustments_into_header_extra(db, int(document.business_id), inv_type, header_extra)
        totals = dict(header_extra.get("totals") or {})
        totals.pop(SALES_RECEIVABLE_TOTAL_KEY, None)
        total_with_tax = total_with_tax_from_totals_dict(totals)
        _adj_extra_hdr = dict(header_extra)
        ex_merge = dict(document.extra_info or {})
        if isinstance(header_extra, dict):
            if header_extra.get("global_discount"):
                ex_merge["global_discount"] = header_extra["global_discount"]
            else:
                ex_merge.pop("global_discount", None)
        # Match CREATE's JSON number format while retaining Decimal for accounting.
        ex_merge["totals"] = {
            key: float(value) if isinstance(value, Decimal) else value
            for key, value in totals.items()
        }
        if club_discount_applied:
            ex_merge["totals"][SALES_RECEIVABLE_TOTAL_KEY] = str(total_with_tax)
        if "invoice_adjustments" in header_extra:
            ex_merge["invoice_adjustments"] = header_extra["invoice_adjustments"]
        else:
            ex_merge.pop("invoice_adjustments", None)
        if header_extra.get("purchase_accounting_mode"):
            ex_merge["purchase_accounting_mode"] = header_extra["purchase_accounting_mode"]
        if "customer_club" in header_extra:
            ex_merge["customer_club"] = header_extra["customer_club"]
        elif "customer_club" in ex_merge and data.get("loyalty_redemption_points") is None:
            cc_m = dict(ex_merge.get("customer_club") or {})
            cc_m.pop("redeem_points_requested", None)
            cc_m.pop("redeem_discount_amount", None)
            if cc_m:
                ex_merge["customer_club"] = cc_m
            else:
                ex_merge.pop("customer_club", None)
        document.extra_info = _normalize_document_extra_info_for_storage(ex_merge)
        flag_modified(document, "extra_info")

        gross = Decimal(str(totals.get("gross", 0)))
        discount = Decimal(str(totals.get("discount", 0)))
        net = gross - discount
        tax = Decimal(str(totals.get("tax", 0)))
        person_id = _person_id_from_header({"extra_info": header_extra})
        person_id = _resolve_and_validate_person_id(db, document.business_id, person_id)

        if inv_type == INVOICE_SALES and person_id:
            header_extra = _validate_and_apply_sales_credit_checks(
                db,
                int(document.business_id),
                fiscal_year,
                int(person_id),
                totals,
                header_extra,
                data,
                previous_ar_effect=_previous_sales_ar_effect,
            )
            if header_extra.get("warnings"):
                ex_merge_warn = dict(document.extra_info or {})
                ex_merge_warn["warnings"] = header_extra["warnings"]
                document.extra_info = _normalize_document_extra_info_for_storage(ex_merge_warn)
                flag_modified(document, "extra_info")

        # inventory/COGS handled in warehouse posting

        if inv_type == INVOICE_SALES:
            if person_id:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["person"].id,
                    person_id=person_id,
                    debit=total_with_tax,
                    credit=Decimal(0),
                    description=document.description,
                ))
            _add_sales_revenue_document_lines(
                db,
                document_id=int(document.id),
                accounts=accounts,
                lines_input=lines_input,
                gross=gross,
            )
            # تخفیفات فروش
            if discount > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["sales_discount"].id,
                    debit=discount,
                    credit=Decimal(0),
                    description="تخفیفات فروش",
                ))
            if tax > 0:
                db.add(DocumentLine(document_id=document.id, account_id=accounts["vat_out"].id, debit=Decimal(0), credit=tax, description="مالیات خروجی"))
            add_adjustment_document_lines(
                db,
                business_id=int(document.business_id),
                document_id=int(document.id),
                invoice_type=inv_type,
                accounts=accounts,
                header_extra=_adj_extra_hdr,
            )
            # COGS/Inventory by warehouse posting
            # فروش اقساطی (ثبت سود تحقق‌نیافته و افزایش AR)
            plan_dict, total_interest = _compute_installment_plan(total_with_tax, header_extra, document.document_date)
            if plan_dict:
                # merge extra_info to include plan (preserve links)
                ex_old = document.extra_info or {}
                ex_new = dict(ex_old)
                ex_new["installment_plan"] = plan_dict
                document.extra_info = _normalize_document_extra_info_for_storage(ex_new)
                if total_interest > 0:
                    if person_id:
                        db.add(DocumentLine(
                            document_id=document.id,
                            account_id=accounts["person"].id,
                            person_id=person_id,
                            debit=total_interest,
                            credit=Decimal(0),
                            description="سود کل اقساط افزوده به دریافتنی",
                            extra_info={"installment": True, "side": "person", "person_id": person_id},
                        ))
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=accounts["unearned_installment_profit"].id,
                        debit=Decimal(0),
                        credit=total_interest,
                        description="سود تحقق‌نیافته فروش اقساطی",
                        extra_info={"installment": True},
                    ))
        elif inv_type == INVOICE_SALES_RETURN:
            if person_id:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["person"].id,
                    person_id=person_id,
                    debit=Decimal(0),
                    credit=total_with_tax,
                    description=document.description,
                ))
            _add_sales_return_revenue_document_lines(
                db,
                document_id=int(document.id),
                accounts=accounts,
                lines_input=lines_input,
                gross=gross,
            )
            # برگشت تخفیفات فروش
            if discount > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["sales_discount"].id,
                    debit=Decimal(0),
                    credit=discount,
                    description="برگشت تخفیفات فروش",
                ))
            if tax > 0:
                # تعدیل VAT خروجی فاکتور فروش
                db.add(DocumentLine(document_id=document.id, account_id=accounts["vat_out"].id, debit=tax, credit=Decimal(0), description="تعدیل VAT برگشت از فروش"))
            # Inventory/COGS handled in warehouse posting
        elif inv_type == INVOICE_PURCHASE:
            _purchase_mode_upd = (header_extra.get("purchase_accounting_mode") or "").strip()
            _apply_purchase_invoice_accounting(
                db,
                business_id=int(document.business_id),
                document_id=int(document.id),
                purchase_mode=_purchase_mode_upd,
                accounts=accounts,
                lines_input=lines_input,
                person_id=person_id,
                tax=tax,
                total_with_tax=total_with_tax,
                description=document.description,
                invoice_type=inv_type,
                header_extra=_adj_extra_hdr,
            )
        elif inv_type == INVOICE_PURCHASE_RETURN:
            _purchase_mode_upd = (header_extra.get("purchase_accounting_mode") or "").strip()
            _apply_purchase_return_inventory_credits(
                db,
                document_id=int(document.id),
                purchase_mode=_purchase_mode_upd,
                accounts=accounts,
                lines_input=lines_input,
            )
            # برگشت تخفیفات خرید
            if discount > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["purchase_discount"].id,
                    debit=discount,
                    credit=Decimal(0),
                    description="برگشت تخفیفات خرید",
                ))
            # تعدیل VAT ورودی
            if tax > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["vat_in"].id,
                    debit=Decimal(0),
                    credit=tax,
                    description="تعدیل VAT ورودی",
                ))
            # طرف‌شخص (کاهش بدهی)
            if person_id:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["person"].id,
                    person_id=person_id,
                    debit=total_with_tax,
                    credit=Decimal(0),
                    description=document.description,
                ))
        elif inv_type == INVOICE_DIRECT_CONSUMPTION:
            # محاسبه COGS برای مصرف مستقیم
            total_cogs = _extract_cogs_total_for_invoice(lines_input)
            
            if total_cogs > 0:
                # بدهکار: هزینه مصرف مستقیم
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["direct_consumption"].id,
                    debit=total_cogs,
                    credit=Decimal(0),
                    description="هزینه مصرف مستقیم کالا",
                ))
                
                # بستانکار: موجودی کالا
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["inventory"].id,
                    debit=Decimal(0),
                    credit=total_cogs,
                    description="خروج کالا از موجودی (مصرف مستقیم)",
                ))
        elif inv_type == INVOICE_WASTE:
            # محاسبه COGS برای ضایعات
            total_cogs = _extract_cogs_total_for_invoice(lines_input)
            
            if total_cogs > 0:
                # بدهکار: هزینه ضایعات
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=_waste_expense_account_id(db, int(document.business_id), accounts),
                    debit=total_cogs,
                    credit=Decimal(0),
                    description="هزینه کسری و ضایعات کالا",
                ))
                
                # بستانکار: موجودی کالا
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["inventory"].id,
                    debit=Decimal(0),
                    credit=total_cogs,
                    description="خروج کالا از موجودی (ضایعات)",
                ))
        elif inv_type == INVOICE_PRODUCTION:
            # جداسازی خطوط ورودی و خروجی
            out_lines = [ln for ln in lines_input if (ln.get("extra_info") or {}).get("movement") == "out"]
            in_lines = [ln for ln in lines_input if (ln.get("extra_info") or {}).get("movement") == "in"]
            posting_header = header_extra
            if _try_plugin_production_posting(
                db, document, int(document.business_id), accounts, header_extra, out_lines, in_lines, created_invoice_lines
            ):
                out_lines = []
                in_lines = []
                posting_header = {}
            
            # محاسبه COGS برای مواد اولیه (خروج)
            total_materials_cost = _extract_cogs_total_for_invoice(out_lines)

            # هزینه عملیات/سربار تولید (در صورت ارسال از UI)
            operations_total_raw = (posting_header or {}).get("production_operations_total", 0)
            try:
                operations_total = Decimal(str(operations_total_raw or 0))
            except Exception:
                operations_total = Decimal(0)
            
            # محاسبه مجموع هزینه تمام‌شده (مواد اولیه + هزینه عملیات)
            total_production_cost = total_materials_cost + operations_total
            
            # محاسبه مجموع تعداد محصولات نهایی برای توزیع هزینه
            total_output_quantity = Decimal(0)
            for line in in_lines:
                qty = Decimal(str(line.get("quantity", 0) or 0))
                if qty > 0:
                    total_output_quantity += qty
            
            # محاسبه هزینه محصول نهایی (ورود)
            # ابتدا بررسی می‌کنیم که آیا cost_price دستی ارسال شده است یا نه
            total_finished_cost = Decimal(0)
            total_manual_cost = Decimal(0)  # مجموع هزینه‌های دستی
            remaining_quantity = Decimal(0)  # مجموع تعداد محصولاتی که cost_price دستی ندارند
            
            # مرحله 1: محاسبه هزینه‌های دستی (cost_price از extra_info)
            for line in in_lines:
                extra_info = line.get("extra_info") or {}
                qty = Decimal(str(line.get("quantity", 0) or 0))
                if qty <= 0:
                    continue
                
                if _positive_production_unit_cost(extra_info) is not None:
                    # استفاده از cost_price دستی
                    cost_line = qty * _positive_production_unit_cost(extra_info)
                    total_manual_cost += cost_line
                    total_finished_cost += cost_line
                else:
                    # این خط نیاز به محاسبه خودکار دارد
                    remaining_quantity += qty
            
            # مرحله 2: محاسبه خودکار برای خطوطی که cost_price ندارند
            if remaining_quantity > 0:
                remaining_cost = total_production_cost - total_manual_cost
                if remaining_cost < 0:
                    remaining_cost = Decimal(0)
                cost_per_unit = remaining_cost / remaining_quantity if remaining_quantity > 0 else Decimal(0)
                
                for line in in_lines:
                    extra_info = dict(line.get("extra_info") or {})
                    qty = Decimal(str(line.get("quantity", 0) or 0))
                    if qty > 0 and _positive_production_unit_cost(extra_info) is None:
                        cost_line = qty * cost_per_unit
                        total_finished_cost += cost_line
                        extra_info["cost_price"] = float(cost_per_unit)
                        line["extra_info"] = extra_info
            
            # مرحله 3: اعتبارسنجی توازن WIP
            # اگر همه خطوط cost_price دستی دارند، باید بررسی کنیم که توازن برقرار است
            if remaining_quantity == 0 and total_output_quantity > 0:
                # همه خطوط cost_price دستی دارند
                total_wip_debit = total_materials_cost + operations_total
                total_wip_credit = total_finished_cost
                balance_diff = abs(total_wip_debit - total_wip_credit)
                tolerance = Decimal("0.01")
                
                if balance_diff > tolerance:
                    # توازن برقرار نیست، باید cost_price را اصلاح کنیم
                    # محاسبه خودکار بر اساس کل هزینه و تعداد کل
                    cost_per_unit = total_production_cost / total_output_quantity if total_output_quantity > 0 else Decimal(0)
                    total_finished_cost = Decimal(0)
                    for line in in_lines:
                        qty = Decimal(str(line.get("quantity", 0) or 0))
                        if qty > 0:
                            total_finished_cost += qty * cost_per_unit
                            extra_info = dict(line.get("extra_info") or {})
                            extra_info["cost_price"] = float(cost_per_unit)
                            line["extra_info"] = extra_info
            
            # اعتبارسنجی نهایی توازن WIP
            total_wip_debit = total_materials_cost + operations_total
            total_wip_credit = total_finished_cost
            balance_diff = abs(total_wip_debit - total_wip_credit)
            tolerance = Decimal("0.01")
            
            if balance_diff > tolerance:
                # اگر هنوز توازن برقرار نیست، خطا می‌دهیم
                raise ApiError("PRODUCTION_COST_MISMATCH", "PRODUCTION_COST_MISMATCH",
                    http_status=400
                )
            
            # ثبت حسابداری برای مواد اولیه (خروج)
            if total_materials_cost > 0:
                # بدهکار: WIP
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["wip"].id,
                    debit=total_materials_cost,
                    credit=Decimal(0),
                    description="انتقال مواد اولیه به WIP",
                ))
                
                # بستانکار: موجودی کالا
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["inventory"].id,
                    debit=Decimal(0),
                    credit=total_materials_cost,
                    description="خروج مواد اولیه از موجودی",
                ))

            # ثبت حسابداری هزینه عملیات/سربار تولید: بدهکار WIP / بستانکار حساب سربار
            if operations_total > 0:
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["wip"].id,
                    debit=operations_total,
                    credit=Decimal(0),
                    description="هزینه عملیات تولید (انتقال به WIP)",
                    extra_info={"source": "production_operations"},
                ))
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["production_overhead"].id,
                    debit=Decimal(0),
                    credit=operations_total,
                    description="هزینه عملیات/سربار تولید",
                    extra_info={"source": "production_operations"},
                ))
            
            # ثبت حسابداری برای محصول نهایی (ورود)
            if total_finished_cost > 0:
                # بدهکار: موجودی کالا
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["inventory"].id,
                    debit=total_finished_cost,
                    credit=Decimal(0),
                    description="ورود محصول نهایی به موجودی",
                ))
                
                # بستانکار: WIP
                db.add(DocumentLine(
                    document_id=document.id,
                    account_id=accounts["wip"].id,
                    debit=Decimal(0),
                    credit=total_finished_cost,
                    description="انتقال محصول نهایی از WIP",
                ))
            _sync_payload_cost_price_to_item_lines(created_invoice_lines)
            _fill_blank_production_output_prices(created_invoice_lines)

        # --- پورسانت فروشنده/بازاریاب (به‌صورت تکمیلی) ---
        if inv_type in (INVOICE_SALES, INVOICE_SALES_RETURN):
            seller_id, commission_amount = _calculate_seller_commission(db, inv_type, header_extra, totals)
            if seller_id and commission_amount > 0:
                commission_expense = _get_fixed_account_by_code(db, "70702")
                seller_payable = _get_fixed_account_by_code(db, "20201")
                if inv_type == INVOICE_SALES:
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=commission_expense.id,
                        debit=commission_amount,
                        credit=Decimal(0),
                        description="هزینه پورسانت فروش",
                    ))
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=seller_payable.id,
                        person_id=int(seller_id),
                        debit=Decimal(0),
                        credit=commission_amount,
                        description="بابت پورسانت فروشنده/بازاریاب",
                        extra_info={"seller_id": int(seller_id)},
                    ))
                else:
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=seller_payable.id,
                        person_id=int(seller_id),
                        debit=commission_amount,
                        credit=Decimal(0),
                        description="تعدیل پورسانت فروشنده بابت برگشت از فروش",
                        extra_info={"seller_id": int(seller_id)},
                    ))
                    db.add(DocumentLine(
                        document_id=document.id,
                        account_id=commission_expense.id,
                        debit=Decimal(0),
                        credit=commission_amount,
                        description="تعدیل هزینه پورسانت",
                    ))

    # پردازش تراکنش‌های پرداخت (مشابه create_invoice) — جدا از بازنویسی اقلام
    _sync_invoice_linked_payments(
        db,
        document=document,
        user_id=user_id,
        invoice_type=inv_type,
        old_document_type=_old_document_type,
        data=data,
        old_change_payment_id=_old_change_payment_id,
    )

    # SessionLocal uses autoflush=False. Persist the replacement invoice lines before
    # _remove_old_invoice_warehouse_documents queries them to distinguish unchanged
    # receipts from actual quantity reductions.
    db.flush()

    try:
        _old_posted_warehouse_types = _remove_old_invoice_warehouse_documents(
            db,
            int(document.business_id),
            int(document.id),
            _old_warehouse_document_ids,
            user_id,
        )
        extra_wh = dict(document.extra_info) if document.extra_info else {}
        links_wh = dict(extra_wh.get("links") or {})
        links_wh.pop("warehouse_document_ids", None)
        extra_wh["links"] = links_wh
        document.extra_info = _normalize_document_extra_info_for_storage(extra_wh)
        flag_modified(document, "extra_info")
        db.flush()

        if inv_type == INVOICE_PURCHASE and not document.is_proforma:
            from app.services.fixed_asset_service import sync_capital_assets_from_purchase_invoice

            sync_capital_assets_from_purchase_invoice(
                db, int(document.business_id), document, user_id
            )

        if not document.is_proforma:
            _post_warehouse_types_for_rebuild = set(_old_posted_warehouse_types)
            if inv_type != _old_document_type and _post_warehouse_types_for_rebuild:
                # A type change can switch the replacement from receipt to issue (or vice
                # versa); preserve the prior finalized state for the replacement movement.
                _post_warehouse_types_for_rebuild.update({"issue", "receipt"})
            _create_warehouse_documents_for_invoice(
                db,
                int(document.business_id),
                document,
                user_id,
                lines_input,
                inv_type,
                stock_exclude_warehouse_document_ids=_old_warehouse_document_ids,
                post_warehouse_document_types=_post_warehouse_types_for_rebuild,
            )
    except ApiError:
        raise
    except Exception as ex:
        logger.exception("invoice update warehouse sync failed for document %s: %s", document.id, ex)
        raise ApiError("WAREHOUSE_SYNC_FAILED", "WAREHOUSE_SYNC_FAILED",
            http_status=409,
        )

    if not document.is_proforma and (
        _old_document_type == INVOICE_PRODUCTION or inv_type == INVOICE_PRODUCTION
    ):
        try:
            from app.services.production_order_service import refresh_production_order_actual_costs

            new_order_id = _new_production_order_id if inv_type == INVOICE_PRODUCTION else None
            for production_order_id in sorted({
                order_id for order_id in (_old_production_order_id, new_order_id)
                if order_id is not None
            }):
                refresh_production_order_actual_costs(
                    db, int(document.business_id), production_order_id
                )
        except ApiError:
            raise
        except Exception as cost_ex:
            logger.exception(
                "production order costing refresh on update failed doc_id=%s err=%s",
                document.id,
                cost_ex,
            )
            raise ApiError("PRODUCTION_COSTING_REFRESH_FAILED", "PRODUCTION_COSTING_REFRESH_FAILED",
                http_status=409,
            ) from cost_ex

    if not document.is_proforma:
        db.flush()
        from app.services.invoice_purchase_price_snapshot_service import (
            stamp_document_purchase_price_snapshots,
        )

        stamp_document_purchase_price_snapshots(db, document, overwrite=False)
        _replace_zero_sales_purchase_snapshots_with_inventory_cost(db, document)

    if not document.is_proforma:
        db.flush()
        from adapters.db.models.business import Business as _BizForPriceSyncU
        _biz_ps_u = db.query(_BizForPriceSyncU).filter(_BizForPriceSyncU.id == document.business_id).first()
        if _biz_ps_u:
            from app.services.invoice_product_price_sync_service import apply_invoice_product_price_sync
            apply_invoice_product_price_sync(db, _biz_ps_u, document, document.document_type)

    if not document.is_proforma:
        try:
            from app.services.invoice_profit_ledger_service import on_sales_invoice_document_finalized

            on_sales_invoice_document_finalized(db, int(document.id))
        except Exception as ledger_ex:
            logger.warning(
                "invoice profit ledger on update failed doc_id=%s err=%s",
                document.id,
                ledger_ex,
                exc_info=True,
            )

    if not document.is_proforma:
        try:
            _ledger_product_ids = sorted({
                int(x) for x in (_old_invoice_product_ids + _distinct_product_ids_for_invoice(db, int(document.id)))
                if x is not None
            })
            _refresh_inventory_chain_ledgers_if_needed(
                db,
                int(document.business_id),
                int(document.fiscal_year_id) if document.fiscal_year_id else None,
                inv_type,
                _old_document_type,
                _ledger_product_ids,
                is_proforma=False,
            )
        except Exception as inv_chain_u_ex:
            logger.warning(
                "inventory-chain ledger refresh on update failed doc_id=%s err=%s",
                document.id,
                inv_chain_u_ex,
                exc_info=True,
            )

    if not document.is_proforma:
        try:
            from app.services.customer_club_service import commit_loyalty_redemption_for_sales_invoice

            commit_loyalty_redemption_for_sales_invoice(db, document, user_id)
        except ApiError:
            raise

    if not document.is_proforma:
        try:
            from app.services.customer_club_service import sync_customer_club_for_invoice

            sync_customer_club_for_invoice(db, int(document.id))
        except Exception as club_ex:
            logger.warning(
                "customer_club sync on update failed doc_id=%s err=%s",
                document.id,
                club_ex,
                exc_info=True,
            )

    from app.services.invoice_fx_revaluation import apply_fx_revaluation_to_invoice_extra

    biz_fx = db.get(Business, int(document.business_id))
    if biz_fx is not None:
        try:
            ex_fx = apply_fx_revaluation_to_invoice_extra(
                db,
                biz_fx,
                document_currency_id=int(document.currency_id),
                document_date=document.document_date,
                extra_info=dict(document.extra_info or {}),
                data=data,
                user_can_select_fx_rate=user_can_select_fx_rate,
                registered_at_utc=datetime.now(timezone.utc),
            )
        except ApiError:
            raise
        except Exception:
            logger.exception("invoice_fx_revaluation apply failed (update)")
            raise ApiError("FX_REVALUATION_ERROR", "FX_REVALUATION_ERROR", http_status=400)
        document.extra_info = _normalize_document_extra_info_for_storage(ex_fx) or ex_fx
        flag_modified(document, "extra_info")

    if "tag_ids" in data:
        from app.services.invoice_tag_service import replace_document_invoice_tags

        replace_document_invoice_tags(
            db, int(document.business_id), int(document.id), data.get("tag_ids")
        )

    _validate_outgoing_stock_before_invoice_commit(
        db, int(document.business_id), document, inv_type, lines_input, data
    )

    # P2.5: قفل مبالغ پایه روی خطوط پس از تکمیل به‌روزرسانی فاکتور
    try:
        from app.services.document_line_fx_service import stamp_document_lines_fx_base

        stamp_document_lines_fx_base(
            db,
            document,
            business=biz_fx if "biz_fx" in locals() else None,
            only_missing=False,
            allow_infer=True,
        )
    except Exception:
        logger.exception("stamp_document_lines_fx_base failed (update) doc_id=%s", getattr(document, "id", None))
        raise ApiError("FX_BASE_STAMP_ERROR", "FX_BASE_STAMP_ERROR", http_status=400)

    db.commit()
    db.refresh(document)
    result = invoice_document_to_dict(db, document)
    
    # Invalidate cache بعد از به‌روزرسانی موفق فاکتور
    invalidate_invoices_cache(
        business_id=document.business_id,
        fiscal_year_id=document.fiscal_year_id,
        invoice_id=document.id,
        document_type=document.document_type,
        project_id=document.project_id
    )
    if _old_document_type != document.document_type:
        invalidate_invoices_cache(
            business_id=document.business_id,
            fiscal_year_id=document.fiscal_year_id,
            invoice_id=document.id,
            document_type=_old_document_type,
            project_id=document.project_id,
        )
    
    # همچنین اسناد عمومی را هم invalidate کن (چون فاکتورها از Document ارث‌بری دارند)
    from app.services.document_service import invalidate_documents_cache
    invalidate_documents_cache(
        business_id=document.business_id,
        fiscal_year_id=document.fiscal_year_id,
        document_type=document.document_type
    )
    if _old_document_type != document.document_type:
        invalidate_documents_cache(
            business_id=document.business_id,
            fiscal_year_id=document.fiscal_year_id,
            document_type=_old_document_type,
        )
    
    # اگر expense/income باشد، cache آن را هم invalidate کن
    if document.document_type in ['expense', 'income']:
        from app.services.expense_income_service import invalidate_expense_income_cache
        invalidate_expense_income_cache(
            business_id=document.business_id,
            fiscal_year_id=document.fiscal_year_id,
            document_id=document.id
        )

    try:
        from app.services.workflow.workflow_trigger_service import trigger_invoice_updated

        trigger_invoice_updated(
            db=db,
            business_id=int(document.business_id),
            document=document,
            user_id=user_id,
        )
    except Exception as wfe:
        logger.warning("invoice.updated workflow trigger failed: %s", wfe, exc_info=True)
    
    return result


def delete_invoice(db: Session, document_id: int, *, commit: bool = True) -> bool:
    """
    حذف یک فاکتور
    
    Args:
        db: جلسه دیتابیس
        document_id: شناسه سند فاکتور
    
    Returns:
        True در صورت موفقیت، False در غیر این صورت
    
    Raises:
        ApiError: در صورت عدم وجود سند، عدم امکان حذف، یا خطاهای دیگر
    """
    logger.info(f"[DELETE_INVOICE] ===== Starting delete process for invoice {document_id} =====")
    try:
        document_query = db.query(Document).filter(Document.id == document_id)
        document = document_query.first()
        if document is not None and document.document_type == INVOICE_PURCHASE:
            document = document_query.with_for_update(key_share=True).populate_existing().first()
        if not document:
            logger.error(f"[DELETE_INVOICE] Invoice {document_id} not found")
            raise ApiError("DOCUMENT_NOT_FOUND", "DOCUMENT_NOT_FOUND", http_status=404)
        
        logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Found document - code={document.code}, type={document.document_type}, business_id={document.business_id}")

        from app.services.fixed_asset_service import delete_invoice_capital_assets

        delete_invoice_capital_assets(db, int(document.business_id), int(document.id))
        
        # بررسی نوع سند
        if document.document_type not in SUPPORTED_INVOICE_TYPES:
            logger.error(f"[DELETE_INVOICE] Invoice {document_id}: Invalid document type {document.document_type}")
            raise ApiError("INVALID_DOCUMENT_TYPE", "INVALID_DOCUMENT_TYPE", http_status=400)

        _deleted_invoice_product_ids = _distinct_product_ids_for_invoice(
            db, int(document.id)
        )

        _deleted_production_order_id: Optional[int] = None
        if document.document_type == INVOICE_PRODUCTION:
            raw_order_id = (document.extra_info or {}).get("production_order_id")
            if raw_order_id is not None:
                try:
                    _deleted_production_order_id = int(raw_order_id)
                except (TypeError, ValueError) as exc:
                    raise ApiError("INVALID_PRODUCTION_ORDER", "INVALID_PRODUCTION_ORDER", http_status=409) from exc
                acquire_transaction_lock(
                    db,
                    f"production_order:{int(document.business_id)}:{_deleted_production_order_id}",
                )
        
        # 1) جلوگیری از حذف در سال مالی غیر جاری
        try:
            fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == document.fiscal_year_id).first()
            if fiscal_year is not None and getattr(fiscal_year, "is_last", False) is not True:
                raise ApiError("FISCAL_YEAR_LOCKED", "FISCAL_YEAR_LOCKED",
                    http_status=409,
                )
        except ApiError:
            raise
        except Exception:
            pass
        
        # 2) جلوگیری از حذف در صورت قفل بودن سند
        try:
            locked_flags = []
            if isinstance(document.extra_info, dict):
                locked_flags.append(bool(document.extra_info.get("locked")))
                locked_flags.append(bool(document.extra_info.get("is_locked")))
            if isinstance(document.developer_settings, dict):
                locked_flags.append(bool(document.developer_settings.get("locked")))
                locked_flags.append(bool(document.developer_settings.get("is_locked")))
            if any(locked_flags):
                raise ApiError("DOCUMENT_LOCKED", "DOCUMENT_LOCKED",
                    http_status=409,
                )
        except ApiError:
            raise
        except Exception:
            pass
        
        # 3) بررسی کارپوشه مودیان
        try:
            extra_info = document.extra_info or {}
            tax_workspace = bool(extra_info.get("tax_workspace"))
            tax_status = extra_info.get("tax_status", "")
            logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Tax workspace check - in_workspace={tax_workspace}, status={tax_status}")
            
            if tax_workspace:
                logger.error(f"[DELETE_INVOICE] Invoice {document_id}: Cannot delete - invoice is in tax workspace")
                raise ApiError("TAX_WORKSPACE_INVOICE", "TAX_WORKSPACE_INVOICE",
                    http_status=409,
                )
        except ApiError:
            raise
        except Exception as ex:
            logger.warning(f"[DELETE_INVOICE] Invoice {document_id}: Error checking tax workspace: {ex}")
            pass
        
        # 3.5) جلوگیری از حذف اگر خود فاکتور به تراکنش سیستمی کیف‌پول وصل باشد
        from app.services.wallet_service import raise_if_protected_wallet_document
        raise_if_protected_wallet_document(db, document_id)
        
        # 4) بررسی و حذف حواله‌های انبار مرتبط و اسناد دریافت/پرداخت
        # همه عملیات در یک transaction انجام می‌شوند و در صورت خطا rollback می‌شود
        extra_info = document.extra_info or {}
        links = extra_info.get("links") or {}
        logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Extra info links: {links}")
        
        # بررسی و حذف حواله‌های انبار (همه انواع: draft و finalized)
        warehouse_document_ids = links.get("warehouse_document_ids") or []
        if warehouse_document_ids:
            try:
                from adapters.db.models.warehouse_document import WarehouseDocument
                from adapters.db.models.warehouse_document_line import WarehouseDocumentLine
                warehouse_docs = db.query(WarehouseDocument).filter(
                    WarehouseDocument.id.in_(warehouse_document_ids)
                ).all()
                logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Found {len(warehouse_docs)} warehouse documents")
                
                # حذف همه حواله‌های انبار (draft و finalized) - بدون commit
                for wd in warehouse_docs:
                    status = getattr(wd, "status", None)
                    logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Warehouse document {wd.id} (code: {getattr(wd, 'code', 'N/A')}, status: {status})")
                    
                    # حذف خطوط حواله
                    lines_deleted = db.query(WarehouseDocumentLine).filter(
                        WarehouseDocumentLine.warehouse_document_id == wd.id
                    ).delete(synchronize_session=False)
                    logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Deleted {lines_deleted} lines from warehouse document {wd.id}")
                    
                    # حذف حواله
                    db.delete(wd)
                    logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Marked warehouse document {wd.id} for deletion")
            except ImportError:
                # اگر مدل WarehouseDocument وجود نداشت، از بررسی صرف‌نظر می‌کنیم
                logger.warning(f"[DELETE_INVOICE] Invoice {document_id}: WarehouseDocument model not available")
            except Exception as ex:
                logger.error(f"[DELETE_INVOICE] Invoice {document_id}: Error processing warehouse documents: {ex}", exc_info=True)
                raise  # خطا را propagate کن تا rollback شود
        
        # 5) حذف خودکار همه اسناد دریافت/پرداخت مرتبط (بدون توجه به مبلغ) - بدون commit
        receipt_payment_document_ids = list(links.get("receipt_payment_document_ids") or [])
        change_payment_id = links.get(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID)
        if change_payment_id is not None:
            receipt_payment_document_ids.append(change_payment_id)
        logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Found {len(receipt_payment_document_ids)} receipt/payment document IDs in links: {receipt_payment_document_ids}")
        
        if receipt_payment_document_ids:
            # ابتدا همه اسناد را بخوان
            related_docs = db.query(Document).filter(
                Document.id.in_(receipt_payment_document_ids)
            ).all()
            logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Found {len(related_docs)} receipt/payment documents in database")
            
            # حذف همه اسناد دریافت/پرداخت مرتبط (بدون توجه به مبلغ) - بدون commit
            deleted_count = 0
            for rp_doc in related_docs:
                logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Checking receipt/payment document {rp_doc.id} (code: {rp_doc.code}, type: {rp_doc.document_type})")
                
                # بررسی اینکه آیا این سند واقعاً برای این فاکتور است
                rp_extra_info = rp_doc.extra_info or {}
                rp_invoice_id = rp_extra_info.get("invoice_id")
                logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Receipt/payment {rp_doc.id} extra_info.invoice_id={rp_invoice_id}, expected invoice_id={document_id}")
                
                # اگر invoice_id در extra_info وجود دارد و با document_id مطابقت ندارد، این سند برای فاکتور دیگری است
                if rp_invoice_id is not None and int(rp_invoice_id) != int(document_id):
                    logger.warning(f"[DELETE_INVOICE] Invoice {document_id}: Receipt/payment {rp_doc.id} belongs to different invoice {rp_invoice_id}, skipping deletion")
                    continue
                
                # بررسی نوع سند (باید receipt یا payment باشد)
                if rp_doc.document_type not in ("receipt", "payment"):
                    logger.warning(f"[DELETE_INVOICE] Invoice {document_id}: Receipt/payment {rp_doc.id} has invalid type {rp_doc.document_type}, skipping")
                    continue
                
                # بررسی محدودیت‌های حذف (سال مالی، قفل بودن، چک)
                # این بررسی‌ها را انجام می‌دهیم اما commit نمی‌کنیم
                try:
                    fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == rp_doc.fiscal_year_id).first()
                    if fiscal_year is not None and getattr(fiscal_year, "is_last", False) is not True:
                        raise ApiError("FISCAL_YEAR_LOCKED", "FISCAL_YEAR_LOCKED",
                            http_status=409,
                        )
                    
                    # بررسی قفل بودن
                    locked_flags = []
                    if isinstance(rp_doc.extra_info, dict):
                        locked_flags.append(bool(rp_doc.extra_info.get("locked")))
                        locked_flags.append(bool(rp_doc.extra_info.get("is_locked")))
                    if isinstance(rp_doc.developer_settings, dict):
                        locked_flags.append(bool(rp_doc.developer_settings.get("locked")))
                        locked_flags.append(bool(rp_doc.developer_settings.get("is_locked")))
                    if any(locked_flags):
                        raise ApiError("DOCUMENT_LOCKED", "DOCUMENT_LOCKED",
                            http_status=409,
                        )
                    
                    # بررسی چک
                    has_related_checks = db.query(DocumentLine).filter(
                        and_(
                            DocumentLine.document_id == rp_doc.id,
                            DocumentLine.check_id.isnot(None),
                        )
                    ).first() is not None
                    if has_related_checks:
                        raise ApiError("DOCUMENT_REFERENCED", "DOCUMENT_REFERENCED",
                            http_status=409,
                        )
                except ApiError:
                    raise  # خطاهای ApiError را propagate کن تا rollback شود
                except Exception as ex:
                    logger.warning(f"[DELETE_INVOICE] Invoice {document_id}: Error checking receipt/payment {rp_doc.id} constraints: {ex}")
                    raise  # هر خطای دیگری را هم propagate کن

                # سند دریافت پرداخت آنلاین به تراکنش کیف‌پول وصل است؛ حذف مستقیم آن
                # به‌خاطر ON DELETE SET NULL تراکنش را «موفق» و بدون سند باقی می‌گذارد.
                raise_if_protected_wallet_document(db, int(rp_doc.id))
                
                # حذف خطوط سند دریافت/پرداخت
                rp_lines_deleted = db.query(DocumentLine).filter(
                    DocumentLine.document_id == rp_doc.id
                ).delete(synchronize_session=False)
                logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Deleted {rp_lines_deleted} lines from receipt/payment document {rp_doc.id}")
                
                # حذف سند دریافت/پرداخت (بدون commit)
                db.delete(rp_doc)
                deleted_count += 1
                logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Marked receipt/payment document {rp_doc.id} for deletion")
            
            logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Marked {deleted_count} receipt/payment documents for deletion")
        
        logger.info(f"[DELETE_INVOICE] Invoice {document_id}: All checks passed, proceeding with final deletion")
        
        # حذف خطوط سند حسابداری فاکتور
        lines_deleted = db.query(DocumentLine).filter(DocumentLine.document_id == document_id).delete(synchronize_session=False)
        logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Deleted {lines_deleted} document lines")
        
        # حذف اقلام فاکتور
        items_deleted = db.query(InvoiceItemLine).filter(InvoiceItemLine.document_id == document_id).delete(synchronize_session=False)
        logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Deleted {items_deleted} invoice item lines")
        
        # اقساط در extra_info.installment_plan ذخیره می‌شوند و با حذف سند خودشان حذف می‌شوند
        # نیازی به حذف جداگانه نیست
        
        # دریافت اطلاعات قبل از حذف برای invalidation
        business_id = document.business_id
        fiscal_year_id = document.fiscal_year_id
        document_type = document.document_type
        project_id = document.project_id

        if document_type == INVOICE_PURCHASE and _deleted_invoice_product_ids:
            from app.services.invoice_product_price_sync_service import (
                mark_deleted_purchase_price_source,
            )

            mark_deleted_purchase_price_source(
                db,
                business_id=int(business_id),
                document_id=int(document_id),
                product_ids=_deleted_invoice_product_ids,
            )
        
        # برگشت امتیاز باشگاه مشتریان (قبل از حذف سند)
        try:
            from app.services.customer_club_service import reverse_customer_club_on_invoice_delete

            reverse_customer_club_on_invoice_delete(db, int(document_id), int(business_id))
        except Exception as club_ex:
            logger.warning(
                "[DELETE_INVOICE] customer_club reversal failed for %s: %s",
                document_id,
                club_ex,
                exc_info=True,
            )

        # حذف سند فاکتور
        db.delete(document)
        logger.info(f"[DELETE_INVOICE] Invoice {document_id}: Marked invoice document for deletion")

        if _deleted_production_order_id is not None:
            db.flush()
            try:
                from app.services.production_order_service import refresh_production_order_actual_costs

                refresh_production_order_actual_costs(
                    db,
                    int(document.business_id),
                    _deleted_production_order_id,
                )
            except ApiError:
                raise
            except Exception as cost_ex:
                logger.exception(
                    "production order costing refresh after invoice delete failed doc_id=%s err=%s",
                    document_id,
                    cost_ex,
                )
                raise ApiError("PRODUCTION_COSTING_REFRESH_FAILED", "PRODUCTION_COSTING_REFRESH_FAILED",
                    http_status=409,
                ) from cost_ex
        
        # commit یا flush (برای حذف گروهی / برگشت سال مالی بدون commit میانی)
        if commit:
            try:
                db.commit()
                logger.info(f"[DELETE_INVOICE] Invoice {document_id}: ===== Successfully committed all deletions =====")
            except Exception as commit_ex:
                logger.error(f"[DELETE_INVOICE] Invoice {document_id}: Error committing transaction: {commit_ex}", exc_info=True)
                db.rollback()
                raise ApiError("DELETE_FAILED", f"Failed to commit invoice deletion: {str(commit_ex)}", http_status=500)
        else:
            db.flush()
            logger.info(f"[DELETE_INVOICE] Invoice {document_id}: flushed (no commit)")

        if commit:
            # Invalidate cache بعد از حذف موفق فاکتور
            invalidate_invoices_cache(
                business_id=business_id,
                fiscal_year_id=fiscal_year_id,
                invoice_id=document_id,
                document_type=document_type,
                project_id=project_id
            )

            # همچنین اسناد عمومی را هم invalidate کن
            from app.services.document_service import invalidate_documents_cache
            invalidate_documents_cache(
                business_id=business_id,
                fiscal_year_id=fiscal_year_id,
                document_id=document_id,
                document_type=document_type
            )

            # اگر expense/income باشد
            if document_type in ['expense', 'income']:
                from app.services.expense_income_service import invalidate_expense_income_cache
                invalidate_expense_income_cache(
                    business_id=business_id,
                    fiscal_year_id=fiscal_year_id,
                    document_id=document_id
                )

        return True
    except ApiError as api_err:
        # ApiError code و message در detail ذخیره می‌شوند
        error_detail = api_err.detail if isinstance(api_err.detail, dict) else {}
        error_info = error_detail.get("error", {}) if isinstance(error_detail, dict) else {}
        error_code = error_info.get("code", "UNKNOWN") if isinstance(error_info, dict) else "UNKNOWN"
        error_message = error_info.get("message", str(api_err.detail)) if isinstance(error_info, dict) else str(api_err.detail)
        logger.error(f"[DELETE_INVOICE] Invoice {document_id}: ApiError raised - code={error_code}, message={error_message}, status={api_err.status_code}")
        db.rollback()
        raise
    except Exception as e:
        logger.error(f"[DELETE_INVOICE] Invoice {document_id}: Unexpected error deleting invoice: {e}", exc_info=True)
        db.rollback()
        raise ApiError("DELETE_FAILED", f"Failed to delete invoice: {str(e)}", http_status=500)


BULK_DELETE_INVOICES_MAX = 100


def bulk_delete_invoices(
    db: Session,
    business_id: int,
    invoice_ids: List[int],
) -> Dict[str, Any]:
    """
    حذف گروهی فاکتورها. برای هر فاکتور delete_invoice فراخوانی می‌شود.
    مواردی که به هر دلیل حذف نشوند در skipped با دلیل برگردانده می‌شوند.

    Returns:
        {"deleted": [id, ...], "skipped": [{"id": int, "code": str, "reason": str}, ...]}
    """
    invoice_ids = list(dict.fromkeys(invoice_ids))  # unique, preserve order
    if len(invoice_ids) > BULK_DELETE_INVOICES_MAX:
        raise ApiError("TOO_MANY_ITEMS", "TOO_MANY_ITEMS",
            http_status=400,
        )
    deleted: List[int] = []
    skipped: List[Dict[str, Any]] = []

    for invoice_id in invoice_ids:
        doc = db.query(Document).filter(Document.id == invoice_id).first()
        code = doc.code if doc else ""
        if not doc or doc.business_id != business_id:
            skipped.append({"id": invoice_id, "code": code, "reason": "سند یافت نشد یا متعلق به این کسب‌وکار نیست"})
            continue
        if doc.document_type not in SUPPORTED_INVOICE_TYPES:
            skipped.append({"id": invoice_id, "code": code, "reason": "نوع سند فاکتور نیست"})
            continue
        try:
            delete_invoice(db, invoice_id)
            deleted.append(invoice_id)
        except ApiError as api_err:
            detail = api_err.detail
            if isinstance(detail, dict) and "error" in detail and isinstance(detail["error"], dict):
                reason = detail["error"].get("message", str(detail))
            else:
                reason = str(detail) if detail else api_err.detail
            skipped.append({"id": invoice_id, "code": code, "reason": reason})
        except Exception as e:
            skipped.append({"id": invoice_id, "code": code, "reason": str(e)})

    return {"deleted": deleted, "skipped": skipped}


def _cleanup_dead_receipt_payment_links(db: Session, document: Document) -> bool:
    """
    پاک‌سازی لینک‌های مرده receipt_payment_document_ids از extra_info فاکتور.
    این تابع لینک‌هایی که به اسناد حذف شده اشاره می‌کنند را پیدا و حذف می‌کند.
    
    Returns:
        bool: True اگر تغییری اعمال شد، False در غیر این صورت
    """
    try:
        extra_info = document.extra_info or {}
        links = extra_info.get("links", {})
        receipt_payment_ids = links.get(INVOICE_LINK_RECEIPT_PAYMENT_IDS, [])
        change_payment_id = links.get(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID)

        if not receipt_payment_ids and change_payment_id is None:
            return False
        
        # بررسی وجود واقعی هر سند
        valid_ids = []
        for doc_id in receipt_payment_ids:
            try:
                doc_id_int = int(doc_id)
                # بررسی وجود سند در دیتابیس
                doc = db.query(Document).filter(
                    Document.id == doc_id_int,
                    Document.business_id == document.business_id,
                    Document.document_type.in_(["receipt", "payment"]),
                ).first()
                if doc:
                    valid_ids.append(doc_id_int)
            except (ValueError, TypeError):
                # شناسه نامعتبر، رد می‌شود
                continue
        
        valid_change_payment_id = None
        parsed_change_id = None
        if change_payment_id is not None:
            try:
                parsed_change_id = int(change_payment_id)
                change_doc = db.query(Document).filter(
                    Document.id == parsed_change_id,
                    Document.business_id == document.business_id,
                    Document.document_type == "payment",
                ).first()
                if change_doc:
                    valid_change_payment_id = parsed_change_id
            except (ValueError, TypeError):
                pass

        # اگر همه لینک‌ها معتبر هستند، نیازی به به‌روزرسانی نیست
        if (
            len(valid_ids) == len(receipt_payment_ids)
            and (
                change_payment_id is None
                or (
                    parsed_change_id is not None
                    and valid_change_payment_id == parsed_change_id
                )
            )
        ):
            return False
        
        # به‌روزرسانی extra_info با لینک‌های معتبر
        extra_info = dict(extra_info)
        links = dict(links)
        links[INVOICE_LINK_RECEIPT_PAYMENT_IDS] = valid_ids
        if valid_change_payment_id is None:
            links.pop(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID, None)
        else:
            links[INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID] = valid_change_payment_id
        extra_info["links"] = links

        document.extra_info = _normalize_document_extra_info_for_storage(extra_info)
        flag_modified(document, "extra_info")
        db.add(document)
        
        logger.info(f"پاک‌سازی لینک‌های مرده برای فاکتور {document.id}: {len(receipt_payment_ids)} -> {len(valid_ids)}")
        return True
    except Exception as e:
        logger.warning(f"خطا در پاک‌سازی لینک‌های مرده برای فاکتور {document.id}: {e}")
        return False


def invoice_document_to_dict(
    db: Session,
    document: Document,
    *,
    persist_link_cleanup: bool = True,
    include_tags: bool = True,
) -> Dict[str, Any]:
    # اقلام فاکتور از جدول مجزا خوانده می‌شوند
    item_rows = (
        db.query(InvoiceItemLine, Product)
        .outerjoin(
            Product,
            (Product.id == InvoiceItemLine.product_id) & (Product.business_id == document.business_id),
        )
        .filter(InvoiceItemLine.document_id == document.id)
        .order_by(InvoiceItemLine.id)
        .all()
    )
    product_lines: List[Dict[str, Any]] = []
    from app.services.invoice_remittance_stock import (
        load_posted_invoice_remittance_coverage,
        resolve_invoice_line_warehouse_id,
    )

    remittance_coverage = load_posted_invoice_remittance_coverage(
        db,
        int(document.business_id),
        [int(it.product_id) for it, _product in item_rows if it.product_id],
    )
    for it, product in item_rows:
        line_extra = dict(it.extra_info or {})
        if line_extra.get("warehouse_id") in (None, ""):
            cover = remittance_coverage.cover_for(
                invoice_item_line_id=int(it.id),
                document_id=int(document.id),
                product_id=int(it.product_id) if it.product_id else None,
            )
            filled_warehouse_id = resolve_invoice_line_warehouse_id(line_extra, cover)
            if filled_warehouse_id is not None:
                line_extra["warehouse_id"] = filled_warehouse_id
        from app.services.inventory_lot_allocation_service import invoice_lot_allocations_payload
        from adapters.db.models.inventory_lot import InvoiceItemLineLotAllocation

        lot_rows = (
            db.query(InvoiceItemLineLotAllocation)
            .filter(InvoiceItemLineLotAllocation.invoice_item_line_id == int(it.id))
            .all()
        )
        if lot_rows:
            line_extra["lot_allocations"] = invoice_lot_allocations_payload(lot_rows, db)
        row_dict: Dict[str, Any] = {
            "id": it.id,
            "product_id": it.product_id,
            "product_code": getattr(product, "code", None) if product else None,
            "product_name": getattr(product, "name", None),
            "product_main_unit": getattr(product, "main_unit", None) if product else None,
            "product_secondary_unit": getattr(product, "secondary_unit", None) if product else None,
            "product_tax_code": getattr(product, "tax_code", None) if product else None,
            "product_tax_unit_id": getattr(product, "tax_unit_id", None) if product else None,
            "track_inventory": bool(getattr(product, "track_inventory", False)) if product else False,
            "quantity": float(it.quantity) if it.quantity else None,
            "description": it.description,
            "extra_info": line_extra,
        }
        if document.document_type == INVOICE_PRODUCTION:
            line_extra = apply_production_output_unit_price_from_cost(line_extra, it.quantity)
            row_dict["extra_info"] = line_extra
        for _key in ("unit_price", "line_total", "line_discount", "tax_amount"):
            if line_extra.get(_key) is not None:
                try:
                    row_dict[_key] = float(line_extra[_key])
                except (TypeError, ValueError):
                    pass
        if getattr(it, "ledger_unit_cogs", None) is not None:
            row_dict["ledger_unit_cogs"] = float(it.ledger_unit_cogs)
        if getattr(it, "ledger_line_cogs", None) is not None:
            row_dict["ledger_line_cogs"] = float(it.ledger_line_cogs)
        if getattr(it, "ledger_line_gross_profit", None) is not None:
            row_dict["ledger_line_gross_profit"] = float(it.ledger_line_gross_profit)
        if getattr(it, "ledger_recognized_at", None) is not None:
            row_dict["ledger_recognized_at"] = it.ledger_recognized_at.isoformat()
        if getattr(it, "ledger_recognition_event", None):
            row_dict["ledger_recognition_event"] = it.ledger_recognition_event
        if getattr(it, "purchase_price_snapshot_unit_cost_base", None) is not None:
            row_dict["purchase_price_snapshot"] = {
                "unit_cost_base": float(it.purchase_price_snapshot_unit_cost_base),
                "currency_id": it.purchase_price_snapshot_currency_id,
                "unit": it.purchase_price_snapshot_unit,
                "unit_conversion_factor": (
                    float(it.purchase_price_snapshot_factor)
                    if it.purchase_price_snapshot_factor is not None
                    else None
                ),
                "source": it.purchase_price_snapshot_source,
                "captured_at": (
                    it.purchase_price_snapshot_at.isoformat()
                    if it.purchase_price_snapshot_at is not None
                    else None
                ),
            }
        product_lines.append(row_dict)

    # سطرهای حسابداری از document_lines خوانده می‌شوند
    acc_rows = (
        db.query(DocumentLine, Account)
        .outerjoin(Account, Account.id == DocumentLine.account_id)
        .filter(DocumentLine.document_id == document.id, DocumentLine.account_id != None)  # noqa: E711
        .all()
    )
    account_lines: List[Dict[str, Any]] = []
    for line, account in acc_rows:
        account_lines.append({
            "id": line.id,
            "account_id": line.account_id,
            "account_name": getattr(account, "name", None),
            "account_code": getattr(account, "code", None),
            "debit": float(line.debit),
            "credit": float(line.credit),
            "person_id": line.person_id,
            "description": line.description,
            "extra_info": line.extra_info,
        })

    created_by = db.query(User).filter(User.id == document.created_by_user_id).first()
    created_by_name = f"{getattr(created_by, 'first_name', '')} {getattr(created_by, 'last_name', '')}".strip() if created_by else None
    currency = db.query(Currency).filter(Currency.id == document.currency_id).first()
    
    # دریافت نام پروژه
    project_name = None
    if document.project_id:
        from adapters.db.models.project import Project
        project = db.query(Project).filter(Project.id == document.project_id).first()
        if project:
            project_name = project.name

    # محاسبه سود فاکتور (در صورت فعال بودن)
    profit_data = {}
    business = db.query(Business).filter(Business.id == document.business_id).first()
    if business and business.invoice_profit_calculation_method != "disabled":
        try:
            profit_data = _calculate_invoice_profit(
                db,
                document.business_id,
                document.id,
                business.invoice_profit_calculation_method or "automatic",
                business.invoice_profit_calculation_basis or "purchase_price",
                business.invoice_profit_include_overhead or False,
                business.invoice_profit_overhead_type or "none",
                Decimal(str(business.invoice_profit_overhead_percent or 0)) if business.invoice_profit_overhead_percent else None,
                business.invoice_profit_calculation_type or "gross",
                fifo_shortage_mode=getattr(business, "invoice_profit_fifo_shortage_mode", None),
            )
        except Exception as e:
            logger.warning(f"Error calculating invoice profit for document {document.id}: {e}")
            profit_data = {}

    # پاک‌سازی لینک‌های مرده قبل از بازگرداندن نتیجه (در مسیرهای فقط‌خواندنی عمومی غیرفعال)
    if persist_link_cleanup:
        try:
            if _cleanup_dead_receipt_payment_links(db, document):
                # commit تغییرات
                db.commit()
                db.refresh(document)
        except Exception as e:
            logger.warning(f"خطا در پاک‌سازی لینک‌های مرده در invoice_document_to_dict: {e}")
            try:
                db.rollback()
            except Exception:
                pass

    result = {
        "id": document.id,
        "code": document.code,
        "business_id": document.business_id,
        "document_type": document.document_type,
        "document_date": document.document_date.isoformat(),
        "registered_at": utc_naive_to_iso_z(document.registered_at),
        "currency_id": document.currency_id,
        "currency_code": getattr(currency, "code", None),
        "currency_title": getattr(currency, "title", None) if currency else None,
        "currency_name": getattr(currency, "name", None) if currency else None,
        "created_by_user_id": document.created_by_user_id,
        "created_by_name": created_by_name,
        "is_proforma": document.is_proforma,
        "description": document.description,
        "project_id": document.project_id,
        "project_name": project_name,
        "extra_info": _normalize_document_extra_info_for_storage(document.extra_info),
        "product_lines": product_lines,
        "account_lines": account_lines,
        "created_at": document.created_at.isoformat(),
        "updated_at": document.updated_at.isoformat(),
    }
    
    # اضافه کردن اطلاعات سود به response
    if profit_data:
        if "gross_profit" in profit_data:
            result["gross_profit"] = profit_data["gross_profit"]
            result["gross_profit_percent"] = profit_data["gross_profit_percent"]
        if "net_profit" in profit_data:
            result["net_profit"] = profit_data["net_profit"]
            result["net_profit_percent"] = profit_data["net_profit_percent"]
        if "total_profit" in profit_data:
            result["total_profit"] = profit_data["total_profit"]
            result["total_profit_percent"] = profit_data["total_profit_percent"]
        result["total_overhead"] = profit_data.get("total_overhead", 0.0)
        result["total_cost"] = profit_data.get("total_cost", 0.0)
        result["total_sales"] = profit_data.get("total_sales", 0.0)
        result["line_profits"] = profit_data.get("line_profits", [])
        result["profit_currency_id"] = profit_data.get("profit_currency_id")
        result["document_to_base_rate"] = profit_data.get("document_to_base_rate")
        # پس‌زمینه: gross_profit / line_profits = محاسبه تحلیلی زنده (تنظیمات جاری)
        result["profit_calculation_context"] = "analytical_live"

    # سود و بهای تمام‌شده شناسایی‌شده در دفتر (پس از ذخیره روی خطوط)
    if business and business.invoice_profit_calculation_method != "disabled":
        try:
            from app.services.invoice_profit_ledger_service import build_recognized_profit_summary

            rp = build_recognized_profit_summary(db, document_id=int(document.id))
            if rp:
                result["recognized_profit_ledger"] = rp
        except Exception as e:
            logger.warning(f"recognized profit summary failed for document {document.id}: {e}")

    if include_tags:
        from app.services.invoice_tag_service import tags_for_single_document

        _tlist, _tdisp = tags_for_single_document(db, int(document.business_id), int(document.id))
        result["tags"] = _tlist
        result["tags_display"] = _tdisp
    else:
        result["tags"] = []
        result["tags_display"] = ""

    try:
        from app.services.tax_reference_service import build_tax_edit_constraints_for_api
        from app.services.tax_submission_service import build_tax_status_fields_for_api

        _tax_extra = dict(document.extra_info or {})
        result.update(build_tax_status_fields_for_api(_tax_extra))
        result.update(build_tax_edit_constraints_for_api(document))
    except Exception as tax_meta_ex:
        logger.warning(
            "tax edit constraints for invoice %s failed: %s",
            document.id,
            tax_meta_ex,
            exc_info=True,
        )

    # P2: جمع دوگانه (ارزی + پایه) برای UI چندارزی؛ تک‌ارزی show_dual=false
    try:
        from app.services.document_line_fx_service import build_invoice_dual_totals

        dual = build_invoice_dual_totals(db, document, business=business)
        result["fx_totals"] = dual
        # ارز پایه برای نمایش برچسب در کلاینت
        if business and getattr(business, "default_currency", None):
            bc = business.default_currency
            result["base_currency"] = {
                "id": bc.id,
                "code": getattr(bc, "code", None),
                "title": getattr(bc, "title", None),
                "symbol": getattr(bc, "symbol", None),
                "decimal_places": getattr(bc, "decimal_places", 0),
            }
        elif business and business.default_currency_id:
            result["base_currency"] = {"id": int(business.default_currency_id)}
    except Exception as fx_tot_ex:
        logger.warning(
            "fx dual totals for invoice %s failed: %s",
            document.id,
            fx_tot_ex,
            exc_info=True,
        )

    return result


def _parse_installment_status_in(raw: Any) -> set[str] | None:
    if raw is None:
        return None
    parts: list[str] = []
    if isinstance(raw, str):
        parts = [p.strip().lower() for p in raw.split(",") if p.strip()]
    elif isinstance(raw, (list, tuple)):
        for p in raw:
            s = str(p).strip().lower()
            if s:
                parts.append(s)
    else:
        return None
    allowed = {"pending", "partial", "paid", "overdue"}
    out = {p for p in parts if p in allowed}
    return out or None


def _installment_row_passes_filters(
    st: str,
    due: date,
    today: date,
    overdue_days: int,
    *,
    status_filter: str,
    status_in: set[str] | None,
    bucket: str | None,
    min_overdue_days: int | None,
) -> bool:
    b = (bucket or "").strip().lower() if bucket else None
    if b == "unpaid":
        if st not in ("pending", "partial", "overdue"):
            return False
    elif b == "upcoming":
        if due < today or st == "paid":
            return False
    elif b == "overdue_only":
        if st != "overdue":
            return False
        if min_overdue_days is not None and overdue_days < int(min_overdue_days):
            return False
    if status_in:
        return st in status_in
    if status_filter:
        return st == status_filter
    return True


def _worst_installment_status(statuses: set[str]) -> str:
    for s in ("overdue", "partial", "pending", "paid"):
        if s in statuses:
            return s
    return "paid"


def _build_grouped_installment_invoices(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_inv: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for row in items:
        by_inv[int(row["invoice_id"])].append(row)
    grouped: List[Dict[str, Any]] = []
    for inv_id, rows in by_inv.items():
        rows = sorted(rows, key=lambda r: (r["due_date"], r["seq"]))
        first = rows[0]
        statuses = {str(r.get("status")) for r in rows if r.get("status")}
        next_due = min(r["due_date"] for r in rows)
        max_od = max(int(r.get("overdue_days") or 0) for r in rows)
        sum_rem = sum(float(r.get("remaining") or 0) for r in rows)
        sum_paid = sum(float(r.get("paid_amount") or 0) for r in rows)
        sum_total = sum(float(r.get("total") or 0) for r in rows)
        od_count = sum(1 for r in rows if r.get("status") == "overdue")
        paid_count = sum(1 for r in rows if r.get("status") == "paid")
        grouped.append({
            "invoice_id": inv_id,
            "invoice_code": first.get("invoice_code"),
            "person_id": first.get("person_id"),
            "person_name": first.get("person_name"),
            "person_mobile": first.get("person_mobile"),
            "document_date": first.get("document_date"),
            "currency_id": first.get("currency_id"),
            "currency_code": first.get("currency_code"),
            "amounts_in_base": first.get("amounts_in_base", False),
            "installment_count": len(rows),
            "paid_installment_count": paid_count,
            "overdue_installment_count": od_count,
            "next_due_date": next_due,
            "remaining_sum": sum_rem,
            "paid_sum": sum_paid,
            "total_sum": sum_total,
            "worst_status": _worst_installment_status(statuses),
            "max_overdue_days": max_od,
        })
    grouped.sort(key=lambda g: (g["next_due_date"], g["invoice_id"]))
    return grouped


def _backfill_installment_payments_from_receipts(
    db: Session,
    business_id: int,
    invoice_id: int,
    invoice_extra: Dict[str, Any],
) -> Dict[int, List[Dict[str, Any]]]:
    """
    اگر در JSON طرح اقساط، paid_amount پر باشد ولی آرایه payments خالی مانده باشد،
    از extra_info.settlements اسناد دریافت مرتبط، ردیف‌های payments را بازسازی می‌کند.
    """
    out: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    doc_ids: set[int] = set()
    links = (invoice_extra or {}).get("links") or {}
    for raw in links.get("receipt_payment_document_ids") or []:
        try:
            doc_ids.add(int(raw))
        except (TypeError, ValueError):
            continue
    try:
        ex_col = cast(DocumentLine.extra_info, JSONB)
        rows = (
            db.query(DocumentLine.document_id)
            .join(Document, DocumentLine.document_id == Document.id)
            .filter(
                Document.business_id == int(business_id),
                Document.document_type == "receipt",
                DocumentLine.person_id.isnot(None),
                DocumentLine.extra_info.isnot(None),
                ex_col["invoice_id"].astext == str(int(invoice_id)),
            )
            .distinct()
            .all()
        )
        for (did,) in rows:
            if did is not None:
                doc_ids.add(int(did))
    except Exception:
        logger.exception(
            "backfill_installment_payments: query receipt lines failed invoice_id=%s business_id=%s",
            invoice_id,
            business_id,
        )
    if not doc_ids:
        return out
    inv_id = int(invoice_id)
    docs = (
        db.query(Document)
        .filter(
            Document.id.in_(list(doc_ids)),
            Document.business_id == int(business_id),
            Document.document_type == "receipt",
        )
        .all()
    )
    for doc in docs:
        ex = doc.extra_info or {}
        settlements = ex.get("settlements") or []
        if not isinstance(settlements, list):
            continue
        for st in settlements:
            if not isinstance(st, dict):
                continue
            try:
                st_inv = int(st.get("invoice_id") or 0)
            except (TypeError, ValueError):
                continue
            if st_inv != inv_id:
                continue
            allocs = st.get("allocations") or []
            if not isinstance(allocs, list):
                continue
            for al in allocs:
                if not isinstance(al, dict):
                    continue
                try:
                    seq = int(al.get("seq") or 0)
                    amt = float(al.get("amount") or 0)
                except (TypeError, ValueError):
                    continue
                if seq <= 0 or amt <= 0:
                    continue
                out[seq].append(
                    {
                        "document_id": int(doc.id),
                        "document_code": getattr(doc, "code", None),
                        "document_date": doc.document_date.isoformat()
                        if getattr(doc, "document_date", None)
                        else None,
                        "seq": seq,
                        "amount": amt,
                    }
                )
    for lst in out.values():
        lst.sort(key=lambda x: ((x.get("document_date") or ""), int(x.get("document_id") or 0)))
    return out


def get_invoice_installment_plan(
    db: Session,
    business_id: int,
    invoice_id: int,
) -> Dict[str, Any]:
    """
    بازگرداندن طرح اقساط ذخیره شده برای فاکتور فروش به‌همراه محاسبات مانده هر قسط.
    """
    document = db.query(Document).filter(
        and_(
            Document.id == int(invoice_id),
            Document.business_id == int(business_id),
        )
    ).first()
    if not document:
        raise ApiError("DOCUMENT_NOT_FOUND", "DOCUMENT_NOT_FOUND", http_status=404)
    if document.document_type not in {INVOICE_SALES, INVOICE_SALES_RETURN, INVOICE_PURCHASE, INVOICE_PURCHASE_RETURN}:
        # فقط برای فاکتورهای طرف شخص معنی‌دار است؛ ولی اگر طرح موجود باشد، برمی‌گردانیم
        pass
    extra = document.extra_info or {}
    plan = extra.get("installment_plan")
    if not isinstance(plan, dict):
        raise ApiError("INSTALLMENT_PLAN_NOT_FOUND", "INSTALLMENT_PLAN_NOT_FOUND", http_status=404)
    schedule = plan.get("schedule") or []
    backfill_by_seq = _backfill_installment_payments_from_receipts(
        db, int(business_id), int(invoice_id), extra
    )
    # محاسبات مانده هر قسط
    enriched_schedule: List[Dict[str, Any]] = []
    total_principal = Decimal(str(plan.get("principal_total", 0) or 0))
    total_interest = Decimal(str(plan.get("interest_total", 0) or 0))
    sum_remaining = Decimal(0)
    for item in schedule:
        try:
            total = Decimal(str(item.get("total", 0) or 0))
            paid = Decimal(str(item.get("paid_amount", 0) or 0))
        except Exception:
            total, paid = Decimal(0), Decimal(0)
        remaining = max(total - paid, Decimal(0))
        sum_remaining += remaining
        new_item = dict(item)
        new_item["remaining"] = float(remaining)
        pays = new_item.get("payments")
        new_item["payments"] = list(pays) if isinstance(pays, list) else []
        if not new_item["payments"] and paid > Decimal("0.009"):
            try:
                seq_i = int(new_item.get("seq") or 0)
            except (TypeError, ValueError):
                seq_i = 0
            bf = backfill_by_seq.get(seq_i) if seq_i > 0 else None
            if bf:
                new_item["payments"] = list(bf)
        # اطمینان از وجود status - اگر موجود نباشد، محاسبه کن
        if "status" not in new_item or not new_item.get("status"):
            if total > 0 and paid >= total:
                new_item["status"] = "paid"
            elif paid > 0:
                new_item["status"] = "partial"
            else:
                new_item["status"] = "pending"
        enriched_schedule.append(new_item)
    return {
        "invoice_id": int(document.id),
        "invoice_code": document.code,
        "document_date": document.document_date.isoformat(),
        "currency_id": int(document.currency_id),
        "currency_code": getattr(document.currency, "code", None),
        "person_id": (extra or {}).get("person_id"),
        "plan": {
            **plan,
            "schedule": enriched_schedule,
            "principal_total": float(total_principal),
            "interest_total": float(total_interest),
            "remaining_total": float(sum_remaining),
        },
    }


def search_installments(
    db: Session,
    business_id: int,
    query: Dict[str, Any],
    *,
    disable_pagination: bool = False,
) -> Dict[str, Any]:
    """
    جستجوی اقساط به تفکیک ردیف‌های برنامه اقساط در فاکتورهای فروش.
    فیلترها:
      - fiscal_year_id (اختیاری): بازه سررسید در سال مالی انتخابی
      - due_from, due_to (اختیاری): بازه تاریخ سررسید
      - status: pending|partial|paid|overdue (تک‌انتخاب، سازگار با قبل)
      - status_in: آرایه یا رشتهٔ comma-separated از همان وضعیت‌ها (چندانتخاب)
      - bucket: unpaid | upcoming | overdue_only (فیلتر از پیش‌تعریف‌شده)
      - min_overdue_days: حداقل روز تأخیر (همراه bucket=overdue_only)
      - group_by: invoice برای صفحه‌بندی و خروجی خلاصه به ازای هر فاکتور
      - person_id: فیلتر بر اساس شخص
      - invoice_id: فاکتور خاص
      - currency_id: ارز سند؛ در نبود آن همهٔ مبالغ معادل ارز پایه هستند
      - take/skip: صفحه‌بندی روی ردیف اقساط یا روی فاکتورها وقتی group_by=invoice
    """
    # تاریخ امروز برای تشخیص overdue
    today = datetime.utcnow().date()

    # ورودی‌ها
    fiscal_year_id = query.get("fiscal_year_id")
    due_from = query.get("due_from")
    due_to = query.get("due_to")
    status_filter = (query.get("status") or "").strip().lower()
    status_in = _parse_installment_status_in(query.get("status_in"))
    bucket_raw = query.get("bucket")
    bucket = str(bucket_raw).strip().lower() if bucket_raw else None
    if bucket not in ("unpaid", "upcoming", "overdue_only"):
        bucket = None
    try:
        _mod = query.get("min_overdue_days")
        min_overdue_days_val: int | None = int(_mod) if _mod is not None and str(_mod).strip() != "" else None
    except Exception:
        min_overdue_days_val = None
    group_by_invoice = (query.get("group_by") or "").strip().lower() == "invoice"
    person_id_filter = query.get("person_id")
    invoice_id_filter = query.get("invoice_id")
    currency_id_filter: int | None = None
    try:
        raw_currency_id = query.get("currency_id")
        if raw_currency_id is not None and str(raw_currency_id).strip() != "":
            currency_id_filter = int(raw_currency_id)
    except (TypeError, ValueError):
        currency_id_filter = None
    try:
        take = int(query.get("take", 200))
    except Exception:
        take = 200
    try:
        skip = int(query.get("skip", 0))
    except Exception:
        skip = 0
    take = max(1, min(take, 1000))
    skip = max(0, skip)

    fy_start: date | None = None
    fy_end: date | None = None
    if fiscal_year_id:
        fy = db.query(FiscalYear).filter(
            and_(
                FiscalYear.id == int(fiscal_year_id),
                FiscalYear.business_id == int(business_id),
            )
        ).first()
        if fy:
            fy_start = getattr(fy, "start_date", None)
            fy_end = getattr(fy, "end_date", None)

    def _parse_date(v: Any) -> date | None:
        if not v:
            return None
        try:
            return _parse_iso_date(v)
        except Exception:
            return None

    due_from_dt = _parse_date(due_from)
    due_to_dt = _parse_date(due_to)

    # تنظیمات اعتبار برای محاسبه جریمه دیرکرد
    late_fee_rate_dec: Decimal | None = None
    grace_days_val: int | None = None
    try:
        credit_cfg = get_business_credit_settings(db, business_id)
        if credit_cfg.get("late_fee_rate") is not None:
            late_fee_rate_dec = Decimal(str(credit_cfg.get("late_fee_rate")))
        gd = credit_cfg.get("grace_days")
        if gd is not None:
            try:
                grace_days_val = int(gd)
            except Exception:
                grace_days_val = None
    except Exception:
        late_fee_rate_dec = None
        grace_days_val = None

    # اسناد فروش دارای طرح اقساط
    docs_q = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_SALES,
            Document.is_proforma == False,  # noqa: E712
        )
    )
    if invoice_id_filter:
        try:
            docs_q = docs_q.filter(Document.id == int(invoice_id_filter))
        except Exception:
            pass
    if currency_id_filter is not None:
        docs_q = docs_q.filter(Document.currency_id == currency_id_filter)

    docs = docs_q.order_by(Document.id.desc()).all()
    business = db.get(Business, int(business_id))
    base_currency_id = (
        int(business.default_currency_id)
        if business and business.default_currency_id is not None
        else None
    )
    base_currency = db.get(Currency, base_currency_id) if base_currency_id is not None else None
    amounts_in_base = currency_id_filter is None
    rate_cache: Dict[int, Decimal] = {}
    base_currency_by_business: Dict[int, Optional[int]] = {
        int(business_id): base_currency_id,
    }
    if amounts_in_base:
        from app.services.person_service import amount_in_document_currency_to_base

    items: List[Dict[str, Any]] = []
    sum_principal = Decimal(0)
    sum_interest = Decimal(0)
    sum_total = Decimal(0)
    sum_paid = Decimal(0)
    sum_remaining = Decimal(0)
    sum_late_fee = Decimal(0)
    status_counts: Dict[str, int] = {"pending": 0, "partial": 0, "paid": 0, "overdue": 0}
    for doc in docs:
        document_currency_id = int(doc.currency_id)
        document_currency_code = getattr(doc.currency, "code", None)
        extra = doc.extra_info or {}
        plan = extra.get("installment_plan") if isinstance(extra, dict) else None
        if not isinstance(plan, dict):
            continue
        if person_id_filter is not None:
            try:
                if int(extra.get("person_id")) != int(person_id_filter):
                    continue
            except Exception:
                continue
        # تلاش برای استخراج نام و موبایل شخص برای نمایش در گزارش
        person_name = (extra.get("person_name") or extra.get("person_title")) if isinstance(extra, dict) else None
        person_mobile: str | None = None
        try:
            if extra.get("person_id") is not None:
                pid = int(extra.get("person_id"))
                person = db.query(Person).filter(
                    and_(Person.id == pid, Person.business_id == int(business_id))
                ).first()
                if person is not None:
                    person_name = getattr(person, "name", None) or getattr(person, "alias_name", None) or person_name
                    person_mobile = getattr(person, "mobile", None)
        except Exception:
            person_mobile = None
        schedule = plan.get("schedule") or []
        for it in schedule:
            # استخراج تاریخ سررسید
            try:
                due = _parse_iso_date(it.get("due_date"))
            except Exception:
                continue
            # فیلتر سال مالی (بر اساس تاریخ سررسید)
            if fy_start and due < fy_start:
                continue
            if fy_end and due > fy_end:
                continue
            # فیلترهای تاریخ
            if due_from_dt and due < due_from_dt:
                continue
            if due_to_dt and due > due_to_dt:
                continue
            # محاسبات
            principal = Decimal(str(it.get("principal", 0) or 0))
            interest = Decimal(str(it.get("interest", 0) or 0))
            total = Decimal(str(it.get("total", 0) or 0))
            paid = Decimal(str(it.get("paid_amount", 0) or 0))
            remaining = max(total - paid, Decimal(0))
            # وضعیت
            if remaining <= Decimal("0.01"):
                st = "paid"
            elif paid > 0:
                st = "partial"
            else:
                st = "pending"
            if due < today and st != "paid":
                st = "overdue"
            overdue_days = 0
            if st == "overdue":
                try:
                    overdue_days = max((today - due).days, 0)
                except Exception:
                    overdue_days = 0
            if not _installment_row_passes_filters(
                st,
                due,
                today,
                overdue_days,
                status_filter=status_filter,
                status_in=status_in,
                bucket=bucket,
                min_overdue_days=min_overdue_days_val,
            ):
                continue
            # جریمه دیرکرد ساده بر اساس تنظیمات کسب‌وکار (بدون اعشار)
            late_fee_amount = Decimal(0)
            if (
                st == "overdue"
                and late_fee_rate_dec is not None
                and late_fee_rate_dec > Decimal(0)
                and remaining > Decimal(0)
            ):
                apply_fee = True
                if grace_days_val is not None and grace_days_val > 0:
                    if overdue_days <= grace_days_val:
                        apply_fee = False
                if apply_fee:
                    try:
                        late_fee_amount = (remaining * late_fee_rate_dec / Decimal("100")).quantize(
                            Decimal("1"), rounding=ROUND_HALF_UP
                        )
                    except Exception:
                        late_fee_amount = Decimal(0)
            if amounts_in_base:
                principal = amount_in_document_currency_to_base(
                    db, doc, principal, rate_cache=rate_cache,
                    base_currency_by_business=base_currency_by_business,
                )
                interest = amount_in_document_currency_to_base(
                    db, doc, interest, rate_cache=rate_cache,
                    base_currency_by_business=base_currency_by_business,
                )
                total = amount_in_document_currency_to_base(
                    db, doc, total, rate_cache=rate_cache,
                    base_currency_by_business=base_currency_by_business,
                )
                paid = amount_in_document_currency_to_base(
                    db, doc, paid, rate_cache=rate_cache,
                    base_currency_by_business=base_currency_by_business,
                )
                remaining = amount_in_document_currency_to_base(
                    db, doc, remaining, rate_cache=rate_cache,
                    base_currency_by_business=base_currency_by_business,
                )
                late_fee_amount = amount_in_document_currency_to_base(
                    db, doc, late_fee_amount, rate_cache=rate_cache,
                    base_currency_by_business=base_currency_by_business,
                )
            sum_principal += principal
            sum_interest += interest
            sum_total += total
            sum_paid += paid
            sum_remaining += remaining
            sum_late_fee += late_fee_amount
            status_counts[st] = status_counts.get(st, 0) + 1
            items.append({
                "invoice_id": int(doc.id),
                "invoice_code": doc.code,
                "person_id": extra.get("person_id"),
                "person_name": person_name,
                "person_mobile": person_mobile,
                "document_date": doc.document_date,
                "currency_id": document_currency_id,
                "currency_code": document_currency_code,
                "amounts_in_base": amounts_in_base,
                "seq": int(it.get("seq") or 0),
                "due_date": due,
                "principal": float(principal),
                "interest": float(interest),
                "total": float(total),
                "paid_amount": float(paid),
                "remaining": float(remaining),
                "status": st,
                "overdue_days": overdue_days,
                "late_fee_amount": float(late_fee_amount),
            })

    items.sort(key=lambda row: (row["due_date"], row["invoice_id"], row["seq"]))
    total_flat = len(items)
    grouped_full = _build_grouped_installment_invoices(items) if group_by_invoice else []
    total_groups = len(grouped_full)

    if disable_pagination:
        page_items = items
        grouped_page = grouped_full if group_by_invoice else []
        pagination_total = total_groups if group_by_invoice else total_flat
        effective_take = pagination_total or take
        effective_skip = 0
        has_next = False
    elif group_by_invoice:
        page_items = []
        grouped_page = grouped_full[skip: skip + take]
        pagination_total = total_groups
        effective_take = take
        effective_skip = skip
        has_next = skip + take < total_groups
    else:
        page_items = items[skip: skip + take]
        grouped_page = []
        pagination_total = total_flat
        effective_take = take
        effective_skip = skip
        has_next = skip + take < total_flat

    stats = {
        "total_count": total_flat,
        "principal_total": float(sum_principal),
        "interest_total": float(sum_interest),
        "amount_total": float(sum_total),
        "paid_total": float(sum_paid),
        "remaining_total": float(sum_remaining),
        "late_fee_total": float(sum_late_fee),
        "status_breakdown": {k: int(v) for k, v in status_counts.items()},
    }

    return {
        "items": page_items,
        "grouped_items": grouped_page,
        "pagination": {
            "total": pagination_total,
            "take": effective_take,
            "skip": effective_skip,
            "page": (effective_skip // effective_take) + 1 if effective_take else 1,
            "has_next": has_next,
        },
        "stats": stats,
        "meta": {
            "currency_id": currency_id_filter,
            "amounts_in_base": amounts_in_base,
            "base_currency_id": base_currency_id,
            "base_currency_code": getattr(base_currency, "code", None),
        },
        "filters": {
            "fiscal_year_id": fiscal_year_id,
            "due_from": due_from,
            "due_to": due_to,
            "status": status_filter,
            "status_in": sorted(status_in) if status_in else None,
            "bucket": bucket,
            "min_overdue_days": min_overdue_days_val,
            "group_by": "invoice" if group_by_invoice else None,
            "person_id": person_id_filter,
            "invoice_id": invoice_id_filter,
            "currency_id": currency_id_filter,
        },
    }


def _format_date_for_calendar(value: Any, calendar_type: CalendarType) -> str | None:
    if value is None:
        return None
    dt_value: datetime | None = None
    if isinstance(value, datetime):
        dt_value = value
    elif isinstance(value, date):
        dt_value = datetime.combine(value, datetime.min.time())
    elif isinstance(value, str):
        return value
    if dt_value is None:
        return str(value)
    formatted = CalendarConverter.format_datetime(dt_value, calendar_type)
    return formatted.get("date_only") or formatted.get("formatted")


def _installments_query_for_flat_export(query: Dict[str, Any]) -> Dict[str, Any]:
    q = dict(query or {})
    q.pop("group_by", None)
    return q


def export_installments_csv(
    db: Session,
    business_id: int,
    query: Dict[str, Any],
    calendar_type: CalendarType = "gregorian",
) -> bytes:
    """
    خروجی CSV اقساط بر اساس همان فیلترهای search_installments.
    """
    data = search_installments(db, business_id, _installments_query_for_flat_export(query), disable_pagination=True)
    items = data.get("items") or []
    output = io.StringIO()
    writer = csv.writer(output)
    # header
    writer.writerow([
        "invoice_id",
        "invoice_code",
        "person_id",
        "person_name",
        "person_mobile",
        "document_date",
        "seq",
        "due_date",
        "status",
        "principal",
        "interest",
        "total",
        "paid_amount",
        "remaining",
        "overdue_days",
        "late_fee_amount",
    ])
    for it in items:
        writer.writerow([
            it.get("invoice_id"),
            it.get("invoice_code"),
            it.get("person_id"),
            it.get("person_name"),
            it.get("person_mobile"),
            _format_date_for_calendar(it.get("document_date"), calendar_type),
            it.get("seq"),
            _format_date_for_calendar(it.get("due_date"), calendar_type),
            it.get("status"),
            it.get("principal"),
            it.get("interest"),
            it.get("total"),
            it.get("paid_amount"),
            it.get("remaining"),
            it.get("overdue_days"),
            it.get("late_fee_amount"),
        ])
    return output.getvalue().encode("utf-8-sig")


def export_installments_xlsx(
    db: Session,
    business_id: int,
    query: Dict[str, Any],
    calendar_type: CalendarType = "gregorian",
) -> tuple[bytes, str, str]:
    """
    تلاش برای ساخت فایل XLSX؛ اگر کتابخانه موجود نبود، به CSV برمی‌گردیم.
    Returns: (content_bytes, mime_type, file_ext)
    """
    try:
        from openpyxl import Workbook  # type: ignore
        wb = Workbook()
        ws = wb.active
        ws.title = "Installments"
        headers = [
            "invoice_id",
            "invoice_code",
            "person_id",
            "person_name",
            "person_mobile",
            "document_date",
            "seq",
            "due_date",
            "status",
            "principal",
            "interest",
            "total",
            "paid_amount",
            "remaining",
            "overdue_days",
            "late_fee_amount",
        ]
        ws.append(headers)
        data = search_installments(db, business_id, _installments_query_for_flat_export(query), disable_pagination=True)
        for it in data.get("items", []):
            ws.append([
                it.get("invoice_id"),
                it.get("invoice_code"),
                it.get("person_id"),
                it.get("person_name"),
                it.get("person_mobile"),
                _format_date_for_calendar(it.get("document_date"), calendar_type),
                it.get("seq"),
                _format_date_for_calendar(it.get("due_date"), calendar_type),
                it.get("status"),
                it.get("principal"),
                it.get("interest"),
                it.get("total"),
                it.get("paid_amount"),
                it.get("remaining"),
                it.get("overdue_days"),
                it.get("late_fee_amount"),
            ])
        bio = io.BytesIO()
        wb.save(bio)
        return bio.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    except Exception:
        # Fallback: CSV
        content = export_installments_csv(db, business_id, query, calendar_type=calendar_type)
        return content, "text/csv; charset=utf-8", "csv"


def _invoice_amount_for_aggregate(
    db: Session,
    document: Document,
    amount: Any,
    *,
    currency_id: Optional[int],
    rate_cache: Dict[int, Decimal],
    base_currency_by_business: Dict[int, Optional[int]],
) -> Decimal:
    """برای تجمیع گزارش‌ها: بدون فیلتر ارز → معادل پایه؛ با فیلتر → مبلغ بومی."""
    native = Decimal(str(amount or 0))
    if currency_id is not None:
        return native
    from app.services.person_service import amount_in_document_currency_to_base

    return amount_in_document_currency_to_base(
        db,
        document,
        native,
        rate_cache=rate_cache,
        base_currency_by_business=base_currency_by_business,
    )


def get_daily_sales_report(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int] = None,
    currency_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    skip: int = 0,
    take: int = 50,
) -> Dict[str, Any]:
    """
    گزارش فروش روزانه
    
    Args:
        db: نشست پایگاه داده
        business_id: شناسه کسب‌وکار
        fiscal_year_id: شناسه سال مالی (اختیاری)
        currency_id: شناسه ارز (اختیاری؛ خالی = جمع معادل ارز پایه)
        date_from: از تاریخ (اختیاری، فرمت YYYY-MM-DD)
        date_to: تا تاریخ (اختیاری، فرمت YYYY-MM-DD)
        skip: تعداد رکوردهای رد شده برای pagination
        take: تعداد رکوردهای برگشتی
    
    Returns:
        dict: {
            'items': لیست روزها با آمار فروش,
            'summary': خلاصه آمار,
            'pagination': اطلاعات pagination
        }
    """
    from collections import defaultdict
    
    # تبدیل تاریخ‌ها
    date_from_obj = None
    date_to_obj = None
    
    if date_from:
        try:
            date_from_obj = _parse_iso_date(date_from)
        except Exception:
            pass
    
    if date_to:
        try:
            date_to_obj = _parse_iso_date(date_to)
        except Exception:
            pass
    
    # اگر تاریخ‌ها مشخص نشده‌اند، از سال مالی استفاده کن
    if date_from_obj is None or date_to_obj is None:
        try:
            if fiscal_year_id:
                fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == fiscal_year_id).first()
            else:
                fiscal_year = db.query(FiscalYear).filter(
                    and_(
                        FiscalYear.business_id == business_id,
                        FiscalYear.is_last == True
                    )
                ).first()
            
            if fiscal_year:
                if date_from_obj is None:
                    date_from_obj = fiscal_year.start_date
                if date_to_obj is None:
                    date_to_obj = fiscal_year.end_date if fiscal_year.end_date else date.today()
        except Exception:
            pass
    
    # اگر هنوز تاریخ مشخص نشده
    if date_to_obj is None:
        date_to_obj = date.today()
    if date_from_obj is None:
        date_from_obj = date.today()
    
    # Query فاکتورهای فروش (کل Document برای تبدیل FX)
    sales_query = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_SALES,
            Document.is_proforma == False,
            Document.document_date >= date_from_obj,
            Document.document_date <= date_to_obj,
        )
    )
    
    if currency_id:
        sales_query = sales_query.filter(Document.currency_id == currency_id)
    
    if fiscal_year_id:
        sales_query = sales_query.filter(Document.fiscal_year_id == fiscal_year_id)
    
    sales_documents = sales_query.order_by(Document.document_date.asc()).all()
    rate_cache: Dict[int, Decimal] = {}
    base_currency_by_business: Dict[int, Optional[int]] = {}
    amounts_in_base = currency_id is None
    
    # گروه‌بندی بر اساس روز
    daily_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        'date': None,
        'invoice_count': 0,
        'total_gross': Decimal(0),
        'total_discount': Decimal(0),
        'total_tax': Decimal(0),
        'total_net': Decimal(0),
    })
    
    for doc in sales_documents:
        doc_date = doc.document_date
        if not doc_date:
            continue
        
        date_key = doc_date.isoformat()
        extra_info = doc.extra_info or {}
        totals = extra_info.get('totals') or {}
        
        daily_stats[date_key]['date'] = doc_date.isoformat()
        daily_stats[date_key]['invoice_count'] += 1
        daily_stats[date_key]['total_gross'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('gross', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        daily_stats[date_key]['total_discount'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('discount', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        daily_stats[date_key]['total_tax'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('tax', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        daily_stats[date_key]['total_net'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('net', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
    
    # تبدیل به لیست و مرتب‌سازی (ترتیب نزولی)
    items = []
    for date_key in sorted(daily_stats.keys(), reverse=True):
        stats = daily_stats[date_key]
        items.append({
            'date': stats['date'],
            'invoice_count': stats['invoice_count'],
            'total_gross': float(stats['total_gross']),
            'total_discount': float(stats['total_discount']),
            'total_tax': float(stats['total_tax']),
            'total_net': float(stats['total_net']),
        })
    
    total = len(items)
    current_page = (skip // take) + 1
    total_pages = (total + take - 1) // take if take > 0 else 1
    paginated_items = items[skip:skip + take]
    
    total_invoice_count = sum(item['invoice_count'] for item in items)
    total_gross_sum = sum(item['total_gross'] for item in items)
    total_discount_sum = sum(item['total_discount'] for item in items)
    total_tax_sum = sum(item['total_tax'] for item in items)
    total_net_sum = sum(item['total_net'] for item in items)
    
    return {
        'items': paginated_items,
        'summary': {
            'total_count': total,
            'total_invoice_count': total_invoice_count,
            'total_gross': float(total_gross_sum),
            'total_discount': float(total_discount_sum),
            'total_tax': float(total_tax_sum),
            'total_net': float(total_net_sum),
        },
        'pagination': {
            'total': total,
            'page': current_page,
            'per_page': take,
            'total_pages': total_pages,
            'has_next': current_page < total_pages,
            'has_prev': current_page > 1,
        },
        'meta': {
            'currency_id': currency_id,
            'amounts_in_base': amounts_in_base,
        },
    }


def get_daily_purchases_report(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int] = None,
    currency_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    skip: int = 0,
    take: int = 50,
) -> Dict[str, Any]:
    """
    گزارش خرید روزانه
    
    Args:
        db: نشست پایگاه داده
        business_id: شناسه کسب‌وکار
        fiscal_year_id: شناسه سال مالی (اختیاری)
        currency_id: شناسه ارز (اختیاری)
        date_from: از تاریخ (اختیاری، فرمت YYYY-MM-DD)
        date_to: تا تاریخ (اختیاری، فرمت YYYY-MM-DD)
        skip: تعداد رکوردهای رد شده برای pagination
        take: تعداد رکوردهای برگشتی
    
    Returns:
        dict: {
            'items': لیست روزها با آمار خرید,
            'summary': خلاصه آمار,
            'pagination': اطلاعات pagination
        }
    """
    from collections import defaultdict
    
    # تبدیل تاریخ‌ها
    date_from_obj = None
    date_to_obj = None
    
    if date_from:
        try:
            date_from_obj = _parse_iso_date(date_from)
        except Exception:
            pass
    
    if date_to:
        try:
            date_to_obj = _parse_iso_date(date_to)
        except Exception:
            pass
    
    # اگر تاریخ‌ها مشخص نشده‌اند، از سال مالی استفاده کن
    if date_from_obj is None or date_to_obj is None:
        try:
            if fiscal_year_id:
                fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == fiscal_year_id).first()
            else:
                fiscal_year = db.query(FiscalYear).filter(
                    and_(
                        FiscalYear.business_id == business_id,
                        FiscalYear.is_last == True
                    )
                ).first()
            
            if fiscal_year:
                if date_from_obj is None:
                    date_from_obj = fiscal_year.start_date
                if date_to_obj is None:
                    date_to_obj = fiscal_year.end_date if fiscal_year.end_date else date.today()
        except Exception:
            pass
    
    # اگر هنوز تاریخ مشخص نشده
    if date_to_obj is None:
        date_to_obj = date.today()
    if date_from_obj is None:
        date_from_obj = date.today()
    
    # Query فاکتورهای خرید (کل Document برای تبدیل FX)
    purchases_query = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_PURCHASE,
            Document.is_proforma == False,
            Document.document_date >= date_from_obj,
            Document.document_date <= date_to_obj,
        )
    )
    
    if currency_id:
        purchases_query = purchases_query.filter(Document.currency_id == currency_id)
    
    if fiscal_year_id:
        purchases_query = purchases_query.filter(Document.fiscal_year_id == fiscal_year_id)
    
    purchases_documents = purchases_query.order_by(Document.document_date.asc()).all()
    rate_cache: Dict[int, Decimal] = {}
    base_currency_by_business: Dict[int, Optional[int]] = {}
    amounts_in_base = currency_id is None
    
    # گروه‌بندی بر اساس روز
    daily_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        'date': None,
        'invoice_count': 0,
        'total_gross': Decimal(0),
        'total_discount': Decimal(0),
        'total_tax': Decimal(0),
        'total_net': Decimal(0),
    })
    
    for doc in purchases_documents:
        doc_date = doc.document_date
        if not doc_date:
            continue
        
        date_key = doc_date.isoformat()
        extra_info = doc.extra_info or {}
        totals = extra_info.get('totals') or {}
        
        daily_stats[date_key]['date'] = doc_date.isoformat()
        daily_stats[date_key]['invoice_count'] += 1
        daily_stats[date_key]['total_gross'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('gross', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        daily_stats[date_key]['total_discount'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('discount', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        daily_stats[date_key]['total_tax'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('tax', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        daily_stats[date_key]['total_net'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('net', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
    
    # تبدیل به لیست و مرتب‌سازی (ترتیب نزولی)
    items = []
    for date_key in sorted(daily_stats.keys(), reverse=True):
        stats = daily_stats[date_key]
        items.append({
            'date': stats['date'],
            'invoice_count': stats['invoice_count'],
            'total_gross': float(stats['total_gross']),
            'total_discount': float(stats['total_discount']),
            'total_tax': float(stats['total_tax']),
            'total_net': float(stats['total_net']),
        })
    
    total = len(items)
    current_page = (skip // take) + 1
    total_pages = (total + take - 1) // take if take > 0 else 1
    paginated_items = items[skip:skip + take]
    
    total_invoice_count = sum(item['invoice_count'] for item in items)
    total_gross_sum = sum(item['total_gross'] for item in items)
    total_discount_sum = sum(item['total_discount'] for item in items)
    total_tax_sum = sum(item['total_tax'] for item in items)
    total_net_sum = sum(item['total_net'] for item in items)
    
    return {
        'items': paginated_items,
        'summary': {
            'total_count': total,
            'total_invoice_count': total_invoice_count,
            'total_gross': float(total_gross_sum),
            'total_discount': float(total_discount_sum),
            'total_tax': float(total_tax_sum),
            'total_net': float(total_net_sum),
        },
        'pagination': {
            'total': total,
            'page': current_page,
            'per_page': take,
            'total_pages': total_pages,
            'has_next': current_page < total_pages,
            'has_prev': current_page > 1,
        },
        'meta': {
            'currency_id': currency_id,
            'amounts_in_base': amounts_in_base,
        },
    }


def get_monthly_sales_report(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int] = None,
    currency_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    skip: int = 0,
    take: int = 50,
    calendar_type: Optional[str] = "gregorian",
) -> Dict[str, Any]:
    """
    گزارش فروش ماهانه
    
    Args:
        db: نشست پایگاه داده
        business_id: شناسه کسب‌وکار
        fiscal_year_id: شناسه سال مالی (اختیاری)
        currency_id: شناسه ارز (اختیاری)
        date_from: از تاریخ (اختیاری، فرمت YYYY-MM-DD)
        date_to: تا تاریخ (اختیاری، فرمت YYYY-MM-DD)
        skip: تعداد رکوردهای رد شده برای pagination
        take: تعداد رکوردهای برگشتی
    
    Returns:
        dict: {
            'items': لیست ماه‌ها با آمار فروش,
            'summary': خلاصه آمار,
            'pagination': اطلاعات pagination
        }
    """
    from collections import defaultdict
    
    # تبدیل تاریخ‌ها
    date_from_obj = None
    date_to_obj = None
    
    if date_from:
        try:
            date_from_obj = _parse_iso_date(date_from)
        except Exception:
            pass
    
    if date_to:
        try:
            date_to_obj = _parse_iso_date(date_to)
        except Exception:
            pass
    
    # اگر تاریخ‌ها مشخص نشده‌اند، از سال مالی استفاده کن
    if date_from_obj is None or date_to_obj is None:
        try:
            if fiscal_year_id:
                fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == fiscal_year_id).first()
            else:
                fiscal_year = db.query(FiscalYear).filter(
                    and_(
                        FiscalYear.business_id == business_id,
                        FiscalYear.is_last == True
                    )
                ).first()
            
            if fiscal_year:
                if date_from_obj is None:
                    date_from_obj = fiscal_year.start_date
                if date_to_obj is None:
                    date_to_obj = fiscal_year.end_date if fiscal_year.end_date else date.today()
        except Exception:
            pass
    
    # اگر هنوز تاریخ مشخص نشده
    if date_to_obj is None:
        date_to_obj = date.today()
    if date_from_obj is None:
        date_from_obj = date.today()
    
    # Query فاکتورهای فروش (کل Document برای تبدیل FX)
    sales_query = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_SALES,
            Document.is_proforma == False,
            Document.document_date >= date_from_obj,
            Document.document_date <= date_to_obj,
        )
    )
    
    if currency_id:
        sales_query = sales_query.filter(Document.currency_id == currency_id)
    
    if fiscal_year_id:
        sales_query = sales_query.filter(Document.fiscal_year_id == fiscal_year_id)
    
    sales_documents = sales_query.order_by(Document.document_date.asc()).all()
    rate_cache: Dict[int, Decimal] = {}
    base_currency_by_business: Dict[int, Optional[int]] = {}
    amounts_in_base = currency_id is None
    
    from app.core.date_input import calendar_month_parts

    # گروه‌بندی بر اساس ماه تقویم نمایش
    monthly_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        'year': None,
        'month': None,
        'month_key': None,
        'invoice_count': 0,
        'total_gross': Decimal(0),
        'total_discount': Decimal(0),
        'total_tax': Decimal(0),
        'total_net': Decimal(0),
        'date': None,
    })
    
    for doc in sales_documents:
        doc_date = doc.document_date
        if not doc_date:
            continue
        if isinstance(doc_date, datetime):
            doc_date = doc_date.date()

        year, month, month_key, first_day_of_month = calendar_month_parts(doc_date, calendar_type)
        extra_info = doc.extra_info or {}
        totals = extra_info.get('totals') or {}
        
        monthly_stats[month_key]['year'] = year
        monthly_stats[month_key]['month'] = month
        monthly_stats[month_key]['month_key'] = month_key
        monthly_stats[month_key]['date'] = first_day_of_month
        monthly_stats[month_key]['invoice_count'] += 1
        monthly_stats[month_key]['total_gross'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('gross', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        monthly_stats[month_key]['total_discount'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('discount', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        monthly_stats[month_key]['total_tax'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('tax', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
        monthly_stats[month_key]['total_net'] += _invoice_amount_for_aggregate(
            db, doc, totals.get('net', 0), currency_id=currency_id,
            rate_cache=rate_cache, base_currency_by_business=base_currency_by_business,
        )
    
    # تبدیل به لیست و مرتب‌سازی (ترتیب نزولی)
    items = []
    for month_key in sorted(monthly_stats.keys(), reverse=True):
        stats = monthly_stats[month_key]
        first_day_of_month = stats.get('date')
        
        items.append({
            'year': stats['year'],
            'month': stats['month'],
            'month_key': stats['month_key'],
            'date': first_day_of_month.isoformat() if first_day_of_month else None,
            'invoice_count': stats['invoice_count'],
            'total_gross': float(stats['total_gross']),
            'total_discount': float(stats['total_discount']),
            'total_tax': float(stats['total_tax']),
            'total_net': float(stats['total_net']),
        })
    
    # Pagination
    total = len(items)
    current_page = (skip // take) + 1
    total_pages = (total + take - 1) // take if take > 0 else 1
    paginated_items = items[skip:skip + take]
    
    total_invoice_count = sum(item['invoice_count'] for item in items)
    total_gross_sum = sum(item['total_gross'] for item in items)
    total_discount_sum = sum(item['total_discount'] for item in items)
    total_tax_sum = sum(item['total_tax'] for item in items)
    total_net_sum = sum(item['total_net'] for item in items)
    
    return {
        'items': paginated_items,
        'summary': {
            'total_count': total,
            'total_invoice_count': total_invoice_count,
            'total_gross': float(total_gross_sum),
            'total_discount': float(total_discount_sum),
            'total_tax': float(total_tax_sum),
            'total_net': float(total_net_sum),
        },
        'pagination': {
            'total': total,
            'page': current_page,
            'per_page': take,
            'total_pages': total_pages,
            'has_next': current_page < total_pages,
            'has_prev': current_page > 1,
        },
        'meta': {
            'currency_id': currency_id,
            'amounts_in_base': amounts_in_base,
            'calendar_type': calendar_type or "gregorian",
        },
    }


def get_top_customers_report(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int] = None,
    currency_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: Optional[int] = None,
    skip: int = 0,
    take: int = 50,
) -> Dict[str, Any]:
    """
    گزارش برترین مشتریان بر اساس مبلغ فروش
    
    Args:
        db: نشست پایگاه داده
        business_id: شناسه کسب‌وکار
        fiscal_year_id: شناسه سال مالی (اختیاری)
        currency_id: شناسه ارز (اختیاری)
        date_from: از تاریخ (اختیاری، فرمت YYYY-MM-DD)
        date_to: تا تاریخ (اختیاری، فرمت YYYY-MM-DD)
        limit: تعداد مشتریان برتر (اختیاری، برای pagination)
        skip: تعداد رکوردهای رد شده برای pagination
        take: تعداد رکوردهای برگشتی
    
    Returns:
        dict: {
            'items': لیست مشتریان برتر,
            'summary': خلاصه آمار,
            'pagination': اطلاعات pagination
        }
    """
    from collections import defaultdict

    from app.services.person_service import amount_in_document_currency_to_base

    # تبدیل تاریخ‌ها
    date_from_obj = None
    date_to_obj = None
    
    if date_from:
        try:
            date_from_obj = _parse_iso_date(date_from)
        except Exception:
            pass
    
    if date_to:
        try:
            date_to_obj = _parse_iso_date(date_to)
        except Exception:
            pass
    
    # اگر تاریخ‌ها مشخص نشده‌اند، از سال مالی استفاده کن
    if date_from_obj is None or date_to_obj is None:
        try:
            if fiscal_year_id:
                fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == fiscal_year_id).first()
            else:
                fiscal_year = db.query(FiscalYear).filter(
                    and_(
                        FiscalYear.business_id == business_id,
                        FiscalYear.is_last == True
                    )
                ).first()
            
            if fiscal_year:
                if date_from_obj is None:
                    date_from_obj = fiscal_year.start_date
                if date_to_obj is None:
                    date_to_obj = fiscal_year.end_date if fiscal_year.end_date else date.today()
        except Exception:
            pass
    
    # اگر هنوز تاریخ مشخص نشده، از یک بازه زمانی معقول استفاده کن
    # مثلاً از ابتدای سال جاری تا امروز
    if date_to_obj is None:
        date_to_obj = date.today()
    if date_from_obj is None:
        # اگر سال مالی پیدا نشد، از ابتدای سال جاری استفاده کن
        try:
            current_year = date.today().year
            date_from_obj = date(current_year, 1, 1)
        except Exception:
            date_from_obj = date.today()
    
    # Query فاکتورهای فروش
    sales_query = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_SALES,
            Document.is_proforma == False,
            Document.document_date >= date_from_obj,
            Document.document_date <= date_to_obj,
        )
    )
    
    if currency_id:
        sales_query = sales_query.filter(Document.currency_id == currency_id)
    
    if fiscal_year_id:
        sales_query = sales_query.filter(Document.fiscal_year_id == fiscal_year_id)
    
    sales_documents = sales_query.order_by(Document.document_date.asc()).all()

    rate_cache: Dict[int, Decimal] = {}
    base_currency_by_business: Dict[int, Optional[int]] = {}

    # Debug: لاگ تعداد فاکتورهای پیدا شده و بازه زمانی
    logger.debug(f"Top customers report: Found {len(sales_documents)} sales invoices for business {business_id}, date_range: {date_from_obj} to {date_to_obj}")
    
    # استخراج person_id از DocumentLine ها به صورت batch برای بهبود کارایی
    doc_ids = [doc.id for doc in sales_documents]
    person_id_map = {}
    if doc_ids:
        # دریافت person_id از DocumentLine برای تمام فاکتورها در یک query
        doc_lines_with_person = db.query(
            DocumentLine.document_id,
            DocumentLine.person_id
        ).filter(
            and_(
                DocumentLine.document_id.in_(doc_ids),
                DocumentLine.person_id.isnot(None)
            )
        ).all()
        
        # ساخت map از document_id به person_id (اولین person_id پیدا شده)
        for line in doc_lines_with_person:
            if line.document_id not in person_id_map:
                person_id_map[line.document_id] = line.person_id
    
    # گروه‌بندی بر اساس person_id
    customer_stats: Dict[int, Dict[str, Any]] = defaultdict(lambda: {
        'person_id': None,
        'invoice_count': 0,
        'total_sales': Decimal(0),
        'last_sale_date': None,
    })
    
    # دریافت اطلاعات شخص‌ها از پایگاه داده
    person_ids_set = set()
    invoices_without_person = 0
    
    for doc in sales_documents:
        extra_info = doc.extra_info or {}
        
        # استخراج person_id از extra_info
        person_id = extra_info.get('person_id')
        
        # اگر person_id در extra_info نبود، از person_id_map استفاده کن (از DocumentLine)
        if person_id is None:
            person_id = person_id_map.get(doc.id)
        
        if person_id is None:
            invoices_without_person += 1
            continue
        
        try:
            person_id_int = int(person_id)
        except (ValueError, TypeError):
            invoices_without_person += 1
            continue
        
        person_ids_set.add(person_id_int)
        
        # محاسبه مبلغ فروش از extra_info.totals.net (به ارز پایه برای مقایسهٔ بین ارزها)
        totals = extra_info.get('totals') or {}
        net_amount = Decimal(str(totals.get('net', 0) or 0))
        net_base = amount_in_document_currency_to_base(
            db,
            doc,
            net_amount,
            rate_cache=rate_cache,
            base_currency_by_business=base_currency_by_business,
        )

        customer_stats[person_id_int]['person_id'] = person_id_int
        customer_stats[person_id_int]['invoice_count'] += 1
        customer_stats[person_id_int]['total_sales'] += net_base
        
        # به‌روزرسانی آخرین تاریخ فروش
        doc_date = doc.document_date
        if doc_date:
            current_last_date = customer_stats[person_id_int]['last_sale_date']
            if current_last_date is None or doc_date > current_last_date:
                customer_stats[person_id_int]['last_sale_date'] = doc_date
    
    # Debug: لاگ تعداد فاکتورهای بدون person_id
    if invoices_without_person > 0:
        logger.debug(f"Top customers report: {invoices_without_person} invoices without person_id")
    
    # دریافت اطلاعات شخص‌ها از پایگاه داده
    persons_map = {}
    if person_ids_set:
        persons = db.query(Person).filter(
            and_(
                Person.business_id == business_id,
                Person.id.in_(list(person_ids_set))
            )
        ).all()
        
        for person in persons:
            # ساخت نام نمایشی
            display_name = person.alias_name or ''
            if person.company_name:
                display_name = person.company_name
            elif person.first_name or person.last_name:
                parts = []
                if person.first_name:
                    parts.append(person.first_name)
                if person.last_name:
                    parts.append(person.last_name)
                display_name = ' '.join(parts) if parts else person.alias_name or ''
            
            persons_map[person.id] = {
                'id': person.id,
                'code': person.code,
                'alias_name': person.alias_name,
                'first_name': person.first_name,
                'last_name': person.last_name,
                'company_name': person.company_name,
                'display_name': display_name,
            }
    
    # تبدیل به لیست و مرتب‌سازی بر اساس مبلغ فروش (ترتیب نزولی)
    items = []
    for person_id, stats in customer_stats.items():
        person_info = persons_map.get(person_id, {})
        
        items.append({
            'person_id': person_id,
            'person_code': person_info.get('code'),
            'person_name': person_info.get('display_name', person_info.get('alias_name', '')),
            'invoice_count': stats['invoice_count'],
            'total_sales': float(stats['total_sales']),
            'last_sale_date': stats['last_sale_date'].isoformat() if stats['last_sale_date'] else None,
        })
    
    # مرتب‌سازی بر اساس مبلغ فروش (ترتیب نزولی)
    items.sort(key=lambda x: x['total_sales'], reverse=True)
    
    # اعمال limit اگر مشخص شده باشد
    if limit is not None and limit > 0:
        items = items[:limit]
    
    # Pagination
    total = len(items)
    current_page = (skip // take) + 1
    total_pages = (total + take - 1) // take if take > 0 else 1
    paginated_items = items[skip:skip + take]
    
    # محاسبه خلاصه
    total_customers = len(customer_stats)
    total_invoice_count = sum(item['invoice_count'] for item in items)
    total_sales_sum = sum(item['total_sales'] for item in items)
    
    return {
        'items': paginated_items,
        'summary': {
            'total_count': total,
            'total_customers': total_customers,
            'total_invoice_count': total_invoice_count,
            'total_sales': float(total_sales_sum),
        },
        'pagination': {
            'total': total,
            'page': current_page,
            'per_page': take,
            'total_pages': total_pages,
            'has_next': current_page < total_pages,
            'has_prev': current_page > 1,
        }
    }


def get_top_suppliers_report(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int] = None,
    currency_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: Optional[int] = None,
    skip: int = 0,
    take: int = 50,
) -> Dict[str, Any]:
    """
    گزارش برترین تامین‌کنندگان بر اساس مبلغ خرید
    
    Args:
        db: نشست پایگاه داده
        business_id: شناسه کسب‌وکار
        fiscal_year_id: شناسه سال مالی (اختیاری)
        currency_id: شناسه ارز (اختیاری)
        date_from: از تاریخ (اختیاری، فرمت YYYY-MM-DD)
        date_to: تا تاریخ (اختیاری، فرمت YYYY-MM-DD)
        limit: تعداد تامین‌کنندگان برتر (اختیاری، برای pagination)
        skip: تعداد رکوردهای رد شده برای pagination
        take: تعداد رکوردهای برگشتی
    
    Returns:
        dict: {
            'items': لیست تامین‌کنندگان برتر,
            'summary': خلاصه آمار,
            'pagination': اطلاعات pagination
        }
    """
    from collections import defaultdict
    
    # تبدیل تاریخ‌ها
    date_from_obj = None
    date_to_obj = None
    
    if date_from:
        try:
            date_from_obj = _parse_iso_date(date_from)
        except Exception:
            pass
    
    if date_to:
        try:
            date_to_obj = _parse_iso_date(date_to)
        except Exception:
            pass
    
    # اگر تاریخ‌ها مشخص نشده‌اند، از سال مالی استفاده کن
    if date_from_obj is None or date_to_obj is None:
        try:
            if fiscal_year_id:
                fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == fiscal_year_id).first()
            else:
                fiscal_year = db.query(FiscalYear).filter(
                    and_(
                        FiscalYear.business_id == business_id,
                        FiscalYear.is_last == True
                    )
                ).first()
            
            if fiscal_year:
                if date_from_obj is None:
                    date_from_obj = fiscal_year.start_date
                if date_to_obj is None:
                    date_to_obj = fiscal_year.end_date if fiscal_year.end_date else date.today()
        except Exception:
            pass
    
    # اگر هنوز تاریخ مشخص نشده، از یک بازه زمانی معقول استفاده کن
    # مثلاً از ابتدای سال جاری تا امروز
    if date_to_obj is None:
        date_to_obj = date.today()
    if date_from_obj is None:
        # اگر سال مالی پیدا نشد، از ابتدای سال جاری استفاده کن
        try:
            current_year = date.today().year
            date_from_obj = date(current_year, 1, 1)
        except Exception:
            date_from_obj = date.today()
    
    # Query فاکتورهای خرید
    purchases_query = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_PURCHASE,
            Document.is_proforma == False,
            Document.document_date >= date_from_obj,
            Document.document_date <= date_to_obj,
        )
    )
    
    if currency_id:
        purchases_query = purchases_query.filter(Document.currency_id == currency_id)
    
    if fiscal_year_id:
        purchases_query = purchases_query.filter(Document.fiscal_year_id == fiscal_year_id)
    
    purchases_documents = purchases_query.order_by(Document.document_date.asc()).all()

    rate_cache: Dict[int, Decimal] = {}
    base_currency_by_business: Dict[int, Optional[int]] = {}

    # Debug: لاگ تعداد فاکتورهای پیدا شده
    logger.debug(f"Top suppliers report: Found {len(purchases_documents)} purchase invoices for business {business_id}")
    
    # استخراج person_id از DocumentLine ها به صورت batch برای بهبود کارایی
    doc_ids = [doc.id for doc in purchases_documents]
    person_id_map = {}
    if doc_ids:
        # دریافت person_id از DocumentLine برای تمام فاکتورها در یک query
        doc_lines_with_person = db.query(
            DocumentLine.document_id,
            DocumentLine.person_id
        ).filter(
            and_(
                DocumentLine.document_id.in_(doc_ids),
                DocumentLine.person_id.isnot(None)
            )
        ).all()
        
        # ساخت map از document_id به person_id (اولین person_id پیدا شده)
        for line in doc_lines_with_person:
            if line.document_id not in person_id_map:
                person_id_map[line.document_id] = line.person_id
    
    # گروه‌بندی بر اساس person_id
    supplier_stats: Dict[int, Dict[str, Any]] = defaultdict(lambda: {
        'person_id': None,
        'invoice_count': 0,
        'total_purchases': Decimal(0),
        'last_purchase_date': None,
    })
    
    # دریافت اطلاعات شخص‌ها از پایگاه داده
    person_ids_set = set()
    invoices_without_person = 0
    
    for doc in purchases_documents:
        extra_info = doc.extra_info or {}
        
        # استخراج person_id از extra_info
        person_id = extra_info.get('person_id')
        
        # اگر person_id در extra_info نبود، از person_id_map استفاده کن (از DocumentLine)
        if person_id is None:
            person_id = person_id_map.get(doc.id)
        
        if person_id is None:
            invoices_without_person += 1
            continue
        
        try:
            person_id_int = int(person_id)
        except (ValueError, TypeError):
            invoices_without_person += 1
            continue
        
        person_ids_set.add(person_id_int)
        
        # محاسبه مبلغ خرید از extra_info.totals.net (به ارز پایه)
        totals = extra_info.get('totals') or {}
        net_amount = Decimal(str(totals.get('net', 0) or 0))
        net_base = amount_in_document_currency_to_base(
            db,
            doc,
            net_amount,
            rate_cache=rate_cache,
            base_currency_by_business=base_currency_by_business,
        )

        supplier_stats[person_id_int]['person_id'] = person_id_int
        supplier_stats[person_id_int]['invoice_count'] += 1
        supplier_stats[person_id_int]['total_purchases'] += net_base
        
        # به‌روزرسانی آخرین تاریخ خرید
        doc_date = doc.document_date
        if doc_date:
            current_last_date = supplier_stats[person_id_int]['last_purchase_date']
            if current_last_date is None or doc_date > current_last_date:
                supplier_stats[person_id_int]['last_purchase_date'] = doc_date
    
    # Debug: لاگ تعداد فاکتورهای بدون person_id و تعداد تامین‌کنندگان پیدا شده
    if invoices_without_person > 0:
        logger.debug(f"Top suppliers report: {invoices_without_person} invoices without person_id out of {len(purchases_documents)} total")
    logger.debug(f"Top suppliers report: Found {len(person_ids_set)} unique suppliers")
    
    # دریافت اطلاعات شخص‌ها از پایگاه داده
    persons_map = {}
    if person_ids_set:
        persons = db.query(Person).filter(
            and_(
                Person.business_id == business_id,
                Person.id.in_(list(person_ids_set))
            )
        ).all()
        
        for person in persons:
            # ساخت نام نمایشی
            display_name = person.alias_name or ''
            if person.company_name:
                display_name = person.company_name
            elif person.first_name or person.last_name:
                parts = []
                if person.first_name:
                    parts.append(person.first_name)
                if person.last_name:
                    parts.append(person.last_name)
                display_name = ' '.join(parts) if parts else person.alias_name or ''
            
            persons_map[person.id] = {
                'id': person.id,
                'code': person.code,
                'alias_name': person.alias_name,
                'first_name': person.first_name,
                'last_name': person.last_name,
                'company_name': person.company_name,
                'display_name': display_name,
            }
    
    # تبدیل به لیست و مرتب‌سازی بر اساس مبلغ خرید (ترتیب نزولی)
    items = []
    for person_id, stats in supplier_stats.items():
        person_info = persons_map.get(person_id, {})
        
        items.append({
            'person_id': person_id,
            'person_code': person_info.get('code'),
            'person_name': person_info.get('display_name', person_info.get('alias_name', '')),
            'invoice_count': stats['invoice_count'],
            'total_purchases': float(stats['total_purchases']),
            'last_purchase_date': stats['last_purchase_date'].isoformat() if stats['last_purchase_date'] else None,
        })
    
    # مرتب‌سازی بر اساس مبلغ خرید (ترتیب نزولی)
    items.sort(key=lambda x: x['total_purchases'], reverse=True)
    
    # اعمال limit اگر مشخص شده باشد
    if limit is not None and limit > 0:
        items = items[:limit]
    
    # Pagination
    total = len(items)
    current_page = (skip // take) + 1
    total_pages = (total + take - 1) // take if take > 0 else 1
    paginated_items = items[skip:skip + take]
    
    # محاسبه خلاصه
    total_suppliers = len(supplier_stats)
    total_invoice_count = sum(item['invoice_count'] for item in items)
    total_purchases_sum = sum(item['total_purchases'] for item in items)
    
    return {
        'items': paginated_items,
        'summary': {
            'total_count': total,
            'total_suppliers': total_suppliers,
            'total_invoice_count': total_invoice_count,
            'total_purchases': float(total_purchases_sum),
        },
        'pagination': {
            'total': total,
            'page': current_page,
            'per_page': take,
            'total_pages': total_pages,
            'has_next': current_page < total_pages,
            'has_prev': current_page > 1,
        }
    }


def get_materials_consumption_report(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int] = None,
    currency_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    product_id: Optional[int] = None,
    warehouse_id: Optional[int] = None,
    skip: int = 0,
    take: int = 50,
) -> Dict[str, Any]:
    """
    گزارش مصرف مواد از فاکتورهای تولید
    
    این گزارش خطوط فاکتورهای تولید (invoice_production) که movement: "out" دارند را نمایش می‌دهد.
    این خطوط نشان‌دهنده مواد اولیه مصرف شده در فرآیند تولید هستند.
    
    Args:
        db: نشست پایگاه داده
        business_id: شناسه کسب‌وکار
        fiscal_year_id: شناسه سال مالی (اختیاری)
        currency_id: شناسه ارز (اختیاری)
        date_from: از تاریخ (اختیاری، فرمت YYYY-MM-DD)
        date_to: تا تاریخ (اختیاری، فرمت YYYY-MM-DD)
        product_id: شناسه محصول (اختیاری)
        warehouse_id: شناسه انبار (اختیاری)
        skip: تعداد رکوردهای رد شده برای pagination
        take: تعداد رکوردهای برگشتی
    
    Returns:
        dict: {
            'items': لیست خطوط مصرف مواد,
            'summary': خلاصه آمار,
            'pagination': اطلاعات pagination
        }
    """
    # تبدیل تاریخ‌ها
    date_from_obj = None
    date_to_obj = None
    
    if date_from:
        try:
            date_from_obj = _parse_iso_date(date_from)
        except Exception:
            pass
    
    if date_to:
        try:
            date_to_obj = _parse_iso_date(date_to)
        except Exception:
            pass
    
    # اگر تاریخ‌ها مشخص نشده‌اند، از سال مالی استفاده کن
    if date_from_obj is None or date_to_obj is None:
        try:
            if fiscal_year_id:
                fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == fiscal_year_id).first()
            else:
                fiscal_year = db.query(FiscalYear).filter(
                    and_(
                        FiscalYear.business_id == business_id,
                        FiscalYear.is_last == True
                    )
                ).first()
            
            if fiscal_year:
                if date_from_obj is None:
                    date_from_obj = fiscal_year.start_date
                if date_to_obj is None:
                    date_to_obj = fiscal_year.end_date if fiscal_year.end_date else date.today()
        except Exception:
            pass
    
    # اگر هنوز تاریخ مشخص نشده، از یک بازه زمانی معقول استفاده کن
    if date_to_obj is None:
        date_to_obj = date.today()
    if date_from_obj is None:
        try:
            current_year = date.today().year
            date_from_obj = date(current_year, 1, 1)
        except Exception:
            date_from_obj = date.today()
    
    # Query فاکتورهای تولید
    production_query = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_PRODUCTION,
            Document.is_proforma == False,
            Document.document_date >= date_from_obj,
            Document.document_date <= date_to_obj,
        )
    )
    
    if currency_id:
        production_query = production_query.filter(Document.currency_id == currency_id)
    
    if fiscal_year_id:
        production_query = production_query.filter(Document.fiscal_year_id == fiscal_year_id)
    
    production_documents = production_query.order_by(Document.document_date.asc()).all()
    
    doc_ids = [doc.id for doc in production_documents]
    rate_cache: Dict[int, Decimal] = {}
    base_currency_by_business: Dict[int, Optional[int]] = {}
    amounts_in_base = currency_id is None

    if not doc_ids:
        return {
            'items': [],
            'summary': {
                'total_count': 0,
                'total_quantity': 0.0,
                'total_amount': 0.0,
            },
            'pagination': {
                'total': 0,
                'page': 1,
                'per_page': take,
                'total_pages': 1,
                'has_next': False,
                'has_prev': False,
            }
        }
    
    # Query خطوط فاکتورها که movement: "out" دارند (مواد مصرف شده)
    lines_query = db.query(
        InvoiceItemLine,
        Document,
    ).join(
        Document, Document.id == InvoiceItemLine.document_id
    ).filter(
        and_(
            InvoiceItemLine.document_id.in_(doc_ids),
            InvoiceItemLine.product_id.isnot(None),
        )
    )
    
    if product_id:
        lines_query = lines_query.filter(InvoiceItemLine.product_id == product_id)
    
    lines_with_docs = lines_query.all()
    
    # فیلتر کردن خطوطی که movement: "out" دارند
    items = []
    product_ids_set = set()
    warehouse_ids_set = set()
    
    for line, doc in lines_with_docs:
        line_info = line.extra_info or {}
        movement = line_info.get('movement')
        
        # فقط خطوطی که movement: "out" دارند (مواد مصرف شده)
        if movement != 'out':
            continue
        
        # فیلتر انبار
        line_warehouse_id = line_info.get('warehouse_id')
        if warehouse_id and line_warehouse_id != warehouse_id:
            continue
        
        product_ids_set.add(line.product_id)
        if line_warehouse_id:
            warehouse_ids_set.add(line_warehouse_id)
        
        # محاسبه مبلغ (بدون فیلتر ارز → معادل پایه)
        unit_price = Decimal(str(line_info.get('unit_price', 0) or 0))
        quantity = Decimal(str(line.quantity or 0))
        amount = unit_price * quantity
        amount = _invoice_amount_for_aggregate(
            db,
            doc,
            amount,
            currency_id=currency_id,
            rate_cache=rate_cache,
            base_currency_by_business=base_currency_by_business,
        )
        unit_price_out = float(amount / quantity) if quantity != 0 else float(unit_price)

        items.append({
            'document_id': doc.id,
            'document_code': doc.code,
            'document_date': doc.document_date.isoformat() if doc.document_date else None,
            'product_id': line.product_id,
            'warehouse_id': line_warehouse_id,
            'quantity': float(quantity),
            'unit_price': unit_price_out,
            'amount': float(amount),
            'description': line.description,
            'document_currency_id': doc.currency_id,
            'amounts_in_base': amounts_in_base,
        })
    
    # دریافت اطلاعات محصولات
    products_map = {}
    if product_ids_set:
        products = db.query(Product).filter(
            and_(
                Product.business_id == business_id,
                Product.id.in_(list(product_ids_set))
            )
        ).all()
        
        for product in products:
            products_map[product.id] = {
                'id': product.id,
                'code': product.code,
                'name': product.name,
                'unit': product.main_unit or "",
            }
    
    # دریافت اطلاعات انبارها
    warehouses_map = {}
    if warehouse_ids_set:
        from adapters.db.models.warehouse import Warehouse
        warehouses = db.query(Warehouse).filter(
            and_(
                Warehouse.business_id == business_id,
                Warehouse.id.in_(list(warehouse_ids_set))
            )
        ).all()
        
        for warehouse in warehouses:
            warehouses_map[warehouse.id] = {
                'id': warehouse.id,
                'code': warehouse.code,
                'name': warehouse.name,
            }
    
    # اضافه کردن اطلاعات محصول و انبار به آیتم‌ها
    for item in items:
        product_info = products_map.get(item['product_id'], {})
        item['product_code'] = product_info.get('code')
        item['product_name'] = product_info.get('name')
        item['product_unit'] = product_info.get('unit')
        
        if item.get('warehouse_id'):
            warehouse_info = warehouses_map.get(item['warehouse_id'], {})
            item['warehouse_code'] = warehouse_info.get('code')
            item['warehouse_name'] = warehouse_info.get('name')
        else:
            item['warehouse_code'] = None
            item['warehouse_name'] = None
    
    # مرتب‌سازی بر اساس تاریخ سند
    items.sort(key=lambda x: (x['document_date'] or '', x['document_code'] or ''))
    
    # Pagination
    total = len(items)
    current_page = (skip // take) + 1
    total_pages = (total + take - 1) // take if take > 0 else 1
    paginated_items = items[skip:skip + take]
    
    # محاسبه خلاصه
    total_quantity_sum = sum(item['quantity'] for item in items)
    total_amount_sum = sum(item['amount'] for item in items)
    
    return {
        'items': paginated_items,
        'summary': {
            'total_count': total,
            'total_quantity': float(total_quantity_sum),
            'total_amount': float(total_amount_sum),
        },
        'pagination': {
            'total': total,
            'page': current_page,
            'per_page': take,
            'total_pages': total_pages,
            'has_next': current_page < total_pages,
            'has_prev': current_page > 1,
        },
        'meta': {
            'currency_id': currency_id,
            'amounts_in_base': amounts_in_base,
        },
    }


def get_production_report(
    db: Session,
    business_id: int,
    fiscal_year_id: Optional[int] = None,
    currency_id: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    product_id: Optional[int] = None,
    warehouse_id: Optional[int] = None,
    skip: int = 0,
    take: int = 50,
) -> Dict[str, Any]:
    """
    گزارش تولید (کالاهای ساخته شده) از فاکتورهای تولید
    
    این گزارش خطوط فاکتورهای تولید (invoice_production) که movement: "in" دارند را نمایش می‌دهد.
    این خطوط نشان‌دهنده کالاهای ساخته شده در فرآیند تولید هستند.
    
    Args:
        db: نشست پایگاه داده
        business_id: شناسه کسب‌وکار
        fiscal_year_id: شناسه سال مالی (اختیاری)
        currency_id: شناسه ارز (اختیاری)
        date_from: از تاریخ (اختیاری، فرمت YYYY-MM-DD)
        date_to: تا تاریخ (اختیاری، فرمت YYYY-MM-DD)
        product_id: شناسه محصول (اختیاری)
        warehouse_id: شناسه انبار (اختیاری)
        skip: تعداد رکوردهای رد شده برای pagination
        take: تعداد رکوردهای برگشتی
    
    Returns:
        dict: {
            'items': لیست خطوط تولید,
            'summary': خلاصه آمار,
            'pagination': اطلاعات pagination
        }
    """
    # تبدیل تاریخ‌ها
    date_from_obj = None
    date_to_obj = None
    
    if date_from:
        try:
            date_from_obj = _parse_iso_date(date_from)
        except Exception:
            pass
    
    if date_to:
        try:
            date_to_obj = _parse_iso_date(date_to)
        except Exception:
            pass
    
    # اگر تاریخ‌ها مشخص نشده‌اند، از سال مالی استفاده کن
    if date_from_obj is None or date_to_obj is None:
        try:
            if fiscal_year_id:
                fiscal_year = db.query(FiscalYear).filter(FiscalYear.id == fiscal_year_id).first()
            else:
                fiscal_year = db.query(FiscalYear).filter(
                    and_(
                        FiscalYear.business_id == business_id,
                        FiscalYear.is_last == True
                    )
                ).first()
            
            if fiscal_year:
                if date_from_obj is None:
                    date_from_obj = fiscal_year.start_date
                if date_to_obj is None:
                    date_to_obj = fiscal_year.end_date if fiscal_year.end_date else date.today()
        except Exception:
            pass
    
    # اگر هنوز تاریخ مشخص نشده، از یک بازه زمانی معقول استفاده کن
    if date_to_obj is None:
        date_to_obj = date.today()
    if date_from_obj is None:
        try:
            current_year = date.today().year
            date_from_obj = date(current_year, 1, 1)
        except Exception:
            date_from_obj = date.today()
    
    # Query فاکتورهای تولید
    production_query = db.query(Document).filter(
        and_(
            Document.business_id == business_id,
            Document.document_type == INVOICE_PRODUCTION,
            Document.is_proforma == False,
            Document.document_date >= date_from_obj,
            Document.document_date <= date_to_obj,
        )
    )
    
    if currency_id:
        production_query = production_query.filter(Document.currency_id == currency_id)
    
    if fiscal_year_id:
        production_query = production_query.filter(Document.fiscal_year_id == fiscal_year_id)
    
    production_documents = production_query.order_by(Document.document_date.asc()).all()
    
    doc_ids = [doc.id for doc in production_documents]
    rate_cache: Dict[int, Decimal] = {}
    base_currency_by_business: Dict[int, Optional[int]] = {}
    amounts_in_base = currency_id is None

    if not doc_ids:
        return {
            'items': [],
            'summary': {
                'total_count': 0,
                'total_quantity': 0.0,
                'total_amount': 0.0,
            },
            'pagination': {
                'total': 0,
                'page': 1,
                'per_page': take,
                'total_pages': 1,
                'has_next': False,
                'has_prev': False,
            }
        }
    
    # Query خطوط فاکتورها که movement: "in" دارند (کالاهای تولید شده)
    lines_query = db.query(
        InvoiceItemLine,
        Document,
    ).join(
        Document, Document.id == InvoiceItemLine.document_id
    ).filter(
        and_(
            InvoiceItemLine.document_id.in_(doc_ids),
            InvoiceItemLine.product_id.isnot(None),
        )
    )
    
    if product_id:
        lines_query = lines_query.filter(InvoiceItemLine.product_id == product_id)
    
    lines_with_docs = lines_query.all()
    
    # فیلتر کردن خطوطی که movement: "in" دارند
    items = []
    product_ids_set = set()
    warehouse_ids_set = set()
    
    for line, doc in lines_with_docs:
        line_info = line.extra_info or {}
        movement = line_info.get('movement')
        
        # فقط خطوطی که movement: "in" دارند (کالاهای تولید شده)
        if movement != 'in':
            continue
        
        # فیلتر انبار
        line_warehouse_id = line_info.get('warehouse_id')
        if warehouse_id and line_warehouse_id != warehouse_id:
            continue
        
        product_ids_set.add(line.product_id)
        if line_warehouse_id:
            warehouse_ids_set.add(line_warehouse_id)
        
        # محاسبه مبلغ (بدون فیلتر ارز → معادل پایه)
        unit_price = Decimal(str(line_info.get('unit_price', 0) or 0))
        quantity = Decimal(str(line.quantity or 0))
        amount = unit_price * quantity
        amount = _invoice_amount_for_aggregate(
            db,
            doc,
            amount,
            currency_id=currency_id,
            rate_cache=rate_cache,
            base_currency_by_business=base_currency_by_business,
        )
        unit_price_out = float(amount / quantity) if quantity != 0 else float(unit_price)

        items.append({
            'document_id': doc.id,
            'document_code': doc.code,
            'document_date': doc.document_date.isoformat() if doc.document_date else None,
            'product_id': line.product_id,
            'warehouse_id': line_warehouse_id,
            'quantity': float(quantity),
            'unit_price': unit_price_out,
            'amount': float(amount),
            'description': line.description,
            'document_currency_id': doc.currency_id,
            'amounts_in_base': amounts_in_base,
        })
    
    # دریافت اطلاعات محصولات
    products_map = {}
    if product_ids_set:
        products = db.query(Product).filter(
            and_(
                Product.business_id == business_id,
                Product.id.in_(list(product_ids_set))
            )
        ).all()
        
        for product in products:
            products_map[product.id] = {
                'id': product.id,
                'code': product.code,
                'name': product.name,
                'unit': product.main_unit or "",
            }
    
    # دریافت اطلاعات انبارها
    warehouses_map = {}
    if warehouse_ids_set:
        from adapters.db.models.warehouse import Warehouse
        warehouses = db.query(Warehouse).filter(
            and_(
                Warehouse.business_id == business_id,
                Warehouse.id.in_(list(warehouse_ids_set))
            )
        ).all()
        
        for warehouse in warehouses:
            warehouses_map[warehouse.id] = {
                'id': warehouse.id,
                'code': warehouse.code,
                'name': warehouse.name,
            }
    
    # اضافه کردن اطلاعات محصول و انبار به آیتم‌ها
    for item in items:
        product_info = products_map.get(item['product_id'], {})
        item['product_code'] = product_info.get('code')
        item['product_name'] = product_info.get('name')
        item['product_unit'] = product_info.get('unit')
        
        if item.get('warehouse_id'):
            warehouse_info = warehouses_map.get(item['warehouse_id'], {})
            item['warehouse_code'] = warehouse_info.get('code')
            item['warehouse_name'] = warehouse_info.get('name')
        else:
            item['warehouse_code'] = None
            item['warehouse_name'] = None
    
    # مرتب‌سازی بر اساس تاریخ سند
    items.sort(key=lambda x: (x['document_date'] or '', x['document_code'] or ''))
    
    # Pagination
    total = len(items)
    current_page = (skip // take) + 1
    total_pages = (total + take - 1) // take if take > 0 else 1
    paginated_items = items[skip:skip + take]
    
    # محاسبه خلاصه
    total_quantity_sum = sum(item['quantity'] for item in items)
    total_amount_sum = sum(item['amount'] for item in items)
    
    return {
        'items': paginated_items,
        'summary': {
            'total_count': total,
            'total_quantity': float(total_quantity_sum),
            'total_amount': float(total_amount_sum),
        },
        'pagination': {
            'total': total,
            'page': current_page,
            'per_page': take,
            'total_pages': total_pages,
            'has_next': current_page < total_pages,
            'has_prev': current_page > 1,
        },
        'meta': {
            'currency_id': currency_id,
            'amounts_in_base': amounts_in_base,
        },
    }




def _is_account_payment_line(line: DocumentLine) -> bool:
    line_extra = line.extra_info or {}
    if line_extra.get("is_commission_line"):
        return False
    if line_extra.get("is_check_target_account") or line_extra.get("is_check_source_account"):
        return False
    if line_extra.get("is_check_allocation_offset") or line_extra.get("is_check_person_reversal"):
        return False
    tt = str(line_extra.get("transaction_type") or "").strip().lower()
    # تسویه از نوع شخص روی حساب دریافتنی/پرداختنی همان شخص ثبت می‌شود و person_id دارد.
    if tt == "person" and line.person_id is not None:
        return True
    is_wallet_line = line.person_id is None and tt == "wallet"
    if line.person_id is None and (
        line.bank_account_id is not None
        or line.cash_register_id is not None
        or line.petty_cash_id is not None
        or line.check_id is not None
        or is_wallet_line
    ):
        return True
    return False


def _sum_receipt_doc_account_payments(doc: Document) -> Decimal:
    total = Decimal(0)
    for line in doc.lines:
        if _is_account_payment_line(line):
            total += Decimal(str(line.debit)) + Decimal(str(line.credit))
    return total


def _sum_receipt_doc_payments_for_invoice(doc: Document, invoice_id: int, *, via_person_line: bool) -> Decimal:
    """مبلغ پرداخت‌شدهٔ سند دریافت/پرداخت نسبت به یک فاکتور (به ارز فاکتور)."""
    inv_id = int(invoice_id)
    doc_extra = doc.extra_info if isinstance(doc.extra_info, dict) else {}
    doc_inv = doc_extra.get("invoice_id")
    try:
        doc_matches = doc_inv is not None and int(doc_inv) == inv_id
    except (TypeError, ValueError):
        doc_matches = False

    if via_person_line:
        total = Decimal(0)
        for line in doc.lines:
            if line.person_id is None:
                continue
            extra = line.extra_info or {}
            # خط تسویه از نوع شخص طرف مقابل فاکتور نیست و نباید با تخصیص شخص جمع شود.
            if str(extra.get("transaction_type") or "").strip().lower() == "person":
                continue
            if extra.get("is_check_person_reversal"):
                continue
            raw_inv = extra.get("invoice_id")
            line_matches = False
            if raw_inv is not None:
                try:
                    line_matches = int(raw_inv) == inv_id
                except (TypeError, ValueError):
                    line_matches = False
            if not line_matches and not doc_matches:
                continue
            # پرداخت بین‌ارزی: مبلغ تسویه به ارز فاکتور
            fx_set = extra.get("fx_settlement") if isinstance(extra, dict) else None
            if isinstance(fx_set, dict) and fx_set.get("settles_amount") is not None:
                try:
                    total += Decimal(str(fx_set["settles_amount"]))
                    continue
                except Exception:
                    pass
            if isinstance(doc_extra.get("fx_settlement"), dict) and doc_extra["fx_settlement"].get("settles_amount") is not None:
                try:
                    total += Decimal(str(doc_extra["fx_settlement"]["settles_amount"]))
                    continue
                except Exception:
                    pass
            total += Decimal(str(line.debit)) + Decimal(str(line.credit))
        return total
    if doc_matches and isinstance(doc_extra.get("fx_settlement"), dict):
        try:
            return Decimal(str(doc_extra["fx_settlement"].get("settles_amount") or 0))
        except Exception:
            pass
    return _sum_receipt_doc_account_payments(doc)


def _receipt_amount_for_invoice_balance(
    receipt: Document, invoice: Document, *, via_person_line: bool,
) -> Decimal:
    """Prefer explicit receivable allocations in the invoice's currency."""
    from app.services.receipt_invoice_allocation_service import exact_receipt_allocation

    exact = exact_receipt_allocation(receipt, invoice)
    if exact is not None:
        return exact
    extra = receipt.extra_info or {}
    if (
        invoice.document_type == INVOICE_SALES
        and receipt.document_type == "receipt"
        and invoice.currency_id is not None
        and receipt.currency_id == invoice.currency_id
        and not any(extra.get(key) for key in ("cross_currency", "fx_settlement", "settles_currency_id", "settlements"))
    ):
        person_id = _person_id_from_header({"extra_info": invoice.extra_info})
        invoice_id = str(invoice.id)
        allocations = [
            line for line in receipt.lines
            if person_id is not None
            and line.person_id == person_id
            and str((line.extra_info or {}).get("invoice_id", "")).strip() == invoice_id
            and line.account is not None
            and line.account.code == "10401"
            and line.debit == 0
            and line.credit > 0
        ]
        # Ordinary receipts store debit/credit in Document.currency_id.
        # A converted receipt can instead store base amounts on person lines.
        if allocations and not any((line.extra_info or {}).get("fx_settlement") for line in allocations):
            return sum((line.credit for line in allocations), Decimal(0))
    return _sum_receipt_doc_payments_for_invoice(receipt, invoice.id, via_person_line=via_person_line)


def _get_receipt_payment_ids_linked_to_invoice(
    db: Session,
    business_id: int,
    invoice_id: int,
    *,
    extra_info: Optional[Dict[str, Any]] = None,
) -> List[int]:
    """شناسهٔ اسناد دریافت/پرداخت مرتبط با فاکتور (لینک مستقیم + person_line.invoice_id)."""
    ids: set[int] = set()
    if isinstance(extra_info, dict):
        links = extra_info.get("links") or {}
        for raw in links.get(INVOICE_LINK_RECEIPT_PAYMENT_IDS) or []:
            try:
                ids.add(int(raw))
            except (TypeError, ValueError):
                continue

    line_invoice_id_expr = cast(
        cast(DocumentLine.extra_info, JSONB)["invoice_id"].astext,
        Integer,
    )
    # Keep JSON columns out of DISTINCT: PostgreSQL's JSON type has no equality
    # operator. Select unique document IDs first, then inspect extra_info apart.
    rows = (
        db.query(DocumentLine.document_id)
        .join(Document, DocumentLine.document_id == Document.id)
        .filter(
            Document.business_id == business_id,
            Document.document_type.in_(["receipt", "payment"]),
            DocumentLine.person_id.isnot(None),
            line_invoice_id_expr == int(invoice_id),
        )
        .distinct()
        .all()
    )
    linked_document_ids = {int(row[0]) for row in rows}
    if linked_document_ids:
        linked_documents = (
            db.query(Document.id, Document.extra_info)
            .filter(
                Document.business_id == business_id,
                Document.id.in_(linked_document_ids),
            )
            .all()
        )
        for document_id, document_extra_info in linked_documents:
            document_extra_info = (
                document_extra_info if isinstance(document_extra_info, dict) else {}
            )
            if document_extra_info.get("source") == "quick_sale_change":
                continue
            ids.add(int(document_id))
    return list(ids)


def _invoice_total_amount_for_document(
    document: Document,
    item_lines: Optional[List[InvoiceItemLine]] = None,
) -> Decimal:
    total_amount = Decimal(0)
    extra_info = document.extra_info or {}
    totals = extra_info.get("totals", {})
    if isinstance(totals, dict):
        if "net" in totals or "gross" in totals:
            try:
                from app.services.invoice_adjustments_service import payable_total_from_totals_dict
                return payable_total_from_totals_dict(totals)
            except (ValueError, TypeError):
                pass
        if "net" in totals:
            try:
                total_amount = Decimal(str(totals["net"]))
            except (ValueError, TypeError):
                pass
    if total_amount != 0:
        return total_amount
    if item_lines is None:
        return total_amount
    for item_line in item_lines:
        item_extra = item_line.extra_info or {}
        line_total = item_extra.get("line_total")
        if line_total is not None:
            total_amount += Decimal(str(line_total))
        else:
            qty = Decimal(str(item_line.quantity or 0))
            unit_price = Decimal(str(item_extra.get("unit_price", 0)))
            line_discount = Decimal(str(item_extra.get("line_discount", 0)))
            tax_amount = Decimal(str(item_extra.get("tax_amount", 0)))
            total_amount += (qty * unit_price) - line_discount + tax_amount
    return total_amount


def invoice_documents_to_list_dicts(
    db: Session,
    documents: List[Document],
    *,
    include_profit: bool = False,
) -> List[Dict[str, Any]]:
    """سریال‌سازی فاکتورها برای لیست؛ محاسبه سود در صورت درخواست اختیاری است."""
    if not documents:
        return []

    user_ids = {int(d.created_by_user_id) for d in documents if d.created_by_user_id}
    currency_ids = {int(d.currency_id) for d in documents if d.currency_id}
    project_ids = {int(d.project_id) for d in documents if d.project_id}

    users_by_id: Dict[int, User] = {}
    if user_ids:
        for u in db.query(User).filter(User.id.in_(list(user_ids))).all():
            users_by_id[int(u.id)] = u

    currencies_by_id: Dict[int, Currency] = {}
    if currency_ids:
        for c in db.query(Currency).filter(Currency.id.in_(list(currency_ids))).all():
            currencies_by_id[int(c.id)] = c

    projects_by_id: Dict[int, Any] = {}
    if project_ids:
        from adapters.db.models.project import Project

        for p in db.query(Project).filter(Project.id.in_(list(project_ids))).all():
            projects_by_id[int(p.id)] = p

    results: List[Dict[str, Any]] = []
    for doc in documents:
        created_by = users_by_id.get(int(doc.created_by_user_id)) if doc.created_by_user_id else None
        created_by_name = (
            f"{getattr(created_by, 'first_name', '')} {getattr(created_by, 'last_name', '')}".strip()
            if created_by
            else None
        )
        currency = currencies_by_id.get(int(doc.currency_id)) if doc.currency_id else None
        project_name = None
        if doc.project_id and int(doc.project_id) in projects_by_id:
            project_name = projects_by_id[int(doc.project_id)].name

        results.append(
            {
                "id": doc.id,
                "code": doc.code,
                "business_id": doc.business_id,
                "document_type": doc.document_type,
                "document_date": doc.document_date.isoformat(),
                "registered_at": utc_naive_to_iso_z(doc.registered_at),
                "currency_id": doc.currency_id,
                "currency_code": getattr(currency, "code", None),
                "created_by_user_id": doc.created_by_user_id,
                "created_by_name": created_by_name,
                "is_proforma": doc.is_proforma,
                "description": doc.description,
                "project_id": doc.project_id,
                "project_name": project_name,
                "extra_info": _normalize_document_extra_info_for_storage(doc.extra_info),
                "product_lines": [],
                "account_lines": [],
                "tags": [],
                "tags_display": "",
                "created_at": doc.created_at.isoformat(),
                "updated_at": doc.updated_at.isoformat(),
            }
        )

    if include_profit:
        business_id = int(documents[0].business_id)
        business = db.query(Business).filter(Business.id == business_id).first()
        if business and business.invoice_profit_calculation_method != "disabled":
            for document, item in zip(documents, results):
                if document.document_type not in {
                    "invoice_sales",
                    "invoice_sales_return",
                    "invoice_production",
                }:
                    continue
                try:
                    profit_data = _calculate_invoice_profit(
                        db,
                        business_id,
                        int(document.id),
                        business.invoice_profit_calculation_method or "automatic",
                        business.invoice_profit_calculation_basis or "purchase_price",
                        business.invoice_profit_include_overhead or False,
                        business.invoice_profit_overhead_type or "none",
                        Decimal(str(business.invoice_profit_overhead_percent or 0))
                        if business.invoice_profit_overhead_percent
                        else None,
                        business.invoice_profit_calculation_type or "gross",
                        fifo_shortage_mode=getattr(
                            business, "invoice_profit_fifo_shortage_mode", None
                        ),
                    )
                except Exception as e:
                    logger.warning(
                        "Error calculating list profit for invoice %s: %s",
                        document.id,
                        e,
                    )
                    continue

                if "gross_profit" in profit_data:
                    item["gross_profit"] = profit_data["gross_profit"]
                    item["gross_profit_percent"] = profit_data["gross_profit_percent"]
                if "net_profit" in profit_data:
                    item["net_profit"] = profit_data["net_profit"]
                    item["net_profit_percent"] = profit_data["net_profit_percent"]
                if "total_profit" in profit_data:
                    item["total_profit"] = profit_data["total_profit"]
                    item["total_profit_percent"] = profit_data["total_profit_percent"]
                item["profit_currency_id"] = profit_data.get("profit_currency_id")
                item["document_to_base_rate"] = profit_data.get("document_to_base_rate")

    return results


def batch_add_counterparty_to_invoice_items(
    db: Session,
    items: List[Dict[str, Any]],
) -> None:
    """افزودن counterparty به چند آیتم فاکتور با یک query."""
    person_ids: set[int] = set()
    for item in items:
        extra = item.get("extra_info") or {}
        pid = extra.get("person_id")
        if pid is not None:
            try:
                person_ids.add(int(pid))
            except (ValueError, TypeError):
                pass

    if not person_ids:
        for item in items:
            item["counterparty"] = ""
        return

    persons_by_id: Dict[int, Person] = {}
    for p in db.query(Person).filter(Person.id.in_(list(person_ids))).all():
        persons_by_id[int(p.id)] = p

    for item in items:
        try:
            extra = item.get("extra_info") or {}
            person_id = extra.get("person_id")
            person_name = None
            if person_id is not None:
                p = persons_by_id.get(int(person_id))
                if p is not None:
                    person_name = getattr(p, "display_name", None) or getattr(p, "name", None)
                    if not person_name:
                        person_name = getattr(p, "alias_name", None)
                    if not person_name and (
                        getattr(p, "first_name", None) or getattr(p, "last_name", None)
                    ):
                        name_parts = []
                        if getattr(p, "first_name", None):
                            name_parts.append(p.first_name)
                        if getattr(p, "last_name", None):
                            name_parts.append(p.last_name)
                        person_name = " ".join(name_parts) if name_parts else None
                    if not person_name and getattr(p, "company_name", None):
                        person_name = p.company_name
            item["counterparty"] = person_name or ""
        except Exception:
            item["counterparty"] = ""


def batch_calculate_invoices_remaining(
    db: Session,
    business_id: int,
    documents: List[Document],
) -> Dict[int, Dict[str, Any]]:
    """محاسبه batch مانده فاکتورها برای لیست."""
    if not documents:
        return {}

    invoice_ids = [int(d.id) for d in documents]
    need_item_lines: List[int] = []
    link_doc_ids: set[int] = set()

    for doc in documents:
        extra = doc.extra_info or {}
        totals = extra.get("totals", {})
        has_net = isinstance(totals, dict) and "net" in totals
        if not has_net:
            need_item_lines.append(int(doc.id))
        links = extra.get("links", {}) or {}
        for doc_id in links.get("receipt_payment_document_ids", []) or []:
            try:
                link_doc_ids.add(int(doc_id))
            except (ValueError, TypeError):
                pass
        change_doc_id = links.get(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID)
        if change_doc_id is not None:
            try:
                link_doc_ids.add(int(change_doc_id))
            except (ValueError, TypeError):
                pass

    item_lines_by_doc: Dict[int, List[InvoiceItemLine]] = defaultdict(list)
    if need_item_lines:
        rows = db.query(InvoiceItemLine).filter(
            InvoiceItemLine.document_id.in_(need_item_lines)
        ).all()
        for row in rows:
            item_lines_by_doc[int(row.document_id)].append(row)

    totals_by_id = {
        int(doc.id): _invoice_total_amount_for_document(
            doc, item_lines_by_doc.get(int(doc.id))
        )
        for doc in documents
    }

    invoice_id_set = set(invoice_ids)
    line_invoice_id_expr = cast(
        cast(DocumentLine.extra_info, JSONB)["invoice_id"].astext,
        Integer,
    )

    person_linked_doc_ids: set[int] = set()
    invoice_to_person_rp: Dict[int, set[int]] = defaultdict(set)
    if invoice_id_set:
        plines = (
            db.query(DocumentLine.document_id, line_invoice_id_expr)
            .join(Document, DocumentLine.document_id == Document.id)
            .filter(
                Document.business_id == business_id,
                Document.document_type.in_(["receipt", "payment"]),
                DocumentLine.person_id.isnot(None),
                line_invoice_id_expr.in_(list(invoice_id_set)),
            )
            .all()
        )
        for doc_id, inv_id in plines:
            if inv_id is None:
                continue
            doc_id_int = int(doc_id)
            inv_id_int = int(inv_id)
            person_linked_doc_ids.add(doc_id_int)
            invoice_to_person_rp[inv_id_int].add(doc_id_int)

    all_rp_doc_ids = link_doc_ids | person_linked_doc_ids
    rp_docs_by_id: Dict[int, Document] = {}
    if all_rp_doc_ids:
        rp_docs = (
            db.query(Document)
            .options(selectinload(Document.lines).joinedload(DocumentLine.account))
            .filter(
                Document.id.in_(list(all_rp_doc_ids)),
                Document.business_id == business_id,
                Document.document_type.in_(["receipt", "payment"]),
            )
            .all()
        )
        rp_docs_by_id = {int(d.id): d for d in rp_docs}

    results: Dict[int, Dict[str, Any]] = {}
    for doc in documents:
        inv_id = int(doc.id)
        total_amount = totals_by_id.get(inv_id, Decimal(0))
        total_paid = Decimal(0)
        processed_doc_ids: set[int] = set()

        extra = doc.extra_info or {}
        links = extra.get("links", {}) or {}
        for doc_id in links.get("receipt_payment_document_ids", []) or []:
            try:
                doc_id_int = int(doc_id)
            except (ValueError, TypeError):
                continue
            if doc_id_int in processed_doc_ids:
                continue
            rp_doc = rp_docs_by_id.get(doc_id_int)
            if not rp_doc:
                continue
            processed_doc_ids.add(doc_id_int)
            from app.services.check_allocation_service import receipt_payment_voided_by_check
            if receipt_payment_voided_by_check(db, rp_doc):
                continue
            total_paid += _receipt_amount_for_invoice_balance(rp_doc, doc, via_person_line=False)

        for doc_id_int in invoice_to_person_rp.get(inv_id, set()):
            if doc_id_int in processed_doc_ids:
                continue
            rp_doc = rp_docs_by_id.get(doc_id_int)
            if not rp_doc:
                continue
            processed_doc_ids.add(doc_id_int)
            if (rp_doc.extra_info or {}).get("source") == "quick_sale_change":
                total_paid -= _quick_sale_change_document_amount(rp_doc)
            else:
                from app.services.check_allocation_service import receipt_payment_voided_by_check
                if receipt_payment_voided_by_check(db, rp_doc):
                    continue
                total_paid += _receipt_amount_for_invoice_balance(
                    rp_doc, doc, via_person_line=True
                )

        change_doc_id = links.get(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID)
        try:
            parsed_change_doc_id = int(change_doc_id) if change_doc_id is not None else None
        except (ValueError, TypeError):
            parsed_change_doc_id = None
        if parsed_change_doc_id is not None and parsed_change_doc_id not in processed_doc_ids:
            change_doc = rp_docs_by_id.get(parsed_change_doc_id)
            if change_doc:
                processed_doc_ids.add(parsed_change_doc_id)
                total_paid -= _quick_sale_change_document_amount(change_doc)

        total_paid = _adjust_quick_sale_invoice_paid(doc, total_paid)
        remaining = total_amount - total_paid
        results[inv_id] = {
            "invoice_id": inv_id,
            "total_amount": float(total_amount),
            "paid_amount": float(total_paid),
            "remaining": float(remaining),
            "is_settled": float(remaining) <= 0.01,
        }

    return results


def calculate_invoice_remaining(
    db: Session,
    business_id: int,
    invoice_id: int,
) -> Dict[str, Any]:
    """
    محاسبه مانده فاکتور بر اساس تراکنش‌های مرتبط
    
    Args:
        db: Session دیتابیس
        business_id: شناسه کسب‌وکار
        invoice_id: شناسه فاکتور
    
    Returns:
        {
            'invoice_id': int,
            'total_amount': float,
            'paid_amount': float,
            'remaining': float,
            'is_settled': bool
        }
    """
    try:
        logger.debug("calculate_invoice_remaining invoice_id=%s business_id=%s", invoice_id, business_id)
        
        # دریافت فاکتور
        invoice = db.query(Document).filter(
            Document.id == invoice_id,
            Document.business_id == business_id,
        ).first()
        
        if not invoice:
            logger.warning("Invoice not found invoice_id=%s business_id=%s", invoice_id, business_id)
            raise ApiError("INVOICE_NOT_FOUND", "INVOICE_NOT_FOUND", http_status=404)
        
        # پاک‌سازی لینک‌های مرده قبل از محاسبه مانده
        try:
            if _cleanup_dead_receipt_payment_links(db, invoice):
                # commit تغییرات
                db.commit()
                db.refresh(invoice)
        except Exception as e:
            logger.warning(f"خطا در پاک‌سازی لینک‌های مرده در calculate_invoice_remaining: {e}")
            db.rollback()
        
        # محاسبه مبلغ کل فاکتور
        extra_info = invoice.extra_info or {}
        item_lines = None
        totals = extra_info.get('totals', {})
        if not (isinstance(totals, dict) and 'net' in totals):
            item_lines = db.query(InvoiceItemLine).filter(
                InvoiceItemLine.document_id == invoice_id
            ).all()
        total_amount = _invoice_total_amount_for_document(invoice, item_lines)
    
        # محاسبه مبلغ پرداخت شده
        total_paid = Decimal(0)
        processed_doc_ids = set()
        
        # 1. بررسی از طریق links.receipt_payment_document_ids
        links = extra_info.get('links', {})
        receipt_payment_ids = links.get('receipt_payment_document_ids', [])
    
        for doc_id in receipt_payment_ids:
            try:
                doc_id_int = int(doc_id)
                if doc_id_int in processed_doc_ids:
                    continue
                doc = db.query(Document).options(
                    selectinload(Document.lines).joinedload(DocumentLine.account)
                ).filter(
                    Document.id == doc_id_int,
                    Document.business_id == business_id,
                    Document.document_type.in_(['receipt', 'payment']),
                ).first()
                
                if not doc:
                    continue
                
                processed_doc_ids.add(doc_id_int)
                from app.services.check_allocation_service import receipt_payment_voided_by_check
                if receipt_payment_voided_by_check(db, doc):
                    continue
                total_paid += _receipt_amount_for_invoice_balance(doc, invoice, via_person_line=False)
            except (ValueError, TypeError) as e:
                logger.warning("receipt_payment_id parse error %s: %s", doc_id, e)
                continue
        
        # 2. receipts/payments لینک‌شده از person_lines
        line_invoice_id_expr = cast(
            cast(DocumentLine.extra_info, JSONB)['invoice_id'].astext,
            Integer,
        )
        person_linked_rows = (
            db.query(DocumentLine.document_id)
            .join(Document, DocumentLine.document_id == Document.id)
            .filter(
                Document.business_id == business_id,
                Document.document_type.in_(['receipt', 'payment']),
                DocumentLine.person_id.isnot(None),
                line_invoice_id_expr == int(invoice_id),
            )
            .distinct()
            .all()
        )
        person_doc_ids = [int(r[0]) for r in person_linked_rows]
        if person_doc_ids:
            receipt_payment_docs = (
                db.query(Document)
                .options(selectinload(Document.lines).joinedload(DocumentLine.account))
                .filter(
                    Document.id.in_(person_doc_ids),
                    Document.business_id == business_id,
                )
                .all()
            )
            for doc in receipt_payment_docs:
                if doc.id in processed_doc_ids:
                    continue
                processed_doc_ids.add(doc.id)
                if (doc.extra_info or {}).get("source") == "quick_sale_change":
                    total_paid -= _quick_sale_change_document_amount(doc)
                else:
                    from app.services.check_allocation_service import receipt_payment_voided_by_check
                    if receipt_payment_voided_by_check(db, doc):
                        continue
                    total_paid += _receipt_amount_for_invoice_balance(
                        doc, invoice, via_person_line=True
                    )

        change_doc_id = links.get(INVOICE_LINK_QUICK_SALE_CHANGE_PAYMENT_ID)
        try:
            parsed_change_doc_id = int(change_doc_id) if change_doc_id is not None else None
        except (ValueError, TypeError):
            parsed_change_doc_id = None
        if parsed_change_doc_id is not None and parsed_change_doc_id not in processed_doc_ids:
            change_doc = (
                db.query(Document)
                .options(selectinload(Document.lines))
                .filter(
                    Document.id == parsed_change_doc_id,
                    Document.business_id == business_id,
                    Document.document_type == "payment",
                )
                .first()
            )
            if change_doc:
                processed_doc_ids.add(parsed_change_doc_id)
                total_paid -= _quick_sale_change_document_amount(change_doc)
        
        total_paid = _adjust_quick_sale_invoice_paid(invoice, total_paid)
        remaining = total_amount - total_paid
        
        logger.debug(
            "calculate_invoice_remaining done invoice_id=%s total=%s paid=%s remaining=%s",
            invoice_id, total_amount, total_paid, remaining,
        )
        
        return {
            'invoice_id': invoice_id,
            'total_amount': float(total_amount),
            'paid_amount': float(total_paid),
            'remaining': float(remaining),
            'is_settled': float(remaining) <= 0.01,  # tolerance برای خطای ممیز شناور
        }
    except ApiError:
        raise
    except Exception as e:
        logger.exception(f"خطا در محاسبه مانده فاکتور {invoice_id}: {e}")
        raise
