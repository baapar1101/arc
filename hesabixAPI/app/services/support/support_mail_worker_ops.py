"""IMAP poll cycle for the support mailbox."""

from __future__ import annotations

import imaplib
import logging
import ssl
from datetime import datetime

from sqlalchemy.orm import Session

from adapters.db.models.email_config import EmailConfig
from app.services.mail_secrets import (
    assert_mail_host_allowed,
    imap_password_plain,
    redact_mail_error,
    sanitize_imap_folder,
)
from app.services.support.support_mail_service import active_support_mailbox, ingest_raw_message

logger = logging.getLogger(__name__)


def _ssl_context(verify: bool) -> ssl.SSLContext:
    if verify:
        return ssl.create_default_context()
    return ssl._create_unverified_context()


def _imap_connect(config: EmailConfig) -> imaplib.IMAP4:
    host = (config.imap_host or "").strip()
    assert_mail_host_allowed(host)
    port = int(config.imap_port or (993 if config.imap_use_ssl else 143))
    username = config.imap_username or config.smtp_username
    password = imap_password_plain(config)
    context = _ssl_context(bool(config.verify_tls))
    if config.imap_use_ssl:
        client = imaplib.IMAP4_SSL(host, port, ssl_context=context)
    else:
        client = imaplib.IMAP4(host, port)
        client.starttls(ssl_context=context)
    client.login(username, password)
    return client


def _uidvalidity_of(client: imaplib.IMAP4) -> str:
    values = client.untagged_responses.get("UIDVALIDITY") or []
    if not values:
        return ""
    raw = values[-1]
    if isinstance(raw, bytes):
        return raw.decode(errors="replace").strip()
    return str(raw).strip()


def _search_uids(client: imaplib.IMAP4, config: EmailConfig) -> list[bytes]:
    folder = sanitize_imap_folder(config.imap_folder)
    status, data = client.select(folder)
    if status != "OK":
        raise RuntimeError(f"cannot select {folder}")
    uidvalidity = _uidvalidity_of(client)
    if uidvalidity and config.imap_uidvalidity and uidvalidity != config.imap_uidvalidity:
        logger.warning(
            "IMAP UIDVALIDITY changed for config %s (%s -> %s); resetting cursor",
            config.id,
            config.imap_uidvalidity,
            uidvalidity,
        )
        config.imap_last_uid = 0
    if uidvalidity:
        config.imap_uidvalidity = uidvalidity
    last_uid = int(config.imap_last_uid or 0)
    if last_uid <= 0:
        status, data = client.uid("SEARCH", None, "UNSEEN")
    else:
        status, data = client.uid("SEARCH", None, f"UID {last_uid + 1}:*")
    if status != "OK" or not data or not data[0]:
        return []
    uids = [uid for uid in data[0].split() if uid]
    if last_uid > 0:
        uids = [uid for uid in uids if int(uid) > last_uid]
    return uids


def poll_support_mailbox(db: Session) -> dict:
    config = active_support_mailbox(db)
    if config is None:
        return {"polled": False, "reason": "no-active-support-mailbox", "processed": 0}
    processed = 0
    errors = 0
    client = None
    try:
        client = _imap_connect(config)
        uids = _search_uids(client, config)
        max_uid = int(config.imap_last_uid or 0)
        for uid in uids:
            try:
                status, fetched = client.uid("FETCH", uid, "(RFC822)")
                if status != "OK" or not fetched or not isinstance(fetched[0], tuple):
                    continue
                raw = fetched[0][1]
                ingest_raw_message(db, raw, config, imap_uid=uid.decode(errors="replace"))
                client.uid("STORE", uid, "+FLAGS", "(\\Seen \\Answered)")
                processed += 1
                max_uid = max(max_uid, int(uid))
            except Exception:
                errors += 1
                logger.exception("support mail uid %s failed", uid)
        config.imap_last_uid = max_uid
        config.last_poll_at = datetime.utcnow()
        config.last_poll_error = None if errors == 0 else f"{errors} message(s) failed"
        db.commit()
        return {"polled": True, "processed": processed, "errors": errors, "config_id": config.id}
    except Exception as exc:
        logger.exception("support mailbox poll failed")
        config.last_poll_at = datetime.utcnow()
        config.last_poll_error = redact_mail_error(str(exc), config)
        db.commit()
        return {"polled": False, "reason": str(exc), "processed": processed, "errors": errors + 1}
    finally:
        if client is not None:
            try:
                client.logout()
            except Exception:
                pass
