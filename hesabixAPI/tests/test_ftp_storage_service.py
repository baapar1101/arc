"""Tests for system FTP storage helpers."""

from __future__ import annotations

from io import BytesIO
from unittest.mock import MagicMock, patch

from app.services.ftp_storage_service import (
	delete_ftp_object,
	ftp_remote_file_path,
	ftp_storage_directory,
	get_ftp_object,
	params_from_storage_config,
	put_ftp_object,
)


def test_ftp_directory_prefers_form_directory():
	assert ftp_storage_directory({"directory": "/files"}) == "/files"
	assert ftp_storage_directory({"base_path": "/legacy"}) == "/legacy"
	assert ftp_storage_directory({}) == "/hesabix_files"


def test_ftp_remote_file_path_uses_directory():
	assert ftp_remote_file_path({"directory": "/hesabix_files"}, "a.txt") == "/hesabix_files/a.txt"
	assert ftp_remote_file_path({"directory": "/"}, "a.txt") == "/a.txt"


def test_params_from_storage_config_reads_tls_and_passive():
	params = params_from_storage_config({
		"host": "ftp.example.com",
		"port": 21,
		"username": "u",
		"password": "p",
		"directory": "/data",
		"use_tls": True,
		"passive": False,
	})
	assert params.host == "ftp.example.com"
	assert params.use_ftps is True
	assert params.passive is False
	assert params.remote_path == "/data"


def test_put_get_delete_roundtrip_with_mock_ftp():
	store: dict[str, bytes] = {}
	cwd = {"path": "/"}
	ftp = MagicMock()

	def cwd_side(path):
		cwd["path"] = path if str(path).startswith("/") else f"{cwd['path'].rstrip('/')}/{path}"

	def storbinary(cmd, bio, blocksize=8192):
		name = cmd.split(" ", 1)[1]
		store[name] = bio.read() if hasattr(bio, "read") else bytes(bio)

	def retrbinary(cmd, callback):
		name = cmd.split(" ", 1)[1].rsplit("/", 1)[-1]
		callback(store[name])

	def delete(path):
		name = str(path).rsplit("/", 1)[-1]
		store.pop(name, None)

	ftp.cwd.side_effect = cwd_side
	ftp.storbinary.side_effect = storbinary
	ftp.retrbinary.side_effect = retrbinary
	ftp.delete.side_effect = delete

	cfg = {
		"host": "ftp.example.com",
		"port": 21,
		"username": "u",
		"password": "p",
		"directory": "/hesabix_files",
	}
	with patch("app.services.ftp_storage_service._connect_ftp", return_value=ftp):
		put_ftp_object(cfg, "/hesabix_files/a.txt", b"hello")
		assert get_ftp_object(cfg, "/hesabix_files/a.txt") == b"hello"
		delete_ftp_object(cfg, "/hesabix_files/a.txt")
	assert store == {}
