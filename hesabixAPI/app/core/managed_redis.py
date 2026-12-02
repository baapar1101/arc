"""TLS-only Redis clients for explicitly isolated ARC cache and queue stores."""
from urllib.parse import urlsplit, unquote

from redis import Redis


def managed_redis_requested(settings) -> bool:
    return settings.arc_cache_redis_url is not None or settings.arc_queue_redis_url is not None


def _endpoint(value: str):
    try:
        url = urlsplit(value)
        host = url.hostname
        port = url.port or 6379
        if (url.scheme != "rediss" or not host or not url.password
                or url.path not in ("", "/", "/0") or url.query or url.fragment
                or not 1 <= port <= 65535):
            raise ValueError
        return (host.lower().rstrip("."), port, unquote(url.username or ""), unquote(url.password))
    except Exception:
        raise ValueError("Managed Redis requires a rediss URL with credentials, DB 0, and no query overrides.") from None


def managed_redis_endpoints(settings):
    if settings.arc_cache_redis_url is None or settings.arc_queue_redis_url is None:
        raise ValueError("Both ARC_CACHE_REDIS_URL and ARC_QUEUE_REDIS_URL are required.")
    cache = _endpoint(settings.arc_cache_redis_url.get_secret_value())
    queue = _endpoint(settings.arc_queue_redis_url.get_secret_value())
    if cache[:2] == queue[:2]:
        raise ValueError("Managed cache and queue must use separate Redis endpoints.")
    return cache, queue


def managed_redis_client(settings, *, queue: bool = False, subscriber: bool = False):
    if queue and subscriber:
        raise ValueError("Realtime subscribers must use the cache endpoint.")
    cache, jobs = managed_redis_endpoints(settings)
    host, port, username, password = jobs if queue else cache
    return Redis(host=host, port=port, username=username or None, password=password,
                 db=0, ssl=True, ssl_cert_reqs="required", ssl_check_hostname=True,
                 ssl_ca_certs=settings.arc_redis_ssl_root_cert,
                 decode_responses=not queue, socket_connect_timeout=2,
                 socket_timeout=None if subscriber else (10 if queue else 2), health_check_interval=30)
