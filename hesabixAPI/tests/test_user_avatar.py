"""Profile photos are stored as square JPEGs, separate from signatures."""

import io

from PIL import Image

from app.core.responses import ApiError
from app.services.user_avatar_service import AVATAR_SIZE, normalize_avatar_image


def _png_bytes(width: int, height: int, color: tuple[int, int, int] = (20, 80, 160)) -> bytes:
	buffer = io.BytesIO()
	Image.new("RGB", (width, height), color).save(buffer, format="PNG")
	return buffer.getvalue()


def test_normalize_avatar_image_crops_to_square_jpeg():
	result = normalize_avatar_image(_png_bytes(800, 400), "image/png")
	with Image.open(io.BytesIO(result)) as img:
		assert img.format == "JPEG"
		assert img.size == (AVATAR_SIZE, AVATAR_SIZE)


def test_normalize_avatar_image_rejects_non_image():
	try:
		normalize_avatar_image(b"not-an-image", "image/png")
	except ApiError as exc:
		assert exc.code == "INVALID_AVATAR_IMAGE"
	else:
		raise AssertionError("expected invalid image")


def test_normalize_avatar_image_rejects_bad_mime():
	try:
		normalize_avatar_image(_png_bytes(64, 64), "application/pdf")
	except ApiError as exc:
		assert exc.code == "INVALID_FILE_FORMAT"
	else:
		raise AssertionError("expected invalid format")
