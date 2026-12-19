from __future__ import annotations

from typing import Any
import logging

from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from .i18n import apply_format


def _translate_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
	translator = getattr(request.state, "translator", None)
	if translator is None:
		# fallback
		return JSONResponse(
			status_code=422,
			content={"success": False, "error": {"code": "VALIDATION_ERROR", "message": "Validation error", "details": exc.errors()}},
		)

	# translated details
	details: list[dict[str, Any]] = []
	for err in exc.errors():
		type_ = err.get("type")
		loc = err.get("loc", [])
		ctx = err.get("ctx", {}) or {}
		msg = err.get("msg", "")

		# extract field name (skip body/query/path)
		field_name = None
		if isinstance(loc, (list, tuple)):
			for part in loc:
				if str(part) not in ("body", "query", "path"):
					field_name = str(part)

		if type_ == "string_too_short":
			# Check if it's a password field
			if field_name and "password" in field_name.lower():
				msg = translator.t("PASSWORD_MIN_LENGTH")
			else:
				min_len = ctx.get("min_length")
				if min_len is not None:
					msg = apply_format(
						translator.t("STRING_TOO_SHORT_MIN", default="Minimum {min} characters"),
						min=min_len,
					)
				else:
					msg = translator.t("STRING_TOO_SHORT")
		elif type_ == "string_too_long":
			max_len = ctx.get("max_length")
			if max_len is not None:
				msg = apply_format(
					translator.t("STRING_TOO_LONG_MAX", default="Maximum {max} characters"),
					max=max_len,
				)
			else:
				msg = translator.t("STRING_TOO_LONG")
		elif type_ in {"missing", "value_error.missing"}:
			msg = translator.t("FIELD_REQUIRED")
		# broader email detection
		elif (
			type_ in {"value_error.email", "email"}
			or (field_name == "email" and isinstance(type_, str) and type_.startswith("value_error"))
			or (isinstance(msg, str) and "email address" in msg.lower())
		):
			msg = translator.t("INVALID_EMAIL")
		else:
			raw = msg
			ctx_err = ctx.get("error")
			if ctx_err is not None:
				raw = str(ctx_err)
			elif isinstance(raw, str) and raw.lower().startswith("value error,"):
				raw = raw.split(",", 1)[1].strip()
			if isinstance(raw, str) and raw.strip():
				msg = translator.t(raw, default=raw)

		details.append({"loc": loc, "msg": msg, "type": type_})

	return JSONResponse(
		status_code=422,
		content={
			"success": False,
			"error": {
				"code": "VALIDATION_ERROR",
				"message": translator.t("VALIDATION_ERROR"),
				"details": details,
			},
		},
	)


def _translate_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
	translator = getattr(request.state, "translator", None)
	detail = exc.detail
	status_code = exc.status_code or 400
	headers = exc.headers
	if isinstance(detail, dict) and isinstance(detail.get("error"), dict):
		error = detail["error"]
		code = error.get("code")
		message = error.get("message")
		if translator is not None and isinstance(code, str):
			specific = message if isinstance(message, str) else ""
			from_code = translator.t(code, default=code)
			if from_code and from_code != code:
				error["message"] = from_code
			elif specific.strip() and specific != code:
				error["message"] = translator.t(specific, default=specific)
			else:
				error["message"] = from_code or specific or code
			details = error.get("details")
			if isinstance(details, dict) and isinstance(error.get("message"), str):
				fmt = {str(k): v for k, v in details.items() if k is not None}
				if "detail" not in fmt and "credits_remaining" in fmt:
					fmt["detail"] = fmt["credits_remaining"]
				if fmt:
					error["message"] = apply_format(error["message"], **fmt)
		if status_code in (400, 409, 422) or status_code >= 500:
			logger = logging.getLogger(__name__)
			logger.warning(
				"HTTPException method=%s path=%s status=%s code=%s message=%s",
				request.method,
				request.url.path,
				status_code,
				code,
				error.get("message") if isinstance(error, dict) else message,
			)
		return JSONResponse(status_code=status_code, content=detail, headers=headers)
	# ساختار قدیمی: { "error": "CODE", "message": "...", ... } (مثلاً file_storage_service)
	if isinstance(detail, dict) and isinstance(detail.get("error"), str):
		code = detail["error"]
		raw_message = detail.get("message")
		message = raw_message if isinstance(raw_message, str) else ""
		if translator is not None and isinstance(code, str):
			from_code = translator.t(code, default=code)
			if from_code and from_code != code:
				message = from_code
			elif message:
				localized = translator.t(code, default=message)
				if isinstance(localized, str) and localized.strip():
					message = localized
		error_obj: dict[str, Any] = {"code": code, "message": message}
		for k, v in detail.items():
			if k in ("error", "message"):
				continue
			error_obj[k] = v
		return JSONResponse(
			status_code=status_code,
			content={"success": False, "error": error_obj},
			headers=headers,
		)
	# fallback generic shape
	message = ""
	if isinstance(detail, str):
		message = detail
	elif isinstance(detail, dict) and "detail" in detail:
		message = str(detail["detail"])
	if translator is not None and message and message.strip():
		message = translator.t(message, default=message)
	elif not (message and message.strip()) and translator is not None:
		message = translator.t("HTTP_ERROR", default=message)
	return JSONResponse(
		status_code=status_code,
		content={"success": False, "error": {"code": "HTTP_ERROR", "message": message}},
		headers=headers,
	)


def _handle_pydantic_serialization_error(request: Request, exc: BaseException) -> JSONResponse:
	"""خطای سریالایز JSON پاسخ (مثلاً بقایای SQLAlchemy در dict)."""
	logger = logging.getLogger(__name__)
	logger.error(
		"PydanticSerializationError path=%s method=%s: %s",
		request.url.path,
		request.method,
		exc,
		exc_info=exc,
		extra={"path": request.url.path, "method": request.method},
	)
	translator = getattr(request.state, "translator", None)
	message = "Failed to serialize the response. Details are recorded in the server log."
	if translator is not None:
		message = translator.t("SERIALIZATION_ERROR", default=message)
	return JSONResponse(
		status_code=500,
		content={
			"success": False,
			"error": {
				"code": "SERIALIZATION_ERROR",
				"message": message,
			},
		},
	)


def _handle_generic_exception(request: Request, exc: Exception) -> JSONResponse:
	"""Handler برای خطاهای عمومی و غیرمنتظره"""
	logger = logging.getLogger(__name__)
	
	# لاگ خطا با جزئیات کامل
	logger.error(
		f"Unhandled exception: {type(exc).__name__}: {str(exc)}",
		exc_info=True,
		extra={
			"path": request.url.path,
			"method": request.method,
			"query_params": dict(request.query_params),
		}
	)
	
	translator = getattr(request.state, "translator", None)
	message = "An internal server error occurred. Please contact support."
	if translator is not None:
		message = translator.t("INTERNAL_SERVER_ERROR", default=message)
	
	return JSONResponse(
		status_code=500,
		content={
			"success": False,
			"error": {
				"code": "INTERNAL_SERVER_ERROR",
				"message": message,
			},
		},
	)


def register_error_handlers(app: FastAPI) -> None:
	app.add_exception_handler(RequestValidationError, _translate_validation_error)
	app.add_exception_handler(HTTPException, _translate_http_exception)
	# قبل از Exception عمومی تا خطای سریالایز پاسخ با برچسب SERIALIZATION_ERROR لاگ شود
	try:
		from pydantic_core import PydanticSerializationError as _PydanticSerializationError

		app.add_exception_handler(_PydanticSerializationError, _handle_pydantic_serialization_error)
	except ImportError:  # pragma: no cover
		pass
	app.add_exception_handler(Exception, _handle_generic_exception)


