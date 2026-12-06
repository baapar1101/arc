"""SMTP/IMAP secret helpers: encrypt at rest, host allow-list, folder sanitize."""

from __future__ import annotations

import ipaddress
import re
import socket

from app.services.ai.encryption import decrypt_api_key, encrypt_api_key

_METADATA_HOSTS = frozenset(
    {
        "169.254.169.254",
        "metadata.google.internal",
        "metadata.google.com",
        "metadata.goog",
        "instance-data",
    }
)
_FOLDER_OK = re.compile(r"^[A-Za-z0-9._/\- ]{1,100}$")


def encrypt_mail_secret(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    return encrypt_api_key(text)


def decrypt_mail_secret(value: str | None) -> str:
    text = value or ""
    if not text:
        return ""
    decrypted = decrypt_api_key(text)
    if decrypted is not None:
        return decrypted
    return text


def smtp_password_plain(config) -> str:
    return decrypt_mail_secret(getattr(config, "smtp_password", None))


def imap_password_plain(config) -> str:
    stored = getattr(config, "imap_password", None) or getattr(config, "smtp_password", None)
    return decrypt_mail_secret(stored)


def sanitize_imap_folder(value: str | None, default: str = "INBOX") -> str:
    text = (value or "").strip() or default
    if any(ch in text for ch in "\r\n\x00\"\\"):
        return default
    if not _FOLDER_OK.match(text):
        return default
    return text


def _ip_is_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip.is_link_local:
        return True
    return str(ip) in _METADATA_HOSTS


def is_blocked_mail_host(host: str | None) -> bool:
    h = (host or "").strip().lower().rstrip(".")
    if not h:
        return False
    if h in _METADATA_HOSTS:
        return True
    try:
        return _ip_is_blocked(ipaddress.ip_address(h))
    except ValueError:
        return False


def assert_mail_host_allowed(host: str | None) -> None:
    h = (host or "").strip()
    if not h:
        raise RuntimeError("mail host is required")
    if is_blocked_mail_host(h):
        raise RuntimeError("mail host is not allowed")
    try:
        infos = socket.getaddrinfo(h, None)
    except socket.gaierror:
        return
    for info in infos:
        addr = info[4][0] if info[4] else ""
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if _ip_is_blocked(ip):
            raise RuntimeError("mail host resolves to a blocked address")


def redact_mail_error(text: str | None, config) -> str:
    out = str(text or "")
    secrets = [
        smtp_password_plain(config),
        imap_password_plain(config),
        getattr(config, "smtp_password", None) or "",
        getattr(config, "imap_password", None) or "",
        getattr(config, "smtp_username", None) or "",
        getattr(config, "imap_username", None) or "",
    ]
    for secret in secrets:
        if secret and len(str(secret)) >= 3:
            out = out.replace(str(secret), "***")
    return out[:500]
