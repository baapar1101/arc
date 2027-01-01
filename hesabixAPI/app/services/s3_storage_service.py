"""S3-compatible object storage (ParsPack cloud storage and similar)."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_PARSPACK_HOST_RE = re.compile(r"^(c[0-9]+)\.parspack\.net$", re.IGNORECASE)
_AUTH_ERROR_CODES = {
	"InvalidAccessKeyId",
	"SignatureDoesNotMatch",
	"InvalidToken",
	"AuthorizationHeaderMalformed",
	"InvalidSecurity",
	"ExpiredToken",
}
_ACCESS_ERROR_CODES = {
	"AccessDenied",
	"AllAccessDisabled",
	"AccountProblem",
}


def _utcnow_iso() -> str:
	return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()


def normalize_endpoint_url(raw: str) -> str:
	value = (raw or "").strip()
	if not value:
		return ""
	if "://" not in value:
		value = "https://" + value
	parsed = urlparse(value)
	if parsed.scheme not in ("http", "https") or not parsed.netloc:
		raise ValueError("آدرس Endpoint نامعتبر است")
	path = parsed.path.rstrip("/")
	return f"{parsed.scheme}://{parsed.netloc}{path}"


def endpoint_hostname(endpoint_url: str) -> str:
	parsed = urlparse(normalize_endpoint_url(endpoint_url) if endpoint_url else "")
	return (parsed.hostname or "").strip()


def derive_bucket_name(endpoint_url: str, bucket: str | None = None) -> str:
	explicit = (bucket or "").strip()
	if explicit:
		return explicit
	host = endpoint_hostname(endpoint_url)
	match = _PARSPACK_HOST_RE.match(host)
	if match:
		return match.group(1)
	return ""


def normalize_s3_config(config_data: dict[str, Any] | None) -> dict[str, Any]:
	raw = dict(config_data or {})
	endpoint = normalize_endpoint_url(str(raw.get("endpoint_url") or raw.get("endpoint") or ""))
	bucket = derive_bucket_name(endpoint, str(raw.get("bucket") or raw.get("bucket_name") or ""))
	prefix = str(raw.get("prefix") or raw.get("directory") or "hesabix_files").strip().strip("/")
	region = str(raw.get("region") or "").strip()
	force_path_style = raw.get("force_path_style")
	if force_path_style is None:
		force_path_style = True
	return {
		"endpoint_url": endpoint,
		"access_key": str(raw.get("access_key") or raw.get("aws_access_key_id") or "").strip(),
		"secret_key": str(raw.get("secret_key") or raw.get("aws_secret_access_key") or "").strip(),
		"bucket": bucket,
		"region": region,
		"prefix": prefix,
		"force_path_style": bool(force_path_style),
	}


def s3_object_key(config_data: dict[str, Any], stored_name: str) -> str:
	cfg = normalize_s3_config(config_data)
	name = (stored_name or "").lstrip("/")
	prefix = cfg["prefix"]
	if prefix:
		return f"{prefix}/{name}"
	return name


def public_s3_config(config_data: dict[str, Any] | None) -> dict[str, Any]:
	cfg = dict(config_data or {})
	has_secret = bool(str(cfg.get("secret_key") or "").strip())
	cfg.pop("secret_key", None)
	cfg["has_secret_key"] = has_secret
	return cfg


def merge_s3_secret(new_data: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
	merged = dict(new_data or {})
	prev = previous if isinstance(previous, dict) else {}
	if not str(merged.get("secret_key") or "").strip() and str(prev.get("secret_key") or "").strip():
		merged["secret_key"] = prev["secret_key"]
	return merged


def _assert_endpoint_allowed(endpoint_url: str) -> None:
	from app.core.egress_policy import assert_public_egress_host
	from app.core.responses import ApiError

	host = endpoint_hostname(endpoint_url)
	try:
		assert_public_egress_host(host, purpose="S3")
	except ApiError as exc:
		raise ValueError("اتصال به این Endpoint مجاز نیست") from exc


def _client_error_code(exc: Exception) -> str:
	response = getattr(exc, "response", None)
	if isinstance(response, dict):
		error = response.get("Error") or {}
		if isinstance(error, dict):
			return str(error.get("Code") or "")
	return ""


def format_s3_error(exc: Exception) -> str:
	code = _client_error_code(exc)
	if code in _AUTH_ERROR_CODES:
		return "خطا در احراز هویت S3: کلید دسترسی یا کلید محرمانه نادرست است"
	if code in _ACCESS_ERROR_CODES:
		return "دسترسی S3 کافی نیست"
	if code in {"NoSuchBucket", "NotFound"}:
		return "باکت S3 پیدا نشد"
	if code:
		return f"خطا در اتصال S3: {code}"
	message = str(exc).strip() or exc.__class__.__name__
	return f"خطا در اتصال S3: {message}"


def build_s3_client(config_data: dict[str, Any]):
	try:
		import boto3
		from botocore.config import Config
	except ImportError as exc:
		raise RuntimeError("کتابخانه boto3 برای ذخیره‌سازی S3 نصب نشده است") from exc

	cfg = normalize_s3_config(config_data)
	if not cfg["endpoint_url"] or not cfg["access_key"] or not cfg["secret_key"] or not cfg["bucket"]:
		raise ValueError("پارامترهای ضروری S3 (endpoint_url, access_key, secret_key, bucket) موجود نیست")
	_assert_endpoint_allowed(cfg["endpoint_url"])
	addressing = "path" if cfg["force_path_style"] else "auto"
	return boto3.client(
		"s3",
		endpoint_url=cfg["endpoint_url"],
		aws_access_key_id=cfg["access_key"],
		aws_secret_access_key=cfg["secret_key"],
		region_name=cfg["region"] or "us-east-1",
		config=Config(
			signature_version="s3v4",
			s3={"addressing_style": addressing},
			retries={"max_attempts": 3, "mode": "standard"},
		),
	), cfg


def upload_s3_file(config_data: dict[str, Any], key: str, local_path: str) -> None:
	client, cfg = build_s3_client(config_data)
	client.upload_file(local_path, cfg["bucket"], key)


def put_s3_object(config_data: dict[str, Any], key: str, content: bytes, content_type: str | None = None) -> None:
	client, cfg = build_s3_client(config_data)
	extra: dict[str, Any] = {}
	if content_type:
		extra["ContentType"] = content_type
	client.put_object(Bucket=cfg["bucket"], Key=key, Body=content, **extra)


def get_s3_object(config_data: dict[str, Any], key: str) -> bytes:
	client, cfg = build_s3_client(config_data)
	response = client.get_object(Bucket=cfg["bucket"], Key=key)
	body = response["Body"].read()
	return body if isinstance(body, (bytes, bytearray)) else bytes(body)


def delete_s3_object(config_data: dict[str, Any], key: str) -> None:
	client, cfg = build_s3_client(config_data)
	client.delete_object(Bucket=cfg["bucket"], Key=key)


def run_s3_connection_test(config_data: dict[str, Any] | None) -> dict[str, Any]:
	"""تست اتصال S3 با نوشتن، خواندن و حذف یک آبجکت آزمایشی."""
	tested_at = _utcnow_iso()
	try:
		cfg = normalize_s3_config(config_data)
		if not cfg["endpoint_url"] or not cfg["access_key"] or not cfg["secret_key"]:
			return {
				"success": False,
				"error": "پارامترهای ضروری S3 (endpoint_url, access_key, secret_key) موجود نیست",
				"storage_type": "s3",
				"tested_at": tested_at,
			}
		if not cfg["bucket"]:
			return {
				"success": False,
				"error": "نام باکت مشخص نیست. برای پارسپک معمولاً همان شناسه Endpoint است.",
				"storage_type": "s3",
				"tested_at": tested_at,
			}

		client, cfg = build_s3_client(cfg)
		key = s3_object_key(cfg, f".hesabix_connection_test_{datetime.now(timezone.utc).timestamp()}.txt")
		payload = b"hesabix-s3-connection-test"
		client.put_object(Bucket=cfg["bucket"], Key=key, Body=payload, ContentType="text/plain")
		try:
			got = client.get_object(Bucket=cfg["bucket"], Key=key)["Body"].read()
			if got != payload:
				return {
					"success": False,
					"error": "خواندن فایل تست S3 با محتوای نوشته‌شده مطابقت ندارد",
					"storage_type": "s3",
					"tested_at": tested_at,
				}
		finally:
			try:
				client.delete_object(Bucket=cfg["bucket"], Key=key)
			except Exception:
				logger.warning("s3_test_cleanup_failed", extra={"bucket": cfg["bucket"]})

		return {
			"success": True,
			"message": "اتصال به فضای ابری S3 موفقیت‌آمیز بود",
			"storage_type": "s3",
			"endpoint_url": cfg["endpoint_url"],
			"bucket": cfg["bucket"],
			"prefix": cfg["prefix"],
			"tested_at": tested_at,
		}
	except Exception as exc:
		logger.info("s3_connection_test_failed", extra={"error": format_s3_error(exc)})
		return {
			"success": False,
			"error": format_s3_error(exc),
			"storage_type": "s3",
			"tested_at": tested_at,
		}
