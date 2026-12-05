#!/usr/bin/env python3
"""
Hesabix Telephony Connector — عامل سمت Issabel/Asterisk

رویدادهای AMI را به Hesabix می‌فرستد، دستورات Originate/Softphone را اجرا می‌کند،
و تونل رسانه خروجی (Softphone Relay) را نگه می‌دارد.
نصب: روی سرور تلفن مشتری (نه روی سرور حسابیکس).

پیکربندی از متغیر محیطی یا فایل .env:
  HESABIX_API_URL=https://api.example.com
  HESABIX_BUSINESS_ID=12
  HESABIX_PBX_ID=3
  HESABIX_CONNECTOR_TOKEN=hsx_tel_...
  AMI_HOST=127.0.0.1
  AMI_PORT=5038
  AMI_USER=hesabix
  AMI_SECRET=secret
  AUDIOSOCKET_HOST=127.0.0.1
  AUDIOSOCKET_PORT=9092
  MEDIA_TUNNEL_ENABLED=1
"""
from __future__ import annotations

import json
import logging
import os
import socket
import threading
import time
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple, Union
from urllib import error, request

LOG = logging.getLogger("hesabix.telephony.connector")

try:
	from ami_response_tracker import Action, AmiResponseTracker
	from ami_dispatch_evidence import DispatchEvidenceSink
	from bridge_journal import BridgeJournal
	from command_journal import CommandJournal
	from media_audiosocket import AudioSocketServer
	from media_tunnel import MediaTunnelClient
except ImportError:
	# وقتی به‌صورت پکیج از parent اجرا شود
	from app.ami_response_tracker import Action, AmiResponseTracker
	from app.ami_dispatch_evidence import DispatchEvidenceSink
	from app.bridge_journal import BridgeJournal
	from app.command_journal import CommandJournal  # type: ignore
	from app.media_audiosocket import AudioSocketServer  # type: ignore
	from app.media_tunnel import MediaTunnelClient  # type: ignore


def load_dotenv(path: str) -> None:
	"""بارگذاری ساده .env بدون وابستگی خارجی (برای وقتی EnvironmentFile اعمال نشده)."""
	if not os.path.isfile(path):
		return
	try:
		with open(path, "r", encoding="utf-8") as f:
			for raw in f:
				line = raw.strip()
				if not line or line.startswith("#") or "=" not in line:
					continue
				key, _, val = line.partition("=")
				key = key.strip()
				val = val.strip().strip("'").strip('"')
				if key and key not in os.environ:
					os.environ[key] = val
	except Exception as e:
		LOG.warning("could not read .env (%s): %s", path, e)


def env(key: str, default: Optional[str] = None) -> str:
	v = os.environ.get(key, default)
	if v is None or v == "":
		raise RuntimeError(f"Missing env: {key}")
	return v


class HesabixClient:
	def __init__(self, base_url: str, business_id: int, pbx_id: int, token: str) -> None:
		self.base = base_url.rstrip("/")
		self.business_id = business_id
		self.pbx_id = pbx_id
		self.token = token

	def _headers(self) -> Dict[str, str]:
		return {
			"Authorization": f"Bearer {self.token}",
			"Content-Type": "application/json",
			"X-Hesabix-Business-Id": str(self.business_id),
			"X-Hesabix-Pbx-Id": str(self.pbx_id),
		}

	def _post(self, path: str, payload: Dict[str, Any], *, timeout: int = 20) -> Dict[str, Any]:
		req = request.Request(
			f"{self.base}{path}",
			data=json.dumps(payload).encode("utf-8"),
			headers=self._headers(),
			method="POST",
		)
		with request.urlopen(req, timeout=timeout) as resp:
			return json.loads(resp.read().decode("utf-8"))

	def _get(self, path: str) -> Dict[str, Any]:
		req = request.Request(f"{self.base}{path}", headers=self._headers(), method="GET")
		with request.urlopen(req, timeout=20) as resp:
			return json.loads(resp.read().decode("utf-8"))

	def heartbeat(self, status: str = "ok", **extra: Any) -> None:
		body = {"status": status, "connector_version": "0.1.0", **extra}
		try:
			self._post("/api/v1/telephony/connector/heartbeat", body)
		except Exception as e:
			LOG.warning("heartbeat failed: %s", e)

	def send_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
		try:
			data = self._post("/api/v1/telephony/connector/events", event)
			payload = data.get("data") if isinstance(data, dict) else None
			return payload if isinstance(payload, dict) else (data if isinstance(data, dict) else {})
		except Exception as e:
			LOG.warning("event failed: %s", e)
			return {}

	def poll_commands(self) -> list:
		try:
			data = self._get("/api/v1/telephony/connector/commands/poll?limit=10")
			payload = data.get("data") or data
			items = payload.get("items") if isinstance(payload, dict) else []
			return items or []
		except Exception as e:
			LOG.warning("poll failed: %s", e)
			return []

	def ack(self, command_id: str, accepted: bool = True, **extra: Any) -> bool:
		try:
			response = self._post(
				f"/api/v1/telephony/connector/commands/{command_id}/ack",
				{"accepted": accepted, **extra}, timeout=3,
			)
			data = response.get("data") or response
			return (isinstance(data, dict) and data.get("ok") is True
				and data.get("command_id") == command_id
				and data.get("status") == ("acked" if accepted else "failed"))
		except Exception:
			LOG.warning("Command acknowledgement not confirmed")
			return False


class AmiClient:
	"""کلاینت AMI بسیار ساده برای Login / Originate / رویدادهای متنی."""

	def __init__(self, host: str, port: int, username: str, secret: str) -> None:
		self.host = host
		self.port = port
		self.username = username
		self.secret = secret
		self._sock: Optional[socket.socket] = None
		self._buf = b""
		self._lock = threading.Lock()
		self._capture = threading.local()

	def connect(self) -> None:
		self._sock = socket.create_connection((self.host, self.port), timeout=10)
		self._sock.settimeout(1.0)
		self._login()

	def close(self) -> None:
		if self._sock:
			try:
				self._sock.close()
			except Exception:
				pass
			self._sock = None

	def _send(self, lines: Union[Dict[str, str], List[Tuple[str, str]]]) -> None:
		assert self._sock is not None
		items = list(lines.items()) if isinstance(lines, dict) else list(lines)
		captured = getattr(self._capture, "actions", None)
		if captured is not None:
			if len(captured) >= 32:
				raise RuntimeError("AMI action count exceeds command limit")
			kind = next((str(v) for k, v in items if k.lower() == "action"), "")
			original_id = next((str(v) for k, v in items if k.lower() == "actionid"), "")
			action = Action(kind, original_id=original_id)
			items = [(k, v) for k, v in items if k.lower() != "actionid"]
			items.append(("ActionID", action.action_id))
			captured.append(action)
		# Reject delimiter injection in any AMI header, not just action identifiers.
		if any("\r" in str(k) or "\n" in str(k) or "\r" in str(v) or "\n" in str(v) for k, v in items):
			raise ValueError("Invalid AMI header")
		payload = "".join(f"{k}: {v}\r\n" for k, v in items) + "\r\n"
		with self._lock:
			self._sock.sendall(payload.encode("utf-8"))

	def begin_capture(self):
		if getattr(self._capture, "actions", None) is not None:
			raise RuntimeError("Nested AMI capture")
		self._capture.actions = []

	def end_capture(self):
		actions = self._capture.actions
		self._capture.actions = None
		return actions

	def _login(self) -> None:
		self._send({"Action": "Login", "Username": self.username, "Secret": self.secret})
		# پاسخ Login را بخوان
		deadline = time.time() + 5
		buf = b""
		assert self._sock is not None
		while time.time() < deadline:
			try:
				chunk = self._sock.recv(4096)
				if not chunk:
					break
				buf += chunk
				if b"\r\n\r\n" in buf:
					break
			except socket.timeout:
				continue
		text = buf.decode("utf-8", errors="ignore")
		if "Success" not in text and "Authentication accepted" not in text:
			raise RuntimeError(f"AMI login rejected: {text[:300]!r}")

	def originate(self, extension: str, destination: str, context: str = "from-internal", timeout_ms: int = 30000) -> None:
		self._send(
			{
				"Action": "Originate",
				"Channel": f"Local/{extension}@{context}",
				"Context": context,
				"Exten": destination,
				"Priority": "1",
				"Timeout": str(timeout_ms),
				"CallerID": extension,
				"Async": "true",
			}
		)

	def originate_to_application(
		self,
		channel: str,
		application: str,
		data: str,
		*,
		caller_id: str = "",
		timeout_ms: int = 30000,
		variable: Optional[str] = None,
		action_id: Optional[str] = None,
		variables: Optional[Dict[str, str]] = None,
	) -> None:
		items: List[Tuple[str, str]] = [
			("Action", "Originate"),
			("Channel", channel),
			("Application", application),
			("Data", data),
			("Timeout", str(timeout_ms)),
			("Async", "true"),
			# بدون EarlyMedia اپلیکیشن AudioSocket فقط بعد از Answer مقصد اجرا می‌شود
			# و Softphone در حالت «در حال زنگ زدن» بی‌صدا می‌ماند.
			("EarlyMedia", "true"),
		]
		if caller_id:
			items.append(("CallerID", caller_id))
		if action_id:
			items.append(("ActionID", action_id))
		vars_map: Dict[str, str] = dict(variables or {})
		if variable and "=" in variable:
			k, _, v = variable.partition("=")
			vars_map[k.strip()] = v
		for k, v in vars_map.items():
			items.append(("Variable", f"{k}={v}"))
		self._send(items)

	def play_dtmf(self, channel: str, digit: str) -> None:
		self._send({"Action": "PlayDTMF", "Channel": channel, "Digit": digit})

	def hangup(self, channel: str) -> None:
		self._send({"Action": "Hangup", "Channel": channel, "Cause": "16"})

	def set_var(self, channel: str, variable: str, value: str, *, action_id: str = "") -> None:
		self._send(
			{
				"Action": "Setvar",
				"Channel": channel,
				"Variable": variable,
				"Value": value,
				**({"ActionID": action_id} if action_id else {}),
			}
		)

	def redirect(self, channel: str, exten: str, context: str = "from-internal", *, action_id: str = "") -> None:
		self._send(
			{
				"Action": "Redirect",
				"Channel": channel,
				"Exten": exten,
				"Context": context,
				"Priority": "1",
				**({"ActionID": action_id} if action_id else {}),
			}
		)

	def park_or_hold(self, channel: str) -> None:
		# Issabel/Asterisk: soft hold via Park or Redirect to parking lot if configured
		self._send(
			{
				"Action": "Park",
				"Channel": channel,
			}
		)

	def read_events(self):
		assert self._sock is not None
		while True:
			try:
				chunk = self._sock.recv(4096)
				if not chunk:
					break
				self._buf += chunk
				while b"\r\n\r\n" in self._buf:
					raw, self._buf = self._buf.split(b"\r\n\r\n", 1)
					text = raw.decode("utf-8", errors="ignore")
					ev: Dict[str, str] = {}
					headers = {}
					ambiguous = False
					for line in text.split("\r\n"):
						if ": " in line:
							k, v = line.split(": ", 1)
							k,v = k.strip(),v.strip()
							lower = k.lower()
							if lower in ("event","response","actionid","uniqueid","channel","userevent","audiouuid") and lower in headers and headers[lower]!=v:
								ambiguous = True
							headers[lower] = v
							ev[k] = v
					if ambiguous:
						# No further dispatch after ambiguous AMI identity evidence.
						return
					if ev:
						yield ev
			except socket.timeout:
				yield {"Event": "Idle"}
			except Exception as e:
				LOG.error("AMI read error: %s", e)
				break


def map_ami_event(ev: Dict[str, str]) -> Optional[Dict[str, Any]]:
	name = ev.get("Event")
	if name == "UserEvent" and (ev.get("UserEvent") or "") == "HesabixInboundSoftphone":
		extension = ev.get("Extension") or "500"
		return {
			"event_id": str(uuid.uuid4()),
			"type": "call.ringing",
			"uniqueid": ev.get("Uniqueid") or str(uuid.uuid4()),
			"linkedid": ev.get("Linkedid"),
			"direction": "inbound",
			"from": ev.get("CallerID") or ev.get("CallerIDNum"),
			"to": extension,
			"extension": extension,
			"channel": ev.get("Channel"),
			"softphone_relay": True,
		}
	if name == "DialBegin":
		return {
			"event_id": str(uuid.uuid4()),
			"type": "call.ringing",
			"uniqueid": ev.get("DestUniqueid") or ev.get("Uniqueid") or str(uuid.uuid4()),
			"linkedid": ev.get("Linkedid"),
			"direction": "inbound",
			"from": ev.get("CallerIDNum"),
			"to": ev.get("DestExten") or ev.get("Exten"),
			"extension": ev.get("DestCallerIDNum") or ev.get("DestExten"),
			"channel": ev.get("Channel"),
			"dest_channel": ev.get("DestChannel"),
		}
	if name == "Newstate" and (ev.get("ChannelStateDesc") or "") == "Up":
		return {
			"event_id": str(uuid.uuid4()),
			"type": "call.answered",
			"uniqueid": ev.get("Uniqueid") or str(uuid.uuid4()),
			"linkedid": ev.get("Linkedid"),
			"from": ev.get("CallerIDNum"),
			"to": ev.get("ConnectedLineNum") or ev.get("Exten"),
			"channel": ev.get("Channel"),
		}
	if name == "Hangup":
		return {
			"event_id": str(uuid.uuid4()),
			"type": "call.ended",
			"uniqueid": ev.get("Uniqueid") or str(uuid.uuid4()),
			"linkedid": ev.get("Linkedid"),
			"hangup_cause": ev.get("Cause"),
			"extension": ev.get("CallerIDNum"),
			"from": ev.get("CallerIDNum"),
			"to": ev.get("ConnectedLineNum"),
			"channel": ev.get("Channel"),
		}
	return None


def _local_channel_mates(channel: str) -> List[str]:
	ch = (channel or "").strip()
	if not ch:
		return []
	out = [ch]
	if ch.endswith(";1"):
		out.append(ch[:-2] + ";2")
	elif ch.endswith(";2"):
		out.append(ch[:-2] + ";1")
	return out


def main() -> int:
	logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
	# مسیرهای محتمل .env
	for candidate in (
		os.environ.get("HESABIX_PBX_ENV"),
		"/opt/HesabixTelephonyConnector/.env",
		os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"),
		os.path.join(os.getcwd(), ".env"),
	):
		if candidate:
			load_dotenv(candidate)

	# Explicit isolated rehearsal, before AMI/API credentials or legacy startup.
	multiplex_mode = os.environ.get("ARC_MULTIPLEX_REHEARSAL", "0")
	if multiplex_mode not in ("0", "1"):
		LOG.error("Invalid ARC_MULTIPLEX_REHEARSAL setting")
		return 1
	unified_mode = os.environ.get("ARC_UNIFIED_MULTIPLEX", "0")
	turnover_mode = os.environ.get("ARC_UNIFIED_TURNOVER","0")
	if turnover_mode not in ("0","1") or (turnover_mode=="1" and unified_mode!="1"):
		LOG.error("Invalid coordinated turnover configuration")
		return 1
	if unified_mode not in ("0","1") or (unified_mode=="1" and multiplex_mode=="1"):
		LOG.error("Invalid unified media configuration")
		return 1
	if unified_mode=="1" and (os.environ.get("ARC_BRIDGE_JOURNAL_ENABLED")!="1"
			or "ARC_AMI_EVIDENCE_FD" not in os.environ
			or os.environ.get("MEDIA_TUNNEL_ENABLED","1")=="0"
			or os.environ.get("AUDIOSOCKET_HOST","127.0.0.1")!="127.0.0.1"
			or os.environ.get("HESABIX_MEDIA_INSECURE_SSL")=="1"):
		LOG.error("Unified media requires journal, evidence relay and verified control connection")
		return 1
	if multiplex_mode == "1":
		try:
			from media_multiplex_runtime import rehearsal_main
		except ImportError:
			from app.media_multiplex_runtime import rehearsal_main
		return rehearsal_main()

	try:
		api = HesabixClient(
			base_url=env("HESABIX_API_URL"),
			business_id=int(env("HESABIX_BUSINESS_ID")),
			pbx_id=int(env("HESABIX_PBX_ID")),
			token=env("HESABIX_CONNECTOR_TOKEN"),
		)
		ami = AmiClient(
			host=os.environ.get("AMI_HOST", "127.0.0.1"),
			port=int(os.environ.get("AMI_PORT", "5038")),
			username=env("AMI_USER"),
			secret=env("AMI_SECRET"),
		)
	except Exception as e:
		LOG.error("پیکربندی ناقص یا نامعتبر: %s", e)
		return 1

	try:
		journal = CommandJournal(
			os.environ.get("HESABIX_COMMAND_STATE_DIR", "/var/lib/hesabix-telephony-connector"),
			base_url=api.base, business_id=api.business_id, pbx_id=api.pbx_id,
		)
	except Exception:
		LOG.error("Persistent command journal unavailable; connector refused to start")
		return 1
	bridge_journal = None
	if os.environ.get("ARC_BRIDGE_JOURNAL_ENABLED") == "1":
		try:
			bridge_journal = BridgeJournal(journal.db.execute("PRAGMA database_list").fetchone()[2])
			if bridge_journal.uncertain_count():
				LOG.warning("Unresolved bridge identities require reconciliation: %d", bridge_journal.uncertain_count())
		except Exception:
			LOG.error("Persistent bridge journal unavailable; connector refused to start")
			journal.close()
			return 1
	# Staging turnover never restarts over unresolved effects. The process
	# lock is still held and both journals have quarantined crash leftovers.
	# Completed but unacknowledged commands are not uncertain PBX actions.
	if turnover_mode=="1" and (bridge_journal is None or journal.uncertain_count()
			or bridge_journal.uncertain_count()):
		LOG.error("Turnover startup refused: journal reconciliation required")
		if bridge_journal is not None:
			bridge_journal.close()
		journal.close()
		return 1
	evidence = None
	tracker = AmiResponseTracker(journal)
	if journal.uncertain_count():
		LOG.warning("Uncertain command dispatches require operator reconciliation: %d", journal.uncertain_count())

	def flush_command_acks(limit=1):
		for cid, accepted, reason in journal.pending_acks(limit):
			if api.ack(cid, accepted=accepted, dispatch_state=reason):
				journal.mark_acked(cid)
			else:
				journal.defer_ack(cid)

	LOG.info("Connecting AMI %s@%s:%s …", ami.username, ami.host, ami.port)
	try:
		ami.connect()
	except Exception as e:
		LOG.error("اتصال/ورود AMI ناموفق: %s", e)
		LOG.error("روی سرور تلفن بررسی کنید: manager.conf، AMI_USER/AMI_SECRET، و: asterisk -rx 'manager show connected'")
		journal.close()
		return 1

	try:
		api.heartbeat(status="ok", media_tunnel=False)
	except Exception as e:
		LOG.error("heartbeat حسابیکس ناموفق: %s", e)
		ami.close()
		journal.close()
		return 1

	# Softphone media state
	as_uuid_to_session: Dict[str, str] = {}
	session_to_as_uuid: Dict[str, str] = {}
	session_to_bridge_id: Dict[str, str] = {}
	session_to_call_id: Dict[str, Any] = {}
	online_agents_by_ext: Dict[str, str] = {}  # extension -> session_id
	session_channels: Dict[str, Set[str]] = {}
	uniqueid_to_session: Dict[str, str] = {}
	action_to_session: Dict[str, str] = {}
	cancelled_sessions: Dict[str, float] = {}
	hangup_initiated: Set[str] = set()
	media_lock = threading.Lock()
	tunnel_ref: Dict[str, Any] = {"client": None}

	def _prepare_bridge(session_id, as_uuid, *, call_id=None, bridge_id=None):
		with media_lock:
			# The same physical bridge UUID must be available to both control peers.
			if unified_mode=="1" and not bridge_id:
				bridge_id = session_to_bridge_id.get(session_id) if session_to_as_uuid.get(session_id)==as_uuid else None
				bridge_id = bridge_id or str(uuid.uuid4())
			if bridge_journal is not None:
				try:
					if not bridge_journal.prepare(session_id, as_uuid, call_id=call_id, bridge_id=bridge_id):
						return False
				except Exception:
					LOG.warning("Bridge identity could not be persisted")
					return False
			if unified_mode=="1" and not audio_server.reserve(session_id,as_uuid):
				return False
			as_uuid_to_session[as_uuid] = session_id
			session_to_as_uuid[session_id] = as_uuid
			if bridge_id:
				session_to_bridge_id[session_id] = bridge_id
			if call_id is not None:
				session_to_call_id[session_id] = call_id
			return True

	def _admit_audio(as_uuid):
		with media_lock:
			return as_uuid in as_uuid_to_session

	def _remember_channel(session_id: str, channel: Optional[str] = None, uniqueid: Optional[str] = None) -> None:
		if not session_id:
			return
		with media_lock:
			bucket = session_channels.setdefault(session_id, set())
			for ch in _local_channel_mates(channel or ""):
				bucket.add(ch)
			if uniqueid:
				uniqueid_to_session[str(uniqueid)] = session_id

	def _session_from_ami(ev: Dict[str, str]) -> str:
		aid = ev.get("ActionID") or ""
		uid = ev.get("Uniqueid") or ""
		lid = ev.get("Linkedid") or ""
		ch = ev.get("Channel") or ""
		dest = ev.get("DestChannel") or ""
		with media_lock:
			if aid and aid in action_to_session:
				return action_to_session[aid]
			if uid and uid in uniqueid_to_session:
				return uniqueid_to_session[uid]
			if lid and lid in uniqueid_to_session:
				return uniqueid_to_session[lid]
			for sid, chans in session_channels.items():
				if ch in chans or dest in chans:
					return sid
		return ""

	def _track_ami_event(ev: Dict[str, str]) -> None:
		name = ev.get("Event") or ""
		if name not in ("Newchannel", "Newstate", "DialBegin", "BridgeEnter", "OriginateResponse", "Hangup"):
			return
		sid = _session_from_ami(ev)
		if name == "OriginateResponse":
			aid = ev.get("ActionID") or ""
			if not sid and aid:
				with media_lock:
					sid = action_to_session.get(aid, "")
		if not sid:
			return
		_remember_channel(sid, ev.get("Channel"), ev.get("Uniqueid"))
		_remember_channel(sid, ev.get("DestChannel"), ev.get("DestUniqueid"))
		if ev.get("Linkedid"):
			_remember_channel(sid, None, ev.get("Linkedid"))

	def _session_cancelled(session_id: str) -> bool:
		if not session_id:
			return False
		exp = cancelled_sessions.get(session_id)
		if not exp:
			return False
		if exp < time.time():
			cancelled_sessions.pop(session_id, None)
			return False
		return True

	def _hangup_session(
		*,
		session_id: str = "",
		as_uuid: str = "",
		channels: Optional[List[Any]] = None,
		extra_channel: str = "",
		strict: bool = False,
		expected_call_id: Any = None,
	) -> None:
		chans: Set[str] = set()
		detach_target = None
		for raw in channels or []:
			chans.update(_local_channel_mates(str(raw or "")))
		chans.update(_local_channel_mates(extra_channel))
		with media_lock:
			current_audio = session_to_as_uuid.get(session_id) if session_id else None
			current_call = session_to_call_id.get(session_id) if session_id else None
			mapped_session = as_uuid_to_session.get(as_uuid) if as_uuid else None
			if ((session_id and as_uuid and current_audio and current_audio != as_uuid)
					or (session_id and mapped_session and mapped_session != session_id)
					or (expected_call_id is not None and current_call is not None
						and str(current_call) != str(expected_call_id))):
				if strict:
					raise RuntimeError("Stale hangup generation")
				LOG.warning("Stale bridge stop rejected")
				return
			if (strict and session_id and type(expected_call_id) is int
					and expected_call_id > 0 and current_call == expected_call_id
					and current_audio and (not as_uuid or as_uuid == current_audio)
					and as_uuid_to_session.get(current_audio) == session_id):
				detach_target = (session_id, current_audio, expected_call_id)
			if session_id:
				cancelled_sessions[session_id] = time.time() + 120.0
				hangup_initiated.add(session_id)
				chans.update(session_channels.get(session_id, set()))
			if not as_uuid and session_id:
				as_uuid = session_to_as_uuid.get(session_id, "") or ""
			if as_uuid:
				mapped = as_uuid_to_session.get(as_uuid, "")
				if mapped:
					chans.update(session_channels.get(mapped, set()))
					session_id = session_id or mapped
		if bridge_journal is not None and session_id:
			with media_lock:
				current = session_to_as_uuid.get(session_id)
				if not current or (as_uuid and current != as_uuid):
					raise RuntimeError("Unverified bridge hangup target")
				if not bridge_journal.terminate(session_id, current, uncertain=True):
					raise RuntimeError("Bridge state could not be quarantined")
		LOG.info("hangup session=%s uuid=%s channels=%s", session_id, as_uuid, sorted(chans))
		if strict and not chans and not as_uuid:
			raise RuntimeError("No identifiable hangup target")
		failed = False
		for ch in list(chans):
			if not ch:
				continue
			try:
				ami.hangup(ch)
			except Exception:
				failed = True
				LOG.debug("AMI hangup failed channel=%s", ch)
		if as_uuid:
			audio_server.hangup(as_uuid)
		removed = False
		with media_lock:
			if session_id and session_to_as_uuid.get(session_id, "") == as_uuid:
				session_channels.pop(session_id, None)
				session_to_as_uuid.pop(session_id, None)
				session_to_bridge_id.pop(session_id, None)
				session_to_call_id.pop(session_id, None)
				removed = True
			if as_uuid and as_uuid_to_session.get(as_uuid) == session_id:
				as_uuid_to_session.pop(as_uuid, None)
		if removed and detach_target and not audio_server.has_connection(detach_target[1]):
			# Best-effort local media observation only; never an AMI ACK.
			client = tunnel_ref.get("client")
			if client:
				try:
					client.send_json({
						"type": "bridge.media_detached", "session_id": detach_target[0],
						"audiosocket_uuid": detach_target[1], "call_id": detach_target[2],
					})
				except Exception:
					LOG.warning("Media-detach observation not delivered")
		if strict and failed:
			raise RuntimeError("Hangup dispatch uncertain")

	def _notify_bridge_active(session_id: str, as_uuid: str, *, call_id: Any = None) -> None:
		client = tunnel_ref.get("client")
		if not client or not session_id:
			return
		with media_lock:
			if session_to_as_uuid.get(session_id) != as_uuid:
				return
			if bridge_journal is not None and not bridge_journal.activate(session_id, as_uuid):
				return
			bridge_id = session_to_bridge_id.get(session_id)
			if call_id is None:
				call_id = session_to_call_id.get(session_id)
		payload: Dict[str, Any] = {
			"type": "bridge.active",
			"session_id": session_id,
			"audiosocket_uuid": as_uuid,
		}
		if bridge_id:
			payload["bridge_id"] = bridge_id
		if call_id is not None:
			payload["call_id"] = call_id
		client.send_json(payload)

	def on_as_pcm(as_uuid: str, pcm: bytes) -> None:
		with media_lock:
			session_id = as_uuid_to_session.get(as_uuid)
		client: Optional[MediaTunnelClient] = tunnel_ref.get("client")
		if session_id and client:
			client.send_pcm(session_id, pcm)

	def on_as_connect(as_uuid: str) -> None:
		with media_lock:
			session_id = as_uuid_to_session.get(as_uuid)
		if session_id:
			LOG.info("AudioSocket ready → bridge.active session=%s uuid=%s", session_id, as_uuid)
			_notify_bridge_active(session_id, as_uuid)

	def on_as_hangup(as_uuid: str) -> None:
		# Unified admission is one-use and this callback belongs to the
		# exact registered socket. Revoke before journal/control-tunnel I/O.
		if unified_mode=="1" and evidence is not None:
			evidence.audio_detached(as_uuid)
		with media_lock:
			session_id = as_uuid_to_session.pop(as_uuid, None)
			if session_id and session_to_as_uuid.get(session_id) == as_uuid:
				if bridge_journal is not None:
					bridge_journal.terminate(session_id, as_uuid, uncertain=True)
				session_to_as_uuid.pop(session_id, None)
				session_to_bridge_id.pop(session_id, None)
			else:
				session_id = None
		if session_id and session_id in hangup_initiated:
			hangup_initiated.discard(session_id)
			return
		client = tunnel_ref.get("client")
		if client and session_id:
			client.send_json({"type": "bridge.failed", "session_id": session_id, "reason": "audiosocket_hangup", "audiosocket_uuid": as_uuid})

	def on_tunnel_pcm(session_id: str, pcm: bytes) -> None:
		if unified_mode=="1":
			return
		with media_lock:
			as_uuid = session_to_as_uuid.get(session_id)
		if as_uuid:
			audio_server.send_pcm(as_uuid, pcm)

	def on_tunnel_json(payload: Dict[str, Any]) -> None:
		typ = payload.get("type")
		if typ == "bridge.start":
			session_id = str(payload.get("session_id") or "")
			as_uuid = str(payload.get("audiosocket_uuid") or "")
			bridge_id = str(payload.get("bridge_id") or "")
			if session_id and as_uuid:
				if not _prepare_bridge(session_id, as_uuid, call_id=payload.get("call_id"), bridge_id=bridge_id):
					LOG.warning("Bridge start rejected; identity unresolved")
					return
				# اگر AudioSocket از قبل وصل است (نادر)، فوری active کن؛ وگرنه بعد از TCP connect
				if audio_server.has_connection(as_uuid):
					_notify_bridge_active(session_id, as_uuid, call_id=payload.get("call_id"))
				else:
					LOG.info("bridge.start mapped session=%s uuid=%s (waiting AudioSocket)", session_id, as_uuid)
		elif typ == "bridge.stop":
			session_id = str(payload.get("session_id") or "")
			as_uuid = str(payload.get("audiosocket_uuid") or "")
			raw_channels = payload.get("channels") if isinstance(payload.get("channels"), list) else []
			_hangup_session(
				session_id=session_id,
				as_uuid=as_uuid,
				channels=raw_channels,
				extra_channel=str(payload.get("channel") or ""),
			)
		elif typ == "agent.online":
			ext = str(payload.get("extension") or "").strip()
			sid = str(payload.get("session_id") or "").strip()
			if ext and sid:
				with media_lock:
					online_agents_by_ext[ext] = sid
			LOG.info("softphone agent online ext=%s session=%s", ext, sid)
		elif typ == "agent.offline":
			sid = str(payload.get("session_id") or "").strip()
			ext = str(payload.get("extension") or "").strip()
			with media_lock:
				if ext and online_agents_by_ext.get(ext) == sid:
					online_agents_by_ext.pop(ext, None)
				elif sid:
					for k, v in list(online_agents_by_ext.items()):
						if v == sid:
							online_agents_by_ext.pop(k, None)
			LOG.info("softphone agent offline session=%s", sid)

	audio_host = os.environ.get("AUDIOSOCKET_HOST", "127.0.0.1")
	audio_port = int(os.environ.get("AUDIOSOCKET_PORT", "9092"))
	try:
		if unified_mode=="1":
			try:
				from media_unified_runtime import UnifiedAudioRuntime
			except ImportError:
				from app.media_unified_runtime import UnifiedAudioRuntime
			audio_server = UnifiedAudioRuntime(url=env("ARC_UNIFIED_MULTIPLEX_URL"),
				ca_file=env("ARC_UNIFIED_MULTIPLEX_CA"),port=audio_port,
				business_id=api.business_id,pbx_id=api.pbx_id,
				on_connect=on_as_connect,on_hangup=on_as_hangup,allow_turnover=turnover_mode=="1")
		else:
			audio_server = AudioSocketServer(
				host=audio_host,port=audio_port,on_pcm=on_as_pcm,
				on_hangup=on_as_hangup,on_connect=on_as_connect,
				admit=_admit_audio if bridge_journal is not None else None)
		audio_server.start()
	except Exception as e:
		if unified_mode=="1":
			LOG.error("Unified audio unavailable; no legacy fallback")
			ami.close()
			bridge_journal.close()
			journal.close()
			return 1
		LOG.error("شروع AudioSocket ناموفق: %s — Softphone Relay کار نمی‌کند تا پورت آزاد شود.", e)

	# Optional, inherited local rehearsal relay; disabled in normal deployments.
	def _dispatch_identity(audio_uuid, require_active):
		with media_lock:
			sid = as_uuid_to_session.get(audio_uuid)
			if not sid or session_to_as_uuid.get(sid) != audio_uuid:
				return None
			call_id = session_to_call_id.get(sid)
			if type(call_id) is not int or call_id < 1 or bridge_journal is None:
				return None
			state = bridge_journal.state(audio_uuid)
			if state not in ("prepared","active"):
				return None
			if require_active and (state != "active" or not audio_server.has_connection(audio_uuid)):
				return None
			return sid,call_id

	if "ARC_AMI_EVIDENCE_FD" in os.environ:
		try:
			if bridge_journal is None:
				raise ValueError("Bridge journal required")
			evidence = DispatchEvidenceSink.inherited(os.environ["ARC_AMI_EVIDENCE_FD"],
				business_id=api.business_id,pbx_id=api.pbx_id,lookup=_dispatch_identity,recycle=turnover_mode=="1")
			tracker.on_confirmed = evidence.confirmed
		except Exception:
			LOG.error("Private AMI evidence relay unavailable; connector refused to start")
			audio_server.stop()
			ami.close()
			if bridge_journal is not None:
				bridge_journal.close()
			journal.close()
			return 1

	media_enabled = os.environ.get("MEDIA_TUNNEL_ENABLED", "1") != "0"
	if media_enabled:
		tunnel = MediaTunnelClient(
			api_base=api.base,
			business_id=api.business_id,
			pbx_id=api.pbx_id,
			token=api.token,
			on_json=on_tunnel_json,
			on_pcm=on_tunnel_pcm,
		)
		tunnel_ref["client"] = tunnel
		tunnel.start()
		LOG.info("Media tunnel starter → %s", tunnel.ws_url)
	else:
		LOG.warning("MEDIA_TUNNEL_ENABLED=0 — فقط CTI بدون Softphone Relay")

	LOG.info("Connector آماده است (AMI + Hesabix + Softphone media).")

	last_hb = 0.0
	last_poll = 0.0
	last_ack_flush = 0.0
	last_media_ping = 0.0
	try:
		for ev in ami.read_events():
			if unified_mode=="1" and (audio_server.failed or audio_server.capacity_drained):
				if audio_server.capacity_drained:
					LOG.warning("Media identity capacity drained; operator reconciliation required")
				else:
					LOG.error("Unified audio generation ended; fresh authorization required")
				return 1
			if evidence is not None:
				evidence.observe(ev)
			tracker.observe(ev)
			tracker.expire()
			if evidence is not None:
				evidence.flush()
			now = time.time()
			if now - last_hb > 60:
				api.heartbeat(status="ok", media_tunnel=bool(tunnel_ref.get("client") and tunnel_ref["client"].connected))
				last_hb = now
			# ping رسانه جدا از heartbeat حسابیکس — تا tunnel_online سمت API پایدار بماند
			if now - last_media_ping > 15:
				client = tunnel_ref.get("client")
				if client and client.connected:
					client.send_json({"type": "ping", "ts": int(now)})
				last_media_ping = now
			if now - last_ack_flush > 15:
				flush_command_acks()
				last_ack_flush = now
			if now - last_poll > 0.4 and len(tracker.pending) <= 54:
				for cmd in api.poll_commands():
					if not isinstance(cmd, dict):
						continue
					cid = cmd.get("command_id")
					ctype = cmd.get("type")
					decision = journal.claim(cmd)
					if decision != "execute":
						if decision == "replay_ack":
							accepted, reason = journal.outcome(cid)
							if api.ack(cid, accepted=accepted, dispatch_state=reason):
								journal.mark_acked(cid)
						else:
							LOG.warning("Command replay rejected; reconciliation required")
						continue
					# Reject new media commands at capacity before a bridge
					# journal entry, inbound intent or AMI action is created.
					if (unified_mode=="1" and ctype in ("softphone_bridge_in","softphone_bridge_out")
							and audio_server.admission.exhausted):
						journal.complete(cid,accepted=False,reason="unsupported_or_invalid")
						if api.ack(cid,accepted=False,dispatch_state="unsupported_or_invalid"):
							journal.mark_acked(cid)
						continue
					accepted, reason = True, "submitted_to_ami"
					inbound_intent = None
					if ctype=="softphone_bridge_in" and evidence is not None:
						inbound_intent = evidence.claim_inbound(cmd)
						if inbound_intent is None:
							journal.complete(cid,accepted=False,reason="unsupported_or_invalid")
							if api.ack(cid,accepted=False,dispatch_state="unsupported_or_invalid"):
								journal.mark_acked(cid)
							continue
					ami.begin_capture()
					try:
						if ctype == "originate":
							ami.originate(
								extension=str(cmd.get("extension")),
								destination=str(cmd.get("destination")),
								context=str(cmd.get("context") or "from-internal"),
								timeout_ms=int(cmd.get("timeout_ms") or 30000),
							)
						elif ctype == "softphone_bridge_out":
							destination = str(cmd.get("destination"))
							context = str(cmd.get("context") or "from-internal")
							as_uuid = str(cmd.get("audiosocket_uuid") or uuid.uuid4())
							session_id = str(cmd.get("session_id") or "")
							host = str(cmd.get("audiosocket_host") or audio_host)
							port = int(cmd.get("audiosocket_port") or audio_port)
							if _session_cancelled(session_id):
								accepted, reason = False, "session_cancelled"
								LOG.info("skip softphone_bridge_out; session cancelled %s", session_id)
							else:
								if session_id and not _prepare_bridge(session_id, as_uuid, call_id=cmd.get("call_id")):
									raise RuntimeError("Bridge identity unresolved")
								if bridge_journal is not None and not session_id:
									raise RuntimeError("Bridge session required")
								with media_lock:
									if session_id:
										action_to_session[as_uuid] = session_id
										if cmd.get("call_id") is not None:
											session_to_call_id[session_id] = cmd.get("call_id")
								# Asterisk AudioSocket(uuid,host:port) — ترتیب آرگومان مهم است.
								# /n روی Local مانع channel optimization می‌شود تا AudioSocket قطع نشود.
								# Read-only evidence; failure does not enable DTMF or prevent ordinary calls.
								if evidence is not None:
									evidence.arm_outbound(dict(cmd,audiosocket_uuid=as_uuid,session_id=session_id))
								ami.originate_to_application(
									channel=f"Local/{destination}@{context}/n",
									application="AudioSocket",
									data=f"{as_uuid},{host}:{port}",
									caller_id=str(cmd.get("extension") or ""),
									timeout_ms=int(cmd.get("timeout_ms") or 30000),
									action_id=as_uuid,
									variables={
										"HSX_UUID": as_uuid,
										"__HSX_UUID": as_uuid,
										"__HSX_SID": session_id,
									},
								)
								LOG.info(
									"softphone_bridge_out dest=%s uuid=%s as=%s:%s",
									destination,
									as_uuid,
									host,
									port,
								)
								# bridge.active بعد از TCP AudioSocket (on_as_connect) تا میکروفون/سکوت به‌موقع برسد
								if audio_server.has_connection(as_uuid):
									_notify_bridge_active(session_id, as_uuid, call_id=cmd.get("call_id"))
						elif ctype == "softphone_bridge_in":
							as_uuid = str(cmd.get("audiosocket_uuid") or uuid.uuid4())
							session_id = str(cmd.get("session_id") or "")
							channel = cmd.get("channel")
							host = str(cmd.get("audiosocket_host") or audio_host)
							port = int(cmd.get("audiosocket_port") or audio_port)
							if _session_cancelled(session_id):
								accepted, reason = False, "session_cancelled"
								LOG.info("skip softphone_bridge_in; session cancelled %s", session_id)
							else:
								if session_id and not _prepare_bridge(session_id, as_uuid, call_id=cmd.get("call_id")):
									raise RuntimeError("Bridge identity unresolved")
								if bridge_journal is not None and not session_id:
									raise RuntimeError("Bridge session required")
								with media_lock:
									if session_id:
										action_to_session[as_uuid] = session_id
								if channel:
									_remember_channel(session_id, str(channel))
									# انتقال کانال زنگ‌خور به AudioSocket — UUID را روی کانال ست کن
									if inbound_intent is not None:
										ami.set_var(str(channel),"HSX_UUID",as_uuid,action_id=as_uuid)
										ami.redirect(str(channel),"s",context="hesabix-softphone-relay",action_id=as_uuid)
									else:
										ami.set_var(str(channel), "HSX_UUID", as_uuid)
										ami.redirect(str(channel), "s", context="hesabix-softphone-relay")
								else:
									ext = str(cmd.get("extension") or "")
									ami.originate_to_application(
										channel=f"Local/{ext}@from-internal/n",
										application="AudioSocket",
										data=f"{as_uuid},{host}:{port}",
										caller_id=ext,
										timeout_ms=30000,
										action_id=as_uuid,
										variables={
											"HSX_UUID": as_uuid,
											"__HSX_UUID": as_uuid,
											"__HSX_SID": session_id,
										},
									)
								if audio_server.has_connection(as_uuid):
									_notify_bridge_active(session_id, as_uuid, call_id=cmd.get("call_id"))
						elif ctype == "softphone_dtmf":
							if unified_mode=="1":
								# No legacy channel fallback in the distributed runtime.
								channel = evidence.dtmf_channel(cmd) if evidence is not None else None
								with media_lock:
									sid,audio = cmd.get("session_id"),cmd.get("audiosocket_uuid")
									if (channel and session_to_as_uuid.get(sid)==audio
											and as_uuid_to_session.get(audio)==sid
											and session_to_call_id.get(sid)==cmd.get("call_id")
											and session_to_bridge_id.get(sid)==cmd.get("bridge_id")
											and bridge_journal is not None and bridge_journal.state(audio)=="active"
											and audio_server.has_connection(audio)):
										ami.play_dtmf(channel,cmd["digit"])
									else:
										accepted, reason = False, "unsupported_or_invalid"
							else:
								channel = cmd.get("channel")
								digit = str(cmd.get("digit") or "")
								if channel and digit:
									ami.play_dtmf(str(channel), digit)
								else:
									accepted, reason = False, "unsupported_or_invalid"
						elif ctype == "softphone_edge_hangup":
							# Separate command: never expand channels or fall back to
							# _hangup_session. Keep the media alive until PBX evidence.
							channel = evidence.claim_hangup(cmd) if unified_mode=="1" and evidence is not None else None
							with media_lock:
								sid,audio = cmd.get("session_id"),cmd.get("audiosocket_uuid")
								if (channel and session_to_as_uuid.get(sid)==audio
										and as_uuid_to_session.get(audio)==sid
										and session_to_call_id.get(sid)==cmd.get("call_id")
										and session_to_bridge_id.get(sid)==cmd.get("bridge_id")
										and bridge_journal is not None and bridge_journal.state(audio)=="active"
										and audio_server.has_connection(audio)):
									ami.hangup(channel)
								else:
									accepted, reason = False, "unsupported_or_invalid"
						elif ctype == "hangup":
							raw_channels = cmd.get("channels") if isinstance(cmd.get("channels"), list) else []
							_hangup_session(
								session_id=str(cmd.get("session_id") or ""),
								as_uuid=str(cmd.get("audiosocket_uuid") or ""),
								channels=raw_channels,
								extra_channel=str(cmd.get("channel") or ""),
								strict=True,
								expected_call_id=cmd.get("call_id"),
							)
						elif ctype == "transfer":
							channel = cmd.get("channel")
							target = cmd.get("target")
							if channel and target:
								ami.redirect(str(channel), str(target), context=str(cmd.get("context") or "from-internal"))
							else:
								accepted, reason = False, "unsupported_or_invalid"
						elif ctype in ("hold", "resume"):
							channel = cmd.get("channel")
							if channel and ctype == "hold":
								ami.park_or_hold(str(channel))
							else:
								accepted, reason = False, "unsupported_or_invalid"
						else:
							accepted, reason = False, "unsupported_or_invalid"
					except Exception:
						# A socket write can fail after partial delivery. Do not
						# report success/failure or issue the command again.
						journal.uncertain(cid)
						LOG.warning("PBX command dispatch uncertain; operator review required")
						continue
					finally:
						actions = ami.end_capture()
					if accepted:
						# Preserve the existing AudioSocket -> Session tracking while
						# assigning unique ActionIDs to each AMI operation.
						with media_lock:
							for action in actions:
								if action.original_id in action_to_session:
									action_to_session[action.action_id] = action_to_session[action.original_id]
						if inbound_intent is not None and not evidence.register_inbound(cid,actions,inbound_intent):
							journal.uncertain(cid)
							continue
						tracker.register(cid, actions)
					elif actions:
						journal.uncertain(cid)
					else:
						journal.complete(cid, accepted=False, reason=reason)
						if api.ack(cid, accepted=False, dispatch_state=reason):
							journal.mark_acked(cid)
				last_poll = now
			_track_ami_event(ev)
			mapped = map_ami_event(ev)
			if mapped:
				result = api.send_event(mapped)
				call_obj = result.get("call") if isinstance(result, dict) else None
				call_id = None
				if isinstance(call_obj, dict):
					call_id = call_obj.get("id")
				elif isinstance(result, dict):
					call_id = result.get("call_id")
				# زنگ Softphone وب وقتی داخلی Relay آنلاین است
				if mapped.get("softphone_relay"):
					ext = str(mapped.get("extension") or "").strip()
					with media_lock:
						session_id = online_agents_by_ext.get(ext)
					client = tunnel_ref.get("client")
					if session_id and client:
						LOG.info(
							"inbound softphone ring ext=%s session=%s channel=%s from=%s call_id=%s",
							ext,
							session_id,
							mapped.get("channel"),
							mapped.get("from"),
							call_id,
						)
						client.send_json(
							{
								"type": "incoming_softphone_ring",
								"session_id": session_id,
								"extension": ext,
								"from": mapped.get("from"),
								"channel": mapped.get("channel"),
								"uniqueid": mapped.get("uniqueid"),
								"linkedid": mapped.get("linkedid"),
								"call_id": call_id,
							}
						)
	except KeyboardInterrupt:
		LOG.info("Stopping…")
	except Exception as e:
		LOG.exception("حلقه رویداد قطع شد: %s", e)
		return 1
	finally:
		try:
			tracker.disconnect()
		finally:
			if evidence is not None:
				evidence.close()
			client = tunnel_ref.get("client")
			if client:
				client.stop()
			audio_server.stop()
			ami.close()
			if bridge_journal is not None:
				bridge_journal.close()
			journal.close()
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
