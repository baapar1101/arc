"""Legacy van lot review and approval recording; never change stock identities."""
from decimal import Decimal
from datetime import datetime
from hashlib import sha256
import json

from sqlalchemy.exc import IntegrityError

from adapters.db.models.distribution import (DistributionVan, DistributionVanLot,
    DistributionVanLotApproval, DistributionVanLotRemediation)
from adapters.db.models.inventory_lot import InventoryLot
from adapters.db.models.product import Product
from adapters.db.models.warehouse import Warehouse
from app.core.responses import ApiError
from app.core.transaction_lock import acquire_transaction_lock
from app.core.business_calendar import business_today
from app.core.permissions import has_business_permission_for_business
from app.services import distribution_service as dist_svc
from app.services.distribution_field_ops_service import NO_EXPIRY
from app.services.inventory_lot_service import acquire_lot_stock_locks, compute_available_lot_stock, is_expiry_tracked_product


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
                     "legacy_quantity": str(qty), "candidate_ids": [], "status": "unresolved",
                     "lot_code": row.lot_code,
                     "manufacturing_date": row.manufacturing_date.isoformat() if row.manufacturing_date else None,
                     "expiry_date": row.expiry_date.isoformat() if row.expiry_date else None,
                     "updated_at": row.updated_at.isoformat() if row.updated_at else None}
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


def review_legacy_van_lot_evidence(db, business_id: int, van_id: int, legacy_row_id: int, as_of):
    """Provide posted warehouse evidence for a manager's review, never approval.

    A posted movement proves activity for a candidate lot, not that an old
    distribution row was created from that movement. Only tenant-scoped,
    posted movements through the review date are included.
    """
    from adapters.db.models.inventory_lot import WarehouseLineLotAllocation
    from adapters.db.models.warehouse_document import WarehouseDocument
    from adapters.db.models.warehouse_document_line import WarehouseDocumentLine

    with db.no_autoflush:
        report = audit_legacy_van_lots(db, business_id, van_id, as_of)
        entry = next((row for row in report["rows"]
                      if row["legacy_row_id"] == legacy_row_id), None)
        if entry is None:
            raise ApiError("NOT_FOUND", "Unresolved legacy van lot not found", http_status=404)
        van = db.query(DistributionVan).filter_by(id=van_id, business_id=business_id).one()
        evidence = []
        if entry["candidate_ids"]:
            rows = (
                db.query(WarehouseDocument, WarehouseDocumentLine, WarehouseLineLotAllocation)
                .join(WarehouseDocumentLine,
                      WarehouseDocumentLine.warehouse_document_id == WarehouseDocument.id)
                .join(WarehouseLineLotAllocation,
                      WarehouseLineLotAllocation.warehouse_document_line_id == WarehouseDocumentLine.id)
                .filter(
                    WarehouseDocument.business_id == business_id,
                    WarehouseDocument.status == "posted",
                    WarehouseDocument.document_date <= as_of,
                    WarehouseDocumentLine.product_id == entry["product_id"],
                    WarehouseDocumentLine.warehouse_id == van.warehouse_id,
                    WarehouseLineLotAllocation.business_id == business_id,
                    WarehouseLineLotAllocation.product_id == entry["product_id"],
                    WarehouseLineLotAllocation.lot_id.in_(entry["candidate_ids"]),
                )
                .order_by(WarehouseDocument.document_date, WarehouseDocument.id,
                          WarehouseDocumentLine.id, WarehouseLineLotAllocation.id)
                .all()
            )
            for doc, line, allocation in rows:
                evidence.append({
                    "document_id": doc.id,
                    "document_code": doc.code,
                    "document_date": doc.document_date.isoformat(),
                    "document_type": doc.doc_type,
                    "line_id": line.id,
                    "allocation_id": allocation.id,
                    "native_lot_id": allocation.lot_id,
                    "movement": line.movement,
                    "quantity_main": str(allocation.quantity),
                })
        review = {
            "business_id": business_id, "van_id": van_id,
            "warehouse_id": van.warehouse_id, "as_of": report["as_of"],
            "read_only": True, "historical_identity_proven": False,
            "approval_granted": False, "candidate": entry,
            "posted_warehouse_evidence": evidence,
        }
        # The observation date is retained in the audit snapshot, but is not
        # identity evidence. Re-approval is required only when the candidate,
        # physical balance, or posted warehouse evidence actually changes.
        hash_payload = {key: value for key, value in review.items() if key != "as_of"}
        review["review_hash"] = sha256(
            json.dumps(hash_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        return review


def record_legacy_van_lot_approval(db, business_id: int, van_id: int, legacy_row_id: int, *,
                                   ctx, native_lot_id: int, review_hash: str,
                                   evidence_allocation_ids: list[int], reason: str):
    """Record an authenticated manager's decision, not permission to auto-apply.

    This entry point owns its transaction. Recompute the review under the
    distribution and inventory locks. Future remediation must independently
    revalidate the stored decision and physical stock before any write.
    """
    try:
        if ctx is None or ctx.get_user_id() is None:
            raise ApiError("UNAUTHORIZED", "Authenticated manager required", http_status=401)
        if not ctx.can_access_business(business_id) or not has_business_permission_for_business(
            ctx, db, business_id, "distribution", "manage",
        ):
            raise ApiError("FORBIDDEN", "distribution.manage required", http_status=403)
        dist_svc._ensure_plugin(db, business_id)
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 4000:
            raise ApiError("VALIDATION_ERROR", "A documented review reason is required", http_status=400)
        if (type(native_lot_id) is not int or native_lot_id <= 0 or
            not isinstance(evidence_allocation_ids, list) or not evidence_allocation_ids or
            any(type(i) is not int or i <= 0 for i in evidence_allocation_ids) or
            len(set(evidence_allocation_ids)) != len(evidence_allocation_ids)):
            raise ApiError("VALIDATION_ERROR", "Select distinct posted evidence allocations", http_status=400)
        dist_svc._serialize_distribution_plan_mutation(db, business_id)
        with db.no_autoflush:
            van = db.query(DistributionVan).filter_by(id=van_id, business_id=business_id).populate_existing().one_or_none()
            row = db.query(DistributionVanLot).filter_by(
                id=legacy_row_id, business_id=business_id, van_id=van_id, native_lot_id=None,
            ).populate_existing().one_or_none()
            if van is None or row is None:
                raise ApiError("NOT_FOUND", "Unresolved legacy van lot not found", http_status=404)
            acquire_lot_stock_locks(db, business_id, [(van.warehouse_id, row.product_id, native_lot_id)])
            db.expire_all()
            review = review_legacy_van_lot_evidence(db, business_id, van_id, legacy_row_id, business_today(business_id))
            candidate = review["candidate"]
            if review["review_hash"] != review_hash:
                raise ApiError("CONFLICT", "Review changed; obtain a fresh review", http_status=409)
            if candidate["status"] != "candidate_requires_review" or candidate["candidate_ids"] != [native_lot_id]:
                raise ApiError("CONFLICT", "Candidate is not a unique balanced unresolved lot", http_status=409)
            eligible = {
                item["allocation_id"] for item in review["posted_warehouse_evidence"]
                if item["native_lot_id"] == native_lot_id and item["movement"] == "in"
            }
            if not set(evidence_allocation_ids).issubset(eligible):
                raise ApiError("VALIDATION_ERROR", "Evidence must reference posted incoming candidate allocations", http_status=400)
            if db.query(DistributionVanLotApproval.id).filter_by(
                business_id=business_id, legacy_row_id=legacy_row_id, review_hash=review_hash,
            ).first() is not None:
                raise ApiError("CONFLICT", "This review has already been recorded", http_status=409)
            approval = DistributionVanLotApproval(
                business_id=business_id, van_id=van_id, legacy_row_id=legacy_row_id,
                native_lot_id=native_lot_id, approved_by_user_id=ctx.get_user_id(),
                review_hash=review_hash, reason=reason.strip(),
                evidence_allocation_ids=sorted(evidence_allocation_ids), review_snapshot=review,
            )
            db.add(approval)
        db.flush()
        result = {"approval_id": approval.id, "review_hash": review_hash,
                  "approved_by_user_id": approval.approved_by_user_id,
                  "status": "approval_recorded", "inventory_changed": False,
                  "remediation_applied": False}
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise

def list_legacy_van_lot_approvals(db, business_id: int, van_id: int, *, ctx, limit=50, before_id=None):
    """Read historical decisions, including decisions for a retired van."""
    if ctx is None or ctx.get_user_id() is None:
        raise ApiError("UNAUTHORIZED", "Authenticated manager required", http_status=401)
    if not ctx.can_access_business(business_id) or not has_business_permission_for_business(
        ctx, db, business_id, "distribution", "manage",
    ):
        raise ApiError("FORBIDDEN", "distribution.manage required", http_status=403)
    dist_svc._ensure_plugin(db, business_id)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ApiError("VALIDATION_ERROR", "Invalid history page size", http_status=400)
    if before_id is not None and (type(before_id) is not int or before_id <= 0):
        raise ApiError("VALIDATION_ERROR", "Invalid history cursor", http_status=400)
    with db.no_autoflush:
        query = db.query(DistributionVanLotApproval).filter_by(business_id=business_id, van_id=van_id)
        if before_id is not None:
            query = query.filter(DistributionVanLotApproval.id < before_id)
        rows = query.order_by(DistributionVanLotApproval.id.desc()).limit(limit + 1).all()
        items = [{
            "approval_id": row.id, "legacy_row_id": row.legacy_row_id,
            "native_lot_id": row.native_lot_id, "approved_by_user_id": row.approved_by_user_id,
            "review_hash": row.review_hash, "reason": row.reason,
            "evidence_allocation_ids": row.evidence_allocation_ids,
            "review_snapshot": row.review_snapshot, "created_at": row.created_at.isoformat() + "Z",
        } for row in rows[:limit]]
        return {"items": items, "next_before_id": rows[limit-1].id if len(rows) > limit else None,
                "read_only": True}

def _legacy_van_lot_identity_snapshot(row: DistributionVanLot) -> dict:
    return {
        "legacy_row_id": int(row.id),
        "business_id": int(row.business_id),
        "van_id": int(row.van_id),
        "product_id": int(row.product_id),
        "lot_code": row.lot_code,
        "manufacturing_date": row.manufacturing_date.isoformat() if row.manufacturing_date else None,
        "expiry_date": row.expiry_date.isoformat() if row.expiry_date else None,
        "quantity": str(Decimal(str(row.quantity))),
        "native_lot_id": int(row.native_lot_id) if row.native_lot_id is not None else None,
        "variant_id": int(row.variant_id) if row.variant_id is not None else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def remediate_legacy_van_lot(db, business_id: int, van_id: int, legacy_row_id: int, *,
                             ctx, approval_id: int):
    """Apply one manager-approved identity link without moving or changing stock.

    The approval is bound to its exact review hash. A transaction-owned row lock
    plus the shared warehouse/product/lot locks serialize the revalidation and
    write. Unique audit constraints make approval and legacy-row consumption
    one-time even if callers race or retry.
    """
    try:
        if ctx is None or ctx.get_user_id() is None:
            raise ApiError("UNAUTHORIZED", "Authenticated manager required", http_status=401)
        if not ctx.can_access_business(business_id) or not has_business_permission_for_business(
            ctx, db, business_id, "distribution", "manage",
        ):
            raise ApiError("FORBIDDEN", "distribution.manage required", http_status=403)
        if type(approval_id) is not int or approval_id <= 0:
            raise ApiError("VALIDATION_ERROR", "A valid manager approval is required", http_status=400)
        dist_svc._ensure_plugin(db, business_id)
        dist_svc._serialize_distribution_plan_mutation(db, business_id)
        acquire_transaction_lock(
            db, f"distribution_van_lot_remediation:{business_id}:{van_id}:{legacy_row_id}",
        )

        approval = db.query(DistributionVanLotApproval).filter_by(
            id=approval_id, business_id=business_id, van_id=van_id, legacy_row_id=legacy_row_id,
        ).one_or_none()
        if approval is None:
            raise ApiError("NOT_FOUND", "Manager approval not found for this legacy lot", http_status=404)
        if db.query(DistributionVanLotRemediation.id).filter(
            DistributionVanLotRemediation.approval_id == approval_id,
        ).first() is not None or db.query(DistributionVanLotRemediation.id).filter_by(
            business_id=business_id, legacy_row_id=legacy_row_id,
        ).first() is not None:
            raise ApiError("CONFLICT", "This legacy lot has already been remediated", http_status=409)

        van = db.query(DistributionVan).filter_by(id=van_id, business_id=business_id).one_or_none()
        row = db.query(DistributionVanLot).filter_by(
            id=legacy_row_id, business_id=business_id, van_id=van_id,
        ).one_or_none()
        if van is None or row is None:
            raise ApiError("NOT_FOUND", "Legacy van lot not found", http_status=404)
        if row.native_lot_id is not None:
            raise ApiError("CONFLICT", "Legacy lot already has a native identity", http_status=409)

        acquire_lot_stock_locks(
            db, business_id, [(int(van.warehouse_id), int(row.product_id), int(approval.native_lot_id))],
        )
        db.expire_all()

        approval = db.query(DistributionVanLotApproval).filter_by(
            id=approval_id, business_id=business_id, van_id=van_id, legacy_row_id=legacy_row_id,
        ).one_or_none()
        van = db.query(DistributionVan).filter_by(id=van_id, business_id=business_id).one_or_none()
        row = db.query(DistributionVanLot).filter_by(
            id=legacy_row_id, business_id=business_id, van_id=van_id,
        ).one_or_none()
        if approval is None or van is None or row is None:
            raise ApiError("NOT_FOUND", "Approval or legacy lot no longer exists", http_status=404)
        if row.native_lot_id is not None:
            raise ApiError("CONFLICT", "Legacy lot already has a native identity", http_status=409)
        if db.query(DistributionVanLotRemediation.id).filter(
            DistributionVanLotRemediation.approval_id == approval_id,
        ).first() is not None or db.query(DistributionVanLotRemediation.id).filter_by(
            business_id=business_id, legacy_row_id=legacy_row_id,
        ).first() is not None:
            raise ApiError("CONFLICT", "This legacy lot has already been remediated", http_status=409)

        if not isinstance(approval.review_snapshot, dict) or (
            approval.review_snapshot.get("review_hash") != approval.review_hash
        ):
            raise ApiError("CONFLICT", "Approval snapshot is incomplete or inconsistent", http_status=409)

        review = review_legacy_van_lot_evidence(
            db, business_id, van_id, legacy_row_id, business_today(business_id),
        )
        candidate = review["candidate"]
        if review["review_hash"] != approval.review_hash:
            raise ApiError("CONFLICT", "Approved evidence or stock changed; obtain a new review and approval", http_status=409)
        if candidate["status"] != "candidate_requires_review" or candidate["candidate_ids"] != [approval.native_lot_id]:
            raise ApiError("CONFLICT", "Approved native lot is no longer the unique balanced candidate", http_status=409)

        eligible_evidence = {
            item["allocation_id"] for item in review["posted_warehouse_evidence"]
            if item["native_lot_id"] == approval.native_lot_id and item["movement"] == "in"
        }
        if not approval.evidence_allocation_ids or not set(approval.evidence_allocation_ids).issubset(eligible_evidence):
            raise ApiError("CONFLICT", "Approved warehouse evidence is no longer valid", http_status=409)

        lot = db.query(InventoryLot).filter_by(
            id=approval.native_lot_id, business_id=business_id, product_id=row.product_id,
        ).one_or_none()
        if lot is None:
            raise ApiError("CONFLICT", "Approved native lot no longer belongs to this product", http_status=409)

        before = _legacy_van_lot_identity_snapshot(row)
        if (Decimal(before["quantity"]) != Decimal(candidate["legacy_quantity"]) or
            Decimal(candidate["native_quantity"]) != Decimal(candidate["legacy_quantity"])):
            raise ApiError("CONFLICT", "Physical stock no longer matches the legacy mirror", http_status=409)

        # Identity-only link: quantity, lot labels, dates and warehouse ledger are untouched.
        row.native_lot_id = int(lot.id)
        row.variant_id = int(lot.variant_id) if lot.variant_id is not None else None
        row.updated_at = datetime.utcnow()
        after = _legacy_van_lot_identity_snapshot(row)
        event = DistributionVanLotRemediation(
            business_id=business_id, approval_id=approval_id, van_id=van_id,
            legacy_row_id=legacy_row_id, native_lot_id=int(lot.id),
            applied_by_user_id=ctx.get_user_id(),
            before_snapshot=before, after_snapshot=after,
        )
        db.add(event)
        db.flush()
        result = {
            "remediation_id": int(event.id), "approval_id": approval_id,
            "legacy_row_id": legacy_row_id, "native_lot_id": int(lot.id),
            "variant_id": int(lot.variant_id) if lot.variant_id is not None else None,
            "quantity_preserved": True, "inventory_movement_created": False,
            "status": "remediated",
        }
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise ApiError("CONFLICT", "This approval or legacy row has already been consumed", http_status=409) from exc
    except Exception:
        db.rollback()
        raise


def list_legacy_van_lot_remediations(db, business_id: int, van_id: int, *, ctx, limit=50, before_id=None):
    """Read-only, tenant-scoped remediation history."""
    if ctx is None or ctx.get_user_id() is None:
        raise ApiError("UNAUTHORIZED", "Authenticated manager required", http_status=401)
    if not ctx.can_access_business(business_id) or not has_business_permission_for_business(
        ctx, db, business_id, "distribution", "manage",
    ):
        raise ApiError("FORBIDDEN", "distribution.manage required", http_status=403)
    dist_svc._ensure_plugin(db, business_id)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ApiError("VALIDATION_ERROR", "Invalid history page size", http_status=400)
    if before_id is not None and (type(before_id) is not int or before_id <= 0):
        raise ApiError("VALIDATION_ERROR", "Invalid history cursor", http_status=400)
    with db.no_autoflush:
        query = db.query(DistributionVanLotRemediation).filter_by(business_id=business_id, van_id=van_id)
        if before_id is not None:
            query = query.filter(DistributionVanLotRemediation.id < before_id)
        rows = query.order_by(DistributionVanLotRemediation.id.desc()).limit(limit + 1).all()
        items = [{
            "remediation_id": row.id, "approval_id": row.approval_id,
            "legacy_row_id": row.legacy_row_id, "native_lot_id": row.native_lot_id,
            "applied_by_user_id": row.applied_by_user_id,
            "before_snapshot": row.before_snapshot, "after_snapshot": row.after_snapshot,
            "created_at": row.created_at.isoformat() + "Z",
        } for row in rows[:limit]]
        return {"items": items, "next_before_id": rows[limit - 1].id if len(rows) > limit else None,
                "read_only": True}
