"""Shared helpers for tenant-pinned MCP tools. extra_info stays out of schemas."""
from __future__ import annotations

from contextvars import ContextVar, Token
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from app.core.i18n import DEFAULT_LOCALE, get_translator

_mcp_locale: ContextVar[str] = ContextVar("mcp_locale", default=DEFAULT_LOCALE)


def mcp_schema(properties: Dict[str, Any], required: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(required or []),
        "additionalProperties": False,
    }


def mcp_raise(exc: BaseException) -> None:
    from app.core.responses import ApiError

    if isinstance(exc, ApiError):
        raise ValueError(exc.message) from exc
    raise exc


def mcp_run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        mcp_raise(exc)


def mcp_bid(context: Dict[str, Any]) -> int:
    return int(context["business_id"])


def mcp_db(context: Dict[str, Any]):
    return context["db"]


def mcp_require_quick_sales(context: dict[str, Any]) -> None:
    from app.core.quick_sales_plugin_dependency import ensure_quick_sales_plugin_active

    mcp_run(ensure_quick_sales_plugin_active, mcp_db(context), mcp_bid(context))


def mcp_uid(context: Dict[str, Any]) -> int:
    user = context.get("user_context")
    if user is None:
        raise ValueError("AI_USER_IDENTITY_MISSING")
    return int(user.get_user_id())


def mcp_can(context: Dict[str, Any], section: str, action: str) -> bool:
    user = context.get("user_context")
    if user is None or not hasattr(user, "has_business_permission"):
        return False
    return bool(user.has_business_permission(section, action))


def mcp_picked(args: Dict[str, Any], keys: Iterable[str]) -> Dict[str, Any]:
    return {k: v for k, v in args.items() if k in keys}


def mcp_jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: mcp_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mcp_jsonable(v) for v in value]
    return value


def mcp_unwrap(result: Any) -> Any:
    if isinstance(result, dict) and "data" in result:
        extra = set(result) - {"data", "message"}
        if not extra:
            return result["data"]
    return result


def mcp_commit(context: Dict[str, Any]) -> None:
    db = mcp_db(context)
    if hasattr(db, "commit"):
        db.commit()


def mcp_await(coro):
    import asyncio
    import concurrent.futures

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result(timeout=300)


def bind_mcp_locale(context: Dict[str, Any] | None) -> Token:
    lang = DEFAULT_LOCALE
    if isinstance(context, dict):
        user = context.get("user_context")
        lang = (
            getattr(user, "language", None)
            or context.get("language")
            or context.get("locale")
            or lang
        )
    return _mcp_locale.set(str(lang or DEFAULT_LOCALE))


def reset_mcp_locale(token: Token) -> None:
    _mcp_locale.reset(token)


def mcp_locale() -> str:
    return _mcp_locale.get()


def mcp_translator():
    return get_translator(mcp_locale())


def mcp_fmt(key: str, default: str | None = None, **kwargs: Any) -> str:
    from app.core.i18n import apply_format

    return apply_format(mcp_translator().t(key, default=default or key), **kwargs)
