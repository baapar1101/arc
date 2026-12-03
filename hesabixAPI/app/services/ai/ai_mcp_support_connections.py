"""Manage platform support-desk MCP credentials. Not bound to a business."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from adapters.db.models.api_key import ApiKey
from adapters.db.models.user import User
from app.core.auth_dependency import AuthContext
from app.core.responses import ApiError
from app.core.security import generate_api_key
from adapters.db.models.ai_mcp_oauth import McpOAuthClient, McpOAuthRefreshToken
from app.services.ai.ai_mcp_connections import (
    apply_permissions_to_grant,
    connection_status,
    keep_unrestricted_grant,
    mcp_client_kind,
    parse_scope_list,
    parse_tool_permissions,
    representative_rows,
    resolve_write_enabled,
    scopes_include_write,
    user_display_name,
)

logger = logging.getLogger(__name__)

SUPPORT_MCP_KEY_TYPE = "mcp_support"
SUPPORT_MCP_BEARER_PREFIX = "mcp_sup_"
SUPPORT_MCP_READ_SCOPE = "ai:tools:read"
SUPPORT_MCP_WRITE_SCOPE = "ai:tools:write"
SUPPORT_CONNECTION_LIMIT_PER_USER = 10
SUPPORT_CONNECTION_TTL_DAYS = 90


def _require_support_operator(ctx: AuthContext) -> None:
    if not (ctx.is_superadmin() or ctx.can_access_support_operator()):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)


def _support_rows(db: Session) -> Any:
    return db.query(ApiKey).filter(ApiKey.key_type == SUPPORT_MCP_KEY_TYPE)


def require_managed_support_connection(db: Session, ctx: AuthContext, connection_id: int) -> ApiKey:
    _require_support_operator(ctx)
    row = _support_rows(db).filter(ApiKey.id == connection_id).first()
    if not row:
        raise ApiError("NOT_FOUND", "NOT_FOUND", http_status=404)
    if not (ctx.is_superadmin() or row.user_id == ctx.get_user_id()):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    return row


def grantable_support_tool_catalog(db: Session, ctx: AuthContext) -> list[dict[str, Any]]:
    from app.services.ai.ai_mcp_discovery import support_tool_catalog

    return support_tool_catalog(db, ctx)


def serialize_support_connection(
    row: ApiKey,
    user: User | None,
    *,
    can_manage: bool,
    client: McpOAuthClient | None = None,
    now: datetime | None = None,
) -> Dict[str, Any]:
    scopes = parse_scope_list(row.scopes)
    status = connection_status(row, membership_active=True, now=now)
    oauth = bool(row.oauth_grant_id)
    kind = mcp_client_kind(row.oauth_client_id, oauth=oauth)
    tools = list(row.mcp_tool_permissions) if row.mcp_tool_permissions is not None else None
    client_name = (client.client_name if client and client.client_name else "") or {
        "chatgpt": "ChatGPT",
        "claude": "Claude",
        "cursor": "Cursor",
        "oauth": "OAuth",
        "manual": "اتصال دستی",
    }.get(kind, kind)
    return {
        "id": row.id,
        "name": row.name,
        "user_id": row.user_id,
        "user_name": user_display_name(user),
        "user_email": user.email if user else None,
        "oauth": oauth,
        "oauth_client_id": row.oauth_client_id,
        "client_kind": kind,
        "client_name": client_name,
        "scopes": scopes,
        "write_enabled": scopes_include_write(scopes),
        "tool_count": len(tools) if tools is not None else None,
        "unrestricted_tools": tools is None,
        "created_at": row.created_at.isoformat() + "Z" if row.created_at else None,
        "expires_at": row.expires_at.isoformat() + "Z" if row.expires_at else None,
        "last_used_at": row.last_used_at.isoformat() + "Z" if row.last_used_at else None,
        "revoked": row.revoked_at is not None,
        "status": status,
        "can_manage": can_manage,
        "channel": "support",
    }


def list_support_connections(db: Session, ctx: AuthContext) -> List[Dict[str, Any]]:
    _require_support_operator(ctx)
    query = _support_rows(db)
    if not ctx.is_superadmin():
        query = query.filter(ApiKey.user_id == ctx.get_user_id())
    rows = representative_rows(query.order_by(ApiKey.created_at.desc()).all())
    user_ids = {row.user_id for row in rows}
    client_ids = {str(row.oauth_client_id) for row in rows if row.oauth_client_id}
    users = {
        user.id: user
        for user in db.query(User).filter(User.id.in_(user_ids)).all()
    } if user_ids else {}
    clients = {
        client.client_id: client
        for client in (
            db.query(McpOAuthClient).filter(McpOAuthClient.client_id.in_(client_ids)).all()
            if client_ids
            else []
        )
    }
    viewer_id = ctx.get_user_id()
    items = []
    for row in rows:
        can_manage = ctx.is_superadmin() or row.user_id == viewer_id
        items.append(
            serialize_support_connection(
                row,
                users.get(row.user_id),
                can_manage=can_manage,
                client=clients.get(str(row.oauth_client_id)) if row.oauth_client_id else None,
            )
        )
    return items


def create_support_connection(
    db: Session,
    ctx: AuthContext,
    *,
    name: str,
    resource: str,
) -> Dict[str, Any]:
    _require_support_operator(ctx)
    active = (
        _support_rows(db)
        .filter(
            ApiKey.user_id == ctx.get_user_id(),
            ApiKey.revoked_at.is_(None),
            ApiKey.expires_at > datetime.utcnow(),
        )
        .count()
    )
    if active >= SUPPORT_CONNECTION_LIMIT_PER_USER:
        raise ApiError("MCP_CONNECTION_LIMIT", "MCP_CONNECTION_LIMIT",
            http_status=409,
        )
    label = (name or "اتصال MCP پشتیبانی").strip()[:100] or "اتصال MCP پشتیبانی"
    scopes = [SUPPORT_MCP_READ_SCOPE, SUPPORT_MCP_WRITE_SCOPE]
    secret, key_hash = generate_api_key(prefix=SUPPORT_MCP_BEARER_PREFIX)
    row = ApiKey(
        user_id=ctx.get_user_id(),
        key_hash=key_hash,
        key_type=SUPPORT_MCP_KEY_TYPE,
        business_id=None,
        mcp_resource=resource,
        name=label,
        scopes=json.dumps(scopes),
        mcp_tool_permissions=None,
        expires_at=datetime.utcnow() + timedelta(days=SUPPORT_CONNECTION_TTL_DAYS),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info(
        "support MCP connection created connection_id=%s user_id=%s",
        row.id,
        row.user_id,
    )
    payload = serialize_support_connection(row, ctx.user, can_manage=True)
    payload["token"] = secret
    payload["token_once"] = True
    payload["authorization"] = "Bearer"
    payload["server_url"] = resource
    return payload


def revoke_support_connection(db: Session, ctx: AuthContext, connection_id: int) -> Dict[str, Any]:
    row = require_managed_support_connection(db, ctx, connection_id)
    now = datetime.utcnow()
    if row.revoked_at is None:
        row.revoked_at = now
        db.add(row)
    if row.oauth_grant_id:
        db.query(ApiKey).filter(
            ApiKey.oauth_grant_id == row.oauth_grant_id,
            ApiKey.key_type == SUPPORT_MCP_KEY_TYPE,
            ApiKey.revoked_at.is_(None),
        ).update({ApiKey.revoked_at: now}, synchronize_session=False)
        db.query(McpOAuthRefreshToken).filter(
            McpOAuthRefreshToken.grant_id == row.oauth_grant_id,
            McpOAuthRefreshToken.revoked_at.is_(None),
        ).update({McpOAuthRefreshToken.revoked_at: now}, synchronize_session=False)
    db.commit()
    db.refresh(row)
    logger.info(
        "support MCP connection revoked connection_id=%s user_id=%s by=%s",
        row.id,
        row.user_id,
        ctx.get_user_id(),
    )
    user = db.get(User, row.user_id)
    return serialize_support_connection(row, user, can_manage=True)


def revoke_all_support_connections(db: Session, ctx: AuthContext) -> Dict[str, Any]:
    _require_support_operator(ctx)
    query = _support_rows(db).filter(ApiKey.revoked_at.is_(None))
    if not ctx.is_superadmin():
        query = query.filter(ApiKey.user_id == ctx.get_user_id())
    rows = query.all()
    now = datetime.utcnow()
    grant_ids = {row.oauth_grant_id for row in rows if row.oauth_grant_id}
    for row in rows:
        row.revoked_at = now
        db.add(row)
    if grant_ids:
        db.query(McpOAuthRefreshToken).filter(
            McpOAuthRefreshToken.grant_id.in_(grant_ids),
            McpOAuthRefreshToken.revoked_at.is_(None),
        ).update({McpOAuthRefreshToken.revoked_at: now}, synchronize_session=False)
    db.commit()
    logger.info(
        "support MCP connections revoked by=%s count=%s",
        ctx.get_user_id(),
        len(rows),
    )
    return {"revoked": True, "count": len(rows), "channel": "support"}


def support_connection_catalog_payload(db: Session, ctx: AuthContext, connection_id: int) -> Dict[str, Any]:
    row = require_managed_support_connection(db, ctx, connection_id)
    user = db.get(User, row.user_id)
    catalog_ctx = AuthContext(user=user, api_key_id=0, business_id=None, db=db) if user else ctx
    catalog = grantable_support_tool_catalog(db, catalog_ctx) if user else []
    selected = list(row.mcp_tool_permissions) if row.mcp_tool_permissions is not None else [
        item["name"] for item in catalog
    ]
    return {
        "connection_id": row.id,
        "status": connection_status(row, membership_active=True),
        "write_enabled": scopes_include_write(parse_scope_list(row.scopes)),
        "unrestricted_tools": row.mcp_tool_permissions is None,
        "selected": selected,
        "tools": catalog,
        "channel": "support",
    }


def update_support_connection_permissions(
    db: Session,
    ctx: AuthContext,
    connection_id: int,
    *,
    tool_permissions_raw: Any,
    enable_writes_raw: Any,
    unrestricted_tools_raw: Any = False,
) -> Dict[str, Any]:
    row = require_managed_support_connection(db, ctx, connection_id)
    if row.revoked_at is not None:
        raise ApiError("MCP_CONNECTION_REVOKED", "MCP_CONNECTION_REVOKED", http_status=409)
    if row.expires_at is not None and row.expires_at <= datetime.utcnow():
        raise ApiError("MCP_CONNECTION_EXPIRED", "MCP_CONNECTION_EXPIRED", http_status=409)
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        raise ApiError("MCP_MEMBERSHIP_INACTIVE", "MCP_MEMBERSHIP_INACTIVE", http_status=409)
    catalog_ctx = AuthContext(user=user, api_key_id=0, business_id=None, db=db)
    catalog = grantable_support_tool_catalog(db, catalog_ctx)
    catalog_by_name = {str(item["name"]): item for item in catalog}
    originally_unrestricted = row.mcp_tool_permissions is None
    if keep_unrestricted_grant(originally_unrestricted, unrestricted_tools_raw):
        if enable_writes_raw is None:
            enable_writes = scopes_include_write(parse_scope_list(row.scopes))
        elif enable_writes_raw is True or enable_writes_raw is False:
            enable_writes = bool(enable_writes_raw)
        else:
            raise ApiError("MCP_INVALID_TOOL_PERMISSIONS", "MCP_INVALID_TOOL_PERMISSIONS", http_status=400)
        selected = None
    else:
        selected = parse_tool_permissions(tool_permissions_raw)
        unknown = [name for name in selected if name not in catalog_by_name]
        if unknown:
            raise ApiError(
                "MCP_TOOL_NOT_PERMITTED",
                "MCP_TOOL_NOT_PERMITTED",
                http_status=400,
                details={"tools": unknown[:20]},
            )
        enable_writes = resolve_write_enabled(selected, catalog_by_name, enable_writes_raw)
    apply_permissions_to_grant(
        db,
        row,
        tool_permissions=selected,
        enable_writes=enable_writes,
        key_type=SUPPORT_MCP_KEY_TYPE,
    )
    db.commit()
    db.refresh(row)
    return serialize_support_connection(row, user, can_manage=True)
