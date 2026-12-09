import inspect

from adapters.api.v1.notifications_ws import notifications_ws


def test_notifications_ws_authenticates_off_the_event_loop():
	src = inspect.getsource(notifications_ws)
	assert "asyncio.to_thread(_authenticate_api_key" in src
