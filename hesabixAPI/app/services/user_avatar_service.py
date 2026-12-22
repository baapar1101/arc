"""Normalize a profile photo to a square JPEG."""

from __future__ import annotations

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.responses import ApiError

AVATAR_SIZE = 512
AVATAR_SMALL_SIZE = 256
ALLOWED_AVATAR_MIME = {
	"image/jpeg",
	"image/jpg",
	"image/png",
	"image/gif",
	"image/webp",
	"image/bmp",
	"image/x-ms-bmp",
}


def normalize_avatar_image(content: bytes, mime_type: str | None = None) -> bytes:
	"""Center-crop to a square and resize to a compact JPEG."""
	mime = (mime_type or "").split(";")[0].strip().lower()
	if mime and mime not in ALLOWED_AVATAR_MIME and mime != "application/octet-stream":
		raise ApiError("INVALID_FILE_FORMAT", "INVALID_FILE_FORMAT", http_status=400)
	if not content:
		raise ApiError("INVALID_AVATAR_IMAGE", "INVALID_AVATAR_IMAGE", http_status=400)
	try:
		with Image.open(io.BytesIO(content)) as img:
			img = ImageOps.exif_transpose(img) or img
			img = img.convert("RGB")
			width, height = img.size
			if width < 8 or height < 8:
				raise ApiError("INVALID_AVATAR_IMAGE", "INVALID_AVATAR_IMAGE", http_status=400)
			side = min(width, height)
			left = (width - side) // 2
			top = (height - side) // 2
			img = img.crop((left, top, left + side, top + side))
			img = img.resize((AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)
			buffer = io.BytesIO()
			img.save(buffer, format="JPEG", quality=88, optimize=True)
			return buffer.getvalue()
	except ApiError:
		raise
	except (UnidentifiedImageError, OSError, ValueError):
		raise ApiError("INVALID_AVATAR_IMAGE", "INVALID_AVATAR_IMAGE", http_status=400)
