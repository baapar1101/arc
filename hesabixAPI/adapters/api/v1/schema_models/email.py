from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from datetime import datetime


class EmailConfigBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Configuration name")
    smtp_host: str = Field(..., min_length=1, max_length=255, description="SMTP host")
    smtp_port: int = Field(..., ge=1, le=65535, description="SMTP port")
    smtp_username: str = Field(..., min_length=1, max_length=255, description="SMTP username")
    smtp_password: str = Field(default="", max_length=255, description="SMTP password")
    use_tls: bool = Field(default=True, description="Use TLS encryption")
    use_ssl: bool = Field(default=False, description="Use SSL encryption")
    from_email: EmailStr = Field(..., description="From email address")
    from_name: str = Field(..., min_length=1, max_length=100, description="From name")
    is_active: bool = Field(default=True, description="Is this configuration active")
    is_default: bool = Field(default=False, description="Is this the default configuration")
    purpose: str = Field(default="transactional", description="transactional or support")
    imap_host: Optional[str] = Field(None, max_length=255)
    imap_port: Optional[int] = Field(None, ge=1, le=65535)
    imap_username: Optional[str] = Field(None, max_length=255)
    imap_password: Optional[str] = Field(None, max_length=255)
    imap_use_ssl: bool = Field(default=True)
    imap_folder: str = Field(default="INBOX", max_length=100)
    imap_sent_folder: str = Field(default="Sent", max_length=100)
    verify_tls: bool = Field(default=True)
    support_enabled: bool = Field(default=False)
    support_category_id: Optional[int] = None
    support_priority_id: Optional[int] = None
    skip_localparts: Optional[str] = None
    skip_addresses: Optional[str] = None
    max_auto_replies_per_thread: int = Field(default=3, ge=0, le=50)
    max_inbound_per_sender_day: int = Field(default=10, ge=0, le=500)
    max_new_threads_per_day: int = Field(default=25, ge=0, le=500)
    poll_seconds: int = Field(default=60, ge=15, le=3600)


class EmailConfigCreate(EmailConfigBase):
    pass


class EmailConfigUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    smtp_host: Optional[str] = Field(None, min_length=1, max_length=255)
    smtp_port: Optional[int] = Field(None, ge=1, le=65535)
    smtp_username: Optional[str] = Field(None, min_length=1, max_length=255)
    smtp_password: Optional[str] = Field(None, min_length=1, max_length=255)
    use_tls: Optional[bool] = None
    use_ssl: Optional[bool] = None
    from_email: Optional[EmailStr] = None
    from_name: Optional[str] = Field(None, min_length=1, max_length=100)
    is_active: Optional[bool] = None
    is_default: Optional[bool] = None
    purpose: Optional[str] = None
    imap_host: Optional[str] = Field(None, max_length=255)
    imap_port: Optional[int] = Field(None, ge=1, le=65535)
    imap_username: Optional[str] = Field(None, max_length=255)
    imap_password: Optional[str] = Field(None, max_length=255)
    imap_use_ssl: Optional[bool] = None
    imap_folder: Optional[str] = Field(None, max_length=100)
    imap_sent_folder: Optional[str] = Field(None, max_length=100)
    verify_tls: Optional[bool] = None
    support_enabled: Optional[bool] = None
    support_category_id: Optional[int] = None
    support_priority_id: Optional[int] = None
    skip_localparts: Optional[str] = None
    skip_addresses: Optional[str] = None
    max_auto_replies_per_thread: Optional[int] = Field(None, ge=0, le=50)
    max_inbound_per_sender_day: Optional[int] = Field(None, ge=0, le=500)
    max_new_threads_per_day: Optional[int] = Field(None, ge=0, le=500)
    poll_seconds: Optional[int] = Field(None, ge=15, le=3600)


class EmailConfigResponse(EmailConfigBase):
    id: int
    created_at: datetime
    updated_at: datetime
    imap_password_set: bool = False
    last_poll_at: Optional[datetime] = None
    last_poll_error: Optional[str] = None

    class Config:
        from_attributes = True


class SendEmailRequest(BaseModel):
    to: EmailStr = Field(..., description="Recipient email address")
    subject: str = Field(..., min_length=1, max_length=255, description="Email subject")
    body: str = Field(..., min_length=1, description="Email body (plain text)")
    html_body: Optional[str] = Field(None, description="Email body (HTML)")
    config_id: Optional[int] = Field(None, description="Specific config ID to use")


class TestConnectionRequest(BaseModel):
    config_id: int = Field(..., description="Configuration ID to test")


def email_config_public_dict(config) -> dict:
    return {
        "id": config.id,
        "name": config.name,
        "smtp_host": config.smtp_host,
        "smtp_port": config.smtp_port,
        "smtp_username": config.smtp_username,
        "smtp_password": "",
        "use_tls": config.use_tls,
        "use_ssl": config.use_ssl,
        "from_email": config.from_email,
        "from_name": config.from_name,
        "is_active": config.is_active,
        "is_default": config.is_default,
        "purpose": getattr(config, "purpose", None) or "transactional",
        "imap_host": getattr(config, "imap_host", None),
        "imap_port": getattr(config, "imap_port", None),
        "imap_username": getattr(config, "imap_username", None),
        "imap_password": "",
        "imap_password_set": bool(getattr(config, "imap_password", None)),
        "imap_use_ssl": bool(getattr(config, "imap_use_ssl", True)),
        "imap_folder": getattr(config, "imap_folder", None) or "INBOX",
        "imap_sent_folder": getattr(config, "imap_sent_folder", None) or "Sent",
        "verify_tls": bool(getattr(config, "verify_tls", True)),
        "support_enabled": bool(getattr(config, "support_enabled", False)),
        "support_category_id": getattr(config, "support_category_id", None),
        "support_priority_id": getattr(config, "support_priority_id", None),
        "skip_localparts": getattr(config, "skip_localparts", None),
        "skip_addresses": getattr(config, "skip_addresses", None),
        "max_auto_replies_per_thread": int(getattr(config, "max_auto_replies_per_thread", None) or 3),
        "max_inbound_per_sender_day": int(getattr(config, "max_inbound_per_sender_day", None) or 10),
        "max_new_threads_per_day": int(getattr(config, "max_new_threads_per_day", None) or 25),
        "poll_seconds": int(getattr(config, "poll_seconds", None) or 60),
        "last_poll_at": getattr(config, "last_poll_at", None),
        "last_poll_error": getattr(config, "last_poll_error", None),
        "created_at": config.created_at,
        "updated_at": config.updated_at,
    }
