"""Pure helpers for inbound support mail (no database, no IMAP)."""

from __future__ import annotations

import email
import hashlib
import re
from dataclasses import dataclass
from email.header import decode_header, make_header
from email.message import Message as EmailMessage
from email.utils import parseaddr
from typing import Iterable, Optional

DEFAULT_SKIP_LOCALPARTS = frozenset(
    {
        "noreply",
        "no-reply",
        "noreplay",
        "mailer-daemon",
        "postmaster",
        "abuse",
        "hostmaster",
        "bounce",
        "bounces",
        "notifications",
        "notification",
        "root",
        "cron",
    }
)
SYSTEM_SENDER_LOCALPARTS = frozenset(
    {"noreply", "no-reply", "noreplay", "mailer-daemon", "notifications", "notification"}
)
MAX_BODY = 12000
MAX_RAW_MESSAGE = 512_000
MAX_PART_BYTES = 64_000


@dataclass(frozen=True)
class ParsedMail:
    message_id: str
    in_reply_to: str
    references: list[str]
    from_email: str
    from_name: str
    reply_to_email: str
    subject: str
    body: str
    auto_submitted: str
    precedence: str
    list_id: str
    list_unsubscribe: str
    hesabix_auto_reply: str
    authentication_results: str
    auth_failed: bool
    skip_reason: Optional[str]
    peer_email: str
    peer_name: str


def decode_mime(value: str | None) -> str:
    if not value:
        return ""
    try:
        text = str(make_header(decode_header(value)))
    except Exception:
        text = value
    return sanitize_header(text)


def sanitize_header(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())


def normalize_email(value: str | None) -> str:
    return (value or "").strip().lower()


def strip_html(value: str) -> str:
    value = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", value)
    value = re.sub(r"(?i)<br\s*/?>", "\n", value)
    value = re.sub(r"(?i)</p>", "\n", value)
    value = re.sub(r"(?s)<[^>]+>", " ", value)
    return re.sub(r"[ \t]+\n", "\n", value)


def plain_body(message: EmailMessage, max_body: int = MAX_BODY) -> str:
    if message.is_multipart():
        plain = None
        html = None
        for part in message.walk():
            if part.get_content_maintype() == "multipart":
                continue
            disposition = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            charset = part.get_content_charset() or "utf-8"
            payload = part.get_payload(decode=True) or b""
            if len(payload) > MAX_PART_BYTES:
                payload = payload[:MAX_PART_BYTES]
            text = payload.decode(charset, errors="replace")
            subtype = part.get_content_subtype()
            if subtype == "plain" and plain is None:
                plain = text
            elif subtype == "html" and html is None:
                html = text
        body = plain if plain is not None else strip_html(html or "")
    else:
        charset = message.get_content_charset() or "utf-8"
        payload = message.get_payload(decode=True) or b""
        if len(payload) > MAX_PART_BYTES:
            payload = payload[:MAX_PART_BYTES]
        text = payload.decode(charset, errors="replace")
        if message.get_content_subtype() == "html":
            body = strip_html(text)
        else:
            body = text
    body = body.strip()
    if len(body) > max_body:
        body = body[:max_body] + "\n…"
    return body


def _addr(header_value: str | None) -> tuple[str, str]:
    name, address = parseaddr(header_value or "")
    return decode_mime(name), normalize_email(address)


def _localpart(address: str) -> str:
    if "@" not in address:
        return address
    return address.split("@", 1)[0]


def _token_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in sanitize_header(value).split() if part.strip()]


def canonical_message_id(raw_id: str | None, fallback_raw: bytes | None = None) -> str:
    mid = sanitize_header(raw_id)
    if mid:
        return mid
    digest = hashlib.sha256(fallback_raw or b"").hexdigest()
    return f"sha256:{digest}"


def strip_subject_re(subject: str) -> str:
    text = decode_mime(subject)
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"^(re|fw|fwd|aw|sv)\s*:\s*", "", text, flags=re.IGNORECASE).strip()
    return text


def authentication_failed(header: str | None) -> bool:
    text = (header or "").strip().lower()
    if not text:
        return False
    if "dmarc=fail" in text or "dmarc=reject" in text:
        return True
    if "spf=fail" in text and "dkim=fail" in text:
        return True
    return False


def resolve_peer(
    from_email: str,
    from_name: str,
    reply_to_email: str,
    *,
    mailbox: str,
) -> tuple[str, str]:
    """Identity is From. Reply-To is used only when From is our own mailbox."""
    mailbox_n = normalize_email(mailbox)
    from_n = normalize_email(from_email)
    reply_n = normalize_email(reply_to_email)
    if from_n == mailbox_n and reply_n and reply_n != mailbox_n:
        return reply_n, from_name
    if from_n and from_n != mailbox_n:
        return from_n, from_name
    if reply_n and reply_n != mailbox_n:
        return reply_n, from_name
    return "", from_name


def skip_reason_for(
    *,
    auto_submitted: str,
    hesabix_auto_reply: str,
    precedence: str,
    list_id: str,
    list_unsubscribe: str,
    from_email: str,
    reply_to_email: str,
    subject: str,
    mailbox: str,
    skip_localparts: Iterable[str] = DEFAULT_SKIP_LOCALPARTS,
    skip_addresses: Iterable[str] = (),
) -> Optional[str]:
    auto = (auto_submitted or "").strip().lower()
    if auto and auto != "no":
        return f"auto-submitted:{auto}"
    if (hesabix_auto_reply or "").strip():
        return "own-auto-reply"
    prec = (precedence or "").strip().lower()
    if prec in {"bulk", "list", "junk"}:
        return f"precedence:{prec}"
    if (list_id or "").strip() or (list_unsubscribe or "").strip():
        return "mailing-list"
    skip_lp = {item.strip().lower() for item in skip_localparts if item}
    skip_addr = {normalize_email(item) for item in skip_addresses if item}
    mailbox_n = normalize_email(mailbox)
    from_n = normalize_email(from_email)
    reply_n = normalize_email(reply_to_email)
    if from_n == mailbox_n and (not reply_n or reply_n == mailbox_n):
        return "from-self"
    identity_email, _ = resolve_peer(from_n, "", reply_n, mailbox=mailbox_n)
    if identity_email in skip_addr:
        return f"skip-address:{identity_email}"
    local = _localpart(identity_email or from_n)
    if local in skip_lp:
        return f"automated-sender:{local}"
    if from_n in skip_addr:
        return f"skip-address:{from_n}"
    if _localpart(from_n) in skip_lp:
        return f"automated-sender:{_localpart(from_n)}"
    if (subject or "").lower().startswith("cron "):
        return "cron"
    if not identity_email or "@" not in identity_email:
        return "no-sender"
    return None


def parse_rfc822(
    raw: bytes,
    *,
    mailbox: str,
    skip_localparts: Iterable[str] = DEFAULT_SKIP_LOCALPARTS,
    skip_addresses: Iterable[str] = (),
) -> ParsedMail:
    incoming = email.message_from_bytes(raw)
    from_name, from_email = _addr(incoming.get("From"))
    _reply_name, reply_to_email = _addr(incoming.get("Reply-To"))
    subject = decode_mime(incoming.get("Subject"))
    message_id = canonical_message_id(incoming.get("Message-ID"), raw)
    in_reply_to = sanitize_header(incoming.get("In-Reply-To"))
    references = _token_list(incoming.get("References"))
    auto_submitted = (incoming.get("Auto-Submitted") or "").strip()
    precedence = (incoming.get("Precedence") or "").strip()
    list_id = (incoming.get("List-Id") or "").strip()
    list_unsubscribe = (incoming.get("List-Unsubscribe") or "").strip()
    hesabix_auto_reply = (incoming.get("X-Hesabix-Auto-Reply") or "").strip()
    authentication_results = (incoming.get("Authentication-Results") or "").strip()
    auth_failed = authentication_failed(authentication_results)
    reason = skip_reason_for(
        auto_submitted=auto_submitted,
        hesabix_auto_reply=hesabix_auto_reply,
        precedence=precedence,
        list_id=list_id,
        list_unsubscribe=list_unsubscribe,
        from_email=from_email,
        reply_to_email=reply_to_email,
        subject=subject,
        mailbox=mailbox,
        skip_localparts=skip_localparts,
        skip_addresses=skip_addresses,
    )
    peer_email, peer_name = resolve_peer(from_email, from_name, reply_to_email, mailbox=mailbox)
    body = "" if reason else plain_body(incoming)
    if not reason and not body:
        reason = "empty-body"
    return ParsedMail(
        message_id=message_id,
        in_reply_to=in_reply_to,
        references=references,
        from_email=from_email,
        from_name=from_name,
        reply_to_email=reply_to_email,
        subject=subject,
        body=body,
        auto_submitted=auto_submitted,
        precedence=precedence,
        list_id=list_id,
        list_unsubscribe=list_unsubscribe,
        hesabix_auto_reply=hesabix_auto_reply,
        authentication_results=authentication_results,
        auth_failed=auth_failed,
        skip_reason=reason,
        peer_email=peer_email,
        peer_name=peer_name,
    )
