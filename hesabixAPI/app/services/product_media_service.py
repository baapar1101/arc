"""گالری عکس کالا و مقصد انتشار هر تصویر."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.core.responses import ApiError

MEDIA_CHANNELS = ("catalog", "woocommerce", "basalam")
MAX_PRODUCT_IMAGES = 12


def _clean_channels(raw: Any, *, default: List[str]) -> List[str]:
	if raw is None:
		return list(default)
	if not isinstance(raw, list):
		raise ApiError("INVALID_PRODUCT_MEDIA", "INVALID_PRODUCT_MEDIA", http_status=400)
	out: List[str] = []
	for item in raw:
		channel = str(item or "").strip().lower()
		if channel in MEDIA_CHANNELS and channel not in out:
			out.append(channel)
	return out


def normalize_product_media(raw: Any) -> Optional[List[Dict[str, Any]]]:
	if raw is None:
		return None
	if not isinstance(raw, list):
		raise ApiError("INVALID_PRODUCT_MEDIA", "INVALID_PRODUCT_MEDIA", http_status=400)
	seen: set[str] = set()
	out: List[Dict[str, Any]] = []
	primary_seen = False
	for item in raw:
		if not isinstance(item, dict):
			raise ApiError("INVALID_PRODUCT_MEDIA", "INVALID_PRODUCT_MEDIA", http_status=400)
		file_id = str(item.get("file_id") or "").strip()
		if not file_id or file_id in seen:
			continue
		if len(file_id) > 64:
			raise ApiError("INVALID_PRODUCT_MEDIA", "INVALID_PRODUCT_MEDIA", http_status=400)
		seen.add(file_id)
		is_primary = bool(item.get("is_primary")) and not primary_seen
		if is_primary:
			primary_seen = True
		out.append(
			{
				"file_id": file_id,
				"is_primary": is_primary,
				"channels": _clean_channels(item.get("channels"), default=list(MEDIA_CHANNELS)),
			}
		)
		if len(out) > MAX_PRODUCT_IMAGES:
			raise ApiError("PRODUCT_MEDIA_TOO_LARGE", "PRODUCT_MEDIA_TOO_LARGE", http_status=400)
	if out and not primary_seen:
		out[0]["is_primary"] = True
	return out


def effective_product_media(product: Any) -> List[Dict[str, Any]]:
	stored = getattr(product, "product_media", None)
	if isinstance(stored, list) and stored:
		normalized = normalize_product_media(stored) or []
		if normalized:
			return normalized
	out: List[Dict[str, Any]] = []
	primary = str(getattr(product, "image_file_id", None) or "").strip()
	if primary:
		out.append({"file_id": primary, "is_primary": True, "channels": list(MEDIA_CHANNELS)})
	gallery = getattr(product, "catalog_gallery_file_ids", None) or []
	if isinstance(gallery, list):
		for raw_id in gallery:
			file_id = str(raw_id or "").strip()
			if not file_id or file_id == primary or any(item["file_id"] == file_id for item in out):
				continue
			out.append({"file_id": file_id, "is_primary": False, "channels": ["catalog"]})
			if len(out) >= MAX_PRODUCT_IMAGES:
				break
	return out


def media_primary_file_id(media: List[Dict[str, Any]]) -> Optional[str]:
	for item in media:
		if item.get("is_primary"):
			return str(item["file_id"])
	return str(media[0]["file_id"]) if media else None


def media_file_ids_for_channel(product: Any, channel: str) -> List[str]:
	wanted = str(channel or "").strip().lower()
	media = effective_product_media(product)
	ordered = sorted(media, key=lambda item: 0 if item.get("is_primary") else 1)
	out: List[str] = []
	for item in ordered:
		if wanted in (item.get("channels") or []) and item["file_id"] not in out:
			out.append(item["file_id"])
	return out


def catalog_gallery_ids_for_public(product: Any) -> List[str]:
	primary = str(getattr(product, "image_file_id", None) or "").strip()
	return [file_id for file_id in media_file_ids_for_channel(product, "catalog") if file_id != primary]


def catalog_cover_enabled(product: Any) -> bool:
	primary = str(getattr(product, "image_file_id", None) or "").strip()
	if not primary:
		return False
	return primary in media_file_ids_for_channel(product, "catalog")


def legacy_fields_from_media(media: List[Dict[str, Any]]) -> Dict[str, Any]:
	primary = media_primary_file_id(media)
	gallery = [
		item["file_id"]
		for item in media
		if item["file_id"] != primary and "catalog" in (item.get("channels") or [])
	]
	return {
		"image_file_id": primary,
		"catalog_gallery_file_ids": gallery or None,
		"product_media": media or None,
	}


def product_media_payload(product: Any) -> Dict[str, Any]:
	business_id = int(getattr(product, "business_id", 0) or 0)
	media = []
	for item in effective_product_media(product):
		file_id = item["file_id"]
		media.append(
			{
				**item,
				"image_url": f"/api/v1/business/{business_id}/storage/files/{file_id}/download",
				"thumbnail_url": f"/api/v1/business/{business_id}/storage/files/{file_id}/thumbnail?size=small",
			}
		)
	woo_ids = media_file_ids_for_channel(product, "woocommerce")
	return {
		"product_media": media,
		"woocommerce_images": [
			{
				"file_id": file_id,
				"image_url": f"/api/v1/business/{business_id}/storage/files/{file_id}/download",
			}
			for file_id in woo_ids
		],
	}
