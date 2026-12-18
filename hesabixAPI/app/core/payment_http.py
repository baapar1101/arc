"""HTTP clients for payment gateways."""

from __future__ import annotations

import httpx


def payment_verify_http_client(timeout: float = 15.0) -> httpx.Client:
	"""Direct client for PSP verify/confirm calls.

	The API process uses HTTPS_PROXY for other outbound traffic. Iranian
	gateways often time out on that proxy, so verification must ignore it.
	"""
	return httpx.Client(timeout=timeout, trust_env=False)
