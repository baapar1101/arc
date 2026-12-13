"""استخراج و دانلود فایل صوتی/تصویری از پیام تلگرام یا بله."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

IMAGE_MIME_PREFIXES = ("image/",)
IMAGE_NAME_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
DOCUMENT_MIME_PREFIXES = (
	"application/pdf",
	"application/msword",
	"application/vnd.ms-excel",
	"application/vnd.ms-powerpoint",
	"application/vnd.openxmlformats-officedocument",
	"text/csv",
	"text/plain",
)
DOCUMENT_NAME_SUFFIXES = (
	".pdf",
	".doc",
	".docx",
	".xls",
	".xlsx",
	".csv",
	".txt",
	".ods",
	".odt",
)
MAX_DOWNLOAD_BYTES = 8 * 1024 * 1024
PREFERRED_PHOTO_BYTES = 1_500_000


@dataclass(frozen=True)
class MessengerMedia:
	kind: str
	file_id: str
	mime: Optional[str] = None
	filename: Optional[str] = None
	file_size: Optional[int] = None
	caption: str = ""


def _caption(message: dict[str, Any]) -> str:
	return (message.get("caption") or message.get("text") or "").strip()


def _is_image_document(doc: dict[str, Any] | None) -> bool:
	if not isinstance(doc, dict) or not doc.get("file_id"):
		return False
	mime = str(doc.get("mime_type") or "").lower()
	if mime.startswith(IMAGE_MIME_PREFIXES):
		return True
	name = str(doc.get("file_name") or "").lower()
	return any(name.endswith(suf) for suf in IMAGE_NAME_SUFFIXES)


def _is_office_document(doc: dict[str, Any] | None) -> bool:
	if not isinstance(doc, dict) or not doc.get("file_id"):
		return False
	mime = str(doc.get("mime_type") or "").lower()
	if any(mime.startswith(prefix) for prefix in DOCUMENT_MIME_PREFIXES):
		return True
	name = str(doc.get("file_name") or "").lower()
	return any(name.endswith(suf) for suf in DOCUMENT_NAME_SUFFIXES)


def _pick_photo(photos: Any) -> dict[str, Any] | None:
	if not isinstance(photos, list) or not photos:
		return None
	usable = [p for p in photos if isinstance(p, dict) and p.get("file_id")]
	if not usable:
		return None
	under_cap = [
		p for p in usable
		if isinstance(p.get("file_size"), int) and int(p["file_size"]) <= PREFERRED_PHOTO_BYTES
	]
	return under_cap[-1] if under_cap else usable[-1]


def extract_messenger_media(message: dict[str, Any] | None) -> MessengerMedia | None:
	"""اولویت: صوت، سپس عکس، سپس سند تصویری."""
	msg = message or {}
	caption = _caption(msg)

	voice = msg.get("voice")
	if isinstance(voice, dict) and voice.get("file_id"):
		return MessengerMedia(
			kind="voice",
			file_id=str(voice["file_id"]),
			mime=str(voice.get("mime_type") or "audio/ogg"),
			filename="voice.ogg",
			file_size=voice.get("file_size"),
			caption=caption,
		)

	audio = msg.get("audio")
	if isinstance(audio, dict) and audio.get("file_id"):
		name = str(audio.get("file_name") or "audio.ogg")
		return MessengerMedia(
			kind="audio",
			file_id=str(audio["file_id"]),
			mime=str(audio.get("mime_type") or "audio/ogg"),
			filename=name,
			file_size=audio.get("file_size"),
			caption=caption,
		)

	photo = _pick_photo(msg.get("photo"))
	if photo:
		return MessengerMedia(
			kind="photo",
			file_id=str(photo["file_id"]),
			mime="image/jpeg",
			filename="invoice.jpg",
			file_size=photo.get("file_size"),
			caption=caption,
		)

	doc = msg.get("document")
	if _is_image_document(doc if isinstance(doc, dict) else None):
		assert isinstance(doc, dict)
		name = str(doc.get("file_name") or "image.jpg")
		return MessengerMedia(
			kind="document_image",
			file_id=str(doc["file_id"]),
			mime=str(doc.get("mime_type") or "image/jpeg"),
			filename=name,
			file_size=doc.get("file_size"),
			caption=caption,
		)
	if _is_office_document(doc if isinstance(doc, dict) else None):
		assert isinstance(doc, dict)
		name = str(doc.get("file_name") or "document.pdf")
		return MessengerMedia(
			kind="document",
			file_id=str(doc["file_id"]),
			mime=str(doc.get("mime_type") or "application/octet-stream"),
			filename=name,
			file_size=doc.get("file_size"),
			caption=caption,
		)
	return None


def should_route_message_to_ai(message: dict[str, Any] | None) -> bool:
	from app.services.messenger_ai_channel import should_route_text_to_ai

	msg = message or {}
	media = extract_messenger_media(msg)
	if media is not None:
		return True
	plain = (msg.get("text") or msg.get("caption") or "").strip()
	return should_route_text_to_ai(plain)


def guess_image_mime(media: MessengerMedia) -> str:
	mime = (media.mime or "").lower()
	if mime.startswith("image/"):
		return mime
	name = (media.filename or "").lower()
	if name.endswith(".png"):
		return "image/png"
	if name.endswith(".webp"):
		return "image/webp"
	return "image/jpeg"


def download_bot_file(provider: Any, file_id: str) -> tuple[bytes, str]:
	"""دانلود فایل ربات. خروجی: (bytes, file_path)."""
	get_file = getattr(provider, "get_file", None)
	download = getattr(provider, "download_file", None)
	if not callable(get_file) or not callable(download):
		raise RuntimeError("provider_missing_file_api")
	info = get_file(str(file_id)) or {}
	path = str(info.get("file_path") or "").strip()
	if not path:
		raise RuntimeError("file_path_missing")
	data = download(path)
	if not isinstance(data, (bytes, bytearray)) or not data:
		raise RuntimeError("empty_file")
	if len(data) > MAX_DOWNLOAD_BYTES:
		raise RuntimeError("file_too_large")
	return bytes(data), path
