#!/usr/bin/env python3
"""Read-only ARC preview probe. Uses an existing approved Vercel bypass secret.
Never creates secrets, changes aliases, sends business data, or follows redirects.
"""
import datetime as dt
import http.client
import json
import os
import ssl
import sys

HOST = 'arc-staging-gbs7m8iib-baapar1101s-projects.vercel.app'
UI = 'https://arc-staging-crm-baapar1101s-projects.vercel.app'
SOURCE = '6695d527e974f1e15223c32a049af2c99ebfd6a9'
CASES = (
    ('allowed_origin', 'GET', '/__arc/platform', UI, 200, True),
    ('denied_origin', 'GET', '/__arc/platform', 'https://unapproved.example.invalid', 200, False),
    ('no_origin', 'GET', '/__arc/platform', None, 200, False),
    ('null_origin', 'GET', '/__arc/platform', 'null', 200, False),
    ('lookalike_origin', 'GET', '/__arc/platform', UI + '.example.invalid', 200, False),
    ('business_health', 'GET', '/api/v1/health', UI, 503, False),
    ('docs', 'GET', '/docs', UI, 503, False),
    ('openapi', 'GET', '/openapi.json', UI, 503, False),
    ('preflight_refused', 'OPTIONS', '/__arc/platform', UI, 503, False),
)


def request(secret, method, path, origin):
    # Direct TLS with normal certificate/hostname verification, no redirects or proxy.
    conn = http.client.HTTPSConnection(HOST, timeout=15, context=ssl.create_default_context())
    headers = {'x-vercel-protection-bypass': secret, 'Accept': 'application/json', 'Cache-Control': 'no-cache'}
    if origin is not None:
        headers['Origin'] = origin
    if method == 'OPTIONS':
        headers['Access-Control-Request-Method'] = 'GET'
        headers['Access-Control-Request-Headers'] = 'x-arc-unapproved'
    try:
        conn.request(method, path, headers=headers)
        response = conn.getresponse()
        data = response.read(65537)
        if len(data) > 65536:
            raise ValueError('Response too large')
        return response.status, response.getheaders(), data
    finally:
        conn.close()


def verify(case, response):
    name, method, path, origin, expected_status, allowed = case
    status, pairs, body = response
    headers = {}
    for k, v in pairs:
        headers.setdefault(k.lower(), []).append(v.strip())
    cors = headers.get('access-control-allow-origin', [])
    tokens = lambda key: {s.strip().lower() for v in headers.get(key, []) for s in v.split(',')}
    try:
        payload = json.loads(body)
        if not isinstance(payload, dict):
            raise ValueError('not object')
    except (ValueError, UnicodeError):
        payload = {}
    identity = (payload.get('service') == 'arc-api' and
                payload.get('source') == SOURCE and payload.get('source_origin') == 'build_receipt' and
                payload.get('runtime') == 'python-container' and payload.get('mode') == 'isolated-platform-preview' and
                all(payload.get(k) is False for k in ('business_api_enabled','database_verified','ws_probe_enabled','production_ready')) and
                payload.get('blob_roundtrip') == 'not_requested') if expected_status == 200 else (
                payload.get('code') == 'ARC_PLATFORM_PREVIEW_ONLY' and payload.get('success') is False)
    checks = {'status': status == expected_status,
              'cors': cors == ([UI] if allowed else []),
              'no_credentials_header': not headers.get('access-control-allow-credentials'),
              'no_store': 'no-store' in tokens('cache-control'),
              'vary_origin': expected_status != 200 or 'origin' in tokens('vary'),
              'json_identity': identity}
    return {'test': name, 'status': status, 'checks': checks, 'passed': all(checks.values())}


def probe(secret, transport=request):
    results = []
    for case in CASES:
        try:
            result = verify(case, transport(secret, *case[1:4]))
        except Exception:
            # Never include error strings, raw headers, bodies or credentials in receipt.
            result = {'test': case[0], 'passed': False, 'error': 'transport_or_parse_failed'}
        results.append(result)
    return results


def main():
    secret = os.environ.get('VERCEL_AUTOMATION_BYPASS_SECRET', '')
    if (os.environ.get('ARC_LIVE_CORS_APPROVED') != '1' or not secret or
            len(secret) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in secret)):
        print('ARC_LIVE_CORS_REFUSED: approved existing secret required', file=sys.stderr)
        return 1
    results = probe(secret)
    passed = all(r['passed'] for r in results)
    print(json.dumps({'schema':'arc-live-cors-probe-v1', 'timestamp_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
                      'host':HOST, 'source_sha':SOURCE, 'results':results,
                      'authenticated_http_cors_verified':passed, 'browser_verified':False,
                      'alias_change_authorized':False, 'production_ready':False}, indent=2))
    return 0 if passed else 2


if __name__ == '__main__':
    sys.exit(main())
