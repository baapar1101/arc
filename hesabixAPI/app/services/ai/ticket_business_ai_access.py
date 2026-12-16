"""اجرای ابزارهای فقط-خواندن حسابداری با هویت صاحب تیکت و grant فعال."""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from adapters.db.models.support.ticket import Ticket
from adapters.db.models.support.ticket_business_grant import TicketBusinessGrant
from adapters.db.models.user import User
from app.core.auth_dependency import AuthContext
from app.core.i18n import DEFAULT_LOCALE
from app.core.responses import ApiError
from app.services.ai.ai_channel_policy import CHANNEL_TICKET_READ_TOOLS, filter_tools_by_allowlist
from app.services.ai.ai_write_guard import is_write_function
from app.services.support.ticket_business_grant_service import TicketBusinessGrantService

logger = logging.getLogger(__name__)

GRANT_PROMPT_ACTIVE = (
    "\n\nدسترسی فقط-خواندن به کسب‌وکار مشتری برای این تیکت فعال است. "
    "برای موجودی، فاکتور، سند یا مانده از function calling استفاده کن و داده را حدس نزن."
)
GRANT_PROMPT_MISSING = (
    "\n\nدسترسی به داده حسابداری این تیکت وجود ندارد. "
    "مبالغ، فاکتور، سند یا موجودی را حدس نزن. "
    "اگر داده کسب‌وکار لازم است بگو اپراتور باید دسترسی کسب‌وکار را درخواست کند."
)


def build_owner_auth_context(
    db: Session,
    ticket: Ticket,
    grant: TicketBusinessGrant,
    operator_ctx: Any,
) -> AuthContext:
    user = getattr(ticket, "user", None)
    if user is None:
        user = db.get(User, int(ticket.user_id))
    if user is None:
        raise ApiError("TICKET_NOT_FOUND", "TICKET_NOT_FOUND", http_status=404)
    language = getattr(operator_ctx, "language", None) or DEFAULT_LOCALE
    try:
        calendar_type = operator_ctx.get_calendar_type()
    except Exception:
        calendar_type = "jalali"
    timezone = getattr(operator_ctx, "timezone", None)
    api_key_id = int(getattr(operator_ctx, "api_key_id", 0) or 0)
    return AuthContext(
        user=user,
        api_key_id=api_key_id,
        language=language,
        calendar_type=calendar_type,
        timezone=timezone,
        business_id=int(grant.business_id),
        db=db,
    )


def operator_id_from_context(operator_context: Any) -> Optional[int]:
    if operator_context is None:
        return None
    if isinstance(operator_context, dict):
        ctx = operator_context.get("user_context")
    else:
        ctx = operator_context
    if ctx is None:
        return None
    getter = getattr(ctx, "get_user_id", None)
    if callable(getter):
        try:
            return int(getter())
        except Exception:
            return None
    user = getattr(ctx, "user", None)
    if user is not None and getattr(user, "id", None) is not None:
        return int(user.id)
    return None


def allowed_grant_scopes(grant: TicketBusinessGrant) -> set[str]:
    allowed = set(CHANNEL_TICKET_READ_TOOLS)
    scopes = grant.scopes if isinstance(grant.scopes, list) and grant.scopes else list(allowed)
    return {str(name) for name in scopes if str(name) in allowed}


def run_granted_read_tool(
    db: Session,
    ticket_id: int,
    tool_name: str,
    args: Dict[str, Any],
    operator_context: Any,
) -> Any:
    from app.services.ai.function_registry import registry

    if tool_name not in CHANNEL_TICKET_READ_TOOLS or is_write_function(tool_name, registry):
        raise ApiError("BUSINESS_ACCESS_DENIED", "BUSINESS_ACCESS_DENIED", http_status=403)
    service = TicketBusinessGrantService(db)
    grant = service.require_active_grant(int(ticket_id))
    if tool_name not in allowed_grant_scopes(grant):
        raise ApiError("BUSINESS_ACCESS_DENIED", "BUSINESS_ACCESS_DENIED", http_status=403)
    ticket = service.access.get_operator_ticket(int(ticket_id))
    operator_ctx = operator_context.get("user_context") if isinstance(operator_context, dict) else operator_context
    owner_ctx = build_owner_auth_context(db, ticket, grant, operator_ctx)
    inner_args = dict(args or {})
    inner_args.pop("ticket_id", None)
    inner_args.pop("business_id", None)
    inner_args["business_id"] = int(grant.business_id)
    call_context = {
        "db": db,
        "user_context": owner_ctx,
        "business_id": int(grant.business_id),
        "session_business_id": int(grant.business_id),
        "support_grant_id": grant.id,
        "support_operator_id": operator_id_from_context(operator_context),
        "calendar_type": owner_ctx.get_calendar_type(),
    }
    logger.info(
        "support grant tool ticket=%s grant=%s operator=%s tool=%s business=%s",
        ticket_id,
        grant.id,
        call_context["support_operator_id"],
        tool_name,
        grant.business_id,
    )
    return registry.call_function(tool_name, inner_args, call_context)


def resolve_ticket_suggest_business_tools(
    db: Session,
    ticket: Ticket,
    operator_ctx: Any,
    *,
    use_business_info: bool,
    ai_service: Any,
) -> Tuple[List[Dict[str, Any]], Optional[AuthContext], Optional[int], str]:
    if not use_business_info:
        return [], None, None, GRANT_PROMPT_MISSING
    grant = TicketBusinessGrantService(db).get_active_grant(ticket.id)
    if grant is None:
        return [], None, None, GRANT_PROMPT_MISSING
    owner_ctx = build_owner_auth_context(db, ticket, grant, operator_ctx)
    catalog = ai_service.get_available_functions(
        session_business_id=int(grant.business_id),
        user_query=ticket.title or ticket.description or "",
        execution_mode="analyzer",
        channel="ticket",
        tool_user_context=owner_ctx,
    )
    tools = filter_tools_by_allowlist(catalog, allowed_grant_scopes(grant))
    return tools, owner_ctx, int(grant.business_id), GRANT_PROMPT_ACTIVE
