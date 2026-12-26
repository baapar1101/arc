"""HTTP client for سامانه مودیان.

The API process uses HTTPS_PROXY for other outbound traffic. Iranian tax
endpoints time out on that proxy, so Moadian calls must ignore env proxies.
"""

from __future__ import annotations

import httpx


def moadian_http_client(
    *,
    timeout: float,
    base_url: str | None = None,
) -> httpx.Client:
    kwargs: dict[str, object] = {
        "timeout": timeout,
        "trust_env": False,
    }
    if base_url:
        kwargs["base_url"] = base_url
    return httpx.Client(**kwargs)
