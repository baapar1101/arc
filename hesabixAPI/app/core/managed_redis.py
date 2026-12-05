"""TLS-only Redis clients for explicitly isolated ARC cache and queue stores."""
import re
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


def managed_media_redis_endpoint(settings):
    cache, queue = managed_redis_endpoints(settings)
    if settings.arc_media_redis_url is None:
        raise ValueError("Dedicated ARC_MEDIA_REDIS_URL is required.")
    media = _endpoint(settings.arc_media_redis_url.get_secret_value())
    if media[:2] in (cache[:2], queue[:2]):
        raise ValueError("Media Redis must not share cache or queue endpoints.")
    return media


def verify_staging_redis_targets(settings, *, expected_cache, expected_queue, expected_media):
    """Compare to independently approved, credential-free host:port targets.

    Does not connect or establish physical/provider isolation. The operator
    must independently verify that DNS aliases do not identify a shared store.
    """
    def approved(value):
        try:
            if not isinstance(value, str) or not re.fullmatch(
                    r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?:[1-9][0-9]{0,4}", value):
                raise ValueError
            host, port = value.rsplit(":", 1)
            if any(not label or label.startswith("-") or label.endswith("-")
                   for label in host.split(".")) or not 1 <= int(port) <= 65535:
                raise ValueError
            return host, int(port)
        except (TypeError, ValueError):
            raise ValueError("Explicit canonical staging Redis host:port required") from None

    targets = tuple(map(approved, (expected_cache, expected_queue, expected_media)))
    if len(set(targets)) != 3:
        raise ValueError("Approved staging Redis targets must be distinct")
    cache, queue = managed_redis_endpoints(settings)
    media = managed_media_redis_endpoint(settings)
    if (cache[:2], queue[:2], media[:2]) != targets:
        raise ValueError("Managed Redis does not match approved staging targets")
    return {"cache_target_verified": True, "queue_target_verified": True,
            "media_target_verified": True}


def managed_media_redis_client(settings):
    """Candidate gateway client. Provision a dedicated noeviction primary first."""
    from redis.asyncio import Redis as AsyncRedis
    from redis.asyncio.retry import Retry
    from redis.backoff import NoBackoff

    host, port, username, password = managed_media_redis_endpoint(settings)
    return AsyncRedis(host=host, port=port, username=username or None, password=password,
                      db=0, ssl=True, ssl_cert_reqs="required", ssl_check_hostname=True,
                      ssl_ca_certs=settings.arc_redis_ssl_root_cert,
                      decode_responses=True, socket_connect_timeout=2, socket_timeout=2,
                      health_check_interval=0, retry=Retry(NoBackoff(), 0),
                      retry_on_timeout=False, max_connections=8)
