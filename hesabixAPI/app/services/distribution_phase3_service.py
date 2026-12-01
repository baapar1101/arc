"""قابلیت‌های فاز ۳ افزونه پخش مویرگی."""

from __future__ import annotations

import math
import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session
from sqlalchemy import or_

from adapters.db.models.distribution import (
	DistributionFieldVisit,
	DistributionOfflineSyncBatch,
	DistributionRoute,
	DistributionRouteAssignment,
	DistributionRouteStop,
	DistributionUserLiveLocation,
	DistributionUserPreference,
	DistributionVan,
)
from adapters.db.models.person import Person
from adapters.db.models.product import Product
from adapters.db.models.warehouse import Warehouse
from app.core.auth_dependency import AuthContext
from app.core.business_calendar import business_day_utc_bounds, business_today
from app.core.responses import ApiError
from app.services import distribution_service as dist_svc
from app.services.distribution_geo import check_geofence, haversine_meters, person_coords
from app.services.warehouse_service import create_manual_warehouse_document, get_physical_stock, post_warehouse_document


_MAP_TILE_SOURCES = frozenset({"osm", "memaps"})


def _van_available_qty(
	db: Session,
	business_id: int,
	product_id: int,
	warehouse_id: int,
	as_of: date,
	*,
	sellable: bool,
) -> float:
	from app.services.inventory_lot_service import is_expiry_tracked_product, sellable_quantity

	product = db.get(Product, int(product_id))
	if sellable and product is not None and is_expiry_tracked_product(product):
		return float(sellable_quantity(db, business_id, product, warehouse_id, as_of) or 0)
	return float(get_physical_stock(db, business_id, product_id, warehouse_id, as_of) or 0)


def normalize_map_tile_source(value: Any) -> str:
	source = str(value or "osm").strip().lower()
	return source if source in _MAP_TILE_SOURCES else "osm"


def extend_settings_dict(row: Any) -> Dict[str, Any]:
	if not row:
		return {
			"shared_routing_catalog": False,
			"require_visit_in_daily_plan": False,
			"geofence_radius_meters": 0,
			"require_geofence": False,
			"visit_checklist_template": [],
			"enable_van_sales": False,
			"default_source_warehouse_id": None,
			"enable_presell": False,
			"enable_promotions": False,
			"visitor_max_discount_percent": 0,
			"enable_suggested_order": True,
			"map_tile_source": "osm",
			"memaps_api_key": None,
			"share_live_location": False,
			"carry_over_missed_visits": True,
			"carry_over_days": 7,
			"require_pod_signature": False,
			"require_pod_photo": False,
			"nav_provider": "neshan",
			"setup_completed": False,
			"auto_apply_promotions": True,
			"enable_perfect_store": True,
			"near_expiry_days": 14,
			"exclusive_assignments": True,
			"exclusive_territories": False,
			"exclusive_customer_ownership": True,
			"require_location_consent": True,
			"lock_published_plans": False,
			"require_published_plan": False,
		}
	key = getattr(row, "memaps_api_key", None)
	key_s = str(key).strip() if key else None
	return {
		"shared_routing_catalog": bool(row.shared_routing_catalog),
		"require_visit_in_daily_plan": bool(row.require_visit_in_daily_plan),
		"geofence_radius_meters": int(getattr(row, "geofence_radius_meters", 0) or 0),
		"require_geofence": bool(getattr(row, "require_geofence", False)),
		"visit_checklist_template": getattr(row, "visit_checklist_template", None) or [],
		"enable_van_sales": bool(getattr(row, "enable_van_sales", False)),
		"default_source_warehouse_id": getattr(row, "default_source_warehouse_id", None),
		"enable_presell": bool(getattr(row, "enable_presell", False)),
		"enable_promotions": bool(getattr(row, "enable_promotions", False)),
		"visitor_max_discount_percent": float(getattr(row, "visitor_max_discount_percent", 0) or 0),
		"enable_suggested_order": bool(getattr(row, "enable_suggested_order", True)),
		"map_tile_source": normalize_map_tile_source(getattr(row, "map_tile_source", "osm")),
		"memaps_api_key": key_s or None,
		"share_live_location": bool(getattr(row, "share_live_location", False)),
		"carry_over_missed_visits": bool(getattr(row, "carry_over_missed_visits", True)),
		"carry_over_days": int(getattr(row, "carry_over_days", 7) or 7),
		"require_pod_signature": bool(getattr(row, "require_pod_signature", False)),
		"require_pod_photo": bool(getattr(row, "require_pod_photo", False)),
		"nav_provider": str(getattr(row, "nav_provider", None) or "neshan"),
		"setup_completed": bool(getattr(row, "setup_completed", False)),
		"auto_apply_promotions": bool(getattr(row, "auto_apply_promotions", True)),
		"enable_perfect_store": bool(getattr(row, "enable_perfect_store", True)),
		"near_expiry_days": int(getattr(row, "near_expiry_days", 14) or 14),
		"exclusive_assignments": bool(getattr(row, "exclusive_assignments", True)),
		"exclusive_territories": bool(getattr(row, "exclusive_territories", False)),
		"exclusive_customer_ownership": bool(getattr(row, "exclusive_customer_ownership", True)),
		"require_location_consent": bool(getattr(row, "require_location_consent", True)),
		"lock_published_plans": bool(getattr(row, "lock_published_plans", False)),
		"require_published_plan": bool(getattr(row, "require_published_plan", False)),
	}


def validate_geofence_on_start(
	db: Session,
	business_id: int,
	person_id: int,
	start_lat: Optional[float],
	start_lng: Optional[float],
	allow_override: bool = False,
) -> Dict[str, Any]:
	settings = dist_svc.get_distribution_settings_row(db, business_id)
	radius = int(getattr(settings, "geofence_radius_meters", 0) or 0)
	require = bool(getattr(settings, "require_geofence", False))
	if radius <= 0 or not require:
		return {"ok": True, "distance_meters": None}
	person = db.query(Person).filter(Person.id == person_id, Person.business_id == business_id).first()
	if not person:
		raise ApiError("NOT_FOUND", "Person not found", http_status=404)
	plats = person_coords(person)
	ok, dist, msg = check_geofence(plats[0], plats[1], start_lat, start_lng, radius, True)
	if ok:
		return {"ok": True, "distance_meters": dist}
	if allow_override:
		return {"ok": True, "distance_meters": dist, "geofence_warning": msg}
	raise ApiError("GEOFENCE_VIOLATION", msg, http_status=400, details={"distance_meters": dist})


def update_person_location(db: Session, business_id: int, person_id: int, lat: float, lng: float, *, commit: bool = True) -> Dict[str, Any]:
	dist_svc._serialize_distribution_plan_mutation(db, business_id)
	if not (-90 <= lat <= 90 and -180 <= lng <= 180):
		raise ApiError("VALIDATION_ERROR", "Invalid customer coordinates", http_status=400)
	person = db.query(Person).filter(Person.id == person_id, Person.business_id == business_id).first()
	if not person:
		raise ApiError("NOT_FOUND", "Person not found", http_status=404)
	dist_svc.assert_customer_schedule_unlocked(db, business_id, person_id)
	person.latitude = lat
	person.longitude = lng
	person.updated_at = datetime.utcnow()
	if commit:
		db.commit()
	else:
		db.flush()
	return {"person_id": person_id, "latitude": lat, "longitude": lng}


def list_vans(db: Session, business_id: int, ctx: AuthContext) -> List[Dict[str, Any]]:
	dist_svc._ensure_plugin(db, business_id)
	from app.services.distribution_documents import user_label

	q = db.query(DistributionVan).filter(DistributionVan.business_id == business_id)
	q = dist_svc.apply_user_id_scope(q, DistributionVan.user_id, db, business_id, ctx)
	rows = q.order_by(DistributionVan.code.asc()).all()
	out = []
	for v in rows:
		out.append(
			{
				"id": v.id,
				"code": v.code,
				"name": v.name,
				"warehouse_id": v.warehouse_id,
				"user_id": v.user_id,
				"user_name": user_label(db, v.user_id),
				"is_active": v.is_active,
				"plate_number": getattr(v, "plate_number", None),
				"max_weight_kg": float(v.max_weight_kg) if getattr(v, "max_weight_kg", None) else None,
				"max_volume_m3": float(v.max_volume_m3) if getattr(v, "max_volume_m3", None) else None,
			}
		)
	return out


def update_van(db: Session, business_id: int, van_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
	dist_svc._ensure_plugin(db, business_id)
	van = db.query(DistributionVan).filter(DistributionVan.id == van_id, DistributionVan.business_id == business_id).first()
	if not van:
		raise ApiError("NOT_FOUND", "Van not found", http_status=404)
	if "name" in payload and payload["name"]:
		van.name = str(payload["name"]).strip()[:255]
	if "user_id" in payload:
		van.user_id = int(payload["user_id"]) if payload.get("user_id") else None
	if "is_active" in payload:
		van.is_active = bool(payload["is_active"])
	if "plate_number" in payload:
		raw = str(payload.get("plate_number") or "").strip()
		van.plate_number = raw[:32] or None
	if "max_weight_kg" in payload:
		van.max_weight_kg = float(payload["max_weight_kg"]) if payload.get("max_weight_kg") else None
	if "max_volume_m3" in payload:
		van.max_volume_m3 = float(payload["max_volume_m3"]) if payload.get("max_volume_m3") else None
	van.updated_at = datetime.utcnow()
	db.commit()
	db.refresh(van)
	return {
		"id": van.id,
		"code": van.code,
		"name": van.name,
		"warehouse_id": van.warehouse_id,
		"user_id": van.user_id,
		"is_active": van.is_active,
		"plate_number": getattr(van, "plate_number", None),
		"max_weight_kg": float(van.max_weight_kg) if getattr(van, "max_weight_kg", None) else None,
		"max_volume_m3": float(van.max_volume_m3) if getattr(van, "max_volume_m3", None) else None,
	}


def create_van(db: Session, business_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
	dist_svc._ensure_plugin(db, business_id)
	code = str(payload.get("code") or "").strip()
	name = str(payload.get("name") or "").strip()
	if not code or not name:
		raise ApiError("VALIDATION_ERROR", "code and name required", http_status=400)
	if db.query(DistributionVan).filter(DistributionVan.business_id == business_id, DistributionVan.code == code).first():
		raise ApiError("DUPLICATE", "Van code exists", http_status=400)
	wh_code = f"VAN-{code}"[:64]
	wh = Warehouse(
		business_id=business_id,
		code=wh_code,
		name=f"ون {name}"[:255],
		description="انبار اختصاصی ون توزیع",
		is_default=False,
		created_at=datetime.utcnow(),
		updated_at=datetime.utcnow(),
	)
	db.add(wh)
	db.flush()
	van = DistributionVan(
		business_id=business_id,
		warehouse_id=wh.id,
		user_id=int(payload["user_id"]) if payload.get("user_id") else None,
		code=code[:50],
		name=name[:255],
		is_active=bool(payload.get("is_active", True)),
		plate_number=(str(payload.get("plate_number") or "").strip()[:32] or None),
		max_weight_kg=float(payload["max_weight_kg"]) if payload.get("max_weight_kg") else None,
		max_volume_m3=float(payload["max_volume_m3"]) if payload.get("max_volume_m3") else None,
	)
	db.add(van)
	db.commit()
	db.refresh(van)
	return {"id": van.id, "warehouse_id": van.warehouse_id, "code": van.code, "name": van.name}


def get_van_for_user(db: Session, business_id: int, user_id: int) -> Optional[DistributionVan]:
	return (
		db.query(DistributionVan)
		.filter(
			DistributionVan.business_id == business_id,
			DistributionVan.user_id == user_id,
			DistributionVan.is_active == True,  # noqa: E712
		)
		.first()
	)


def get_van_stock(db: Session, business_id: int, van_id: int, ctx: Optional[AuthContext] = None) -> Dict[str, Any]:
	dist_svc._ensure_plugin(db, business_id)
	van = db.query(DistributionVan).filter(DistributionVan.id == van_id, DistributionVan.business_id == business_id).first()
	if not van:
		raise ApiError("NOT_FOUND", "Van not found", http_status=404)
	if ctx is not None:
		dist_svc._assert_owner_or_access(
			ctx,
			business_id,
			van.user_id,
			write=False,
			message="موجودی این ون در دسترس شما نیست.",
			db=db,
		)
	from app.services.distribution_documents import _resolve_unit_price

	products = db.query(Product).filter(Product.business_id == business_id, Product.track_inventory == True).all()  # noqa: E712
	items = []
	for p in products:
		as_of = business_today(business_id)
		qty = get_physical_stock(db, business_id, p.id, van.warehouse_id, as_of)
		if qty and float(qty) > 0:
			unit_price = _resolve_unit_price(db, business_id, p, None)
			tax_rate = float(p.sales_tax_rate or 0) if bool(getattr(p, "is_sales_taxable", False)) else 0.0
			items.append(
				{
					"product_id": p.id,
					"product_name": p.name,
					"quantity": float(qty),
					"sellable_quantity": _van_available_qty(
						db, business_id, int(p.id), int(van.warehouse_id), as_of, sellable=True
					),
					"unit_price": unit_price,
					"tax_rate": tax_rate,
					"is_sales_taxable": bool(getattr(p, "is_sales_taxable", False)),
					"general_barcodes": getattr(p, "general_barcodes", None),
					"code": p.code,
				}
			)
	from app.services.distribution_field_ops_service import van_capacity_snapshot

	cap = van_capacity_snapshot(db, business_id, van)
	lot_by_pid: Dict[int, list] = {}
	for lot in cap.get("lots") or []:
		lot_by_pid.setdefault(int(lot["product_id"]), []).append(lot)
	for it in items:
		it["lots"] = lot_by_pid.get(int(it["product_id"]), [])
		it["near_expiry"] = any(x.get("near_expiry") or x.get("expired") for x in it["lots"])
		lot_qty = sum(float(x.get("quantity") or 0) for x in it["lots"])
		it["lot_quantity"] = round(lot_qty, 3)
		it["lot_variance"] = round(float(it["quantity"]) - lot_qty, 3)
	return {
		"van_id": van_id,
		"warehouse_id": van.warehouse_id,
		"items": items,
		"capacity": cap,
		"plate_number": getattr(van, "plate_number", None),
		"max_weight_kg": float(van.max_weight_kg) if getattr(van, "max_weight_kg", None) else None,
		"max_volume_m3": float(van.max_volume_m3) if getattr(van, "max_volume_m3", None) else None,
	}


def _native_van_transfer_rows(db: Session, business_id: int, wh_id: int, warehouse_id: int, movement: str):
	"""Use persisted native quantities (main units), not raw request quantities."""
	from adapters.db.models.inventory_lot import InventoryLot, WarehouseLineLotAllocation
	from adapters.db.models.product_variant_allocation import WarehouseLineVariantAllocation
	from adapters.db.models.warehouse_document_line import WarehouseDocumentLine
	from app.services.inventory_lot_service import is_expiry_tracked_product
	from app.services.distribution_field_ops_service import _van_quantity

	rows = db.query(WarehouseDocumentLine).filter(
		WarehouseDocumentLine.warehouse_document_id == wh_id,
		WarehouseDocumentLine.warehouse_id == warehouse_id,
		WarehouseDocumentLine.movement == movement,
	).order_by(WarehouseDocumentLine.id).all()
	if not rows:
		raise ApiError("CONFLICT", "Posted transfer has no matching van lines", http_status=409)
	for line in rows:
		product = db.query(Product).filter(Product.id == line.product_id, Product.business_id == business_id).first()
		if product is None:
			raise ApiError("CONFLICT", "Transfer product is outside business", http_status=409)
		qty = _van_quantity(line.quantity)
		allocations = db.query(WarehouseLineLotAllocation, InventoryLot).join(
			InventoryLot, InventoryLot.id == WarehouseLineLotAllocation.lot_id,
		).filter(
			WarehouseLineLotAllocation.warehouse_document_line_id == line.id,
		).all()
		requires_lots = is_expiry_tracked_product(product) and str(product.inventory_mode or "bulk") != "unique"
		if requires_lots and not allocations:
			raise ApiError("CONFLICT", "Posted tracked transfer has no native lot allocations", http_status=409)
		items = []
		for alloc, lot in allocations:
			if alloc.business_id != business_id or lot.business_id != business_id or alloc.product_id != line.product_id or lot.product_id != line.product_id:
				raise ApiError("CONFLICT", "Transfer contains a foreign lot allocation", http_status=409)
			items.append({
				"native_lot_id": int(lot.id),
				"variant_id": lot.variant_id,
				"lot_code": lot.lot_code,
				"expiry_date": lot.expiry_date,
				"manufacturing_date": lot.manufacturing_date,
				"quantity": _van_quantity(alloc.quantity),
			})
		if items and sum(item["quantity"] for item in items) != qty:
			raise ApiError("CONFLICT", "Native lot quantities do not match transfer line", http_status=409)
		if items:
			expected = {}
			for alloc in db.query(WarehouseLineVariantAllocation).filter(
				WarehouseLineVariantAllocation.warehouse_document_line_id == line.id,
			).all():
				if alloc.business_id != business_id or alloc.product_id != line.product_id:
					raise ApiError("CONFLICT", "Foreign variant allocation", http_status=409)
				expected[alloc.variant_id] = expected.get(alloc.variant_id, 0) + _van_quantity(alloc.quantity)
			actual = {}
			for item in items:
				vid = item["variant_id"]
				actual[vid] = actual.get(vid, 0) + item["quantity"]
			if actual != (expected or {None: qty}):
				raise ApiError("CONFLICT", "Native lot and variant allocations differ", http_status=409)
		yield line, qty, items, requires_lots


def _notify_van_transfer_after_commit(db: Session, wh_id: int) -> None:
	from adapters.db.models.warehouse_document import WarehouseDocument
	from app.services.warehouse_service import fire_warehouse_inventory_workflows
	try:
		wh = db.get(WarehouseDocument, wh_id)
		if wh is not None:
			fire_warehouse_inventory_workflows(db, wh)
	except Exception:
		import logging
		logging.getLogger(__name__).exception("Post-commit van transfer workflow failed: %s", wh_id)


def load_van(
	db: Session,
	business_id: int,
	user_id: int,
	van_id: int,
	lines: List[Dict[str, Any]],
	source_warehouse_id: Optional[int] = None,
	ctx: Optional[AuthContext] = None,
) -> Dict[str, Any]:
	try:
		result = _stage_load_van(db, business_id, user_id, van_id, lines, source_warehouse_id, ctx)
		db.commit()
	except Exception:
		db.rollback()
		raise
	_notify_van_transfer_after_commit(db, result["warehouse_document_id"])
	return result


def _validate_van_transfer_stock(db: Session, business_id: int, warehouse_id: int, lines, as_of: date, *, loading: bool) -> None:
	from decimal import Decimal
	from app.services.invoice_unit_conversion_service import payload_line_unit, warehouse_payload_quantity_to_main

	totals = {}
	sellable_totals = {}
	for line in lines:
		pid = int(line["product_id"])
		product = db.query(Product).filter(Product.id == pid, Product.business_id == business_id).first()
		if product is None:
			raise ApiError("NOT_FOUND", "Transfer product not found in this business", http_status=404)
		extra = dict(line.get("extra_info") or {})
		unit = payload_line_unit(line, extra)
		if unit is not None:
			extra["unit"] = unit
		qty, _ = warehouse_payload_quantity_to_main(product, Decimal(str(line["quantity"])), extra)
		totals[pid] = totals.get(pid, Decimal(0)) + qty
		explicit = any(line.get(key) or extra.get(key) for key in ("lot_allocations", "lot_code", "expiry_date"))
		if loading and not explicit:
			sellable_totals[pid] = sellable_totals.get(pid, Decimal(0)) + qty
	for pid, qty in totals.items():
		available = _van_available_qty(db, business_id, pid, warehouse_id, as_of, sellable=False)
		if Decimal(str(available)) < qty:
			raise ApiError("INSUFFICIENT_STOCK", f"Insufficient stock for product {pid}", http_status=400)
	for pid, qty in sellable_totals.items():
		available = _van_available_qty(db, business_id, pid, warehouse_id, as_of, sellable=True)
		if Decimal(str(available)) < qty:
			raise ApiError("INSUFFICIENT_STOCK", f"Insufficient sellable stock for product {pid}", http_status=400)


def _stage_load_van(
	db: Session,
	business_id: int,
	user_id: int,
	van_id: int,
	lines: List[Dict[str, Any]],
	source_warehouse_id: Optional[int] = None,
	ctx: Optional[AuthContext] = None,
) -> Dict[str, Any]:
	dist_svc._ensure_plugin(db, business_id)
	dist_svc._serialize_distribution_plan_mutation(db, business_id)
	van = db.query(DistributionVan).filter(DistributionVan.id == van_id, DistributionVan.business_id == business_id).first()
	if not van:
		raise ApiError("NOT_FOUND", "Van not found", http_status=404)
	if ctx is not None:
		dist_svc._assert_owner_or_access(
			ctx,
			business_id,
			van.user_id,
			write=True,
			message="بارگیری این ون برای شما مجاز نیست.",
			db=db,
		)
	settings = dist_svc.get_distribution_settings_row(db, business_id)
	src = source_warehouse_id or getattr(settings, "default_source_warehouse_id", None)
	if not src:
		raise ApiError("VALIDATION_ERROR", "source_warehouse_id required", http_status=400)
	if not lines:
		raise ApiError("VALIDATION_ERROR", "lines required", http_status=400)
	from adapters.db.models.product import Product

	today = business_today(business_id)
	wh_lines = []
	for i, ln in enumerate(lines):
		if not isinstance(ln, dict):
			raise ApiError("VALIDATION_ERROR", f"lines[{i}] invalid", http_status=400)
		pid = int(ln.get("product_id") or 0)
		qty = float(ln.get("quantity") or 0)
		if pid <= 0 or not math.isfinite(qty) or qty <= 0:
			raise ApiError("VALIDATION_ERROR", f"lines[{i}] product_id and quantity required", http_status=400)
		payload_line = {"product_id": pid, "quantity": qty, "extra_info": dict(ln.get("extra_info") or {})}
		for key in ("unit", "allocations", "variant_id", "instance_ids", "lot_allocations", "lot_code", "expiry_date", "manufacturing_date"):
			if key in ln:
				payload_line[key] = ln[key]
		for key in ("unit_weight_kg", "unit_volume_m3"):
			if ln.get(key) is not None:
				payload_line["extra_info"][key] = float(ln[key])
		wh_lines.append(payload_line)
	_validate_van_transfer_stock(db, business_id, int(src), wh_lines, today, loading=True)
	wh_doc = create_manual_warehouse_document(
		db,
		business_id,
		user_id,
		{
			"doc_type": "transfer",
			"document_date": today.isoformat(),
			"warehouse_id_from": int(src),
			"warehouse_id_to": int(van.warehouse_id),
			"description": f"بارگیری ون {van.code}",
			"lines": wh_lines,
		},
	)
	post_warehouse_document(db, wh_doc.id, defer_inventory_workflows=True)
	from app.services.distribution_field_ops_service import add_native_van_lot, add_van_lot, assert_van_capacity

	for line, qty, items, _ in _native_van_transfer_rows(db, business_id, int(wh_doc.id), int(van.warehouse_id), "in"):
		weights = {
			"unit_weight_kg": (line.extra_info or {}).get("unit_weight_kg"),
			"unit_volume_m3": (line.extra_info or {}).get("unit_volume_m3"),
		}
		if items:
			for item in items:
				add_native_van_lot(
					db, business_id, int(van.id), int(line.product_id),
					item["native_lot_id"], item["quantity"], **weights,
				)
		else:
			add_van_lot(db, business_id, int(van.id), int(line.product_id), qty, **weights)
		db.flush()
	db.flush()
	assert_van_capacity(db, business_id, van)
	return {"van_id": van_id, "warehouse_document_id": wh_doc.id, "status": "posted"}


def unload_van(
	db: Session,
	business_id: int,
	user_id: int,
	van_id: int,
	lines: List[Dict[str, Any]],
	dest_warehouse_id: Optional[int] = None,
	ctx: Optional[AuthContext] = None,
) -> Dict[str, Any]:
	"""تخلیهٔ موجودی ون به انبار مرکزی."""
	try:
		result = _stage_unload_van(db, business_id, user_id, van_id, lines, dest_warehouse_id, ctx)
		db.commit()
	except Exception:
		db.rollback()
		raise
	_notify_van_transfer_after_commit(db, result["warehouse_document_id"])
	return result


def _stage_unload_van(
	db: Session,
	business_id: int,
	user_id: int,
	van_id: int,
	lines: List[Dict[str, Any]],
	dest_warehouse_id: Optional[int] = None,
	ctx: Optional[AuthContext] = None,
) -> Dict[str, Any]:
	"""تخلیهٔ موجودی ون به انبار مرکزی."""
	dist_svc._ensure_plugin(db, business_id)
	dist_svc._serialize_distribution_plan_mutation(db, business_id)
	van = db.query(DistributionVan).filter(DistributionVan.id == van_id, DistributionVan.business_id == business_id).first()
	if not van:
		raise ApiError("NOT_FOUND", "Van not found", http_status=404)
	if ctx is not None:
		dist_svc._assert_owner_or_access(
			ctx,
			business_id,
			van.user_id,
			write=True,
			message="تخلیهٔ این ون برای شما مجاز نیست.",
			db=db,
		)
	settings = dist_svc.get_distribution_settings_row(db, business_id)
	dest = dest_warehouse_id or getattr(settings, "default_source_warehouse_id", None)
	if not dest:
		raise ApiError("VALIDATION_ERROR", "dest_warehouse_id required", http_status=400)
	if int(dest) == int(van.warehouse_id):
		raise ApiError("VALIDATION_ERROR", "destination must differ from van warehouse", http_status=400)
	if not lines:
		raise ApiError("VALIDATION_ERROR", "lines required", http_status=400)
	wh_lines = []
	for i, ln in enumerate(lines):
		if not isinstance(ln, dict):
			raise ApiError("VALIDATION_ERROR", f"lines[{i}] invalid", http_status=400)
		pid = int(ln.get("product_id") or 0)
		qty = float(ln.get("quantity") or 0)
		if pid <= 0 or not math.isfinite(qty) or qty <= 0:
			raise ApiError("VALIDATION_ERROR", f"lines[{i}] product_id and quantity required", http_status=400)
		payload = {"product_id": pid, "quantity": qty, "extra_info": dict(ln.get("extra_info") or {})}
		for key in ("unit", "allocations", "variant_id", "instance_ids", "lot_allocations", "lot_code", "expiry_date", "manufacturing_date"):
			if key in ln:
				payload[key] = ln[key]
		wh_lines.append(payload)
	_validate_van_transfer_stock(db, business_id, int(van.warehouse_id), wh_lines, business_today(business_id), loading=False)
	wh_doc = create_manual_warehouse_document(
		db,
		business_id,
		user_id,
		{
			"doc_type": "transfer",
			"document_date": business_today(business_id).isoformat(),
			"warehouse_id_from": int(van.warehouse_id),
			"warehouse_id_to": int(dest),
			"description": f"تخلیه ون {van.code}",
			"lines": wh_lines,
		},
	)
	post_warehouse_document(db, wh_doc.id, defer_inventory_workflows=True)
	from app.services.distribution_field_ops_service import consume_native_van_lots, consume_van_lots_fefo

	for line, qty, items, requires_lots in _native_van_transfer_rows(db, business_id, int(wh_doc.id), int(van.warehouse_id), "out"):
		if items:
			consume_native_van_lots(db, business_id, int(van.id), int(line.product_id), qty, items)
		else:
			consume_van_lots_fefo(
				db, int(van.id), int(line.product_id), qty, skip_expired=False,
				as_of=business_today(business_id), business_id=business_id,
				require_lots=requires_lots,
			)
		db.flush()
	return {"van_id": van_id, "warehouse_document_id": wh_doc.id, "status": "posted"}


def apply_route_optimize(
	db: Session,
	business_id: int,
	route_id: int,
	plan_date: date,
	start_lat: Optional[float] = None,
	start_lng: Optional[float] = None,
) -> Dict[str, Any]:
	"""بهینه‌سازی و ذخیرهٔ ترتیب فقط برای همان روز (بدون بازنویسی sort_order کاتالوگ)."""
	dist_svc._ensure_plugin(db, business_id)
	# Lock before reading the catalog, not just before storing its result.
	dist_svc.assert_plan_unlocked_for_route(db, business_id, route_id, plan_date)
	result = optimize_route_plan(db, business_id, route_id, plan_date, start_lat, start_lng)
	items = result.get("items") or []
	if not result.get("optimized"):
		return {**result, "persisted": False, "persist_mode": "day_override"}
	route = db.query(DistributionRoute).filter(
		DistributionRoute.id == route_id,
		DistributionRoute.business_id == business_id,
	).first()
	if not route:
		raise ApiError("NOT_FOUND", "Route not found", http_status=404)
	overrides = dict(route.plan_sort_overrides or {})
	day_key = plan_date.isoformat()
	day_map: Dict[str, int] = {}
	for it in items:
		sid = it.get("stop_id")
		new_sort = it.get("optimized_sort")
		if sid is None or new_sort is None:
			continue
		day_map[str(int(sid))] = int(new_sort)
	overrides[day_key] = day_map
	# Do not prune older overrides: a legacy locked plan may still rely on them.
	route.plan_sort_overrides = overrides
	route.updated_at = datetime.utcnow()
	db.commit()
	return {**result, "persisted": True, "persist_mode": "day_override", "day": day_key}


def record_van_sale_issue(
	db: Session,
	business_id: int,
	user_id: int,
	visit: DistributionFieldVisit,
	van_lines: List[Dict[str, Any]],
) -> Optional[int]:
	if not van_lines:
		return None
	van = get_van_for_user(db, business_id, user_id)
	if not van:
		raise ApiError("VALIDATION_ERROR", "No van assigned to this user", http_status=400)
	wh_lines = []
	for ln in van_lines:
		pid = int(ln.get("product_id") or 0)
		qty = float(ln.get("quantity") or 0)
		if pid <= 0 or qty <= 0:
			continue
		avail = _van_available_qty(
			db,
			business_id,
			pid,
			int(van.warehouse_id),
			business_today(business_id),
			sellable=True,
		)
		if float(avail or 0) < qty:
			raise ApiError("INSUFFICIENT_VAN_STOCK", f"Insufficient stock for product {pid}", http_status=400)
		wh_lines.append({"product_id": pid, "quantity": qty})
	if not wh_lines:
		return None
	wh_doc = create_manual_warehouse_document(
		db,
		business_id,
		user_id,
		{
			"doc_type": "issue",
			"document_date": business_today(business_id).isoformat(),
			"warehouse_id_from": int(van.warehouse_id),
			"description": f"فروش ون — ویزیت #{visit.id}",
			"lines": wh_lines,
			"extra_info": {"distribution_visit_id": visit.id},
		},
	)
	post_warehouse_document(db, wh_doc.id)
	return int(wh_doc.id)


def optimize_route_plan(
	db: Session,
	business_id: int,
	route_id: int,
	plan_date: date,
	start_lat: Optional[float] = None,
	start_lng: Optional[float] = None,
) -> Dict[str, Any]:
	dist_svc._ensure_plugin(db, business_id)
	route = db.query(DistributionRoute).filter(DistributionRoute.id == route_id, DistributionRoute.business_id == business_id).first()
	if not route:
		raise ApiError("NOT_FOUND", "Route not found", http_status=404)
	stops = (
		db.query(DistributionRouteStop)
		.filter(DistributionRouteStop.route_id == route_id)
		.all()
	)
	items: List[Dict[str, Any]] = []
	for s in stops:
		if not dist_svc._weekday_matches(plan_date, s.weekday):
			continue
		person = db.query(Person).filter(Person.id == s.person_id, Person.business_id == business_id).first()
		if person is None:
			continue
		lat, lng = person_coords(person) if person else (None, None)
		items.append(
			{
				"stop_id": s.id,
				"person_id": s.person_id,
				"person_name": (person.alias_name or "").strip() if person else str(s.person_id),
				"sort_order": s.sort_order,
				"latitude": lat,
				"longitude": lng,
			}
		)
	if len(items) < 2:
		return {"route_id": route_id, "plan_date": plan_date.isoformat(), "items": items, "optimized": False}
	cur_lat, cur_lng = start_lat, start_lng
	if cur_lat is None or cur_lng is None:
		first_with_coords = next((x for x in items if x["latitude"] is not None), None)
		if first_with_coords:
			cur_lat, cur_lng = first_with_coords["latitude"], first_with_coords["longitude"]
		else:
			items.sort(key=lambda x: (x["sort_order"], x["person_id"]))
			return {"route_id": route_id, "plan_date": plan_date.isoformat(), "items": items, "optimized": False}
	remaining = items[:]
	ordered: List[Dict[str, Any]] = []
	while remaining:
		best_i = 0
		best_d = math.inf
		for i, it in enumerate(remaining):
			lat, lng = it.get("latitude"), it.get("longitude")
			if lat is None or lng is None or cur_lat is None or cur_lng is None:
				d = float(it["sort_order"])
			else:
				d = haversine_meters(cur_lat, cur_lng, lat, lng)
			if d < best_d:
				best_d = d
				best_i = i
		pick = remaining.pop(best_i)
		pick["optimized_sort"] = len(ordered) + 1
		ordered.append(pick)
		if pick.get("latitude") is not None:
			cur_lat, cur_lng = pick["latitude"], pick["longitude"]
	return {"route_id": route_id, "plan_date": plan_date.isoformat(), "items": ordered, "optimized": True}


def _parse_utc_ts(value: Any) -> Optional[datetime]:
	if isinstance(value, datetime):
		return value.replace(tzinfo=None) if value.tzinfo else value
	if not value:
		return None
	raw = str(value).strip().replace("Z", "+00:00")
	try:
		dt = datetime.fromisoformat(raw)
		return dt.replace(tzinfo=None) if dt.tzinfo else dt
	except ValueError:
		return None


def _presence_from_age(updated_at: Optional[datetime]) -> str:
	if updated_at is None:
		return "none"
	age = (datetime.utcnow() - updated_at).total_seconds()
	if age <= 120:
		return "online"
	if age <= 15 * 60:
		return "recent"
	if age <= 24 * 3600:
		return "stale"
	return "offline"


def get_team_map(
	db: Session,
	business_id: int,
	ctx: AuthContext,
	plan_date: Optional[date] = None,
) -> Dict[str, Any]:
	dist_svc._ensure_plugin(db, business_id)
	if not dist_svc._can_see_team_distribution(ctx, business_id):
		raise ApiError("FORBIDDEN", "Team map requires manage or reports_team", http_status=403)
	from app.services.distribution_documents import user_label

	d = plan_date or business_today(business_id)
	start_utc, end_utc = business_day_utc_bounds(business_id, d)
	settings = dist_svc.get_distribution_settings_row(db, business_id)
	share_live = bool(getattr(settings, "share_live_location", False))

	user_ids: set[int] = set()
	assigns = (
		db.query(DistributionRouteAssignment.user_id)
		.filter(
			DistributionRouteAssignment.business_id == business_id,
			DistributionRouteAssignment.valid_from <= d,
			or_(
				DistributionRouteAssignment.valid_to.is_(None),
				DistributionRouteAssignment.valid_to >= d,
			),
		)
		.distinct()
		.all()
	)
	user_ids.update(int(r[0]) for r in assigns if r[0])
	van_users = (
		db.query(DistributionVan.user_id)
		.filter(DistributionVan.business_id == business_id, DistributionVan.is_active.is_(True))
		.all()
	)
	user_ids.update(int(r[0]) for r in van_users if r[0])

	visits = (
		db.query(DistributionFieldVisit)
		.filter(
			DistributionFieldVisit.business_id == business_id,
			DistributionFieldVisit.started_at >= start_utc,
			DistributionFieldVisit.started_at <= end_utc,
		)
		.order_by(DistributionFieldVisit.started_at.desc())
		.all()
	)
	latest_visit: Dict[int, DistributionFieldVisit] = {}
	in_progress: Dict[int, DistributionFieldVisit] = {}
	for v in visits:
		uid = int(v.user_id)
		user_ids.add(uid)
		if uid not in latest_visit:
			latest_visit[uid] = v
		if v.status == "in_progress" and uid not in in_progress:
			in_progress[uid] = v

	live_rows = (
		db.query(DistributionUserLiveLocation)
		.filter(DistributionUserLiveLocation.business_id == business_id)
		.all()
	)
	live_by_user = {int(r.user_id): r for r in live_rows}
	user_ids.update(live_by_user.keys())
	allowed_users = dist_svc.scoped_user_ids_for_ctx(db, business_id, ctx)
	if allowed_users is not None:
		user_ids = {uid for uid in user_ids if uid in allowed_users}

	require_consent = bool(getattr(settings, "require_location_consent", True))
	consent_by_user: Dict[int, bool] = {}
	if user_ids:
		pref_rows = (
			db.query(DistributionUserPreference)
			.filter(
				DistributionUserPreference.business_id == business_id,
				DistributionUserPreference.user_id.in_(user_ids),
			)
			.all()
		)
		consent_by_user = {int(r.user_id): bool(r.location_consent) for r in pref_rows}

	visitors: List[Dict[str, Any]] = []
	customers: List[Dict[str, Any]] = []
	seen_customers: set[int] = set()

	for uid in sorted(user_ids):
		visit = in_progress.get(uid) or latest_visit.get(uid)
		person = None
		safe_person_id = None
		plats: Tuple[Optional[float], Optional[float]] = (None, None)
		if visit:
			# Old visits may reference a person in another business.
			# Do not disclose their customer name, coordinates or ID.
			person = db.query(Person).filter(
				Person.id == visit.person_id,
				Person.business_id == business_id,
			).first()
			if person is not None:
				safe_person_id = int(person.id)
				plats = person_coords(person)
			if safe_person_id is not None and plats[0] is not None and plats[1] is not None and safe_person_id not in seen_customers:
				seen_customers.add(safe_person_id)
				customers.append(
					{
						"person_id": safe_person_id,
						"person_name": (person.alias_name or "").strip() if person else None,
						"latitude": plats[0],
						"longitude": plats[1],
						"user_id": uid,
					}
				)

		live = live_by_user.get(uid)
		lat = lng = None
		loc_source = None
		updated_at = None
		live_ok = share_live and ((not require_consent) or consent_by_user.get(uid, False))
		if live_ok and live is not None:
			lat = float(live.latitude)
			lng = float(live.longitude)
			updated_at = live.recorded_at
			loc_source = "live"
		elif visit:
			extra = visit.extra_info if isinstance(visit.extra_info, dict) else {}
			live_ex = extra.get("live_location") if isinstance(extra.get("live_location"), dict) else {}
			if live_ok and live_ex.get("latitude") is not None and live_ex.get("longitude") is not None:
				lat = float(live_ex["latitude"])
				lng = float(live_ex["longitude"])
				updated_at = _parse_utc_ts(live_ex.get("updated_at"))
				loc_source = "live"
			elif visit.status == "completed" and visit.end_latitude is not None:
				lat = float(visit.end_latitude)
				lng = float(visit.end_longitude) if visit.end_longitude is not None else None
				loc_source = "end"
				updated_at = visit.ended_at or visit.updated_at

		current = in_progress.get(uid)
		started = current.started_at if current else (visit.started_at if visit else None)
		visitors.append(
			{
				"user_id": uid,
				"user_name": user_label(db, uid),
				"latitude": lat,
				"longitude": lng,
				"location_source": loc_source,
				"location_consent": consent_by_user.get(uid, False),
				"live_allowed": live_ok,
				"presence": _presence_from_age(updated_at),
				"live_updated_at": updated_at.isoformat() + "Z" if updated_at else None,
				"visit_id": current.id if current else (visit.id if visit else None),
				"status": current.status if current else (visit.status if visit else None),
				"person_id": safe_person_id,
				"person_name": (person.alias_name or "").strip() if person else None,
				"customer_latitude": plats[0],
				"customer_longitude": plats[1],
				"started_at": started.isoformat() + "Z" if started else None,
			}
		)

	visitors.sort(
		key=lambda x: (
			{"online": 0, "recent": 1, "stale": 2, "offline": 3, "none": 4}.get(str(x["presence"]), 9),
			(x["user_name"] or "").lower(),
		)
	)
	markers = [
		{
			"user_id": v["user_id"],
			"user_name": v["user_name"],
			"visit_id": v["visit_id"],
			"status": v["status"],
			"person_id": v["person_id"],
			"person_name": v["person_name"],
			"visit_latitude": v["latitude"],
			"visit_longitude": v["longitude"],
			"location_source": v["location_source"],
			"location_consent": v.get("location_consent"),
			"live_allowed": v.get("live_allowed"),
			"live_updated_at": v["live_updated_at"],
			"customer_latitude": v["customer_latitude"],
			"customer_longitude": v["customer_longitude"],
			"started_at": v["started_at"],
			"presence": v["presence"],
		}
		for v in visitors
		if v["latitude"] is not None and v["longitude"] is not None
	]
	return {
		"plan_date": d.isoformat(),
		"share_live_location": share_live,
		"require_location_consent": require_consent,
		"visitors": visitors,
		"customers": customers,
		"markers": markers,
		"generated_at": datetime.utcnow().isoformat() + "Z",
	}


def process_offline_sync(
	db: Session,
	business_id: int,
	user_id: int,
	client_batch_id: str,
	actions: List[Dict[str, Any]],
	ctx: AuthContext,
) -> Dict[str, Any]:
	dist_svc._ensure_plugin(db, business_id)
	batch_id = (client_batch_id or "").strip() or str(uuid.uuid4())
	existing = (
		db.query(DistributionOfflineSyncBatch)
		.filter(
			DistributionOfflineSyncBatch.business_id == business_id,
			DistributionOfflineSyncBatch.user_id == user_id,
			DistributionOfflineSyncBatch.client_batch_id == batch_id,
		)
		.first()
	)
	if existing and existing.results:
		return {"client_batch_id": batch_id, "results": existing.results, "idempotent": True}
	results: List[Dict[str, Any]] = []
	for i, act in enumerate(actions):
		op = str(act.get("op") or "").strip()
		client_ref = act.get("client_ref") or f"{i}"
		payload = act.get("payload") if isinstance(act.get("payload"), dict) else {}
		try:
			if op == "start_visit":
				data = dist_svc.start_visit(db, business_id, user_id, payload, ctx=ctx)
				results.append({"client_ref": client_ref, "ok": True, "visit_id": data.get("id")})
			elif op == "complete_visit":
				vid = int(payload.get("visit_id") or 0)
				data = dist_svc.complete_visit(
					db,
					business_id,
					user_id,
					vid,
					payload,
					allow_manage_override=ctx.has_business_permission("distribution", "manage"),
				)
				results.append({"client_ref": client_ref, "ok": True, "visit_id": data.get("id")})
			elif op == "cancel_visit":
				vid = int(payload.get("visit_id") or 0)
				data = dist_svc.cancel_visit(
					db,
					business_id,
					user_id,
					vid,
					payload.get("reason"),
					allow_manage_override=ctx.has_business_permission("distribution", "manage"),
				)
				results.append({"client_ref": client_ref, "ok": True, "visit_id": data.get("id")})
			elif op == "create_return":
				data = dist_svc.create_return_request(db, business_id, user_id, payload, ctx=ctx)
				results.append({"client_ref": client_ref, "ok": True, "return_request_id": data.get("id")})
			elif op == "create_presell_order":
				from app.services import distribution_commercial_service as dist_c

				data = dist_c.create_visit_order(
					db, business_id, user_id, payload, auto_confirm=bool(payload.get("confirm")), ctx=ctx,
				)
				results.append({"client_ref": client_ref, "ok": True, "order_id": data.get("id"), "document_id": data.get("document_id")})
			elif op == "complete_visit_with_presell":
				# سفارش پیش‌فروش + تکمیل ویزیت در یک عمل آفلاین
				from app.services import distribution_commercial_service as dist_c

				order_payload = payload.get("order") if isinstance(payload.get("order"), dict) else {}
				visit_payload = payload.get("visit") if isinstance(payload.get("visit"), dict) else {}
				vid = int(visit_payload.get("visit_id") or payload.get("visit_id") or 0)
				order_data = dist_c.create_visit_order(
					db, business_id, user_id, order_payload, auto_confirm=bool(order_payload.get("confirm", True)), ctx=ctx,
				)
				if order_data.get("document_id") and not visit_payload.get("document_id"):
					visit_payload = dict(visit_payload)
					visit_payload["document_id"] = order_data["document_id"]
				ex = dict(visit_payload.get("extra_info") or {})
				ex["presell_order_id"] = order_data.get("id")
				visit_payload["extra_info"] = ex
				data = dist_svc.complete_visit(
					db,
					business_id,
					user_id,
					vid,
					visit_payload,
					allow_manage_override=ctx.has_business_permission("distribution", "manage"),
				)
				results.append({
					"client_ref": client_ref,
					"ok": True,
					"visit_id": data.get("id"),
					"order_id": order_data.get("id"),
				})
			else:
				results.append({"client_ref": client_ref, "ok": False, "error": f"unknown op {op}"})
		except ApiError as e:
			detail = e.detail if isinstance(e.detail, dict) else {}
			results.append(
				{
					"client_ref": client_ref,
					"ok": False,
					"error": detail.get("message", str(e)),
					"code": detail.get("code"),
				}
			)
		except Exception as e:
			results.append({"client_ref": client_ref, "ok": False, "error": str(e)})
	row = DistributionOfflineSyncBatch(
		business_id=business_id,
		user_id=user_id,
		client_batch_id=batch_id,
		actions=actions,
		results=results,
		status="completed",
	)
	db.add(row)
	db.commit()
	return {"client_batch_id": batch_id, "results": results}
