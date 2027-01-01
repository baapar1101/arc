"""FTP/FTPS helpers for system file storage configs."""

from __future__ import annotations

import logging
import posixpath
from ftplib import error_perm
from io import BytesIO
from typing import Any

from app.services.business_ftp_service import (
	FtpConnectionParams,
	_connect_ftp,
	_normalize_remote_path,
)

logger = logging.getLogger(__name__)


def ftp_storage_directory(config_data: dict[str, Any] | None) -> str:
	raw = ""
	if isinstance(config_data, dict):
		raw = str(config_data.get("directory") or config_data.get("base_path") or "").strip()
	return _normalize_remote_path(raw or "/hesabix_files")


def ftp_remote_file_path(config_data: dict[str, Any] | None, stored_name: str) -> str:
	directory = ftp_storage_directory(config_data)
	name = posixpath.basename((stored_name or "").replace("\\", "/")) or "file"
	if directory == "/":
		return f"/{name}"
	return posixpath.join(directory, name)


def params_from_storage_config(config_data: dict[str, Any] | None) -> FtpConnectionParams:
	cd = config_data if isinstance(config_data, dict) else {}
	host = str(cd.get("host") or "").strip()
	username = str(cd.get("username") or "").strip()
	password = str(cd.get("password") or "")
	if not host or not username or not password:
		raise ValueError("پارامترهای ضروری FTP (host, username, password) موجود نیست")
	try:
		port = int(cd.get("port", 21))
	except (TypeError, ValueError) as exc:
		raise ValueError("پورت FTP نامعتبر است") from exc
	return FtpConnectionParams(
		host=host,
		port=port,
		username=username,
		password=password,
		remote_path=ftp_storage_directory(cd),
		passive=cd.get("passive", True) is not False,
		use_ftps=bool(cd.get("use_tls", False)),
		use_sftp=False,
	)


def _close_ftp(ftp) -> None:
	try:
		ftp.quit()
	except Exception:
		try:
			ftp.close()
		except Exception:
			pass


def ensure_ftp_directory(ftp, remote_dir: str) -> None:
	rp = _normalize_remote_path(remote_dir)
	try:
		ftp.cwd(rp)
		return
	except error_perm:
		pass
	parts = [p for p in rp.split("/") if p]
	ftp.cwd("/")
	for part in parts:
		try:
			ftp.cwd(part)
		except error_perm:
			ftp.mkd(part)
			ftp.cwd(part)


def upload_ftp_file(config_data: dict[str, Any] | None, remote_path: str, local_path: str) -> None:
	params = params_from_storage_config(config_data)
	ftp = _connect_ftp(params)
	try:
		path = _normalize_remote_path(remote_path)
		parent = posixpath.dirname(path) or "/"
		name = posixpath.basename(path)
		if not name:
			raise ValueError("مسیر فایل FTP نامعتبر است")
		ensure_ftp_directory(ftp, parent)
		with open(local_path, "rb") as handle:
			ftp.storbinary(f"STOR {name}", handle, blocksize=65536)
	finally:
		_close_ftp(ftp)


def put_ftp_object(config_data: dict[str, Any] | None, remote_path: str, content: bytes) -> None:
	params = params_from_storage_config(config_data)
	ftp = _connect_ftp(params)
	try:
		path = _normalize_remote_path(remote_path)
		parent = posixpath.dirname(path) or "/"
		name = posixpath.basename(path)
		if not name:
			raise ValueError("مسیر فایل FTP نامعتبر است")
		ensure_ftp_directory(ftp, parent)
		ftp.storbinary(f"STOR {name}", BytesIO(content), blocksize=65536)
	finally:
		_close_ftp(ftp)


def get_ftp_object(config_data: dict[str, Any] | None, remote_path: str) -> bytes:
	params = params_from_storage_config(config_data)
	ftp = _connect_ftp(params)
	buf = BytesIO()
	try:
		path = _normalize_remote_path(remote_path)
		try:
			ftp.retrbinary(f"RETR {path}", buf.write)
		except error_perm:
			parent = posixpath.dirname(path) or "/"
			name = posixpath.basename(path)
			ftp.cwd(parent)
			buf = BytesIO()
			ftp.retrbinary(f"RETR {name}", buf.write)
		return buf.getvalue()
	finally:
		_close_ftp(ftp)


def delete_ftp_object(config_data: dict[str, Any] | None, remote_path: str) -> None:
	params = params_from_storage_config(config_data)
	ftp = _connect_ftp(params)
	try:
		path = _normalize_remote_path(remote_path)
		try:
			ftp.delete(path)
			return
		except error_perm:
			parent = posixpath.dirname(path) or "/"
			name = posixpath.basename(path)
			try:
				ftp.cwd(parent)
				ftp.delete(name)
			except error_perm as exc:
				# فایل از قبل نباشد حذف را موفق در نظر بگیر
				msg = str(exc).lower()
				if "not found" in msg or "no such" in msg or "550" in msg:
					logger.info("ftp_delete_missing", extra={"path": path})
					return
				raise
	finally:
		_close_ftp(ftp)
