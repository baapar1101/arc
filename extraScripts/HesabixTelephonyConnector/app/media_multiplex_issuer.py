"""Private loopback HTTPS bundle issuer client; no redirects, proxy or retry."""
from __future__ import annotations

import asyncio
import http.client
import json
import os
import ssl
from urllib.parse import urlsplit

try:
    from .media_multiplex import TOKEN
except ImportError:
    from media_multiplex import TOKEN


def _request(plan, credential):
    if (not isinstance(credential, str) or not credential.startswith("hsx_tel_")
            or len(credential) > 512 or not credential.isascii()
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in credential)):
        raise ValueError("Connector credential required")
    parsed = urlsplit(plan.url)
    if parsed.scheme != "wss" or parsed.hostname != "127.0.0.1" or not parsed.port:
        raise ValueError("Private issuer required")
    ctx = ssl.create_default_context(cafile=plan.ca_file)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    payload = json.dumps({"members": [
        {"session_id": m.session_id, "generation": m.generation, "audio_uuid": m.audio_uuid}
        for m in plan.members]}, separators=(",", ":")).encode("ascii")
    conn = http.client.HTTPSConnection("127.0.0.1", parsed.port, timeout=2, context=ctx)
    try:
        conn.request("POST", "/media/bundle-ticket", body=payload, headers={
            "Authorization": "Bearer " + credential, "Content-Type": "application/json",
            "Cache-Control": "no-store"})
        res = conn.getresponse()
        if res.status != 200:
            raise ValueError("Bundle issuance denied")
        raw = res.read(1025)
        if len(raw) > 1024:
            raise ValueError("Invalid issuer response")
        def unique(pairs):
            data = dict(pairs)
            if len(data) != len(pairs):
                raise ValueError("Duplicate issuer response field")
            return data
        data = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
        if (not isinstance(data, dict) or set(data) != {"ticket"}
                or not isinstance(data["ticket"], str) or not TOKEN.fullmatch(data["ticket"])):
            raise ValueError("Invalid issuer response")
        return data["ticket"]
    finally:
        conn.close()


async def acquire_ticket(plan):
    # The worker performs one bounded request. A lost response is never retried.
    return await asyncio.get_running_loop().run_in_executor(
        None, _request, plan, os.environ.get("HESABIX_CONNECTOR_TOKEN"))
