"""Read-only legacy van lot reconciliation; never infer or write identities."""
from decimal import Decimal

from adapters.db.models.distribution import DistributionVan, DistributionVanLot
from adapters.db.models.inventory_lot import InventoryLot
from adapters.db.models.product import Product
from adapters.db.models.warehouse import Warehouse
from app.core.responses import ApiError
from app.services.distribution_field_ops_service import NO_EXPIRY
from app.services.inventory_lot_service import compute_available_lot_stock, is_expiry_tracked_product


def audit_legacy_van_lots(db, business_id: int, van_id: int, as_of):
    """Return candidate mappings for review, not authorization to migrate.

    A unique label/date/production match and equal current balance are necessary
    but not sufficient to establish historical identity. No mutation or commit.
    """
    with db.no_autoflush:
        van = db.query(DistributionVan).filter_by(id=van_id, business_id=business_id).one_or_none()
        if van is None or db.query(Warehouse.id).filter_by(
            id=van.warehouse_id, business_id=business_id,
        ).first() is None:
            raise ApiError("NOT_FOUND", "Van warehouse not found in this business", http_status=404)
        if db.query(DistributionVan.id).filter(
            DistributionVan.warehouse_id == van.warehouse_id,
            DistributionVan.business_id == business_id,
            DistributionVan.id != van_id,
        ).first() is not None:
            raise ApiError("CONFLICT", "Shared van warehouse requires manual reconciliation", http_status=409)
        legacy = db.query(DistributionVanLot).filter(
            DistributionVanLot.business_id == business_id,
            DistributionVanLot.van_id == van_id,
            DistributionVanLot.native_lot_id.is_(None),
            DistributionVanLot.quantity > 0,
        ).order_by(DistributionVanLot.id).all()
        report = []
        for row in legacy:
            qty = Decimal(str(row.quantity))
            entry = {"legacy_row_id": row.id, "product_id": row.product_id,
                     "legacy_quantity": str(qty), "candidate_ids": [], "status": "unresolved"}
            product = db.query(Product).filter_by(id=row.product_id, business_id=business_id).one_or_none()
            if product is None:
                entry["status"] = "foreign_product"
            elif not is_expiry_tracked_product(product) or str(product.inventory_mode or "bulk") == "unique":
                entry["status"] = "not_native_bulk_lot"
            else:
                exp = None if row.expiry_date == NO_EXPIRY else row.expiry_date
                candidates = db.query(InventoryLot).filter(
                    InventoryLot.business_id == business_id,
                    InventoryLot.product_id == row.product_id,
                    InventoryLot.lot_code == row.lot_code,
                    InventoryLot.expiry_date == exp,
                    InventoryLot.manufacturing_date == row.manufacturing_date,
                ).order_by(InventoryLot.id).all()
                entry["candidate_ids"] = [int(lot.id) for lot in candidates]
                if len(candidates) != 1:
                    entry["status"] = "ambiguous_identity" if candidates else "no_identity_match"
                else:
                    lot = candidates[0]
                    existing = db.query(DistributionVanLot.id).filter(
                        DistributionVanLot.business_id == business_id,
                        DistributionVanLot.van_id == van_id,
                        DistributionVanLot.product_id == row.product_id,
                        DistributionVanLot.native_lot_id == lot.id,
                    ).first()
                    physical = compute_available_lot_stock(db, business_id, row.product_id,
                                                          van.warehouse_id, lot.id, as_of)
                    entry["native_quantity"] = str(physical)
                    entry["candidate_variant_id"] = lot.variant_id
                    entry["status"] = (
                        "existing_native_mirror" if existing else
                        "quantity_mismatch" if physical != qty else
                        "candidate_requires_review"
                    )
            report.append(entry)
        return {"business_id": business_id, "van_id": van_id, "as_of": as_of.isoformat(),
                "read_only": True, "rows": report}
