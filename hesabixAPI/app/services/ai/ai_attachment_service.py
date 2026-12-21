"""پیوست فایل گفت‌وگوی AI: تصویر، سند اداری و متن."""
from __future__ import annotations

import base64
import io
import logging
import re
import zipfile
from typing import Any, Dict, List, Optional, Tuple
from xml.etree import ElementTree

from sqlalchemy.orm import Session

from adapters.db.models.ai_chat_attachment import AIChatAttachment
from app.core.responses import ApiError

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_EXTRACTED_CHARS = 20_000
MAX_ATTACHMENTS_PER_SESSION = 10
MAX_IMAGE_EDGE = 1600

TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".log", ".xml", ".html", ".htm"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xlsm"}
ALLOWED_EXTENSIONS = TEXT_EXTENSIONS | IMAGE_EXTENSIONS | DOCUMENT_EXTENSIONS

IMAGE_MIME_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


def _extension(filename: str) -> str:
    if "." not in filename:
        return ""
    return filename[filename.rfind(".") :].lower()


def attachment_kind(filename: str, mime_type: Optional[str] = None) -> str:
    ext = _extension(filename)
    mime = (mime_type or "").lower()
    if ext in IMAGE_EXTENSIONS or mime.startswith("image/"):
        return "image"
    if ext in DOCUMENT_EXTENSIONS or mime in {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }:
        return "document"
    return "text"


def _clip_text(text: str) -> str:
    text = re.sub(r"\s+\n", "\n", (text or "").strip())
    if len(text) > MAX_EXTRACTED_CHARS:
        return text[:MAX_EXTRACTED_CHARS] + "\n… [متن کوتاه شد]"
    return text


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "cp1256", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ApiError("ENCODING_ERROR", "ENCODING_ERROR", http_status=400)


def _pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        reader = PdfReader(io.BytesIO(data))
        parts = []
        for page in reader.pages[:40]:
            parts.append(page.extract_text() or "")
        return "\n".join(parts)
    except Exception as exc:
        logger.warning("PDF parse failed: %s", exc)
        raise ApiError("PDF_PARSE_ERROR", "PDF_PARSE_ERROR", http_status=400) from exc


def _docx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("word/document.xml")
    except Exception as exc:
        raise ApiError("UNSUPPORTED_FILE_TYPE", "UNSUPPORTED_FILE_TYPE", http_status=400) from exc
    root = ElementTree.fromstring(xml)
    texts = [
        (node.text or "")
        for node in root.iter()
        if node.tag.endswith("}t") and node.text
    ]
    return "\n".join(texts)


def _xlsx_text(data: bytes) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ApiError("UNSUPPORTED_FILE_TYPE", "UNSUPPORTED_FILE_TYPE", http_status=400) from exc
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ApiError("UNSUPPORTED_FILE_TYPE", "UNSUPPORTED_FILE_TYPE", http_status=400) from exc
    lines: List[str] = []
    try:
        for sheet in workbook.worksheets[:8]:
            lines.append(f"# {sheet.title}")
            for index, row in enumerate(sheet.iter_rows(values_only=True)):
                if index >= 200:
                    lines.append("…")
                    break
                cells = ["" if cell is None else str(cell) for cell in row]
                if any(cell.strip() for cell in cells):
                    lines.append("\t".join(cells))
    finally:
        workbook.close()
    return "\n".join(lines)


def extract_text_from_bytes(filename: str, data: bytes, mime_type: Optional[str] = None) -> str:
    ext = _extension(filename)
    mime = (mime_type or "").lower()
    kind = attachment_kind(filename, mime_type)

    if kind == "image":
        return f"[تصویر پیوست‌شده: {filename}]"
    if ext == ".pdf" or mime == "application/pdf":
        text = _pdf_text(data)
        text = _clip_text(text)
        return text or f"[PDF پیوست‌شده: {filename}]"
    if ext == ".docx" or mime.endswith("wordprocessingml.document"):
        text = _clip_text(_docx_text(data))
        return text or f"[سند Word پیوست‌شده: {filename}]"
    if ext in {".xlsx", ".xlsm"} or mime.endswith("spreadsheetml.sheet"):
        text = _clip_text(_xlsx_text(data))
        return text or f"[جدول Excel پیوست‌شده: {filename}]"
    if ext in TEXT_EXTENSIONS or mime.startswith("text/"):
        text = _clip_text(_decode_text(data))
        if not text:
            raise ApiError("EMPTY_FILE", "EMPTY_FILE", http_status=400)
        return text
    raise ApiError("UNSUPPORTED_FILE_TYPE", "UNSUPPORTED_FILE_TYPE", http_status=400)


def prepare_image_for_model(data: bytes, mime_type: Optional[str] = None) -> Tuple[bytes, str]:
    mime = (mime_type or "image/jpeg").lower()
    if mime == "image/jpg":
        mime = "image/jpeg"
    try:
        from PIL import Image

        image = Image.open(io.BytesIO(data))
        image.load()
        if image.mode not in {"RGB", "L"}:
            image = image.convert("RGB")
            mime = "image/jpeg"
        image.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE))
        out = io.BytesIO()
        fmt = "PNG" if mime == "image/png" else "JPEG"
        if fmt == "JPEG" and image.mode != "RGB":
            image = image.convert("RGB")
        image.save(out, format=fmt, quality=85)
        return out.getvalue(), "image/png" if fmt == "PNG" else "image/jpeg"
    except Exception:
        return data, mime if mime.startswith("image/") else "image/jpeg"


def create_attachment(
    db: Session,
    session_id: int,
    user_id: int,
    filename: str,
    file_bytes: bytes,
    mime_type: Optional[str] = None,
) -> AIChatAttachment:
    if not file_bytes:
        raise ApiError("EMPTY_FILE", "EMPTY_FILE", http_status=400)
    if len(file_bytes) > MAX_FILE_BYTES:
        raise ApiError("FILE_TOO_LARGE", "FILE_TOO_LARGE", http_status=400)

    ext = _extension(filename)
    mime = (mime_type or "").lower()
    if ext not in ALLOWED_EXTENSIONS and not mime.startswith("image/") and not mime.startswith("text/"):
        raise ApiError("UNSUPPORTED_FILE_TYPE", "UNSUPPORTED_FILE_TYPE", http_status=400)

    count = (
        db.query(AIChatAttachment)
        .filter(
            AIChatAttachment.session_id == session_id,
            AIChatAttachment.source != "assistant",
        )
        .count()
    )
    if count >= MAX_ATTACHMENTS_PER_SESSION:
        raise ApiError("TOO_MANY_ATTACHMENTS", "TOO_MANY_ATTACHMENTS", http_status=400)

    kind = attachment_kind(filename, mime_type)
    text = extract_text_from_bytes(filename, file_bytes, mime_type)
    stored_mime = mime_type
    if kind == "image" and not stored_mime:
        stored_mime = IMAGE_MIME_BY_EXT.get(ext, "image/jpeg")
    row = AIChatAttachment(
        session_id=session_id,
        user_id=user_id,
        filename=filename[:512],
        mime_type=stored_mime,
        extracted_text=text,
        char_count=len(text),
        file_bytes=file_bytes,
        size_bytes=len(file_bytes),
        kind=kind,
        source="user",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_session_attachments(db: Session, session_id: int) -> List[AIChatAttachment]:
    return (
        db.query(AIChatAttachment)
        .filter(AIChatAttachment.session_id == session_id)
        .order_by(AIChatAttachment.created_at.asc())
        .all()
    )


def get_session_attachment(
    db: Session, session_id: int, attachment_id: int, user_id: int
) -> Optional[AIChatAttachment]:
    row = (
        db.query(AIChatAttachment)
        .filter(
            AIChatAttachment.id == attachment_id,
            AIChatAttachment.session_id == session_id,
        )
        .first()
    )
    if not row or row.user_id != user_id:
        return None
    return row


def delete_attachment(db: Session, attachment_id: int, user_id: int) -> bool:
    row = db.query(AIChatAttachment).filter(AIChatAttachment.id == attachment_id).first()
    if not row or row.user_id != user_id:
        return False
    db.delete(row)
    db.commit()
    return True


def attachment_to_dict(row: AIChatAttachment, include_text: bool = False) -> Dict[str, Any]:
    kind = row.kind or attachment_kind(row.filename, row.mime_type)
    d: Dict[str, Any] = {
        "id": row.id,
        "session_id": row.session_id,
        "filename": row.filename,
        "mime_type": row.mime_type,
        "char_count": row.char_count,
        "size_bytes": row.size_bytes or 0,
        "kind": kind,
        "is_image": kind == "image",
        "has_file": bool(row.file_bytes),
        "source": row.source or "user",
        "message_id": row.message_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    if include_text:
        d["extracted_text"] = row.extracted_text
    return d


def format_attachments_for_prompt(db: Session, session_id: int, max_chars: int = 12_000) -> str:
    rows = [
        row
        for row in list_session_attachments(db, session_id)
        if (row.source or "user") != "assistant"
    ]
    if not rows:
        return ""

    parts: List[str] = []
    used = 0
    for row in rows:
        kind = row.kind or attachment_kind(row.filename, row.mime_type)
        header = f"\n[پیوست: {row.filename} | نوع: {kind} | شناسه: {row.id}]\n"
        body = row.extracted_text or ""
        if kind == "image":
            body = (
                "این فایل تصویر است و همراه همین پیام به صورت تصویر برای دیدن ارسال شده. "
                "محتوای بصری را بررسی کن."
            )
        chunk = header + body
        if used + len(chunk) > max_chars:
            remaining = max_chars - used - len(header) - 20
            if remaining > 100:
                parts.append(header + body[:remaining] + "…")
            break
        parts.append(chunk)
        used += len(chunk)

    return (
        "\n\n--- پیوست‌های این گفت‌وگو (برای پاسخ به سوالات مرتبط استفاده کن) ---"
        + "".join(parts)
        + "\nاگر کاربر خواست فایل را در تلگرام، بله یا ایمیل بفرستی از ابزار send_chat_file استفاده کن."
    )


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str) and item.strip():
                parts.append(item.strip())
            elif isinstance(item, dict):
                text = str(item.get("text") or "").strip()
                if text:
                    parts.append(text)
        return "\n".join(parts)
    return str(content or "")


def apply_session_attachments_to_messages(
    db: Session,
    session_id: Optional[int],
    messages: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if not session_id or not messages:
        return messages
    rows = [
        row
        for row in list_session_attachments(db, int(session_id))
        if row.file_bytes and (row.source or "user") != "assistant"
    ]
    if not rows:
        return messages

    last_user = None
    for message in reversed(messages):
        if message.get("role") == "user":
            last_user = message
            break
    if last_user is None:
        return messages

    existing = last_user.get("content")
    parts: List[Dict[str, Any]] = []
    if isinstance(existing, list):
        parts.extend(item for item in existing if isinstance(item, dict))
        if not any(item.get("type") == "text" for item in parts):
            text = _content_text(existing)
            if text:
                parts.insert(0, {"type": "text", "text": text})
    else:
        text = _content_text(existing) or "پیوست‌های این پیام را بررسی کن."
        parts.append({"type": "text", "text": text})

    for row in rows:
        data = bytes(row.file_bytes or b"")
        if not data:
            continue
        kind = row.kind or attachment_kind(row.filename, row.mime_type)
        if kind == "image":
            prepared, mime = prepare_image_for_model(data, row.mime_type)
            b64 = base64.b64encode(prepared).decode("ascii")
            parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{b64}"},
                }
            )
        else:
            mime = row.mime_type or "application/octet-stream"
            parts.append(
                {
                    "type": "file",
                    "file": {
                        "filename": row.filename,
                        "mime": mime,
                        "data": base64.b64encode(data).decode("ascii"),
                    },
                }
            )
    last_user["content"] = parts
    return messages
