"""Dedicated subscriber connection, consistent with the managed cache publisher."""
from app.core.settings import get_settings
from app.core.managed_redis import managed_redis_requested, managed_redis_client


def realtime_redis_enabled():
    settings = get_settings()
    if managed_redis_requested(settings):
        return True
    from app.core.queue import load_redis_settings_from_configuration
    return load_redis_settings_from_configuration()[0]


def realtime_subscriber_client():
    settings = get_settings()
    if managed_redis_requested(settings):
        # Never read restored legacy host/password settings or fall back to plaintext.
        # Dedicated pool, independent of the publisher and job queue.
        return managed_redis_client(settings, subscriber=True)
    from app.core.queue import load_redis_settings_from_configuration
    from redis import Redis
    enabled, host, port, db, password = load_redis_settings_from_configuration()
    if not enabled:
        return None
    return Redis(host=host, port=int(port), db=int(db), password=password,
                 decode_responses=True, socket_connect_timeout=5,
                 socket_timeout=None, retry_on_timeout=True,
                 health_check_interval=30)
