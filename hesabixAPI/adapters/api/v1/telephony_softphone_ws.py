"""WebSocket Softphone: کلاینت اپراتور + تونل رسانه Connector."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from adapters.db.session import SessionLocal
from adapters.db.repositories.api_key_repo import ApiKeyRepository
from adapters.db.models.user import User
from app.core.security import hash_api_key
from app.services.telephony import softphone_service as soft_svc
from app.services.telephony import telephony_service as tel_svc
from app.services.telephony.media_hub import SoftphoneClientLink, media_hub
from app.services.ws_api_key_handshake import (
	WsAuthClientDisconnected,
	WsAuthRejected,
	WsAuthTimeout,
	close_ws_safe,
)

LOG = logging.getLogger("hesabix.telephony.softphone_ws")
router = APIRouter(tags=["telephony-softphone-ws"])


def _db() -> Session:
	return SessionLocal()


def _auth_user_api_key(api_key: str) -> Optional[int]:
	db = _db()
	try:
		repo = ApiKeyRepository(db)
		obj = repo.get_by_hash(hash_api_key(api_key))
		if not obj or obj.revoked_at is not None:
			return None
		user = db.get(User, obj.user_id)
		if not user or not user.is_active:
			return None
		return int(user.id)
	finally:
		db.close()


async def _read_json_auth(websocket: WebSocket, *, timeout_sec: float = 15.0) -> dict[str, Any]:
	try:
		raw = await asyncio.wait_for(websocket.receive_text(), timeout=timeout_sec)
	except asyncio.TimeoutError:
		raise WsAuthTimeout from None
	except WebSocketDisconnect:
		raise WsAuthClientDisconnected from None
	try:
		payload = json.loads(raw)
	except json.JSONDecodeError:
		raise WsAuthRejected(4400) from None
	if not isinstance(payload, dict) or payload.get("type") != "auth":
		raise WsAuthRejected(4400)
	return payload


@router.websocket("/ws/telephony/softphone")
async def softphone_client_ws(websocket: WebSocket) -> None:
	"""
	کانال Softphone اپراتور.

	اولین پیام:
	{"type":"auth","api_key":"...","session_id":"...","media_ticket":"...","business_id":123}
	"""
	from app.services.telephony.media_edge import is_media_edge_process

	await websocket.accept()
	if not is_media_edge_process():
		await close_ws_safe(websocket, 4503)
		return
	try:
		auth = await _read_json_auth(websocket)
	except WsAuthClientDisconnected:
		return
	except WsAuthTimeout:
		await close_ws_safe(websocket, 4408)
		return
	except WsAuthRejected as e:
		await close_ws_safe(websocket, e.close_code)
		return

	api_key = str(auth.get("api_key") or "").strip()
	session_id = str(auth.get("session_id") or "").strip()
	media_ticket = str(auth.get("media_ticket") or "").strip()
	business_id = auth.get("business_id")
	try:
		business_id_i = int(business_id)
	except Exception:
		await close_ws_safe(websocket, 4400)
		return

	registry = media_hub.credential_registry
	snapshot = None
	if registry is not None:
		try:
			business,pbx_id=registry.scope
			if (business!=business_id_i or not registry.connector_ready()
					or media_hub.get_client(session_id) is not None):
				raise RuntimeError("Private socket scope denied")
			from app.services.telephony.gateway_session_control import claim_private_handshake
			tunnel,connector=registry._connector
			claimed=claim_private_handshake(registry.session_factory,business,pbx_id,
				api_key,media_ticket,session_id,media_hub.node_id,tunnel.tunnel_id,connector.token_hash,
				owner=auth.get("session_owner","foreground"))
			if not claimed:
				raise RuntimeError("Private socket claim denied")
			snapshot,extension,user_id=claimed
		except Exception:
			await close_ws_safe(websocket,4401)
			return
	else:
		user_id = _auth_user_api_key(api_key)
		if user_id is None or not session_id or not media_ticket:
			await close_ws_safe(websocket,4401)
			return
		db = _db()
		try:
			row = soft_svc.get_session_by_ticket(db, session_id, media_ticket)
			if row.user_id != user_id or row.business_id != business_id_i:
				await close_ws_safe(websocket,4403)
				return
			soft_svc.mark_session_state(db, session_id, "registered")
			extension = row.extension
			pbx_id = row.pbx_id
		except Exception:
			await close_ws_safe(websocket,4401)
			return
		finally:
			db.close()

	link = SoftphoneClientLink(
		session_id=session_id,
		business_id=business_id_i,
		pbx_id=pbx_id,
		user_id=user_id,
		extension=extension,
		websocket=websocket,
		session_owner=snapshot.session_owner if snapshot is not None else "foreground",
	)
	try:
		if registry is None:
			await media_hub.register_client(link)
		else:
			await media_hub.register_client(link,allow_replace=False)
		if snapshot is not None:
			if not registry.connector_ready() or registry._connector[0] is not tunnel:
				raise RuntimeError("Connector generation changed")
			if not registry.remember_client(link,snapshot):
				raise RuntimeError("Private credential registration denied")
			snapshot = None
		await websocket.send_json(
			{
				"type": "auth_ok",
				"session_id": session_id,
				"media_profile": link.media_profile,
				"session_owner": link.session_owner,
				"media_hub": media_hub.health(),
				"tunnel_online": media_hub.tunnel_online(pbx_id),
			}
		)
	except Exception:
		if registry is not None:
			registry.forget_client(link)
		await media_hub.unregister_client(session_id, reason="send_auth_ok_failed", websocket=websocket)
		if registry is not None:
			from app.services.telephony.gateway_session_control import end_private_socket
			try:
				end_private_socket(registry.session_factory,business_id_i,pbx_id,user_id,
					session_id,"auth_unconfirmed")
			except Exception:
				LOG.warning("Private session cleanup unconfirmed")
			await close_ws_safe(websocket,4403)
		return

	try:
		while True:
			msg = await websocket.receive()
			if msg.get("type") == "websocket.disconnect":
				break
			if not media_hub.owns_client_socket(session_id, websocket):
				break
			if "bytes" in msg and msg["bytes"] is not None:
				if link.session_owner!="foreground":
					await close_ws_safe(websocket,4403)
					break
				parsed = media_hub.unpack_pcm_frame(msg["bytes"])
				if parsed:
					frame_type, sid, pcm = parsed
					if frame_type != 1 or (sid and sid != session_id):
						await close_ws_safe(websocket, 4403)
						break
					await media_hub.forward_media_client_to_tunnel(session_id, pcm, expected_socket=websocket)
				else:
					await media_hub.forward_media_client_to_tunnel(session_id, msg["bytes"], expected_socket=websocket)
				continue
			text = msg.get("text")
			if not text:
				continue
			try:
				payload = json.loads(text)
			except json.JSONDecodeError:
				continue
			if not isinstance(payload, dict):
				continue
			await _handle_client_control(session_id, business_id_i, user_id, payload, websocket=websocket)
	except WebSocketDisconnect:
		pass
	except Exception as e:
		LOG.warning("softphone client ws error: %s", e)
	finally:
		if registry is not None:
			registry.forget_client(link)
		# فقط اگر همین سوکت هنوز کلاینت فعال است سشن را ببند (handoff UI↔FGS)
		removed = await media_hub.unregister_client(
			session_id,
			reason="client_disconnect",
			websocket=websocket,
		)
		if removed is None:
			return
		if registry is not None:
			from app.services.telephony.gateway_session_control import end_private_socket
			try:
				end_private_socket(registry.session_factory,business_id_i,pbx_id,user_id,
					session_id,"ws_disconnect")
			except Exception:
				LOG.warning("Private session cleanup unconfirmed")
			return
		db2 = _db()
		try:
			try:
				soft_svc.end_session(db2, business_id_i, user_id, session_id, reason="ws_disconnect")
			except Exception:
				soft_svc.mark_session_state(db2, session_id, "ended")
		finally:
			db2.close()


async def _handle_client_control(
	session_id: str,
	business_id: int,
	user_id: int,
	payload: dict[str, Any],
	*, websocket: WebSocket = None,
) -> None:
	typ = str(payload.get("type") or "")
	# Private call/session mutations use REST, not legacy socket controls.
	if media_hub.credential_registry is not None and typ not in ("ping","mute"):
		return
	if typ == "ping":
		await media_hub.send_to_client(session_id, {"type": "pong", "ts": payload.get("ts")})
		return
	if typ == "mute":
		link = media_hub.get_client(session_id)
		if link:
			link.muted = bool(payload.get("muted", True))
			await media_hub.send_to_client(session_id, {"type": "mute_ok", "muted": link.muted})
		return
	if typ == "dtmf":
		# Private scoped edge commands must use the authenticated REST path
		# with fresh fence and original physical-leg authorization.
		if media_hub.credential_registry is not None:
			return
		digit = str(payload.get("digit") or "")
		call_id = payload.get("call_id")
		if digit and call_id is not None:
			db = _db()
			try:
				soft_svc.enqueue_dtmf(db, business_id, user_id, int(call_id), digit, session_id=session_id, request_id=payload.get("request_id"))
			finally:
				db.close()
		return
	if typ == "quality":
		link = media_hub.get_client(session_id)
		state = "in_call" if link and link.bridge_id else "registered"
		db = _db()
		try:
			soft_svc.mark_session_state(
				db,
				session_id,
				state,
				quality=payload.get("metrics") if isinstance(payload.get("metrics"), dict) else payload,
			)
		finally:
			db.close()
		return
	if typ == "hangup_media":
		call_id = payload.get("call_id")
		if call_id is not None and (type(call_id) is not int or call_id < 1):
			return
		# Never accept client-supplied AMI channel names. Only the owned
		# current bridge identity may be sent to the connector.
		await media_hub.stop_bridge(
			session_id, reason="client_hangup", require_current=True,
			expected_call_id=call_id,
			expected_bridge_id=str(payload.get("bridge_id") or "") or None,
			expected_socket=websocket,
		)
		return


@router.websocket("/ws/telephony/connector/media")
async def connector_media_tunnel_ws(websocket: WebSocket) -> None:
	"""
	تونل خروجی رسانه Connector.

	اولین پیام:
	{
	  "type":"auth",
	  "connector_token":"...",
	  "business_id":1,
	  "pbx_id":2,
	  "capabilities":["audiosocket","pcm_ws_v1"]
	}
	"""
	from app.services.telephony.media_edge import is_media_edge_process

	await websocket.accept()
	if not is_media_edge_process():
		await close_ws_safe(websocket, 4503)
		return
	try:
		auth = await _read_json_auth(websocket)
	except WsAuthClientDisconnected:
		return
	except WsAuthTimeout:
		await close_ws_safe(websocket, 4408)
		return
	except WsAuthRejected as e:
		await close_ws_safe(websocket, e.close_code)
		return

	token = str(auth.get("connector_token") or auth.get("api_key") or "").strip()
	try:
		business_id = int(auth.get("business_id"))
		pbx_id = int(auth.get("pbx_id"))
	except Exception:
		await close_ws_safe(websocket, 4400)
		return
	capabilities = auth.get("capabilities") if isinstance(auth.get("capabilities"), list) else ["audiosocket", "pcm_ws_v1"]

	registry = media_hub.credential_registry
	snapshot = None
	db = _db()
	try:
		pbx = tel_svc.authenticate_connector(db, token=token, business_id=business_id, pbx_id=pbx_id)
		if registry is not None:
			if not registry.applies(business_id,pbx_id):
				raise RuntimeError("Private media scope denied")
			from app.services.telephony.gateway_credentials import snapshot_connector_handshake
			snapshot = snapshot_connector_handshake(db,pbx,connector_token=token)
		tel_svc.connector_heartbeat(db, pbx, {"status": "ok", "media_tunnel": True})
	except Exception:
		await close_ws_safe(websocket, 4401)
		return
	finally:
		db.close()

	tunnel = await media_hub.register_tunnel(
		business_id=business_id,
		pbx_id=pbx_id,
		websocket=websocket,
		capabilities=[str(c) for c in capabilities],
	)
	try:
		if snapshot is not None:
			if not registry.remember_connector(tunnel,snapshot):
				raise RuntimeError("Private credential registration denied")
			snapshot = None
		await websocket.send_json(
			{
				"type": "auth_ok",
				"tunnel_id": tunnel.tunnel_id,
				"media_hub": media_hub.health(),
				"supported_profiles": ["pcm_ws_v1"],
			}
		)
	except Exception:
		if registry is not None:
			registry.forget_connector(tunnel)
		await media_hub.unregister_tunnel(pbx_id, tunnel.tunnel_id)
		if registry is not None:
			await close_ws_safe(websocket,4403)
		return

	try:
		while True:
			msg = await websocket.receive()
			if msg.get("type") == "websocket.disconnect":
				break
			if not media_hub.owns_tunnel_socket(business_id, pbx_id, tunnel.tunnel_id, websocket):
				break
			await media_hub.touch_tunnel(pbx_id)
			if "bytes" in msg and msg["bytes"] is not None:
				parsed = media_hub.unpack_pcm_frame(msg["bytes"])
				if not parsed:
					continue
				frame_type, session_id, pcm = parsed
				if frame_type != 2 or not media_hub.tunnel_owns_session(business_id, pbx_id, session_id):
					continue
				await media_hub.forward_media_tunnel_to_client(session_id, pcm)
				continue
			text = msg.get("text")
			if not text:
				continue
			try:
				payload = json.loads(text)
			except json.JSONDecodeError:
				continue
			if not isinstance(payload, dict):
				continue
			target_session = str(payload.get("session_id") or "")
			target_bridge = str(payload.get("bridge_id") or "")
			if target_session and not media_hub.tunnel_owns_session(business_id, pbx_id, target_session):
				continue
			if target_bridge and not target_session and not media_hub.tunnel_owns_bridge(business_id, pbx_id, target_bridge):
				continue
			if payload.get("type") == "bridge.media_detached":
				call_id = payload.get("call_id")
				audio_uuid = payload.get("audiosocket_uuid")
				if (target_session and type(call_id) is int and call_id > 0
						and isinstance(audio_uuid, str) and audio_uuid):
					await media_hub.detach_media(
						target_session, business_id=business_id, pbx_id=pbx_id,
						call_id=call_id, audio_uuid=audio_uuid,
						tunnel_id=tunnel.tunnel_id, tunnel_socket=websocket,
					)
				continue
			await _handle_tunnel_control(pbx_id, payload)
	except WebSocketDisconnect:
		pass
	except Exception as e:
		LOG.warning("connector media tunnel error pbx=%s: %s", pbx_id, e)
	finally:
		if registry is not None:
			registry.forget_connector(tunnel)
		await media_hub.unregister_tunnel(pbx_id, tunnel.tunnel_id)


async def _handle_tunnel_control(pbx_id: int, payload: dict[str, Any]) -> None:
	typ = str(payload.get("type") or "")
	if typ == "ping":
		await media_hub.send_to_tunnel(pbx_id, {"type": "pong", "ts": payload.get("ts")})
		await media_hub.touch_tunnel(pbx_id)
		return
	if typ == "bridge.active":
		bridge_id = str(payload.get("bridge_id") or "")
		session_id = str(payload.get("session_id") or "")
		as_uuid = str(payload.get("audiosocket_uuid") or "") or None
		call_id_raw = payload.get("call_id")
		try:
			call_id = int(call_id_raw) if call_id_raw is not None else None
		except (TypeError, ValueError):
			call_id = None
		if session_id:
			# اگر start_bridge روی process دیگر fail شده، اینجا پل را روی Media Edge واقعی می‌سازیم
			await media_hub.ensure_bridge_active(
				session_id=session_id,
				audiosocket_uuid=as_uuid,
				call_id=call_id,
				bridge_id=bridge_id or None,
			)
		elif bridge_id:
			await media_hub.mark_bridge_active(bridge_id)
		return
	if typ == "bridge.failed":
		session_id = str(payload.get("session_id") or "")
		bridge_id = str(payload.get("bridge_id") or "") or None
		audio_uuid = str(payload.get("audiosocket_uuid") or "") or None
		if session_id and (bridge_id or audio_uuid):
			await media_hub.stop_bridge(
				session_id, reason="bridge_failed", require_current=True,
				expected_bridge_id=bridge_id, expected_audio_uuid=audio_uuid,
			)
		return
	if typ == "incoming_softphone_ring":
		session_id = str(payload.get("session_id") or "")
		if session_id:
			await media_hub.send_to_client(
				session_id,
				{
					"type": "incoming_ring",
					"call_id": payload.get("call_id"),
					"from": payload.get("from"),
					"extension": payload.get("extension"),
				},
			)
		return
