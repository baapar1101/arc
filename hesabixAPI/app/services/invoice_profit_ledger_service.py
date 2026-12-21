"""
شناسایی بهای تمام‌شده و سود قطعی (دفتر) در مقابل محاسبه تحلیلی زنده.

مبانی (روی Business.invoice_profit_ledger_recognition_basis):
  - warehouse_document_posting: با قطعی شدن حواله انبار مرتبط با فاکتور
  - sales_invoice_document: با ثبت فاکتور قطعی (غیر پیش‌فاکتور)، بدون انتظار برای حواله
"""
from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# مقدار پیش‌فرض هم‌تراز با migration / مدل Business
LEDGER_BASIS_WAREHOUSE_DOCUMENT_POSTING = "warehouse_document_posting"
LEDGER_BASIS_SALES_INVOICE_DOCUMENT = "sales_invoice_document"

LEDGER_EVENT_WAREHOUSE_DOCUMENT_POSTING = "warehouse_document_posting"
LEDGER_EVENT_SALES_INVOICE_DOCUMENT = "sales_invoice_document"
LEDGER_EVENT_INVENTORY_CHAIN_REFRESH = "inventory_chain_refresh"


def normalize_invoice_profit_ledger_basis(value: Optional[str]) -> str:
    s = str(value or "").strip().lower()
    if s == LEDGER_BASIS_SALES_INVOICE_DOCUMENT:
        return LEDGER_BASIS_SALES_INVOICE_DOCUMENT
    return LEDGER_BASIS_WAREHOUSE_DOCUMENT_POSTING


# انواع سندی که سود فاکتور برایشان محاسبه می‌شود (هم‌راستا با invoice_service)
PROFIT_RECOGNITION_DOCUMENT_TYPES: tuple[str, ...] = (
    "invoice_sales",
    "invoice_sales_return",
    "invoice_production",
)


def document_has_any_posted_warehouse(db: Session, *, document_id: int) -> bool:
    """آیا برای این فاکتور حواله قطعی وجود دارد."""
    from adapters.db.models.document import Document
    from adapters.db.models.warehouse_document import WarehouseDocument

    doc = db.query(Document).filter(Document.id == int(document_id)).first()
    if not doc:
        return False
    links = ((doc.extra_info or {}).get("links") or {}) if doc.extra_info else {}
    wh_ids = links.get("warehouse_document_ids") or []
    if not wh_ids:
        return False
    q = db.query(WarehouseDocument).filter(
        WarehouseDocument.id.in_([int(x) for x in wh_ids]),
        WarehouseDocument.status == "posted",
    ).first()
    return q is not None


def single_sales_issue_cost_scope(db: Session, document_id: int) -> tuple[bool, set[int]]:
    """Identify a single sales issue and its explicitly linked lines if cancelled."""
    from adapters.db.models.document import Document
    from adapters.db.models.warehouse_document import WarehouseDocument
    from app.services.warehouse_service import _payload_invoice_item_line_id

    issues = db.query(WarehouseDocument).join(
        Document, Document.id == WarehouseDocument.source_document_id,
    ).filter(
        Document.id == document_id,
        Document.document_type == "invoice_sales",
        WarehouseDocument.business_id == Document.business_id,
        WarehouseDocument.source_type == "invoice",
        WarehouseDocument.doc_type == "issue",
        WarehouseDocument.status.in_(("posted", "cancelled")),
    ).limit(2).all()
    if len(issues) != 1:
        return False, set()
    if issues[0].status != "cancelled":
        return True, set()
    return True, {
        line_id for line in issues[0].lines if line.movement == "out"
        if (line_id := _payload_invoice_item_line_id({"extra_info": line.extra_info})) is not None
    }


def apply_cancelled_issue_cost(profit_data: dict[str, Any], cancelled_ids: set[int]) -> None:
    for line in profit_data.get("line_profits") or ():
        if line.get("line_id") in cancelled_ids:
            line.update(cost_per_unit=0, total_cost=0, gross_profit=line["sales_amount"])
            profit_data.pop("total_cost", None)


def _decimal_close(a: Any, b: Any, *, tolerance: Decimal = Decimal("0.01")) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(Decimal(str(a)) - Decimal(str(b))) <= tolerance


def _write_profit_snapshot(row: Any, line: dict[str, Any]) -> bool:
    unit_cost, total_cost, gross_profit = (line.get(key) for key in ("cost_per_unit", "total_cost", "gross_profit"))
    if unit_cost is None or total_cost is None:
        return False
    row.ledger_unit_cogs = Decimal(str(unit_cost))
    row.ledger_line_cogs = Decimal(str(total_cost))
    row.ledger_line_gross_profit = Decimal(str(gross_profit)) if gross_profit is not None else None
    return True


def _profit_snapshot_needs_write(row: Any, line: dict[str, Any]) -> bool:
    unit_cost, total_cost, gross_profit = (line.get(key) for key in ("cost_per_unit", "total_cost", "gross_profit"))
    if unit_cost is None or total_cost is None:
        return False
    if getattr(row, "ledger_unit_cogs", None) is None or getattr(row, "ledger_line_cogs", None) is None:
        return True
    if not _decimal_close(row.ledger_unit_cogs, unit_cost):
        return True
    if not _decimal_close(row.ledger_line_cogs, total_cost):
        return True
    return not _decimal_close(getattr(row, "ledger_line_gross_profit", None), gross_profit)


def apply_recognized_profit_to_invoice_lines(
    db: Session,
    business_id: int,
    document_id: int,
    *,
    recognition_event: str,
) -> bool:
    """
    محاسبه سود تحلیلی فعلی را به‌عنوان «قطعی دفتر» روی خطوط فاکتور ذخیره می‌کند.
    فقط زمانی اعمال می‌شود که رویداد با تنظیم کسب‌وکار هم‌خوان باشد.
    برمی‌گرداند True اگر نوشتن انجام شد.
    """
    from adapters.db.models.business import Business
    from adapters.db.models.document import Document
    from adapters.db.models.invoice_item_line import InvoiceItemLine

    biz = db.query(Business).filter(Business.id == int(business_id)).first()
    if not biz:
        return False

    if getattr(biz, "invoice_profit_calculation_method", None) == "disabled":
        return False

    basis = normalize_invoice_profit_ledger_basis(getattr(biz, "invoice_profit_ledger_recognition_basis", None))

    if recognition_event == LEDGER_EVENT_WAREHOUSE_DOCUMENT_POSTING and basis != LEDGER_BASIS_WAREHOUSE_DOCUMENT_POSTING:
        return False
    if recognition_event == LEDGER_EVENT_SALES_INVOICE_DOCUMENT and basis != LEDGER_BASIS_SALES_INVOICE_DOCUMENT:
        return False

    doc = db.query(Document).filter(Document.id == int(document_id)).first()
    if not doc or doc.business_id != int(business_id):
        return False
    if (doc.extra_info or {}).get('sepidar',{}).get('managed'):
        # Only source pricing is authoritative for imported warehouse costs.
        return False
    if doc.is_proforma:
        return False
    if doc.document_type not in PROFIT_RECOGNITION_DOCUMENT_TYPES:
        return False

    # اگر مبنا حواله است، تا قبل از قطعی بودن حواله نباید با مسیر «فاکتور» ذخیره شود؛
    # مسیر حواله خود به‌محض پست شدن فراخوانی می‌شود.
    if recognition_event == LEDGER_EVENT_WAREHOUSE_DOCUMENT_POSTING:
        pass  # فراخوان از حواله قطعی — بدون نیاز به چک اضافی
    elif recognition_event == LEDGER_EVENT_SALES_INVOICE_DOCUMENT:
        pass

    from app.services.invoice_service import _calculate_invoice_profit

    overhead_pct = Decimal(str(getattr(biz, "invoice_profit_overhead_percent", 0) or 0))

    profit_data = _calculate_invoice_profit(
        db,
        int(business_id),
        int(document_id),
        biz.invoice_profit_calculation_method or "automatic",
        biz.invoice_profit_calculation_basis or "purchase_price",
        bool(getattr(biz, "invoice_profit_include_overhead", False)),
        biz.invoice_profit_overhead_type or "none",
        overhead_pct if getattr(biz, "invoice_profit_overhead_percent", None) else None,
        biz.invoice_profit_calculation_type or "gross",
        fifo_shortage_mode=getattr(biz, "invoice_profit_fifo_shortage_mode", None),
    )

    _, cancelled_ids = single_sales_issue_cost_scope(db, document_id)
    apply_cancelled_issue_cost(profit_data, cancelled_ids)
    line_profits: List[Dict[str, Any]] = profit_data.get("line_profits") or []
    if not line_profits:
        return False

    recognized_at = None

    for lp in line_profits:
        lid = lp.get("line_id")
        if lid is None:
            continue
        row = db.query(InvoiceItemLine).filter(
            InvoiceItemLine.id == int(lid),
            InvoiceItemLine.document_id == int(document_id),
        ).first()
        if not row or not _write_profit_snapshot(row, lp):
            continue
        recognized_at = recognized_at or datetime.utcnow()
        row.ledger_recognized_at = recognized_at
        row.ledger_recognition_event = recognition_event

    db.flush()
    return recognized_at is not None


def sync_ledger_profit_from_analytical_for_document(
    db: Session,
    business_id: int,
    document_id: int,
) -> bool:
    """
    هم‌رسانی ستون‌های ledger_* با محاسبهٔ تحلیلی جاری، بدون محدودیت مبنای شناسایی اولیه.
    پس از تغییر زنجیرهٔ خرید/موجودی برای به‌روز نگه‌داشتن سود قطعی ثبت‌شده روی خطوط فروش قبلی فراخوانی می‌شود.
    """
    from adapters.db.models.business import Business
    from adapters.db.models.document import Document
    from adapters.db.models.invoice_item_line import InvoiceItemLine
    from app.services.invoice_service import _calculate_invoice_profit

    biz = db.query(Business).filter(Business.id == int(business_id)).first()
    if not biz or getattr(biz, "invoice_profit_calculation_method", None) == "disabled":
        return False

    doc = db.query(Document).filter(Document.id == int(document_id)).first()
    if not doc or doc.business_id != int(business_id):
        return False
    if doc.is_proforma:
        return False
    if doc.document_type not in PROFIT_RECOGNITION_DOCUMENT_TYPES:
        return False

    overhead_pct = Decimal(str(getattr(biz, "invoice_profit_overhead_percent", 0) or 0))

    profit_data = _calculate_invoice_profit(
        db,
        int(business_id),
        int(document_id),
        biz.invoice_profit_calculation_method or "automatic",
        biz.invoice_profit_calculation_basis or "purchase_price",
        bool(getattr(biz, "invoice_profit_include_overhead", False)),
        biz.invoice_profit_overhead_type or "none",
        overhead_pct if getattr(biz, "invoice_profit_overhead_percent", None) else None,
        biz.invoice_profit_calculation_type or "gross",
        fifo_shortage_mode=getattr(biz, "invoice_profit_fifo_shortage_mode", None),
    )

    _, cancelled_ids = single_sales_issue_cost_scope(db, document_id)
    apply_cancelled_issue_cost(profit_data, cancelled_ids)
    line_profits: List[Dict[str, Any]] = profit_data.get("line_profits") or []
    if not line_profits:
        return False

    recognized_at = None
    wrote_any = False

    for lp in line_profits:
        lid = lp.get("line_id")
        if lid is None:
            continue
        row = db.query(InvoiceItemLine).filter(
            InvoiceItemLine.id == int(lid),
            InvoiceItemLine.document_id == int(document_id),
        ).first()
        if not row or not _profit_snapshot_needs_write(row, lp):
            continue
        if not _write_profit_snapshot(row, lp):
            continue
        wrote_any = True
        if row.ledger_recognized_at is None:
            recognized_at = recognized_at or datetime.utcnow()
            row.ledger_recognized_at = recognized_at
        if not row.ledger_recognition_event:
            row.ledger_recognition_event = LEDGER_EVENT_INVENTORY_CHAIN_REFRESH

    if wrote_any:
        db.flush()
    return wrote_any


def refresh_sales_ledgers_after_inventory_invoice_change(
    db: Session,
    business_id: int,
    product_ids: List[int],
    *,
    fiscal_year_id: Optional[int] = None,
) -> int:
    """پس از ثبت یا ویرایش فاکتور خرید / برگشت از خرید، ledger اسناد فروش و تولید مرتبط را هم‌رسانی می‌کند."""
    from adapters.db.models.document import Document
    from adapters.db.models.invoice_item_line import InvoiceItemLine

    ids = sorted({int(x) for x in product_ids if x is not None})
    if not ids:
        return 0

    q = (
        db.query(Document.id)
        .join(InvoiceItemLine, InvoiceItemLine.document_id == Document.id)
        .filter(
            Document.business_id == int(business_id),
            Document.document_type.in_(PROFIT_RECOGNITION_DOCUMENT_TYPES),
            Document.is_proforma == False,  # noqa: E712
            InvoiceItemLine.product_id.in_(ids),
        )
    )
    if fiscal_year_id is not None:
        q = q.filter(Document.fiscal_year_id == int(fiscal_year_id))

    doc_ids = [int(r[0]) for r in q.distinct().all()]
    updated = 0
    for did in doc_ids:
        try:
            if sync_ledger_profit_from_analytical_for_document(db, business_id, did):
                updated += 1
        except Exception as e:
            logger.warning(
                "ledger refresh failed doc_id=%s business_id=%s err=%s",
                did,
                business_id,
                e,
                exc_info=True,
            )
        try:
            from app.services.invoice_cogs_gl_service import resync_invoice_cogs_gl_lines

            resync_invoice_cogs_gl_lines(db, did)
        except Exception as cogs_exc:
            logger.warning(
                "invoice_cogs_gl refresh after inventory change failed doc_id=%s err=%s",
                did,
                cogs_exc,
                exc_info=True,
            )
    return updated


def on_warehouse_document_posted(db: Session, warehouse_document_id: int) -> None:
    """پس از قطعی شدن حواله: اگر منبع فاکتور است، شناسایی قطعی را به‌روز کن."""
    from adapters.db.models.warehouse_document import WarehouseDocument

    wh = db.query(WarehouseDocument).filter(WarehouseDocument.id == int(warehouse_document_id)).first()
    if not wh or getattr(wh, "status", None) != "posted":
        return
    src_type = str(getattr(wh, "source_type", "") or "").strip().lower()
    src_doc_id = getattr(wh, "source_document_id", None)
    if src_type != "invoice" or not src_doc_id:
        return
    try:
        apply_recognized_profit_to_invoice_lines(
            db,
            int(wh.business_id),
            int(src_doc_id),
            recognition_event=LEDGER_EVENT_WAREHOUSE_DOCUMENT_POSTING,
        )
    except Exception as e:
        logger.warning(
            "ledger recognition after warehouse failed wh_id=%s invoice_id=%s err=%s",
            warehouse_document_id,
            src_doc_id,
            e,
            exc_info=True,
        )

    from app.services.invoice_cogs_gl_service import on_warehouse_invoice_cogs_gl_sync

    on_warehouse_invoice_cogs_gl_sync(db, int(warehouse_document_id))


def heal_invoice_cogs_from_live_profit(db: Session, invoice_document_id: int) -> bool:
    """هم‌رسانی دفتر سود و سطرهای بهای تمام‌شده با محاسبهٔ زندهٔ WMA.

    سود تحلیلی روی GET زنده است، اما سطرهای حساب و ``ledger_line_cogs`` فقط در
    شناسایی اولیه نوشته می‌شوند. پس از اصلاح لایهٔ موجودی افتتاحیه، باز کردن یا
    ذخیرهٔ فاکتور باید همان مبلغ زنده را در دفتر کل و ستون بهای تمام‌شده بنویسد.
    """
    from adapters.db.models.document import Document
    from app.services.invoice_cogs_gl_service import (
        _evaluate_should_have_cogs_gl,
        resync_invoice_cogs_gl_lines,
    )

    doc = db.query(Document).filter(Document.id == int(invoice_document_id)).first()
    if not doc:
        return False
    if bool(getattr(doc, "is_proforma", False)):
        return False
    if str(doc.document_type or "") not in PROFIT_RECOGNITION_DOCUMENT_TYPES:
        return False

    mutated = False
    try:
        if _evaluate_should_have_cogs_gl(db, doc):
            mutated = bool(
                sync_ledger_profit_from_analytical_for_document(
                    db,
                    int(doc.business_id),
                    int(doc.id),
                )
            )
    except Exception as exc:
        logger.warning(
            "heal invoice ledger snapshot failed doc_id=%s err=%s",
            invoice_document_id,
            exc,
            exc_info=True,
        )

    try:
        resync_invoice_cogs_gl_lines(db, int(invoice_document_id))
    except Exception as exc:
        logger.warning(
            "heal invoice cogs gl failed doc_id=%s err=%s",
            invoice_document_id,
            exc,
            exc_info=True,
        )
    return mutated


def on_sales_invoice_document_finalized(db: Session, invoice_document_id: int) -> None:
    """پس از ذخیرهٔ فاکتور قطعی: شناسایی اولیه (در صورت هم‌خوانی مبنا) و هم‌رسانی COGS."""
    from adapters.db.models.document import Document

    doc = db.query(Document).filter(Document.id == int(invoice_document_id)).first()
    if not doc:
        return
    try:
        apply_recognized_profit_to_invoice_lines(
            db,
            int(doc.business_id),
            int(invoice_document_id),
            recognition_event=LEDGER_EVENT_SALES_INVOICE_DOCUMENT,
        )
    except Exception as e:
        logger.warning(
            "ledger recognition on invoice save failed doc_id=%s err=%s",
            invoice_document_id,
            e,
            exc_info=True,
        )

    heal_invoice_cogs_from_live_profit(db, int(invoice_document_id))


def build_recognized_profit_summary(db: Session, *, document_id: int) -> Optional[Dict[str, Any]]:
    """خلاصهٔ مقادیر شناسایی‌شده از روی ستون‌های خطوط (بدون بازمحاسبه)."""
    from adapters.db.models.invoice_item_line import InvoiceItemLine

    rows = (
        db.query(InvoiceItemLine)
        .filter(InvoiceItemLine.document_id == int(document_id))
        .order_by(InvoiceItemLine.id.asc())
        .all()
    )
    line_parts: List[Dict[str, Any]] = []
    total_sales = Decimal(0)
    total_gp = Decimal(0)
    total_cogs = Decimal(0)
    recognized_count = 0

    for r in rows:
        extra = r.extra_info or {}
        qty = Decimal(str(r.quantity or 0))
        unit_price = Decimal(str(extra.get("unit_price", 0) or 0))
        line_discount = Decimal(str(extra.get("line_discount", 0) or 0))
        sales_amt = qty * unit_price - line_discount
        if getattr(r, "ledger_recognized_at", None) is not None:
            recognized_count += 1
            if r.ledger_line_gross_profit is not None:
                total_gp += Decimal(str(r.ledger_line_gross_profit))
            if r.ledger_line_cogs is not None:
                total_cogs += Decimal(str(r.ledger_line_cogs))
            total_sales += sales_amt
        line_parts.append(
            {
                "line_id": r.id,
                "ledger_unit_cogs": float(r.ledger_unit_cogs) if r.ledger_unit_cogs is not None else None,
                "ledger_line_cogs": float(r.ledger_line_cogs) if r.ledger_line_cogs is not None else None,
                "ledger_line_gross_profit": float(r.ledger_line_gross_profit) if r.ledger_line_gross_profit is not None else None,
                "ledger_recognized_at": r.ledger_recognized_at.isoformat() if r.ledger_recognized_at else None,
                "ledger_recognition_event": r.ledger_recognition_event,
            }
        )

    complete = len(rows) > 0 and recognized_count == len(rows)
    pct = (total_gp / total_sales * Decimal(100)) if total_sales > 0 else Decimal(0)

    return {
        "lines": line_parts,
        "recognition_complete": complete,
        "recognized_line_count": recognized_count,
        "total_line_count": len(rows),
        "gross_profit_recognized": float(total_gp),
        "gross_profit_percent_recognized": float(pct),
        "total_cogs_recognized": float(total_cogs),
        "note": (
            "مقادیر «قطعی دفتر» از آخرین شناسایی ذخیره‌شده؛ "
            "محاسبه تحلیلی زنده در فیلدهای gross_profit بدون پیشوند ledger است."
        ),
    }


def backfill_recognized_profit_for_business(
    db: Session,
    business_id: int,
    *,
    fiscal_year_id: Optional[int] = None,
    invoice_ids: Optional[List[int]] = None,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    """
    برای اسناد قطعی قبلی شناسایی قطعی را طبق تنظیم فعلی کسب‌وکار تکمیل می‌کند.
    - مبنای حواله: فقط اگر حواله مرتبط قطعی باشد.
    - مبنای فاکتور: برای همهٔ فاکتورهای قطعی ذکرشده.
    """
    from adapters.db.models.business import Business
    from adapters.db.models.document import Document

    biz = db.query(Business).filter(Business.id == int(business_id)).first()
    if not biz or getattr(biz, "invoice_profit_calculation_method", None) == "disabled":
        return {"processed": 0, "skipped": 0, "errors": ["profit calculation disabled or business missing"]}

    basis = normalize_invoice_profit_ledger_basis(getattr(biz, "invoice_profit_ledger_recognition_basis", None))

    q = db.query(Document).filter(
        Document.business_id == int(business_id),
        Document.document_type.in_(PROFIT_RECOGNITION_DOCUMENT_TYPES),
        Document.is_proforma == False,  # noqa: E712
    )
    if fiscal_year_id is not None:
        q = q.filter(Document.fiscal_year_id == int(fiscal_year_id))
    if invoice_ids:
        q = q.filter(Document.id.in_([int(x) for x in invoice_ids]))

    docs = q.order_by(Document.document_date.asc(), Document.id.asc()).all()
    if limit is not None:
        docs = docs[: max(0, int(limit))]

    processed = 0
    skipped = 0
    errors: List[Dict[str, Any]] = []

    for doc in docs:
        try:
            if basis == LEDGER_BASIS_WAREHOUSE_DOCUMENT_POSTING:
                extra_info = doc.extra_info if isinstance(doc.extra_info, dict) else {}
                has_posted_wh = document_has_any_posted_warehouse(db, document_id=int(doc.id))
                post_inventory_enabled = bool(extra_info.get("post_inventory", True))
                if not has_posted_wh and post_inventory_enabled:
                    skipped += 1
                    continue
                ok = apply_recognized_profit_to_invoice_lines(
                    db,
                    int(business_id),
                    int(doc.id),
                    recognition_event=LEDGER_EVENT_WAREHOUSE_DOCUMENT_POSTING,
                )
            else:
                ok = apply_recognized_profit_to_invoice_lines(
                    db,
                    int(business_id),
                    int(doc.id),
                    recognition_event=LEDGER_EVENT_SALES_INVOICE_DOCUMENT,
                )
            if ok:
                processed += 1
                try:
                    from app.services.invoice_cogs_gl_service import resync_invoice_cogs_gl_lines

                    resync_invoice_cogs_gl_lines(db, int(doc.id))
                except Exception as cogs_exc:
                    logger.warning(
                        "backfill invoice cogs gl failed doc_id=%s err=%s",
                        doc.id,
                        cogs_exc,
                        exc_info=True,
                    )
            else:
                skipped += 1
        except Exception as e:
            errors.append({"document_id": doc.id, "code": doc.code, "error": str(e)})
            skipped += 1

    db.commit()
    return {
        "processed": processed,
        "skipped": skipped,
        "total_candidates": len(docs),
        "errors": errors[:50],
        "basis_used": basis,
    }
