"""Grant-gated, ticket-scoped read tools for support MCP. Not tenant-bound."""
from __future__ import annotations

from typing import Any, Dict, Tuple

from app.services.ai.ai_mcp_tool_util import mcp_db, mcp_jsonable, mcp_raise, mcp_schema, mcp_uid
from app.services.ai.ticket_business_ai_access import run_granted_read_tool

TICKET_READ_WRAPPERS: Tuple[Tuple[str, str, str], ...] = (
    ("get_ticket_business_info", "get_business_info", "اطلاعات کسب‌وکار متصل به تیکت پس از رضایت کاربر."),
    ("search_ticket_invoices", "search_invoices", "جستجوی فاکتورهای کسب‌وکار تیکت پس از رضایت کاربر."),
    ("get_ticket_invoice_details", "get_invoice_details", "جزئیات فاکتور کسب‌وکار تیکت پس از رضایت کاربر."),
    ("get_ticket_invoices_count", "get_invoices_count", "شمارش فاکتورهای کسب‌وکار تیکت پس از رضایت کاربر."),
    ("search_ticket_persons", "search_persons", "جستجوی اشخاص کسب‌وکار تیکت پس از رضایت کاربر."),
    ("get_ticket_customer_info", "get_customer_info", "اطلاعات شخص کسب‌وکار تیکت پس از رضایت کاربر."),
    ("get_ticket_person_balance", "get_person_balance", "مانده شخص کسب‌وکار تیکت پس از رضایت کاربر."),
    ("get_ticket_financial_summary", "get_financial_summary", "خلاصه مالی کسب‌وکار تیکت پس از رضایت کاربر."),
    ("search_ticket_documents", "search_documents", "جستجوی اسناد کسب‌وکار تیکت پس از رضایت کاربر."),
    ("get_ticket_document_details", "get_document_details", "جزئیات سند کسب‌وکار تیکت پس از رضایت کاربر."),
)

TICKET_READ_WRAPPER_NAMES = tuple(item[0] for item in TICKET_READ_WRAPPERS)
TICKET_WRAPPER_TO_INNER = {outer: inner for outer, inner, _desc in TICKET_READ_WRAPPERS}

GET_ACCESS_SCHEMA = mcp_schema({"ticket_id": {"type": "integer", "minimum": 1}}, ["ticket_id"])
REQUEST_ACCESS_SCHEMA = mcp_schema(
    {
        "ticket_id": {"type": "integer", "minimum": 1},
        "business_id": {
            "type": "integer",
            "minimum": 1,
            "description": "اگر کاربر چند کسب‌وکار دارد الزامی است",
        },
    },
    ["ticket_id"],
)


def _ticket_read_schema(registry, inner_name: str) -> Dict[str, Any]:
    inner = registry.get_function(inner_name)
    base = dict((inner.parameters_schema if inner else None) or {})
    props = dict(base.get("properties") or {})
    props.pop("business_id", None)
    props["ticket_id"] = {
        "type": "integer",
        "minimum": 1,
        "description": "شناسه تیکت پشتیبانی؛ کسب‌وکار از رضایت فعال همان تیکت گرفته می‌شود",
    }
    required = [name for name in (base.get("required") or []) if name != "business_id"]
    if "ticket_id" not in required:
        required = ["ticket_id", *required]
    return mcp_schema(props, required)


def get_ticket_business_access_handler(args, context):
    from app.services.support.ticket_access_service import TicketAccessService
    from app.services.support.ticket_business_grant_service import TicketBusinessGrantService

    db = mcp_db(context)
    ticket = _safe(TicketAccessService(db).get_operator_ticket, int(args["ticket_id"]))
    payload = TicketBusinessGrantService(db).describe(ticket, include_candidates=True)
    return mcp_jsonable(payload)


def request_ticket_business_access_handler(args, context):
    from app.services.support.ticket_business_grant_service import TicketBusinessGrantService

    db = mcp_db(context)
    grant = _safe(
        TicketBusinessGrantService(db).request_access,
        int(args["ticket_id"]),
        mcp_uid(context),
        args.get("business_id"),
    )
    return mcp_jsonable(
        {
            "grant_id": grant.id,
            "ticket_id": grant.ticket_id,
            "business_id": grant.business_id,
            "status": grant.status,
        }
    )


def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as exc:
        mcp_raise(exc)


def _make_read_handler(inner_name: str):
    def handler(args, context):
        db = mcp_db(context)
        ticket_id = int(args["ticket_id"])
        inner_args = {key: value for key, value in dict(args or {}).items() if key != "ticket_id"}
        try:
            result = run_granted_read_tool(
                db,
                ticket_id,
                inner_name,
                inner_args,
                context,
            )
        except Exception as exc:
            mcp_raise(exc)
        return mcp_jsonable(result)

    handler.__name__ = f"{inner_name}_ticket_wrapper"
    return handler


def register_mcp_support_business_functions(registry) -> None:
    from app.services.ai.function_registry import AIFunction, AIRole

    roles = {AIRole.OPERATOR, AIRole.ADMIN}
    registry.register(
        AIFunction(
            name="get_ticket_business_access",
            description="وضعیت رضایت دسترسی AI به کسب‌وکار صاحب تیکت؛ شامل کسب‌وکارهای نامزد بدون داده حسابداری.",
            parameters_schema=GET_ACCESS_SCHEMA,
            handler=get_ticket_business_access_handler,
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="request_ticket_business_access",
            description="درخواست رضایت صاحب تیکت برای خواندن داده کسب‌وکار توسط هوش مصنوعی پشتیبانی.",
            parameters_schema=REQUEST_ACCESS_SCHEMA,
            handler=request_ticket_business_access_handler,
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            requires_approval=True,
            risk_level="medium",
            is_readonly=False,
        )
    )
    registry.register(
        AIFunction(
            name="get_ticket_business_info",
            description="اطلاعات کسب‌وکار متصل به تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "get_business_info"),
            handler=_make_read_handler("get_business_info"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="search_ticket_invoices",
            description="جستجوی فاکتورهای کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "search_invoices"),
            handler=_make_read_handler("search_invoices"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="get_ticket_invoice_details",
            description="جزئیات فاکتور کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "get_invoice_details"),
            handler=_make_read_handler("get_invoice_details"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="get_ticket_invoices_count",
            description="شمارش فاکتورهای کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "get_invoices_count"),
            handler=_make_read_handler("get_invoices_count"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="search_ticket_persons",
            description="جستجوی اشخاص کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "search_persons"),
            handler=_make_read_handler("search_persons"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="get_ticket_customer_info",
            description="اطلاعات شخص کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "get_customer_info"),
            handler=_make_read_handler("get_customer_info"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="get_ticket_person_balance",
            description="مانده شخص کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "get_person_balance"),
            handler=_make_read_handler("get_person_balance"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="get_ticket_financial_summary",
            description="خلاصه مالی کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "get_financial_summary"),
            handler=_make_read_handler("get_financial_summary"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="search_ticket_documents",
            description="جستجوی اسناد کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "search_documents"),
            handler=_make_read_handler("search_documents"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
    registry.register(
        AIFunction(
            name="get_ticket_document_details",
            description="جزئیات سند کسب‌وکار تیکت پس از رضایت کاربر.",
            parameters_schema=_ticket_read_schema(registry, "get_document_details"),
            handler=_make_read_handler("get_document_details"),
            allowed_roles=roles,
            required_permissions=["support_operator"],
            business_context_required=False,
            category="support",
            is_readonly=True,
        )
    )
