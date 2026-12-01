"""Native lot sales: reserve in main units, invoice in line units, verify posted issue."""
from collections import defaultdict
from decimal import Decimal

from adapters.db.models.distribution import DistributionVanLot
from adapters.db.models.inventory_lot import InventoryLot, WarehouseLineLotAllocation
from adapters.db.models.product_variant_allocation import WarehouseLineVariantAllocation
from adapters.db.models.warehouse_document import WarehouseDocument
from adapters.db.models.warehouse_document_line import WarehouseDocumentLine
from app.core.responses import ApiError
from app.services import distribution_field_ops_service as lots
from app.services.inventory_lot_service import compute_available_lot_stock, is_lot_sellable
from app.services.invoice_unit_conversion_service import (
    payload_line_unit, quantity_line_to_main, quantity_main_to_line,
)


def has_native_stock(db, business_id, van_id, product_id):
    return db.query(DistributionVanLot.id).filter(
        DistributionVanLot.business_id == business_id, DistributionVanLot.van_id == van_id,
        DistributionVanLot.product_id == product_id, DistributionVanLot.native_lot_id.is_not(None),
    ).first() is not None


def _error(message):
    return ApiError("VALIDATION_ERROR", message, http_status=400)


def _id(value):
    if type(value) is not int or value <= 0:
        raise _error("A positive integer native lot or variant ID is required")
    return value


def _field(line, extra, key):
    if key in line and key in extra and line[key] != extra[key]:
        raise _error("Conflicting " + key + " payloads")
    return line.get(key, extra.get(key))


def prepare_native_sale_line(db, business_id, van, product, line, as_of, reservations):
    """Do not mutate inventory. Reservations are shared across paid/FOC lines.

    One explicit variant per line is supported; a multivariant line must be split.
    Invoice lot quantities remain in the requested invoice unit.
    """
    extra = dict(line.get("extra_info") or {})
    unit = payload_line_unit(line, extra)
    if "unit" in line and "unit" in extra and line["unit"] != extra["unit"]:
        raise _error("Conflicting invoice line units")
    quantity = lots._van_quantity(quantity_line_to_main(line.get("quantity"), product, unit))
    if quantity <= 0:
        raise _error("Van sale quantity must be positive")
    variant = _field(line, extra, "variant_id")
    variants = _field(line, extra, "allocations")
    if variants is not None:
        if not isinstance(variants, list) or len(variants) != 1 or not isinstance(variants[0], dict):
            raise _error("Split native van sales into one variant per invoice line")
        item = variants[0]
        allocated_variant = _id(item.get("variant_id"))
        if variant is not None and _id(variant) != allocated_variant:
            raise _error("Conflicting variant selections")
        if quantity_line_to_main(item.get("quantity"), product, unit) != quantity:
            raise _error("Variant allocation must equal sale quantity")
        variant = allocated_variant
    if variant is not None:
        variant = _id(variant)
    if str(product.variant_mode or "none") == "inventory" and variant is None:
        raise _error("Select a variant for native van sale")
    if str(product.variant_mode or "none") != "inventory" and variant is not None:
        raise _error("Product does not use inventory variants")
    query = lots._native_van_lot_context(db, business_id, int(van.id), int(product.id))
    rows = query.filter(
        DistributionVanLot.native_lot_id.is_not(None),
        DistributionVanLot.variant_id == variant,
        DistributionVanLot.quantity > 0,
    ).all()
    eligible = {}
    for row in rows:
        lot = lots._get_authoritative_native_lot(db, business_id, int(product.id), int(row.native_lot_id))
        lots._validate_native_mirror_identity(row, lot)
        if not is_lot_sellable(lot, product, as_of):
            continue
        # Respect real native warehouse stock even if the mirror is stale.
        physical = compute_available_lot_stock(db, business_id, int(product.id),
                                               int(van.warehouse_id), int(lot.id), as_of)
        available = min(lots._van_quantity(row.quantity), max(Decimal(0), physical))
        # Floor to the supported mirror quantity scale, never round up.
        available = (available // Decimal("0.001")) * Decimal("0.001")
        eligible[int(lot.id)] = (row, lot, max(Decimal(0), available - reservations.get(row.id, Decimal(0))))
    raw = _field(line, extra, "lot_allocations")
    requested = defaultdict(Decimal)
    if raw is not None:
        if not isinstance(raw, list) or not raw:
            raise _error("Native allocations must be a nonempty list")
        for alloc in raw:
            if not isinstance(alloc, dict):
                raise _error("Invalid native lot allocation")
            lid = _id(alloc.get("lot_id", alloc.get("native_lot_id")))
            if "native_lot_id" in alloc and alloc["native_lot_id"] != lid:
                raise _error("Conflicting native lot IDs")
            take = lots._van_quantity(quantity_line_to_main(alloc.get("quantity"), product, unit))
            if take <= 0:
                raise _error("Allocation quantity must be positive")
            requested[lid] += take
        if sum(requested.values(), Decimal(0)) != quantity:
            raise _error("Native allocations must equal sale quantity")
    else:
        need = quantity
        for lid, (row, lot, available) in sorted(
            eligible.items(), key=lambda item: (item[1][1].expiry_date is None,
                item[1][1].expiry_date or lots.NO_EXPIRY, item[0])
        ):
            take = min(available, need)
            if take > 0:
                requested[lid] += take
                need -= take
            if need == 0:
                break
        if need > 0:
            raise ApiError("INSUFFICIENT_VAN_LOT", "Insufficient sellable native lot stock", http_status=409)
    for lid, take in requested.items():
        if lid not in eligible or eligible[lid][2] < take:
            raise ApiError("INSUFFICIENT_VAN_LOT", "Requested native lot is unavailable or unsellable", http_status=409)
    invoice_allocations = []
    expected = []
    for lid, take in requested.items():
        row, lot, _ = eligible[lid]
        reservations[row.id] = reservations.get(row.id, Decimal(0)) + take
        # Use decimal strings to avoid rounding the invoice allocation quantity.
        invoice_allocations.append({"lot_id": lid, "quantity": str(quantity_main_to_line(take, product, unit))})
        expected.append({"native_lot_id": lid, "quantity": take, "variant_id": variant})
    canonical = dict(line)
    canonical.pop("allow_expired_lot_sale", None)
    extra.pop("allow_expired_lot_sale", None)
    canonical["lot_allocations"] = invoice_allocations
    extra["lot_allocations"] = invoice_allocations
    if variant is not None:
        canonical["variant_id"] = extra["variant_id"] = variant
        canonical["allocations"] = extra["allocations"] = [
            {"variant_id": variant, "quantity": str(line["quantity"])}
        ]
    if unit is not None:
        canonical["unit"] = extra["unit"] = unit
    canonical["extra_info"] = extra
    return canonical, expected


def verify_and_consume_native_sale(db, business_id, van, invoice_id, expected_by_product):
    """Verify actual posted warehouse rows, then decrement the exact mirror IDs."""
    db.flush()
    expected = defaultdict(Decimal)
    for pid, allocations in expected_by_product.items():
        for item in allocations:
            expected[(pid, item["native_lot_id"], item["variant_id"])] += item["quantity"]
    actual = defaultdict(Decimal)
    documents = db.query(WarehouseDocument).filter(
        WarehouseDocument.business_id == business_id,
        WarehouseDocument.source_document_id == invoice_id,
        WarehouseDocument.source_type == "invoice",
    ).all()
    for doc in documents:
        for line in db.query(WarehouseDocumentLine).filter(
            WarehouseDocumentLine.warehouse_document_id == doc.id,
            WarehouseDocumentLine.product_id.in_(list(expected_by_product)),
        ).all():
            if doc.status != "posted" or doc.doc_type != "issue" or line.movement != "out" or line.warehouse_id != van.warehouse_id:
                raise ApiError("CONFLICT", "Native sale warehouse issue is not posted to the van", http_status=409)
            by_variant = defaultdict(Decimal)
            for alloc, lot in db.query(WarehouseLineLotAllocation, InventoryLot).join(
                InventoryLot, InventoryLot.id == WarehouseLineLotAllocation.lot_id,
            ).filter(WarehouseLineLotAllocation.warehouse_document_line_id == line.id).all():
                if alloc.business_id != business_id or lot.business_id != business_id or alloc.product_id != line.product_id or lot.product_id != line.product_id:
                    raise ApiError("CONFLICT", "Foreign native sale allocation", http_status=409)
                qty = lots._van_quantity(alloc.quantity)
                actual[(line.product_id, lot.id, lot.variant_id)] += qty
                by_variant[lot.variant_id] += qty
            variants = defaultdict(Decimal)
            for alloc in db.query(WarehouseLineVariantAllocation).filter_by(warehouse_document_line_id=line.id):
                if alloc.business_id != business_id or alloc.product_id != line.product_id:
                    raise ApiError("CONFLICT", "Foreign sale variant allocation", http_status=409)
                variants[alloc.variant_id] += lots._van_quantity(alloc.quantity)
            qty = lots._van_quantity(line.quantity)
            if sum(by_variant.values(), Decimal(0)) != qty or dict(by_variant) != (dict(variants) or {None: qty}):
                raise ApiError("CONFLICT", "Native sale lot/variant issue mismatch", http_status=409)
    if dict(actual) != dict(expected):
        raise ApiError("CONFLICT", "Posted native lot allocations differ from reservation", http_status=409)
    consumed = []
    for pid, items in expected_by_product.items():
        consumed.extend(lots.consume_native_van_lots(
            db, business_id, int(van.id), pid, sum((x["quantity"] for x in items), Decimal(0)), items,
        ))
    return consumed
