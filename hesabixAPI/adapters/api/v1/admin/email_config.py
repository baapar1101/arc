from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import List

from adapters.db.session import get_db
from adapters.db.models.email_config import EmailConfig
from adapters.db.repositories.email_config_repository import EmailConfigRepository
from adapters.api.v1.schema_models.email import (
    EmailConfigCreate,
    EmailConfigUpdate,
    EmailConfigResponse,
    SendEmailRequest,
    TestConnectionRequest,
    email_config_public_dict,
)
from adapters.api.v1.schemas import SuccessResponse
from app.core.responses import success_response, format_datetime_fields
from app.core.permissions import require_app_permission
from app.core.auth_dependency import get_current_user, AuthContext
from app.core.i18n import gettext, negotiate_locale
from app.services.mail_secrets import (
    assert_mail_host_allowed,
    encrypt_mail_secret,
    sanitize_imap_folder,
)

router = APIRouter(prefix="/admin/email", tags=["Email Configuration"])


def _prepare_mail_payload(payload: dict) -> dict:
    if payload.get("smtp_password"):
        payload["smtp_password"] = encrypt_mail_secret(payload["smtp_password"])
    if payload.get("imap_password"):
        payload["imap_password"] = encrypt_mail_secret(payload["imap_password"])
    if payload.get("imap_folder") is not None:
        payload["imap_folder"] = sanitize_imap_folder(payload.get("imap_folder"))
    if payload.get("imap_sent_folder") is not None:
        payload["imap_sent_folder"] = sanitize_imap_folder(payload.get("imap_sent_folder"), "Sent")
    if payload.get("smtp_host"):
        assert_mail_host_allowed(payload["smtp_host"])
    if payload.get("imap_host"):
        assert_mail_host_allowed(payload["imap_host"])
    return payload


@router.get("/configs", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def get_email_configs(
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Get all email configurations"""
    try:
        email_repo = EmailConfigRepository(db)
        configs = email_repo.get_all_configs()
        
        config_responses = [email_config_public_dict(config) for config in configs]
        
        # Format datetime fields based on calendar type
        formatted_data = format_datetime_fields(config_responses, request)
        
        return success_response(
            data=formatted_data,
            request=request
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/configs/{config_id}", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def get_email_config(
    config_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Get specific email configuration"""
    try:
        email_repo = EmailConfigRepository(db)
        config = email_repo.get_by_id(config_id)
        
        if not config:
            locale = negotiate_locale(request.headers.get("Accept-Language"))
            raise HTTPException(status_code=404, detail=gettext("Email configuration not found", locale))
        
        config_response = email_config_public_dict(config)
        
        # Format datetime fields based on calendar type
        formatted_data = format_datetime_fields(config_response, request)
        
        return success_response(
            data=formatted_data,
            request=request
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/configs", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def create_email_config(
    request_data: EmailConfigCreate,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Create new email configuration"""
    try:
        email_repo = EmailConfigRepository(db)
        
        # Get locale from request
        locale = negotiate_locale(request.headers.get("Accept-Language"))
        
        # Check if name already exists
        existing_config = email_repo.get_by_name(request_data.name)
        if existing_config:
            raise HTTPException(status_code=400, detail=gettext("Configuration name already exists", locale))
        
        payload = request_data.model_dump()
        purpose = str(payload.get("purpose") or "transactional").strip().lower()
        if purpose not in ("transactional", "support"):
            purpose = "transactional"
        payload["purpose"] = purpose
        if not payload.get("smtp_password"):
            raise HTTPException(status_code=400, detail=gettext("SMTP password is required", locale))
        if purpose == "support" and payload.get("support_enabled") and not payload.get("imap_host"):
            raise HTTPException(status_code=400, detail=gettext("IMAP host is required for support mailbox", locale))
        try:
            payload = _prepare_mail_payload(payload)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        config = EmailConfig(**payload)
        email_repo.db.add(config)
        email_repo.db.commit()
        email_repo.db.refresh(config)
        if purpose == "support" and config.support_enabled:
            email_repo.clear_other_support_mailboxes(config.id)
            email_repo.db.commit()
        
        # If this is the first config, set it as default
        if not email_repo.get_default_config():
            email_repo.set_default_config(config.id)
        
        config_response = email_config_public_dict(config)
        
        # Format datetime fields based on calendar type
        formatted_data = format_datetime_fields(config_response, request)
        
        return success_response(
            data=formatted_data,
            request=request
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/configs/{config_id}", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def update_email_config(
    config_id: int,
    request_data: EmailConfigUpdate,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Update email configuration"""
    try:
        email_repo = EmailConfigRepository(db)
        config = email_repo.get_by_id(config_id)
        
        # Get locale from request
        locale = negotiate_locale(request.headers.get("Accept-Language"))
        
        if not config:
            raise HTTPException(status_code=404, detail=gettext("Email configuration not found", locale))
        
        # Check name uniqueness if name is being updated
        if request_data.name and request_data.name != config.name:
            existing_config = email_repo.get_by_name(request_data.name)
            if existing_config:
                raise HTTPException(status_code=400, detail=gettext("Configuration name already exists", locale))
        
        # Update config
        update_data = request_data.model_dump(exclude_unset=True)
        
        # Prevent changing is_default through update - use set-default endpoint instead
        if 'is_default' in update_data:
            del update_data['is_default']
        if not update_data.get("smtp_password"):
            update_data.pop("smtp_password", None)
        if not update_data.get("imap_password"):
            update_data.pop("imap_password", None)
        if "purpose" in update_data:
            purpose = str(update_data.get("purpose") or "transactional").strip().lower()
            if purpose not in ("transactional", "support"):
                purpose = "transactional"
            update_data["purpose"] = purpose
        try:
            update_data = _prepare_mail_payload(update_data)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        
        for field, value in update_data.items():
            setattr(config, field, value)

        if getattr(config, "purpose", "") == "support" and config.support_enabled and not getattr(config, "imap_host", None):
            raise HTTPException(status_code=400, detail=gettext("IMAP host is required for support mailbox", locale))
        
        email_repo.update(config)
        if getattr(config, "purpose", "") == "support" and config.support_enabled:
            email_repo.clear_other_support_mailboxes(config.id)
            email_repo.db.commit()
        
        config_response = email_config_public_dict(config)
        
        # Format datetime fields based on calendar type
        formatted_data = format_datetime_fields(config_response, request)
        
        return success_response(
            data=formatted_data,
            request=request
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/configs/{config_id}", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def delete_email_config(
    config_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Delete email configuration"""
    try:
        email_repo = EmailConfigRepository(db)
        config = email_repo.get_by_id(config_id)
        
        # Get locale from request
        locale = negotiate_locale(request.headers.get("Accept-Language"))
        
        if not config:
            raise HTTPException(status_code=404, detail=gettext("Email configuration not found", locale))
        
        # Prevent deletion of default config
        if config.is_default:
            raise HTTPException(status_code=400, detail=gettext("Cannot delete default configuration", locale))
        
        email_repo.delete(config)
        
        return success_response(
            data=None,
            request=request
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/configs/{config_id}/test", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def test_email_config(
    config_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Test email configuration connection"""
    try:
        email_repo = EmailConfigRepository(db)
        config = email_repo.get_by_id(config_id)
        
        # Get locale from request
        locale = negotiate_locale(request.headers.get("Accept-Language"))
        
        if not config:
            raise HTTPException(status_code=404, detail=gettext("Email configuration not found", locale))
        
        result = email_repo.test_connection(config)
        
        return success_response(
            data={
                "connected": result.get("connected", False),
                "error_message": result.get("error_message"),
                "error_details": result.get("error_details")
            },
            request=request
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/configs/{config_id}/activate", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def activate_email_config(
    config_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Activate email configuration"""
    try:
        email_repo = EmailConfigRepository(db)
        config = email_repo.get_by_id(config_id)
        
        # Get locale from request
        locale = negotiate_locale(request.headers.get("Accept-Language"))
        
        if not config:
            raise HTTPException(status_code=404, detail=gettext("Email configuration not found", locale))
        
        success = email_repo.set_active_config(config_id)
        
        if not success:
            raise HTTPException(status_code=500, detail=gettext("Failed to activate configuration", locale))
        
        return success_response(
            data=None,
            request=request
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/configs/{config_id}/set-default", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def set_default_email_config(
    config_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Set email configuration as default"""
    try:
        email_repo = EmailConfigRepository(db)
        config = email_repo.get_by_id(config_id)
        
        # Get locale from request
        locale = negotiate_locale(request.headers.get("Accept-Language"))
        
        if not config:
            raise HTTPException(status_code=404, detail=gettext("Email configuration not found", locale))
        
        success = email_repo.set_default_config(config_id)
        
        if not success:
            raise HTTPException(status_code=500, detail=gettext("Failed to set default configuration", locale))
        
        return success_response(
            data=None,
            request=request
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/send", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def send_email(
    request_data: SendEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user)
):
    """Send email using configured SMTP"""
    try:
        from app.services.email_service import EmailService
        
        email_service = EmailService(db)
        success = email_service.send_email(
            to=request_data.to,
            subject=request_data.subject,
            body=request_data.body,
            html_body=request_data.html_body,
            config_id=request_data.config_id
        )
        
        # Get locale from request
        locale = negotiate_locale(request.headers.get("Accept-Language"))
        
        if not success:
            raise HTTPException(status_code=500, detail=gettext("Failed to send email", locale))
        
        return success_response(
            data={"sent": True},
            request=request
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/configs/{config_id}/test-imap", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def test_imap_email_config(
    config_id: int,
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    email_repo = EmailConfigRepository(db)
    config = email_repo.get_by_id(config_id)
    locale = negotiate_locale(request.headers.get("Accept-Language"))
    if not config:
        raise HTTPException(status_code=404, detail=gettext("Email configuration not found", locale))
    result = email_repo.test_imap_connection(config)
    return success_response(
        data={
            "connected": result.get("connected", False),
            "error_message": result.get("error_message"),
            "error_details": result.get("error_details"),
        },
        request=request,
    )


@router.post("/support/poll", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def poll_support_mailbox_now(
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    from app.services.support.support_mail_worker_ops import poll_support_mailbox

    result = poll_support_mailbox(db)
    return success_response(data=result, request=request)


@router.get("/support/activity", response_model=SuccessResponse)
@require_app_permission("superadmin")
async def support_email_activity(
    request: Request,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_user),
):
    from adapters.db.models.support.email_thread import SupportEmailMessage

    rows = (
        db.query(SupportEmailMessage)
        .order_by(SupportEmailMessage.id.desc())
        .limit(50)
        .all()
    )
    data = [
        {
            "id": row.id,
            "thread_id": row.thread_id,
            "direction": row.direction,
            "from_email": row.from_email,
            "to_email": row.to_email,
            "subject": row.subject,
            "process_status": row.process_status,
            "skip_reason": row.skip_reason,
            "created_at": row.created_at,
            "last_error": row.last_error,
        }
        for row in rows
    ]
    return success_response(data=format_datetime_fields(data, request), request=request)
