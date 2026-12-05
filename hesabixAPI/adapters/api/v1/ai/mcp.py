from __future__ import annotations

import json
import logging
import time
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from adapters.db.models.api_key import ApiKey
from adapters.db.models.user import User
from adapters.db.repositories.api_key_repo import ApiKeyRepository
from adapters.db.session import get_db
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.responses import ApiError, success_response
from app.core.security import generate_api_key, hash_api_key
from app.services.ai.ai_mcp_connections import (
    connection_catalog_payload,
    list_managed_connections,
    revoke_all_connections,
    revoke_connection,
    update_connection_permissions,
)
from app.services.ai.ai_mcp_service import handle_mcp_request
from adapters.api.v1.ai.mcp_oauth import _base_url, _has_explicit_business_access, _resource
from adapters.api.v1.ai.mcp_support import authenticate_support_mcp_bearer
from app.services.ai.ai_mcp_support_connections import SUPPORT_MCP_BEARER_PREFIX

router = APIRouter(prefix="/ai/mcp", tags=["هوش مصنوعی-MCP"])
logger = logging.getLogger(__name__)
MCP_BEARER_PREFIX = "mcp_live_"
MCP_READ_SCOPE = "ai:tools:read"
MCP_WRITE_SCOPE = "ai:tools:write"


def _scopes(row: ApiKey) -> set[str]:
    try:
        value = json.loads(row.scopes or "[]")
        return {str(scope) for scope in value} if isinstance(value, list) else set()
    except (TypeError, ValueError):
        return set()


def _require_business_access(ctx: AuthContext, business_id: int) -> None:
    if not ctx.db or not _has_explicit_business_access(ctx.db, ctx.get_user_id(), business_id):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)


@router.post(
    "/connections",
    summary="ایجاد دسترسی MCP برای یک کسب‌وکار",
    description="صدور توکن یک‌بارمصرف است و در MCP ثبت نشده. فهرست: `list_mcp_connections`.",
)
def create_mcp_connection(
    request: Request,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
    """Mint a one-time, tenant-bound MCP bearer credential. Write scope is explicit opt-in."""
    try:
        business_id = int(body.get("business_id"))
    except (TypeError, ValueError):
        raise ApiError("BUSINESS_ID_REQUIRED", "BUSINESS_ID_REQUIRED", http_status=400)
    _require_business_access(ctx, business_id)
    from app.core.ai_mcp_plugin_dependency import require_ai_mcp_plugin_active

    require_ai_mcp_plugin_active(db, business_id, locale=ctx.language)
    enable_writes = body.get("enable_writes") is True
    if enable_writes and not ctx.is_business_owner(business_id):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)

    from app.core.i18n import get_translator

    name = str(
        body.get("name")
        or get_translator(ctx.language).t("MCP_CONNECTION_DEFAULT_NAME", default="MCP connection")
    ).strip()[:100]
    scopes = [MCP_READ_SCOPE] + ([MCP_WRITE_SCOPE] if enable_writes else [])
    active_connections = (
        db.query(ApiKey)
        .filter(
            ApiKey.key_type == "mcp",
            ApiKey.business_id == business_id,
            ApiKey.revoked_at.is_(None),
            ApiKey.expires_at > datetime.utcnow(),
        )
        .count()
    )
    if active_connections >= 20:
        raise ApiError("MCP_CONNECTION_LIMIT", "MCP_CONNECTION_LIMIT", http_status=409)
    secret, key_hash = generate_api_key(prefix=MCP_BEARER_PREFIX)
    row = ApiKey(
        user_id=ctx.get_user_id(),
        key_hash=key_hash,
        key_type="mcp",
        business_id=business_id,
        name=name or "اتصال MCP",
        scopes=json.dumps(scopes),
        expires_at=datetime.utcnow() + timedelta(days=90),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info(
        "MCP connection created connection_id=%s user_id=%s business_id=%s scopes=%s",
        row.id, row.user_id, row.business_id, ",".join(scopes),
    )
    return {
        "id": row.id,
        "name": row.name,
        "business_id": row.business_id,
        "scopes": scopes,
        "token": secret,
        "token_once": True,
        "expires_at": row.expires_at.isoformat() + "Z",
        "server_url": _base_url(request) + request.url_for("mcp_jsonrpc_endpoint").path,
        "authorization": "Bearer",
    }


@router.get("/connections", summary="فهرست اتصال‌های MCP", description="ابزار MCP: `list_mcp_connections`. توکن خام برنمی‌گردد.")
def list_mcp_connections(
    request: Request,
    business_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
    _require_business_access(ctx, business_id)
    from app.core.ai_mcp_plugin_dependency import get_ai_mcp_plugin_access, public_ai_mcp_plugin_access

    return success_response(
        {
            "items": list_managed_connections(db, ctx, business_id),
            "plugin": public_ai_mcp_plugin_access(get_ai_mcp_plugin_access(db, business_id, locale=ctx.language)),
            "server_url": _base_url(request) + request.url_for("mcp_jsonrpc_endpoint").path,
            "viewer_is_owner": ctx.is_business_owner(business_id),
        },
        request,
    )


@router.post(
    "/connections/revoke-all",
    summary="لغو همه اتصال‌های MCP یک کسب‌وکار",
    description="ابزار MCP: `revoke_all_mcp_connections` (نیازمند تأیید).",
)
def revoke_all_mcp_connections(
    request: Request,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        business_id = int(body.get("business_id"))
    except (TypeError, ValueError):
        raise ApiError("BUSINESS_ID_REQUIRED", "BUSINESS_ID_REQUIRED", http_status=400)
    _require_business_access(ctx, business_id)
    return success_response(revoke_all_connections(db, ctx, business_id), request)


@router.get(
    "/connections/{connection_id}/catalog",
    summary="کاتالوگ ابزار قابل اعطای یک اتصال MCP",
    description="ابزار MCP: `get_mcp_connection_catalog`.",
)
def get_mcp_connection_catalog(
    connection_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
    return success_response(connection_catalog_payload(db, ctx, connection_id), request)


@router.patch(
    "/connections/{connection_id}",
    summary="تغییر دسترسی اتصال MCP",
    description="ابزار MCP: `update_mcp_connection` (نیازمند تأیید). توکن جدید صادر نمی‌شود.",
)
def patch_mcp_connection(
    connection_id: int,
    request: Request,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
    return success_response(
        update_connection_permissions(
            db,
            ctx,
            connection_id,
            tool_permissions_raw=body.get("tool_permissions"),
            enable_writes_raw=body.get("enable_writes"),
            unrestricted_tools_raw=body.get("unrestricted_tools"),
        ),
        request,
    )


@router.delete(
    "/connections/{connection_id}",
    summary="لغو اتصال MCP",
    description="ابزار MCP: `revoke_mcp_connection` (نیازمند تأیید).",
)
def revoke_mcp_connection(
    connection_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
    return success_response(revoke_connection(db, ctx, connection_id), request)


def get_mcp_context(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    """Authenticate a dedicated MCP bearer.

    Business credentials are tenant-bound. Support-operator OAuth grants issued
    against this same URL (ChatGPT custom connector) are not.
    """
    diagnostic_id = getattr(request.state, "diagnostic_request_id", None)
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    resource_metadata = _base_url(request) + "/.well-known/oauth-protected-resource" + request.url.path
    if scheme.lower() == "bearer" and token.startswith(SUPPORT_MCP_BEARER_PREFIX):
        return authenticate_support_mcp_bearer(request, db, _resource(request))
    if scheme.lower() != "bearer" or not token.startswith(MCP_BEARER_PREFIX):
        logger.warning("mcp_auth_rejected diagnostic_id=%s reason=missing_or_invalid_scheme", diagnostic_id)
        raise HTTPException(
            status_code=401,
            detail="A Hesabix MCP bearer credential is required.",
            headers={"WWW-Authenticate": f'Bearer resource_metadata="{resource_metadata}", scope="{MCP_READ_SCOPE}"'},
        )
    row = ApiKeyRepository(db).get_by_hash(hash_api_key(token))
    if (
        not row
        or row.key_type != "mcp"
        or row.revoked_at is not None
        or (row.expires_at and row.expires_at <= datetime.utcnow())
        or not row.business_id
    ):
        logger.warning("mcp_auth_rejected diagnostic_id=%s reason=invalid_expired_or_unbound_credential", diagnostic_id)
        raise HTTPException(
            status_code=401,
            detail="The Hesabix MCP bearer credential is invalid or expired.",
            headers={"WWW-Authenticate": f'Bearer error="invalid_token", resource_metadata="{resource_metadata}"'},
        )
    scopes = _scopes(row)
    if row.mcp_resource and row.mcp_resource != _resource(request):
        logger.warning("mcp_auth_rejected diagnostic_id=%s connection_id=%s reason=wrong_resource", diagnostic_id, row.id)
        raise HTTPException(
            status_code=401,
            detail="The bearer credential was issued for another MCP resource.",
            headers={"WWW-Authenticate": f'Bearer error="invalid_token", error_description="wrong audience", resource_metadata="{resource_metadata}"'},
        )
    if MCP_READ_SCOPE not in scopes:
        logger.warning("mcp_auth_rejected diagnostic_id=%s connection_id=%s reason=missing_read_scope", diagnostic_id, row.id)
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        logger.warning("mcp_auth_rejected diagnostic_id=%s connection_id=%s reason=inactive_user", diagnostic_id, row.id)
        raise HTTPException(
            status_code=401,
            detail="The Hesabix MCP bearer credential is invalid or expired.",
            headers={"WWW-Authenticate": f'Bearer error="invalid_token", resource_metadata="{resource_metadata}"'},
        )
    ctx = AuthContext(
        user=user,
        api_key_id=row.id,
        language="fa",
        calendar_type="jalali" if request.headers.get("X-Calendar-Type", "jalali").lower() != "gregorian" else "gregorian",
        timezone=request.headers.get("X-Timezone"),
        business_id=row.business_id,
        db=db,
    )
    if not _has_explicit_business_access(db, user.id, row.business_id):
        logger.warning("mcp_auth_rejected diagnostic_id=%s connection_id=%s business_id=%s reason=inactive_membership", diagnostic_id, row.id, row.business_id)
        raise HTTPException(
            status_code=403,
            detail="Business membership is no longer active.",
            headers={"WWW-Authenticate": f'Bearer error="invalid_token", resource_metadata="{resource_metadata}"'},
        )
    ctx.mcp_scopes = scopes
    # None means a legacy/manual credential; an empty list is an explicit deny-all grant.
    ctx.mcp_tool_permissions = (
        set(row.mcp_tool_permissions)
        if row.mcp_tool_permissions is not None
        else None
    )
    ctx.mcp_connection_id = row.id
    origin = request.headers.get("origin")
    if origin:
        from app.core.settings import get_settings
        allowed_origins = set(get_settings().mcp_allowed_origins)
        if origin not in allowed_origins:
            logger.warning("mcp_auth_rejected diagnostic_id=%s connection_id=%s reason=origin_not_allowed", diagnostic_id, row.id)
            raise HTTPException(status_code=403, detail="Origin is not allowed for MCP")
    if row.last_used_at is None or (datetime.utcnow() - row.last_used_at).total_seconds() >= 60:
        row.last_used_at = datetime.utcnow()
        db.add(row)
        db.commit()
    return ctx


@router.post(
    "",
    summary="MCP Streamable HTTP endpoint",
    description="نقطه ورود پروتکل MCP است نه یک ابزار کسب‌وکار.",
)
async def mcp_jsonrpc_endpoint(
    request: Request,
    body: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_mcp_context),
) -> Response:
    diagnostic_id = getattr(request.state, "diagnostic_request_id", None) or secrets.token_hex(8)
    method = body.get("method")
    params = body.get("params") or {}
    tool_name = params.get("name") if isinstance(params, dict) else None
    started_at = time.perf_counter()
    logger.info(
        "mcp_request_received diagnostic_id=%s method=%s tool=%s protocol=%s",
        diagnostic_id,
        method,
        tool_name if isinstance(tool_name, str) else "",
        request.headers.get("mcp-protocol-version", ""),
    )
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        return JSONResponse({"error": "Content-Type must be application/json"}, status_code=415)
    accept = request.headers.get("accept", "")
    accepted = {part.split(";", 1)[0].strip().lower() for part in accept.split(",")}
    if not ({"application/json", "*/*"} & accepted) or not ({"text/event-stream", "*/*"} & accepted):
        return JSONResponse({"error": "Accept must include application/json and text/event-stream"}, status_code=406)
    if body.get("jsonrpc") != "2.0" or not isinstance(body.get("method"), str):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32600, "message": "Invalid Request"}},
            status_code=400,
        )
    # Business identity comes only from the credential. Never trust query/body tenant selectors.
    protocol_version = request.headers.get("mcp-protocol-version")
    modern_versions = {"2026-07-28"}
    legacy_versions = {"2025-11-25", "2025-06-18", "2025-03-26"}
    params = body.get("params") or {}
    params_meta = params.get("_meta") if isinstance(params, dict) else None
    modern_version = params_meta.get("io.modelcontextprotocol/protocolVersion") if isinstance(params_meta, dict) else None
    if modern_version in modern_versions:
        if protocol_version != modern_version:
            return JSONResponse(
                {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32020, "message": "Header mismatch: MCP-Protocol-Version"}},
                status_code=400,
            )
        if not isinstance(params_meta.get("io.modelcontextprotocol/clientCapabilities"), dict):
            return JSONResponse(
                {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32600, "message": "Missing modern client capabilities"}},
                status_code=400,
            )
        mirrored_method = request.headers.get("mcp-method")
        if mirrored_method != body.get("method"):
            return JSONResponse(
                {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32020, "message": "Header mismatch: Mcp-Method"}},
                status_code=400,
            )
        header_name = request.headers.get("mcp-name")
        name_value = params.get("name") or params.get("uri") if isinstance(params, dict) else None
        name_required = body.get("method") in {"tools/call", "resources/read", "prompts/get"}
        if name_required and header_name != name_value:
            return JSONResponse(
                {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32020, "message": "Header mismatch: Mcp-Name"}},
                status_code=400,
            )
        protocol_version = modern_version
    elif body.get("method") != "initialize" and protocol_version not in legacy_versions:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32600, "message": "Missing or unsupported MCP-Protocol-Version"}},
            status_code=400,
        )
    if protocol_version and protocol_version not in legacy_versions | modern_versions:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32022, "message": "Unsupported protocol version", "data": {"supported": sorted(legacy_versions | modern_versions), "requested": protocol_version}}},
            status_code=400,
        )
    if getattr(ctx, "mcp_channel", None) == "support":
        from app.services.ai.ai_mcp_support_service import handle_support_mcp_request

        response = await handle_support_mcp_request(
            db,
            ctx,
            body,
            diagnostic_id=diagnostic_id,
        )
    else:
        response = await handle_mcp_request(
            db,
            ctx,
            body,
            business_id=ctx.business_id,
            diagnostic_id=diagnostic_id,
        )
    if body["method"].startswith("notifications/") or body["method"] in {"notifications/initialized", "notifications/cancelled"}:
        return Response(status_code=202)
    negotiated = protocol_version or "2025-11-25"
    if body.get("method") == "initialize" and isinstance(response, dict):
        result = response.get("result") or {}
        negotiated = result.get("protocolVersion", negotiated) if isinstance(result, dict) else negotiated
    if negotiated in modern_versions and isinstance(response, dict):
        response["_meta"] = {"io.modelcontextprotocol/serverInfo": {"name": "hesabix-ai", "version": "1.2.0"}}
        result = response.get("result")
        if isinstance(result, dict) and body.get("method") != "server/discover":
            result.setdefault("resultType", "complete")
    rpc_error = response.get("error") if isinstance(response, dict) else None
    tool_result = response.get("result") if isinstance(response, dict) else None
    tool_is_error = tool_result.get("isError") if isinstance(tool_result, dict) else None
    logger.info(
        "mcp_request_completed diagnostic_id=%s method=%s tool=%s rpc_error_code=%s tool_is_error=%s duration_ms=%.2f",
        diagnostic_id,
        method,
        tool_name if isinstance(tool_name, str) else "",
        rpc_error.get("code") if isinstance(rpc_error, dict) else "",
        tool_is_error,
        (time.perf_counter() - started_at) * 1000,
    )
    return JSONResponse(
        response,
        headers={"MCP-Protocol-Version": negotiated, "X-Hesabix-Diagnostic-ID": diagnostic_id},
    )
