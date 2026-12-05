"""
اجرای queryهای کسب‌وکار برای AI — reuse از service layer و workflow query helpers.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.auth_dependency import AuthContext
from app.services.ai.ai_constants import AI_LIST_TAKE_DEFAULT, AI_LIST_TAKE_MAX
from app.services.ai.ai_mcp_tool_util import mcp_fmt

logger = logging.getLogger(__name__)

# موجودیت‌های پشتیبانی‌شده در query_business_data (فاز ۱؛ فاز ۲ در انتهای فایل merge می‌شود)
_SUPPORTED_ENTITIES_PHASE1 = frozenset({
    "warehouse_document",
    "warehouse",
    "check",
    "transfer",
    "expense_income",
    "document",
    "invoice",
    "bank_account",
    "cash_register",
    "fiscal_year",
    "person_transaction",
    "person",
    "product",
})
SUPPORTED_ENTITIES = _SUPPORTED_ENTITIES_PHASE1

SUPPORTED_ACTIONS = frozenset({"search", "list", "get", "count"})

ENTITY_READ_PERMISSIONS: Dict[str, List[str]] = {
    "warehouse_document": ["warehouses.view", "inventory.read"],
    "warehouse": ["warehouses.view", "inventory.read"],
    "check": ["checks.view"],
    "transfer": ["transfers.view", "accounting_documents.view"],
    "expense_income": ["expenses_income.view", "accounting_documents.view"],
    "document": ["accounting_documents.view"],
    "invoice": ["invoices.read"],
    "bank_account": ["bank_accounts.view"],
    "cash_register": ["cash_registers.view"],
    "fiscal_year": ["fiscal_years.view"],
    "person_transaction": ["persons.read", "reports.read"],
    "person": ["persons.read"],
    "product": ["inventory.read"],
}


def _to_int(v: Any, default: Optional[int] = None) -> Optional[int]:
    if v is None or v == "":
        return default
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _clamp_pagination(
    filters: Dict[str, Any],
    *,
    default_take: int = AI_LIST_TAKE_DEFAULT,
    max_take: int = AI_LIST_TAKE_MAX,
) -> Dict[str, Any]:
    take = max(1, min(_to_int(filters.get("take"), default_take) or default_take, max_take))
    skip = max(0, _to_int(filters.get("skip"), 0) or 0)
    out = dict(filters)
    out["take"] = take
    out["skip"] = skip
    return out


def _build_list_query(filters: Dict[str, Any], *, entity: Optional[str] = None) -> Dict[str, Any]:
    """نگاشت filters عمومی به query dict سرویس‌ها (شامل filters[] پیشرفته)."""
    from app.services.ai.ai_query_filter_service import merge_into_query_dict

    merged = merge_into_query_dict(filters or {}, entity=entity, calendar_type="jalali")
    q = _clamp_pagination(merged)
    for key in (
        "search",
        "search_fields",
        "filters",
        "sort",
        "from_date",
        "to_date",
        "document_type",
        "doc_type",
        "status",
        "fiscal_year_id",
        "person_id",
        "warehouse_id",
        "currency_id",
        "is_proforma",
        "sort_by",
        "sort_desc",
        "account_type",
        "type",
    ):
        if merged.get(key) is not None:
            q[key] = merged[key]
    return q


def query_business_data(
    db: Session,
    business_id: int,
    user_context: AuthContext,
    *,
    entity: str,
    action: str = "search",
    filters: Optional[Dict[str, Any]] = None,
    record_id: Optional[int] = None,
) -> Any:
    """
    ابزار جنریک: entity + action + filters.

    action:
      - search/list: لیست با صفحه‌بندی
      - get: یک رکورد (record_id یا filters.id)
      - count: تعداد (فقط pagination.total)
    """
    entity_key = (entity or "").strip().lower()
    action_key = (action or "search").strip().lower()
    if entity_key not in SUPPORTED_ENTITIES:
        dedicated = {
            "person": "search_persons",
            "people": "search_persons",
            "customer": "search_persons",
            "product": "search_products",
            "item": "search_products",
        }
        hint = ""
        if entity_key in dedicated:
            hint = mcp_fmt("AI_VF_USE_DEDICATED_TOOL", tool=dedicated[entity_key])
        raise ValueError(
            mcp_fmt(
                "AI_VF_INVALID_ENTITY",
                entity_key=entity_key,
                allowed=", ".join(sorted(SUPPORTED_ENTITIES)),
                hint=hint,
            )
        )
    if action_key not in SUPPORTED_ACTIONS:
        raise ValueError(
            mcp_fmt(
                "AI_VF_INVALID_ACTION",
                action_key=action_key,
                allowed=", ".join(sorted(SUPPORTED_ACTIONS)),
            )
        )

    perms = ENTITY_READ_PERMISSIONS.get(entity_key, [])
    if perms:
        from app.services.ai.ai_permission_map import has_any_ai_tool_permission

        if not has_any_ai_tool_permission(
            user_context, perms, business_id=business_id
        ):
            raise PermissionError(mcp_fmt("AI_VF_NO_ENTITY_ACCESS", entity_key=entity_key))

    flt = dict(filters or {})
    try:
        from app.services.ai.ai_query_filter_service import merge_into_query_dict

        cal: str = "jalali"
        if user_context is not None and hasattr(user_context, "get_calendar_type"):
            cal = user_context.get_calendar_type()
        flt = merge_into_query_dict(flt, entity=entity_key, calendar_type=cal)  # type: ignore[arg-type]
    except ValueError as exc:
        raise ValueError(str(exc)) from exc

    rid = record_id if record_id is not None else _to_int(flt.get("id") or flt.get("record_id"))

    if action_key == "get":
        return _entity_get(db, business_id, entity_key, rid, flt, user_context)

    data = _entity_search(db, business_id, entity_key, flt, user_context)
    if action_key == "count":
        total = 0
        if isinstance(data, dict):
            pag = data.get("pagination") or {}
            total = pag.get("total", data.get("total", 0))
        return {"total": total, "entity": entity_key, "filters_applied": flt}
    return data


def _entity_search(
    db: Session,
    business_id: int,
    entity: str,
    filters: Dict[str, Any],
    user_context: Optional[AuthContext] = None,
) -> Any:
    if entity in _PHASE4_ENTITIES:
        return _phase4_entity_search(db, business_id, entity, filters, user_context)
    if entity in _PHASE3_ENTITIES:
        return _phase3_entity_search(db, business_id, entity, filters, user_context)
    if entity in _PHASE2_ENTITIES:
        return _phase2_entity_search(db, business_id, entity, filters, user_context)
    if entity == "warehouse_document":
        from app.services.workflow.actions.hesabix_query_actions import (
            _search_warehouse_documents_internal,
        )

        body = _build_list_query(filters, entity=entity)
        return _search_warehouse_documents_internal(db, business_id, body)

    if entity == "warehouse":
        from app.services.warehouse_service import list_warehouses

        return list_warehouses(db, business_id)

    if entity == "check":
        from app.services.check_service import list_checks

        q = _build_list_query(filters, entity=entity)
        if q.get("search") and not q.get("search_fields"):
            q["search_fields"] = [
                "check_number",
                "sayad_code",
                "bank_name",
                "branch_name",
                "person_name",
            ]
        return list_checks(db, business_id, q)

    if entity == "transfer":
        from app.services.transfer_service import list_transfers

        q = _build_list_query(filters, entity=entity)
        if q.get("search") and not q.get("search_fields"):
            q["search_fields"] = ["code", "description", "created_by_name"]
        return list_transfers(db, business_id, q)

    if entity == "expense_income":
        from app.services.expense_income_service import list_expense_income

        q = _build_list_query(filters, entity=entity)
        if q.get("search") and not q.get("search_fields"):
            q["search_fields"] = ["code", "description", "created_by_name"]
        return list_expense_income(db, business_id, q)

    if entity == "document":
        from app.services.document_service import list_documents

        q = _build_list_query(filters, entity=entity)
        return list_documents(db, business_id, q)

    if entity == "invoice":
        from app.services.workflow.actions.hesabix_query_actions import (
            _list_invoices_workflow,
        )

        return _list_invoices_workflow(db, business_id, _build_list_query(filters, entity=entity))

    if entity == "bank_account":
        from app.services.bank_account_service import list_bank_accounts

        q = _build_list_query(filters, entity=entity)
        if q.get("search") and not q.get("search_fields"):
            q["search_fields"] = ["code", "name", "branch", "account_number", "owner_name"]
        return list_bank_accounts(db, business_id, q)

    if entity == "cash_register":
        from app.services.cash_register_service import list_cash_registers

        q = _build_list_query(filters, entity=entity)
        if q.get("search") and not q.get("search_fields"):
            q["search_fields"] = ["code", "name"]
        return list_cash_registers(db, business_id, q)

    if entity == "fiscal_year":
        return list_fiscal_years_data(db, business_id)

    if entity == "person_transaction":
        from app.services.person_service import get_people_transactions_report

        q = _clamp_pagination(filters, default_take=50)
        person_ids = None
        pid = _to_int(filters.get("person_id"))
        if pid is not None:
            person_ids = [pid]
        return get_people_transactions_report(
            db,
            business_id,
            fiscal_year_id=_to_int(filters.get("fiscal_year_id")),
            currency_id=_to_int(filters.get("currency_id")),
            date_from=filters.get("from_date") or filters.get("date_from"),
            date_to=filters.get("to_date") or filters.get("date_to"),
            person_ids=person_ids,
            document_type=filters.get("document_type") or filters.get("type"),
            search=filters.get("search"),
            skip=q["skip"],
            take=q["take"],
            detail_level=filters.get("detail_level") or "comprehensive",
        )

    if entity == "person":
        from app.services.person_service import get_persons_by_business

        q = _build_list_query(filters, entity=entity)
        return get_persons_by_business(
            db,
            business_id,
            q,
            fiscal_year_id=_to_int(filters.get("fiscal_year_id")),
        )

    if entity == "product":
        from app.services.product_service import list_products

        q = _build_list_query(filters, entity=entity)
        if q.get("search") and not q.get("search_fields"):
            q["search_fields"] = ["code", "name", "barcode"]
        return list_products(db, business_id, q)

    raise ValueError(mcp_fmt("AI_VF_ENTITY_NOT_IMPLEMENTED", entity=entity))


def _entity_get(
    db: Session,
    business_id: int,
    entity: str,
    record_id: Optional[int],
    filters: Dict[str, Any],
    user_context: Optional[AuthContext] = None,
) -> Any:
    if entity in _PHASE4_ENTITIES:
        return _phase4_entity_get(db, business_id, entity, record_id, filters, user_context)
    if entity in _PHASE3_ENTITIES:
        return _phase3_entity_get(db, business_id, entity, record_id, filters, user_context)
    if entity in _PHASE2_ENTITIES:
        return _phase2_entity_get(db, business_id, entity, record_id, filters, user_context)

    rid = record_id or _to_int(filters.get("warehouse_document_id") or filters.get("check_id"))
    if rid is None:
        rid = _to_int(
            filters.get("transfer_id")
            or filters.get("document_id")
            or filters.get("warehouse_id")
        )

    if entity == "warehouse_document":
        from adapters.db.models.warehouse_document import WarehouseDocument
        from app.services.warehouse_service import warehouse_document_to_dict

        doc_id = rid or _to_int(filters.get("id"))
        if doc_id is None:
            raise ValueError("AI_VE_3179722c3190")
        wh = (
            db.query(WarehouseDocument)
            .filter(
                WarehouseDocument.id == doc_id,
                WarehouseDocument.business_id == business_id,
            )
            .first()
        )
        if not wh:
            raise ValueError(mcp_fmt("AI_VF_58de5ad449de", doc_id=doc_id))
        return warehouse_document_to_dict(db, wh)

    if entity == "warehouse":
        from app.services.warehouse_service import get_warehouse

        wid = rid or _to_int(filters.get("id"))
        if wid is None:
            raise ValueError("AI_VE_7d53276e81a1")
        data = get_warehouse(db, business_id, wid)
        if not data:
            raise ValueError(mcp_fmt("AI_VF_a09286afb39f", wid=wid))
        return data

    if entity == "check":
        from app.services.check_service import get_check_by_id
        from adapters.db.models.check import Check

        cid = rid or _to_int(filters.get("id"))
        if cid is None:
            raise ValueError("AI_VE_7ed76ae60b7f")
        chk = db.query(Check).filter(Check.id == cid, Check.business_id == business_id).first()
        if not chk:
            raise ValueError(mcp_fmt("AI_VF_06b4f61f69f0", cid=cid))
        return get_check_by_id(db, cid)

    if entity == "transfer":
        from app.services.transfer_service import get_transfer
        from adapters.db.models.document import Document

        tid = rid or _to_int(filters.get("id"))
        if tid is None:
            raise ValueError("AI_VE_28ca01ce18fd")
        doc = db.query(Document).filter(
            Document.id == tid, Document.business_id == business_id
        ).first()
        if not doc:
            raise ValueError(mcp_fmt("AI_VF_ac329a3edcb6", tid=tid))
        data = get_transfer(db, tid)
        if not data:
            raise ValueError(mcp_fmt("AI_VF_ac329a3edcb6", tid=tid))
        return data

    if entity == "document":
        from app.services.document_service import get_document
        from adapters.db.models.document import Document

        did = rid or _to_int(filters.get("id"))
        if did is None:
            raise ValueError("AI_VE_e74e51f664f1")
        doc = db.query(Document).filter(
            Document.id == did, Document.business_id == business_id
        ).first()
        if not doc:
            raise ValueError(mcp_fmt("AI_VF_5683abbbe2dc", did=did))
        data = get_document(db, did)
        if not data:
            raise ValueError(mcp_fmt("AI_VF_5683abbbe2dc", did=did))
        return data

    if entity == "invoice":
        from app.services.invoice_service import invoice_document_to_dict
        from adapters.db.models.document import Document
        from app.services.invoice_service import SUPPORTED_INVOICE_TYPES

        iid = rid or _to_int(filters.get("invoice_id") or filters.get("id"))
        if iid is None:
            raise ValueError("AI_VE_8574b1aad19c")
        document = (
            db.query(Document)
            .filter(Document.id == iid, Document.business_id == business_id)
            .first()
        )
        if not document or document.document_type not in SUPPORTED_INVOICE_TYPES:
            raise ValueError(mcp_fmt("AI_VF_068dbd84aca4", iid=iid))
        return invoice_document_to_dict(db, document)

    if entity == "person":
        from app.services.person_service import get_person_by_id

        pid = rid or _to_int(filters.get("person_id") or filters.get("id"))
        if pid is None:
            raise ValueError("AI_VE_f86c8d63088b")
        data = get_person_by_id(db, pid, business_id)
        if not data:
            raise ValueError(mcp_fmt("AI_VF_2236c0f91e42", pid=pid))
        return data

    if entity == "product":
        from app.services.product_service import get_product

        pid = rid or _to_int(filters.get("product_id") or filters.get("id"))
        if pid is None:
            raise ValueError("AI_VE_c99adacf1430")
        data = get_product(db, pid, business_id)
        if not data:
            raise ValueError(mcp_fmt("AI_VF_15ba27268c62", pid=pid))
        return data

    if entity == "fiscal_year":
        return get_current_fiscal_year_data(db, business_id)

    raise ValueError(mcp_fmt("AI_VF_38e6909cf8bd", entity=entity))


def list_fiscal_years_data(db: Session, business_id: int) -> Dict[str, Any]:
    from adapters.db.repositories.fiscal_year_repo import FiscalYearRepository

    repo = FiscalYearRepository(db)
    items = repo.list_by_business(business_id)
    data = [
        {
            "id": fy.id,
            "title": fy.title,
            "start_date": fy.start_date.isoformat() if fy.start_date else None,
            "end_date": fy.end_date.isoformat() if fy.end_date else None,
            "is_current": bool(fy.is_last),
        }
        for fy in items
    ]
    current = next((x for x in data if x.get("is_current")), None)
    return {"items": data, "current": current, "total": len(data)}


def get_current_fiscal_year_data(db: Session, business_id: int) -> Dict[str, Any]:
    from adapters.db.repositories.fiscal_year_repo import FiscalYearRepository

    repo = FiscalYearRepository(db)
    fy = repo.get_current_for_business(business_id)
    if not fy:
        return {"current": None, "message": "سال مالی جاری تعریف نشده"}
    return {
        "current": {
            "id": fy.id,
            "title": fy.title,
            "start_date": fy.start_date.isoformat() if fy.start_date else None,
            "end_date": fy.end_date.isoformat() if fy.end_date else None,
            "is_current": True,
        }
    }


def get_business_dashboard_summary(
    db: Session,
    business_id: int,
    user_context: AuthContext,
) -> Dict[str, Any]:
    from app.services.business_dashboard_service import get_business_dashboard_data

    return get_business_dashboard_data(db, business_id, user_context)


def get_warehouse_stock_summary(
    db: Session,
    business_id: int,
    filters: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    from app.services.warehouse_service import get_warehouse_stock_report

    flt = filters or {}
    query = {
        "product_ids": flt.get("product_ids") or [],
        "warehouse_ids": flt.get("warehouse_ids") or [],
        "as_of_date": flt.get("as_of_date"),
        "include_zero": bool(flt.get("include_zero", False)),
    }
    if flt.get("product_id"):
        query["product_ids"] = [int(flt["product_id"])]
    if flt.get("warehouse_id"):
        query["warehouse_ids"] = [int(flt["warehouse_id"])]
    return get_warehouse_stock_report(db, business_id, query)


# --- ادغام فاز ۲ (import در انتها برای جلوگیری از circular import) ---
from app.services.ai.ai_query_phase2_service import (  # noqa: E402
    PHASE2_ENTITIES as _PHASE2_ENTITIES,
    PHASE2_ENTITY_PERMISSIONS,
    phase2_entity_get as _phase2_entity_get,
    phase2_entity_search as _phase2_entity_search,
)

from app.services.ai.ai_query_phase3_service import (  # noqa: E402
    PHASE3_ENTITIES as _PHASE3_ENTITIES,
    PHASE3_ENTITY_PERMISSIONS,
    phase3_entity_get as _phase3_entity_get,
    phase3_entity_search as _phase3_entity_search,
)

from app.services.ai.ai_query_phase4_service import (  # noqa: E402
    PHASE4_ENTITIES as _PHASE4_ENTITIES,
    PHASE4_ENTITY_PERMISSIONS,
    phase4_entity_get as _phase4_entity_get,
    phase4_entity_search as _phase4_entity_search,
)

SUPPORTED_ENTITIES = (
    _SUPPORTED_ENTITIES_PHASE1 | _PHASE2_ENTITIES | _PHASE3_ENTITIES | _PHASE4_ENTITIES
)
ENTITY_READ_PERMISSIONS = {
    **ENTITY_READ_PERMISSIONS,
    **PHASE2_ENTITY_PERMISSIONS,
    **PHASE3_ENTITY_PERMISSIONS,
    **PHASE4_ENTITY_PERMISSIONS,
}
