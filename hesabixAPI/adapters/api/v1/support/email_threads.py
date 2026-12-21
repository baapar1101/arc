from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from adapters.db.models.support.email_thread import (
    SupportEmailMessage,
    SupportEmailSuppression,
    SupportEmailThread,
)
from adapters.db.models.support.ticket import Ticket
from adapters.db.session import get_db
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.permissions import require_app_permission
from app.core.responses import ApiError, format_datetime_fields, success_response
from app.services.support.support_mail_service import (
    release_peer,
    reply_guest_thread,
    suppress_peer,
)

router = APIRouter()


class GuestReplyRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=8000)


def _thread_dict(thread: SupportEmailThread, ticket_id: int | None) -> dict:
    return {
        "id": thread.id,
        "peer_email": thread.peer_email,
        "peer_name": thread.peer_name,
        "subject": thread.subject,
        "user_id": thread.user_id,
        "ticket_id": ticket_id,
        "status": thread.status,
        "inbound_count": thread.inbound_count,
        "auto_reply_count": thread.auto_reply_count,
        "last_message_at": thread.last_message_at,
        "created_at": thread.created_at,
        "suppressed": thread.status == "spam",
    }


def _message_dict(row: SupportEmailMessage) -> dict:
    return {
        "id": row.id,
        "direction": row.direction,
        "from_email": row.from_email,
        "to_email": row.to_email,
        "subject": row.subject,
        "body_text": row.body_text,
        "process_status": row.process_status,
        "skip_reason": row.skip_reason,
        "created_at": row.created_at,
    }


@router.get("/email/threads")
@require_app_permission("support_operator")
async def list_guest_email_threads(
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
    status: str | None = Query(None),
):
    query = db.query(SupportEmailThread).filter(SupportEmailThread.user_id.is_(None))
    wanted = (status or "open").strip().lower()
    if wanted == "spam":
        query = query.filter(SupportEmailThread.status == "spam")
    elif wanted != "all":
        query = query.filter(SupportEmailThread.status != "spam")
    threads = (
        query.order_by(
            func.coalesce(SupportEmailThread.last_message_at, SupportEmailThread.created_at).desc(),
            SupportEmailThread.id.desc(),
        )
        .limit(100)
        .all()
    )
    data = [_thread_dict(thread, None) for thread in threads]
    return success_response(data=format_datetime_fields(data, request), request=request)


@router.get("/email/threads/{thread_id}")
@require_app_permission("support_operator")
async def get_email_thread(
    thread_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    thread = db.query(SupportEmailThread).filter(SupportEmailThread.id == thread_id).first()
    if thread is None:
        raise ApiError("THREAD_NOT_FOUND", "THREAD_NOT_FOUND", http_status=404)
    ticket = db.query(Ticket).filter(Ticket.email_thread_id == thread.id).first()
    messages = (
        db.query(SupportEmailMessage)
        .filter(SupportEmailMessage.thread_id == thread.id)
        .order_by(SupportEmailMessage.id.asc())
        .all()
    )
    payload = _thread_dict(thread, ticket.id if ticket else None)
    payload["messages"] = [_message_dict(row) for row in messages]
    return success_response(data=format_datetime_fields(payload, request), request=request)


@router.post("/email/threads/{thread_id}/reply")
@require_app_permission("support_operator")
async def reply_email_thread(
    thread_id: int,
    payload: GuestReplyRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    thread = db.query(SupportEmailThread).filter(SupportEmailThread.id == thread_id).first()
    if thread is None:
        raise ApiError("THREAD_NOT_FOUND", "THREAD_NOT_FOUND", http_status=404)
    if thread.user_id:
        raise ApiError("USE_TICKET_REPLY", "USE_TICKET_REPLY", http_status=400)
    row = reply_guest_thread(db, thread.id, payload.content.strip(), auto_reply=False)
    return success_response(data=_message_dict(row), request=request)


@router.post("/email/threads/{thread_id}/handoff")
@require_app_permission("support_operator")
async def handoff_email_thread(
    thread_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    thread = db.query(SupportEmailThread).filter(SupportEmailThread.id == thread_id).first()
    if thread is None:
        raise ApiError("THREAD_NOT_FOUND", "THREAD_NOT_FOUND", http_status=404)
    thread.status = "waiting_human"
    db.commit()
    return success_response(data=_thread_dict(thread, None), request=request)


@router.post("/email/threads/{thread_id}/mark-spam")
@require_app_permission("support_operator")
async def mark_email_thread_spam(
    thread_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    thread = db.query(SupportEmailThread).filter(SupportEmailThread.id == thread_id).first()
    if thread is None:
        raise ApiError("THREAD_NOT_FOUND", "THREAD_NOT_FOUND", http_status=404)
    suppress_peer(
        db,
        thread.peer_email,
        reason="spam",
        source="operator",
        detail=(thread.subject or "")[:255],
        actor_id=ctx.user.id,
    )
    thread.status = "spam"
    db.commit()
    return success_response(data=_thread_dict(thread, None), request=request)


@router.post("/email/threads/{thread_id}/allow-sender")
@require_app_permission("support_operator")
async def allow_email_thread_sender(
    thread_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    thread = db.query(SupportEmailThread).filter(SupportEmailThread.id == thread_id).first()
    if thread is None:
        raise ApiError("THREAD_NOT_FOUND", "THREAD_NOT_FOUND", http_status=404)
    release_peer(db, thread.peer_email)
    db.commit()
    db.refresh(thread)
    return success_response(data=_thread_dict(thread, None), request=request)


@router.get("/email/suppressions")
@require_app_permission("support_operator")
async def list_email_suppressions(
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    rows = (
        db.query(SupportEmailSuppression)
        .order_by(
            func.coalesce(SupportEmailSuppression.last_hit_at, SupportEmailSuppression.created_at).desc(),
            SupportEmailSuppression.id.desc(),
        )
        .limit(200)
        .all()
    )
    data = [
        {
            "id": row.id,
            "peer_email": row.peer_email,
            "reason": row.reason,
            "source": row.source,
            "detail": row.detail,
            "hit_count": row.hit_count,
            "last_hit_at": row.last_hit_at,
            "created_at": row.created_at,
        }
        for row in rows
    ]
    return success_response(data=format_datetime_fields(data, request), request=request)
