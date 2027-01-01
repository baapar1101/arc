"""Tests for ParsPack/S3-compatible storage helpers."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.services.s3_storage_service import (
	derive_bucket_name,
	format_s3_error,
	merge_s3_secret,
	normalize_endpoint_url,
	normalize_s3_config,
	public_s3_config,
	s3_object_key,
	run_s3_connection_test,
)


def test_normalize_endpoint_adds_https():
	assert normalize_endpoint_url("c263671.parspack.net") == "https://c263671.parspack.net"


def test_derive_parspack_bucket_from_endpoint():
	assert derive_bucket_name("https://c263671.parspack.net") == "c263671"
	assert derive_bucket_name("https://c263671.parspack.net", "custom") == "custom"


def test_normalize_s3_config_defaults_path_style_and_prefix():
	cfg = normalize_s3_config({
		"endpoint_url": "c263671.parspack.net",
		"access_key": "ak",
		"secret_key": "sk",
	})
	assert cfg["endpoint_url"] == "https://c263671.parspack.net"
	assert cfg["bucket"] == "c263671"
	assert cfg["prefix"] == "hesabix_files"
	assert cfg["force_path_style"] is True


def test_s3_object_key_uses_prefix():
	assert s3_object_key({"endpoint_url": "https://c263671.parspack.net"}, "a.txt") == "hesabix_files/a.txt"


def test_public_s3_config_hides_secret():
	out = public_s3_config({"access_key": "ak", "secret_key": "sk", "bucket": "c263671"})
	assert "secret_key" not in out
	assert out["has_secret_key"] is True
	assert out["access_key"] == "ak"


def test_merge_s3_secret_keeps_previous_when_blank():
	merged = merge_s3_secret({"access_key": "ak", "secret_key": ""}, {"secret_key": "old"})
	assert merged["secret_key"] == "old"


class _FakeClientError(Exception):
	def __init__(self, code: str):
		super().__init__(code)
		self.response = {"Error": {"Code": code}}


def test_format_s3_auth_error():
	msg = format_s3_error(_FakeClientError("SignatureDoesNotMatch"))
	assert "احراز هویت S3" in msg


def test_s3_connection_roundtrip_with_mock_client():
	store: dict[str, bytes] = {}
	client = MagicMock()

	def put_object(**kwargs):
		store[kwargs["Key"]] = kwargs["Body"]

	def get_object(**kwargs):
		body = MagicMock()
		body.read.return_value = store[kwargs["Key"]]
		return {"Body": body}

	def delete_object(**kwargs):
		store.pop(kwargs["Key"], None)

	client.put_object.side_effect = put_object
	client.get_object.side_effect = get_object
	client.delete_object.side_effect = delete_object

	with patch("app.services.s3_storage_service.build_s3_client", return_value=(client, {
		"endpoint_url": "https://c263671.parspack.net",
		"access_key": "ak",
		"secret_key": "sk",
		"bucket": "c263671",
		"region": "",
		"prefix": "hesabix_files",
		"force_path_style": True,
	})):
		result = run_s3_connection_test({
			"endpoint_url": "https://c263671.parspack.net",
			"access_key": "ak",
			"secret_key": "sk",
		})

	assert result["success"] is True
	assert store == {}
	client.put_object.assert_called_once()
	client.get_object.assert_called_once()
	client.delete_object.assert_called_once()
