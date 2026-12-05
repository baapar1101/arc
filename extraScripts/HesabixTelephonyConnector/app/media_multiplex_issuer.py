"""Private loopback HTTPS bundle issuer client; no redirects, proxy or retry."""
from __future__ import annotations

import asyncio
import http.client
import json
import os
import ssl
from urllib.parse import urlsplit

try:
    from .media_multiplex import TOKEN, canonical
except ImportError:
    from media_multiplex import TOKEN, canonical


def _post(plan, credential, path, payload, limit):
    if (not isinstance(credential, str) or not credential.startswith("hsx_tel_")
            or len(credential) > 512 or not credential.isascii()
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in credential)):
        raise ValueError("Connector credential required")
    parsed = urlsplit(plan.url)
    if parsed.scheme != "wss" or parsed.hostname != "127.0.0.1" or not parsed.port:
        raise ValueError("Private issuer required")
    ctx = ssl.create_default_context(cafile=plan.ca_file)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    payload = json.dumps(payload,separators=(",",":")).encode("ascii")
    conn = http.client.HTTPSConnection("127.0.0.1", parsed.port, timeout=2, context=ctx)
    try:
        conn.request("POST", path, body=payload, headers={
            "Authorization": "Bearer " + credential, "Content-Type": "application/json",
            "Cache-Control": "no-store"})
        res = conn.getresponse()
        if res.status != 200:
            raise ValueError("Bundle issuance denied")
        raw = res.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("Invalid issuer response")
        def unique(pairs):
            data = dict(pairs)
            if len(data) != len(pairs):
                raise ValueError("Duplicate issuer response field")
            return data
        return json.loads(raw.decode("ascii"),object_pairs_hook=unique)
    finally:
        conn.close()


def _request(plan, credential):
    data = _post(plan,credential,"/media/bundle-ticket",{"members":[
        {"session_id":m.session_id,"generation":m.generation,"audio_uuid":m.audio_uuid}
        for m in plan.members]},1024)
    if (not isinstance(data,dict) or set(data)!={"ticket"}
            or not isinstance(data["ticket"],str) or not TOKEN.fullmatch(data["ticket"])):
        raise ValueError("Invalid issuer response")
    return data["ticket"]


def _discover(plan, credential):
    business,pbx = plan.discovery_scope
    data = _post(plan,credential,"/media/session-discovery",
                 {"business_id":business,"pbx_id":pbx},2048)
    if not isinstance(data,dict) or set(data)!={"members"}:
        raise ValueError("Invalid discovery response")
    return data["members"]


async def discover_members(plan):
    return await asyncio.get_running_loop().run_in_executor(
        None,_discover,plan,os.environ.get("HESABIX_CONNECTOR_TOKEN"))


async def acquire_ticket(plan):
    # The worker performs one bounded request. A lost response is never retried.
    return await asyncio.get_running_loop().run_in_executor(
        None, _request, plan, os.environ.get("HESABIX_CONNECTOR_TOKEN"))


def _update(plan, credential, tunnel_id, member, action):
    if action not in ("add","renew"):
        raise ValueError("Invalid update action")
    data = _post(plan,credential,"/media/update-ticket",{
        "tunnel_id":canonical(tunnel_id),"action":action,
        "session_id":canonical(member.session_id),"generation":canonical(member.generation),
        "audio_uuid":canonical(member.audio_uuid)},1024)
    if (not isinstance(data,dict) or set(data)!={"ticket","ttl_ms"}
            or not isinstance(data["ticket"],str) or not TOKEN.fullmatch(data["ticket"])
            or type(data["ttl_ms"]) is not int or not 1000<=data["ttl_ms"]<=15000):
        raise ValueError("Invalid update response")
    return data


async def acquire_update(plan, tunnel_id, member, action):
    """One request only. The caller must recheck the exact tunnel after awaiting."""
    return await asyncio.get_running_loop().run_in_executor(None,_update,plan,
        os.environ.get("HESABIX_CONNECTOR_TOKEN"),tunnel_id,member,action)
