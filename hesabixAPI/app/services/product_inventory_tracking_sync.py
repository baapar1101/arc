"""کنترل موجودی روی کارت کالا، دادهٔ اصلی کالاست نه بازنویسی اسناد قطعی.

نرم‌افزارهای حسابداری استاندارد (و این ماژول) هنگام ذخیره یا تغییر
``track_inventory`` فاکتور و حوالهٔ پست‌شده را حذف/بازسازی نمی‌کنند.
پرچم ``inventory_tracked`` روی ردیف فاکتور همان لحظهٔ ثبت سند است؛
فاکتورهای بعدی از ``Product.track_inventory`` کپی می‌گیرند.

بازسازی حواله از روی کارت کالا قبلاً باعث می‌شد:
- موجودی سال‌های قبل ناگهان پست شود
- خطای لات/انقضا یا انبار کالای دیگر همان فاکتور، ذخیرهٔ کالا را متوقف کند
- حواله‌های موجود پاک و از نو ساخته شوند
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from adapters.db.models.document import Document
from adapters.db.models.invoice_item_line import InvoiceItemLine
from app.services.invoice_service import SUPPORTED_INVOICE_TYPES

logger = logging.getLogger(__name__)


def _invoice_lines_for_product(
    db: Session,
    *,
    business_id: int,
    product_id: int,
) -> List[tuple[InvoiceItemLine, Document]]:
    return (
        db.query(InvoiceItemLine, Document)
        .join(Document, Document.id == InvoiceItemLine.document_id)
        .filter(
            InvoiceItemLine.product_id == int(product_id),
            Document.business_id == int(business_id),
            Document.is_proforma == False,  # noqa: E712
            Document.document_type.in_(list(SUPPORTED_INVOICE_TYPES)),
        )
        .order_by(Document.id.asc(), InvoiceItemLine.id.asc())
        .all()
    )


def _set_line_inventory_tracked(line: InvoiceItemLine, tracked: bool) -> bool:
    info = dict(line.extra_info or {})
    new_val = bool(tracked)
    if info.get("inventory_tracked") is new_val:
        return False
    info["inventory_tracked"] = new_val
    line.extra_info = info
    flag_modified(line, "extra_info")
    return True


def product_has_stale_inventory_tracking_lines(
    db: Session,
    *,
    business_id: int,
    product_id: int,
    expected_tracked: bool,
) -> bool:
    """خطوط فاکتور قطعی که inventory_tracked با وضعیت فعلی کالا ناسازگار است.

    فقط تشخیص است؛ ذخیرهٔ کارت کالا این خطوط را عوض نمی‌کند.
    """
    rows = _invoice_lines_for_product(db, business_id=business_id, product_id=product_id)
    expected = bool(expected_tracked)
    from app.services.fixed_asset_capital_purchase import is_capital_invoice_line

    for line, _document in rows:
        info = line.extra_info or {}
        if is_capital_invoice_line(info):
            continue
        current = info.get("inventory_tracked")
        if current is None:
            if not expected:
                continue
            return True
        if bool(current) != expected:
            return True
    return False


def sync_product_inventory_tracking_change(
    db: Session,
    *,
    business_id: int,
    product_id: int,
    old_track_inventory: bool,
    new_track_inventory: bool,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """ذخیره/تغییر کنترل موجودی کارت کالا نباید تاریخچهٔ انبار را بازنویسی کند.

    این تابع عمداً حواله نمی‌سازد، حواله حذف نمی‌کند، و پرچم ردیف‌های
    فاکتور قطعی را عوض نمی‌کند تا کاردکس و موجودی قبلی جابه‌جا نشود.
    """
    del db, user_id
    if bool(old_track_inventory) == bool(new_track_inventory):
        return {
            "changed": False,
            "lines_updated": 0,
            "documents_synced": 0,
        }
    logger.info(
        "product inventory tracking change is master-data only; "
        "posted invoices/warehouse docs left unchanged business_id=%s product_id=%s "
        "old=%s new=%s",
        business_id,
        product_id,
        bool(old_track_inventory),
        bool(new_track_inventory),
    )
    return {
        "changed": False,
        "lines_updated": 0,
        "documents_synced": 0,
        "rewrote_history": False,
    }
