# Private Media Edge — staging deployment candidate

This package is not production-ready. It owns one scope, one child Connector,
and four lifetime evidence identities; restarting does not restore uncertain
commands. Do not point it at a customer PBX or live database. Use a dedicated
Linux staging host with local Asterisk, a disposable business/PBX, and separate
managed TLS stores. No public ingress, automatic restart, or migrations.

## Build and configuration

From the repository root:

```sh
docker build -f docker/media-edge/Dockerfile -t arc-media-edge:staging .
```

Copy edge.staging.env.example to edge.staging.env outside version control.
Provide authorized staging secrets. The PostgreSQL URL must be direct TLS
(no transaction pooler); media Redis must be a dedicated TLS noeviction store
separate from queue and cache. API_KEY_PEPPER must match the staging API.
Install a server certificate with IP SAN 127.0.0.1 and its trusted CA. Ensure
the UID 10001 can read the certs, the private key is mode 0600, and journal/
is owned by UID/GID 10001 with mode 0700. Do not commit secrets or key files.

```sh
docker compose -f docker/media-edge/compose.staging.yml run --rm arc-media-edge --check-config
```

Config checking validates the TLS files, endpoint syntax and scope without
opening DB/Redis/AMI connections. Start only after the combined authentication
and package CI gates pass and staging scope/host is explicitly approved.

```sh
docker compose -f docker/media-edge/compose.staging.yml up -d
docker compose -f docker/media-edge/compose.staging.yml ps
docker compose -f docker/media-edge/compose.staging.yml stop
```

Host networking is intentional for local AMI/AudioSocket and private TLS
loopback; it is Linux-specific and must not be combined with public port
forwarding. Only direct HTTPS loopback /healthz is available. HTTP 200 requires
runtime workers and a currently registered authenticated connector; it does
not prove call routing, PBX capacity, business API availability, or production
readiness. HTTP 503 before connector authentication is expected. SIGTERM
revokes media before terminating the child. Never delete journal data to retry
an uncertain command. Preserve and reconcile it against actual PBX state.

## Remaining gates

Real staged ingress and client handshake tests, trusted control API routing
to the same MediaHub, authorization race/replacement tests, long-lived
generation turnover beyond four calls, backup/recovery and observability.
Do not expose the private app via reverse proxy until the ingress and scope
model has been independently validated. No changes to existing Vercel services.
