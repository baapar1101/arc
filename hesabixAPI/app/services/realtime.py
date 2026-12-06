from __future__ import annotations

from typing import Any, Dict, Optional, Set
import asyncio

from fastapi import WebSocket

_main_loop_holder: Dict[str, Any] = {"loop": None}


def set_main_event_loop(loop: asyncio.AbstractEventLoop) -> None:
	_main_loop_holder["loop"] = loop


def get_main_event_loop() -> Optional[asyncio.AbstractEventLoop]:
	loop = _main_loop_holder.get("loop")
	if loop is None or loop.is_closed():
		return None
	return loop


def schedule_on_main_loop(coro) -> bool:
	"""Run a coroutine on the API event loop, including from worker threads."""
	try:
		running = asyncio.get_running_loop()
		running.create_task(coro)
		return True
	except RuntimeError:
		pass
	loop = get_main_event_loop()
	if loop is None:
		return False
	try:
		asyncio.run_coroutine_threadsafe(coro, loop)
		return True
	except RuntimeError:
		return False


def run_on_main_loop(coro, *, timeout: float = 4.0, default: Any = None) -> Any:
	"""Wait for a coroutine on the API loop when called off the loop.

	If already on the loop, the work is scheduled and `default` is returned so
	the caller never blocks the event loop.
	"""
	try:
		running = asyncio.get_running_loop()
	except RuntimeError:
		running = None
	main = get_main_event_loop()
	if running is not None and (main is None or running is main):
		running.create_task(coro)
		return default
	loop = main
	if loop is None:
		try:
			return asyncio.run(coro)
		except Exception:
			return default
	try:
		return asyncio.run_coroutine_threadsafe(coro, loop).result(timeout=timeout)
	except Exception:
		return default


class RealtimeManager:
	def __init__(self) -> None:
		self._user_sockets: Dict[int, Set[WebSocket]] = {}
		self._lock = asyncio.Lock()

	async def connect(self, user_id: int, websocket: WebSocket, *, already_accepted: bool = False) -> None:
		if not already_accepted:
			await websocket.accept()
		async with self._lock:
			if user_id not in self._user_sockets:
				self._user_sockets[user_id] = set()
			self._user_sockets[user_id].add(websocket)

	async def disconnect(self, user_id: int, websocket: WebSocket) -> None:
		async with self._lock:
			sockets = self._user_sockets.get(user_id)
			if sockets and websocket in sockets:
				sockets.remove(websocket)
				if not sockets:
					self._user_sockets.pop(user_id, None)

	async def send_to_user(self, user_id: int, message: dict) -> bool:
		async with self._lock:
			sockets = list(self._user_sockets.get(user_id, set()))
		if not sockets:
			return False
		delivered = False
		for ws in sockets:
			try:
				await ws.send_json(message)
				delivered = True
			except Exception:
				try:
					await ws.close()
				except Exception:
					pass
				await self.disconnect(user_id, ws)
		return delivered


# singleton
realtime_manager = RealtimeManager()


