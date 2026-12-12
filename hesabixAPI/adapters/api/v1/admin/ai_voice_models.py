from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, Path, Request
from sqlalchemy.orm import Session

from adapters.db.models.ai_voice_model import AIVoiceModel
from adapters.db.repositories.ai_voice_model_repository import (
	AIVoiceModelRepository,
	AIVoicePolicyRepository,
)
from adapters.db.session import get_db
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.responses import ApiError, success_response
from app.core.settings import get_settings
from app.services.voice.audio_wav import pcm16_to_wav
from app.services.voice.contracts import VoiceResolveRequest
from app.services.voice.openai_audio import resample_to_output
from app.services.voice.runtime import resolve_voice_stack
from app.services.voice.tts import DummyTTSEngine, PiperTTSEngine
from app.services.voice.voice_catalog import (
	apply_voice_model_payload,
	clear_other_defaults,
	persist_voice_gateway_credential,
	seed_voice_models_from_env,
	serialize_policy,
	serialize_voice_model,
)

router = APIRouter(prefix="/admin/ai/voice-models", tags=["admin-ai-voice"])


def _require_admin(ctx: AuthContext) -> None:
	if not ctx.has_app_permission("system_settings"):
		raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)


@router.get("", summary="لیست مدل‌های صوت")
async def list_voice_models(
	request: Request,
	kind: Optional[str] = None,
	only_active: Optional[bool] = None,
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	repo = AIVoiceModelRepository(db)
	if only_active:
		rows = repo.get_active(kind=kind)
	elif kind:
		rows = [m for m in repo.get_all_ordered() if m.kind == kind]
	else:
		rows = repo.get_all_ordered()
	return success_response([serialize_voice_model(m) for m in rows], request)


@router.get("/policy", summary="سیاست سراسری صوت")
async def get_voice_policy(
	request: Request,
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	policy = AIVoicePolicyRepository(db).get_or_create()
	body = serialize_policy(policy)
	from app.services.voice.chatgpt_voice_store import public_chatgpt_status
	from app.services.voice.realtime_plan import admin_voice_runtime_status
	body.update(admin_voice_runtime_status(db))
	body["chatgpt"] = public_chatgpt_status(db)
	from app.services.voice.voice_proxy import load_voice_proxy
	body.update(load_voice_proxy(db).public_dict())
	return success_response(body, request)


@router.put("/policy", summary="ویرایش سیاست سراسری صوت")
async def update_voice_policy(
	request: Request,
	payload: Dict[str, Any] = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	policy = AIVoicePolicyRepository(db).get_or_create()
	if "allow_cloud_audio" in payload:
		policy.allow_cloud_audio = bool(payload.get("allow_cloud_audio"))
	if "default_stt_code" in payload:
		policy.default_stt_code = payload.get("default_stt_code") or None
	if "default_tts_code" in payload:
		policy.default_tts_code = payload.get("default_tts_code") or None
	from app.services.voice.conversation_mode import (
		normalize_conversation_mode,
		normalize_realtime_model,
		normalize_realtime_upstream,
	)
	if "conversation_mode" in payload:
		policy.conversation_mode = normalize_conversation_mode(payload.get("conversation_mode"))
	if "realtime_upstream" in payload:
		policy.realtime_upstream = normalize_realtime_upstream(payload.get("realtime_upstream"))
	if "realtime_model_code" in payload:
		raw_model = payload.get("realtime_model_code")
		policy.realtime_model_code = normalize_realtime_model(raw_model) if raw_model else None
	policy.updated_at = datetime.utcnow()
	db.commit()
	db.refresh(policy)
	body = serialize_policy(policy)
	from app.services.voice.chatgpt_voice_store import public_chatgpt_status
	from app.services.voice.realtime_plan import admin_voice_runtime_status
	from app.services.voice.voice_proxy import save_voice_proxy
	if any(key in payload for key in ("voice_openai_proxy", "voice_openai_rewrite_host", "voice_openai_upstream_host")):
		save_voice_proxy(
			db,
			proxy_url=payload.get("voice_openai_proxy") if "voice_openai_proxy" in payload else None,
			rewrite_host=payload.get("voice_openai_rewrite_host") if "voice_openai_rewrite_host" in payload else None,
			upstream_host=payload.get("voice_openai_upstream_host") if "voice_openai_upstream_host" in payload else None,
		)
		db.commit()
	body.update(admin_voice_runtime_status(db))
	body["chatgpt"] = public_chatgpt_status(db)
	from app.services.voice.voice_proxy import load_voice_proxy
	body.update(load_voice_proxy(db).public_dict())
	return success_response(body, request, "VOICE_POLICY_SAVED")


@router.put("/chatgpt-session", summary="ذخیرهٔ نشست ChatGPT برای صوت Realtime")
async def save_chatgpt_voice_session(
	request: Request,
	payload: Dict[str, Any] = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	from app.services.voice.chatgpt_voice_store import (
		clear_chatgpt_session,
		public_chatgpt_status,
		save_chatgpt_access_token,
		save_chatgpt_cookie,
	)
	from app.services.voice.realtime_connect import (
		RealtimeConnectError,
		bearer_web_session,
		fetch_chatgpt_access_token,
	)

	cookie = str(payload.get("cookie") or "").strip()
	access_token = str(payload.get("access_token") or "").strip()
	if not cookie and not access_token:
		clear_chatgpt_session(db)
		db.commit()
		return success_response(public_chatgpt_status(db), request, "CHATGPT_SESSION_CLEARED")
	if access_token and not cookie:
		web = bearer_web_session(access_token)
		if not web.get("account_id"):
			raise ApiError("CHATGPT_SESSION_INVALID", "CHATGPT_SESSION_INVALID", http_status=400)
		save_chatgpt_access_token(
			db,
			access_token,
			{
				"ok": True,
				"email": None,
				"plan_type": web.get("plan_type"),
				"account_id": web.get("account_id"),
				"source": "access_token",
				"error": None,
			},
		)
		db.commit()
		return success_response(public_chatgpt_status(db), request, "CHATGPT_SESSION_SAVED")
	try:
		web = await fetch_chatgpt_access_token(cookie)
	except RealtimeConnectError as exc:
		raise ApiError("CHATGPT_SESSION_INVALID", str(exc), http_status=400) from exc
	meta = {
		"ok": True,
		"email": web.get("email"),
		"plan_type": web.get("plan_type"),
		"account_id": web.get("account_id"),
		"source": "cookie",
		"error": None,
	}
	save_chatgpt_cookie(db, cookie, meta)
	if web.get("access_token"):
		save_chatgpt_access_token(db, str(web["access_token"]))
	db.commit()
	return success_response(public_chatgpt_status(db), request, "CHATGPT_SESSION_SAVED")


@router.post("/seed-from-env", summary="ایجاد خودکار مدل‌های صوت از تنظیمات سرور")
async def seed_voice_models(
	request: Request,
	force: bool = Body(False, embed=True),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	result = seed_voice_models_from_env(db, force=force)
	return success_response(result, request, "SEED_DONE")


@router.get("/{model_id}", summary="جزئیات مدل صوت")
async def get_voice_model(
	model_id: int = Path(...),
	request: Request = None,
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	model = AIVoiceModelRepository(db).get_by_id(model_id)
	if not model:
		raise ApiError("MODEL_NOT_FOUND", "MODEL_NOT_FOUND", http_status=404)
	return success_response(serialize_voice_model(model), request)


@router.post("", summary="ایجاد مدل صوت")
async def create_voice_model(
	request: Request,
	payload: Dict[str, Any] = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	repo = AIVoiceModelRepository(db)
	code = str(payload.get("code") or "").strip()
	if repo.get_by_code(code):
		raise ApiError("DUPLICATE_MODEL_CODE", "DUPLICATE_MODEL_CODE", http_status=400)
	model = AIVoiceModel(
		code="tmp",
		kind="stt",
		display_name="tmp",
		provider="local",
		model_id="tmp",
	)
	apply_voice_model_payload(model, payload, creating=True)
	if model.is_default:
		clear_other_defaults(db, model.kind, None)
	db.add(model)
	db.flush()
	persist_voice_gateway_credential(db, payload, model)
	db.commit()
	db.refresh(model)
	return success_response(serialize_voice_model(model), request, "مدل صوت ایجاد شد")


@router.put("/{model_id}", summary="ویرایش مدل صوت")
async def update_voice_model(
	model_id: int = Path(...),
	request: Request = None,
	payload: Dict[str, Any] = Body(...),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	repo = AIVoiceModelRepository(db)
	model = repo.get_by_id(model_id)
	if not model:
		raise ApiError("MODEL_NOT_FOUND", "MODEL_NOT_FOUND", http_status=404)
	apply_voice_model_payload(model, payload, creating=False)
	if model.is_default:
		clear_other_defaults(db, model.kind, model.id)
	persist_voice_gateway_credential(db, payload, model)
	db.commit()
	db.refresh(model)
	return success_response(serialize_voice_model(model), request, "مدل صوت به‌روزرسانی شد")


@router.delete("/{model_id}", summary="غیرفعال کردن مدل صوت")
async def deactivate_voice_model(
	model_id: int = Path(...),
	request: Request = None,
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	repo = AIVoiceModelRepository(db)
	model = repo.get_by_id(model_id)
	if not model:
		raise ApiError("MODEL_NOT_FOUND", "MODEL_NOT_FOUND", http_status=404)
	model.is_active = False
	db.commit()
	return success_response({"id": model.id}, request, "VOICE_MODEL_DISABLED")


@router.post("/{model_id}/test", summary="آزمایش کوتاه STT/TTS")
async def test_voice_model(
	model_id: int = Path(...),
	request: Request = None,
	payload: Dict[str, Any] = Body(default={}),
	db: Session = Depends(get_db),
	ctx: AuthContext = Depends(get_current_user),
) -> Dict[str, Any]:
	_require_admin(ctx)
	model = AIVoiceModelRepository(db).get_by_id(model_id)
	if not model:
		raise ApiError("MODEL_NOT_FOUND", "MODEL_NOT_FOUND", http_status=404)
	settings = get_settings()
	stack = resolve_voice_stack(
		db,
		VoiceResolveRequest(
			business_id=ctx.business_id or 0,
			stt_code=model.code if model.kind == "stt" else None,
			tts_code=model.code if model.kind == "tts" else None,
			force_allow_cloud=True,
		),
	)
	if model.kind == "tts":
		text = str(payload.get("text") or "سلام، این یک آزمایش کیفیت صدا است.")
		engine = stack.tts_engine
		if isinstance(engine, (PiperTTSEngine, DummyTTSEngine)) or hasattr(engine, "synthesize_pcm16_async"):
			pcm, sr = await engine.synthesize_pcm16_async(text)
		else:
			pcm, sr = engine.synthesize_pcm16(text)
		pcm = resample_to_output(pcm, sr, int(settings.voice_tts_output_sample_rate_hz))
		return success_response(
			{
				"ok": True,
				"kind": "tts",
				"bytes": len(pcm),
				"sample_rate": int(settings.voice_tts_output_sample_rate_hz),
				"dummy": bool(getattr(engine, "dummy", False)),
			},
			request,
			"آزمایش TTS موفق بود",
		)
	# STT: بدون فایل فقط سلامت adapter را گزارش می‌کنیم
	return success_response(
		{
			"ok": True,
			"kind": "stt",
			"engine": getattr(stack.stt, "engine_name", ""),
			"model_id": getattr(stack.stt, "model_id", ""),
			"cloud": bool(getattr(stack.stt, "is_cloud", False)),
		},
		request,
		"آداپتور STT آماده است",
	)
