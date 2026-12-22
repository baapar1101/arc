"""موجودی فاکتورهایی که بعداً کنترل موجودی گرفته‌اند، با حوالهٔ قطعی دیده می‌شود.

روشن کردن کنترل موجودی روی کارت کالا تاریخچه را بازنویسی نمی‌کند. اگر بعداً
از همان فاکتور حواله ساخته و پست شود، ردیف فاکتور ممکن است هنوز
``inventory_tracked=false`` و بدون انبار باشد. گزارش موجودی آن ردیف را کنار
می‌گذارد و خود حوالهٔ فاکتور را هم دوباره نمی‌شمارد؛ نتیجه موجودی صفر است.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Dict, Iterable, Optional, Tuple

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from adapters.db.models.document import Document
from adapters.db.models.invoice_item_line import InvoiceItemLine
from adapters.db.models.product import Product
from adapters.db.models.warehouse_document import WarehouseDocument
from adapters.db.models.warehouse_document_line import WarehouseDocumentLine
from app.services.invoice_unit_conversion_service import inventory_price_to_main


@dataclass(frozen=True)
class RemittanceCover:
    warehouse_id: Optional[int]
    quantity: Decimal


class PostedInvoiceRemittanceCoverage:
    def __init__(self) -> None:
        self.by_line_id: Dict[int, RemittanceCover] = {}
        self.by_document_product: Dict[Tuple[int, int], RemittanceCover] = {}

    def cover_for(
        self,
        *,
        invoice_item_line_id: Optional[int],
        document_id: Optional[int],
        product_id: Optional[int],
    ) -> Optional[RemittanceCover]:
        if invoice_item_line_id is not None:
            found = self.by_line_id.get(int(invoice_item_line_id))
            if found is not None:
                return found
        if document_id is None or product_id is None:
            return None
        return self.by_document_product.get((int(document_id), int(product_id)))


def _as_int(value: Any) -> Optional[int]:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or 0))
    except Exception:
        return Decimal(0)


def load_posted_invoice_remittance_coverage(
    db: Session,
    business_id: int,
    product_ids: Iterable[int],
    *,
    as_of_date: Optional[date] = None,
) -> PostedInvoiceRemittanceCoverage:
    coverage = PostedInvoiceRemittanceCoverage()
    ids = sorted({int(pid) for pid in product_ids if pid is not None})
    if not ids:
        return coverage

    query = (
        db.query(WarehouseDocumentLine, WarehouseDocument)
        .join(
            WarehouseDocument,
            WarehouseDocument.id == WarehouseDocumentLine.warehouse_document_id,
        )
        .filter(
            WarehouseDocument.business_id == int(business_id),
            WarehouseDocument.status == "posted",
            WarehouseDocumentLine.product_id.in_(ids),
            or_(
                WarehouseDocument.source_type == "invoice",
                WarehouseDocument.source_document_id.isnot(None),
            ),
        )
    )
    if as_of_date is not None:
        query = query.filter(WarehouseDocument.document_date <= as_of_date)

    for line, doc in query.all():
        source_type = str(getattr(doc, "source_type", None) or "").strip().lower()
        if source_type not in ("", "invoice") and doc.source_document_id is None:
            continue
        if source_type and source_type != "invoice":
            continue
        extra = line.extra_info if isinstance(line.extra_info, dict) else {}
        cover = RemittanceCover(
            warehouse_id=_as_int(line.warehouse_id),
            quantity=_as_decimal(line.quantity),
        )
        if cover.quantity <= 0:
            continue
        line_id = _as_int(extra.get("invoice_item_line_id"))
        if line_id is not None:
            previous = coverage.by_line_id.get(line_id)
            if previous is None or cover.quantity >= previous.quantity:
                coverage.by_line_id[line_id] = cover
        document_id = _as_int(doc.source_document_id)
        product_id = _as_int(line.product_id)
        if document_id is not None and product_id is not None:
            key = (document_id, product_id)
            previous = coverage.by_document_product.get(key)
            if previous is None:
                coverage.by_document_product[key] = cover
            else:
                warehouse_id = previous.warehouse_id or cover.warehouse_id
                coverage.by_document_product[key] = RemittanceCover(
                    warehouse_id=warehouse_id,
                    quantity=previous.quantity + cover.quantity,
                )
    return coverage


def invoice_line_counts_toward_stock(
    info: Dict[str, Any],
    cover: Optional[RemittanceCover],
) -> bool:
    if info.get("inventory_posted") is False:
        return False
    if info.get("inventory_tracked") is False and cover is None:
        return False
    return True


def resolve_invoice_line_warehouse_id(
    info: Dict[str, Any],
    cover: Optional[RemittanceCover],
) -> Optional[int]:
    warehouse_id = _as_int(info.get("warehouse_id"))
    if warehouse_id is not None:
        return warehouse_id
    if cover is not None:
        return cover.warehouse_id
    return None


def fill_warehouse_document_header_from_lines(
    document: WarehouseDocument,
    lines: Iterable[WarehouseDocumentLine],
) -> bool:
    inbound = set()
    outbound = set()
    for line in lines:
        warehouse_id = _as_int(getattr(line, "warehouse_id", None))
        if warehouse_id is None:
            continue
        movement = str(getattr(line, "movement", "") or "").strip().lower()
        if movement == "in":
            inbound.add(warehouse_id)
        elif movement == "out":
            outbound.add(warehouse_id)
    changed = False
    if document.warehouse_id_to is None and len(inbound) == 1:
        document.warehouse_id_to = next(iter(inbound))
        changed = True
    if document.warehouse_id_from is None and len(outbound) == 1:
        document.warehouse_id_from = next(iter(outbound))
        changed = True
    return changed


def stamp_invoice_lines_from_posted_remittance(
    db: Session,
    warehouse_document: WarehouseDocument,
    lines: Iterable[WarehouseDocumentLine],
) -> int:
    source_type = str(getattr(warehouse_document, "source_type", None) or "").strip().lower()
    if source_type != "invoice" or warehouse_document.source_document_id is None:
        return 0
    updated = 0
    for line in lines:
        extra = line.extra_info if isinstance(line.extra_info, dict) else {}
        line_id = _as_int(extra.get("invoice_item_line_id"))
        invoice_line = None
        if line_id is not None:
            invoice_line = db.get(InvoiceItemLine, line_id)
        if invoice_line is None:
            invoice_line = (
                db.query(InvoiceItemLine)
                .filter(
                    InvoiceItemLine.document_id == int(warehouse_document.source_document_id),
                    InvoiceItemLine.product_id == int(line.product_id),
                )
                .order_by(InvoiceItemLine.id.asc())
                .first()
            )
        if invoice_line is None:
            continue
        info = dict(invoice_line.extra_info or {})
        changed = False
        if info.get("inventory_tracked") is not True:
            info["inventory_tracked"] = True
            changed = True
        warehouse_id = _as_int(line.warehouse_id)
        if warehouse_id is not None and _as_int(info.get("warehouse_id")) is None:
            info["warehouse_id"] = warehouse_id
            changed = True
        if not changed:
            continue
        invoice_line.extra_info = info
        flag_modified(invoice_line, "extra_info")
        updated += 1
    if updated:
        db.flush()
    return updated


def warehouse_document_matches_warehouses(warehouse_ids: Iterable[int]):
    ids = sorted({int(wid) for wid in warehouse_ids if wid is not None})
    if not ids:
        return None
    from sqlalchemy import exists

    line_match = exists().where(
        and_(
            WarehouseDocumentLine.warehouse_document_id == WarehouseDocument.id,
            WarehouseDocumentLine.warehouse_id.in_(ids),
        )
    )
    return or_(
        WarehouseDocument.warehouse_id_from.in_(ids),
        WarehouseDocument.warehouse_id_to.in_(ids),
        line_match,
    )


def last_purchase_unit_costs(
    db: Session,
    business_id: int,
    product_ids: Iterable[int],
    *,
    as_of_date: Optional[date] = None,
) -> Dict[int, Decimal]:
    ids = sorted({int(pid) for pid in product_ids if pid is not None})
    if not ids:
        return {}
    query = (
        db.query(InvoiceItemLine, Document)
        .join(Document, Document.id == InvoiceItemLine.document_id)
        .filter(
            Document.business_id == int(business_id),
            Document.document_type == "invoice_purchase",
            Document.is_proforma == False,  # noqa: E712
            InvoiceItemLine.product_id.in_(ids),
        )
        .order_by(
            Document.document_date.desc(),
            Document.registered_at.desc(),
            Document.id.desc(),
            InvoiceItemLine.id.desc(),
        )
    )
    if as_of_date is not None:
        query = query.filter(Document.document_date <= as_of_date)

    products = {
        int(product.id): product
        for product in db.query(Product).filter(Product.id.in_(ids)).all()
    }
    costs: Dict[int, Decimal] = {}
    for line, _document in query.all():
        product_id = int(line.product_id)
        if product_id in costs:
            continue
        info = line.extra_info if isinstance(line.extra_info, dict) else {}
        unit_price = inventory_price_to_main(
            info.get("unit_price"),
            products.get(product_id),
            info,
            strict=False,
        )
        if unit_price <= 0:
            continue
        costs[product_id] = unit_price
    return costs


def effective_purchase_unit_cost(
    product: Any,
    last_purchase_cost: Optional[Decimal] = None,
) -> Tuple[Decimal, str]:
    base = _as_decimal(getattr(product, "base_purchase_price", None))
    if base > 0:
        return base, "base_purchase_price"
    if last_purchase_cost is not None and last_purchase_cost > 0:
        return last_purchase_cost, "last_purchase_invoice"
    fx = _as_decimal(getattr(product, "purchase_price_fx", None))
    if fx > 0 and getattr(product, "price_fx_currency_id", None) is not None:
        return fx, "purchase_price_fx"
    return Decimal(0), "missing"
