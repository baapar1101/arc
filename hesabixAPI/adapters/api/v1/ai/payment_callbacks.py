"""Callback درگاه برای پرداخت پلن هوش مصنوعی."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from adapters.db.models.ai_user_billing import AIUserPaymentSession
from adapters.db.session import get_db
from app.core.payment_response import (
    render_ai_payment_result,
    resolve_payment_display_name,
    should_return_json,
)
from app.core.responses import success_response
from app.services.ai.ai_payment_gateway import verify_ai_gateway_payment

router = APIRouter(prefix="/ai/payments/callback", tags=["ai-payment-callbacks"])
result_router = APIRouter(tags=["ai-payment-callbacks"])


def _session_amount(db: Session, session_id: int, data: dict[str, Any]) -> float:
    try:
        amount = float(data.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 0.0
    if amount > 0:
        return amount
    if session_id <= 0:
        return 0.0
    session = db.query(AIUserPaymentSession).filter(AIUserPaymentSession.id == int(session_id)).first()
    if session is None:
        return 0.0
    try:
        return float(session.amount or 0)
    except (TypeError, ValueError):
        return 0.0


def _handle_callback(
    request: Request,
    provider: str,
    db: Session,
    session_id: int,
    params: dict[str, Any],
    source: Optional[str],
):
    params = dict(params)
    params["session_id"] = session_id
    try:
        data = verify_ai_gateway_payment(db, provider=provider, params=params)
    except Exception:
        data = {
            "session_id": session_id,
            "invoice_id": None,
            "success": False,
            "external_ref": str(params.get("id_get") or params.get("trans_id") or ""),
            "amount": 0,
        }

    if should_return_json(request):
        return success_response(
            data,
            request,
            message="AI_PAYMENT_OK" if data.get("success") else "AI_PAYMENT_FAILED",
        )

    # Always render a public backend page. ION checkout opens the bank in a
    # browser that may not be logged into arc.hesabix.ir, and Flutter profile
    # routes redirect anonymous users to /login.
    return render_ai_payment_result(
        request,
        success=bool(data.get("success")),
        session_id=int(session_id or 0),
        amount=_session_amount(db, session_id, data),
        external_ref=str(data.get("external_ref") or ""),
        app_name=resolve_payment_display_name(db),
    )


def _render_stored_result(request: Request, db: Session, session_id: int, ref: Optional[str]):
    session = None
    if session_id > 0:
        session = db.query(AIUserPaymentSession).filter(AIUserPaymentSession.id == int(session_id)).first()
    success = bool(session is not None and session.status == "paid")
    amount = 0.0
    external_ref = (ref or "").strip()
    if session is not None:
        try:
            amount = float(session.amount or 0)
        except (TypeError, ValueError):
            amount = 0.0
        external_ref = external_ref or str(session.external_ref or "")
    if should_return_json(request):
        return success_response(
            {
                "session_id": session_id,
                "success": success,
                "external_ref": external_ref,
                "amount": amount,
                "status": session.status if session is not None else "missing",
            },
            request,
            message="AI_PAYMENT_OK" if success else "AI_PAYMENT_FAILED",
        )
    return render_ai_payment_result(
        request,
        success=success,
        session_id=int(session_id or 0),
        amount=amount,
        external_ref=external_ref,
        app_name=resolve_payment_display_name(db),
    )


@result_router.get("/api/v1/ai/payments/result")
@result_router.get("/user/profile/ai-subscription")
def ai_payment_result_page(
    request: Request,
    session_id: int = Query(0),
    ref: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    return _render_stored_result(request, db, session_id, ref)


@router.get("/zarinpal")
def zarinpal_callback(
    request: Request,
    session_id: int = Query(0),
    Authority: Optional[str] = Query(None),
    Status: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    return _handle_callback(
        request,
        "zarinpal",
        db,
        session_id,
        {"Authority": Authority, "Status": Status},
        source,
    )


@router.get("/parsian")
@router.post("/parsian")
async def parsian_callback(
    request: Request,
    session_id: int = Query(0),
    Token: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    OrderId: Optional[str] = Query(None),
    Amount: Optional[str] = Query(None),
    RRN: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    params: dict[str, Any] = {
        "Token": Token,
        "status": status,
        "OrderId": OrderId,
        "Amount": Amount,
        "RRN": RRN,
    }
    if request.method == "POST":
        try:
            form = await request.form()
            for k, v in form.items():
                params[str(k)] = v
            if not session_id:
                session_id = int(params.get("session_id") or 0)
        except Exception:
            pass
    if not session_id:
        try:
            from app.services.parsian_gateway import decode_order_id, parse_amount

            scope, decoded = decode_order_id(parse_amount(params.get("OrderId") or 0))
            if scope == "ai" and decoded > 0:
                session_id = decoded
        except Exception:
            pass
    return _handle_callback(request, "parsian", db, session_id, params, source)


@router.get("/bitpay")
@router.post("/bitpay")
async def bitpay_callback(
    request: Request,
    session_id: int = Query(0),
    trans_id: Optional[str] = Query(None),
    id_get: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    params: dict[str, Any] = {"trans_id": trans_id, "id_get": id_get}
    if request.method == "POST":
        try:
            form = await request.form()
            for k, v in form.items():
                params[str(k)] = v
            if not session_id:
                session_id = int(params.get("session_id") or 0)
        except Exception:
            pass
    return _handle_callback(request, "bitpay", db, session_id, params, source)
