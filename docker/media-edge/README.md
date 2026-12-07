# Private Media Edge — staging deployment candidate

This package is not production-ready. It owns one scope, one child Connector,
and four lifetime evidence identities by default. Explicit
ARC_EDGE_TURNOVER_ENABLE=1 opts into a 64-identity rehearsal across the
runtime, credential registry, observer, dispatcher and connector.
Restarting does not restore uncertain commands. Do not point it at a customer PBX or live database. Use a dedicated
Linux staging host with local Asterisk, a disposable business/PBX, and separate
managed TLS stores. No public ingress, automatic restart, or migrations.

Before any host setup or connected checks, follow the gated
[dedicated staging deployment runbook](DEPLOYMENT_RUNBOOK.md). Offline
qualification and source CI alone do not authorize a real deployment.

## Build and configuration

From the repository root:

```sh
docker build -f docker/media-edge/Dockerfile -t arc-media-edge:staging .
```

Copy edge.staging.env.example to edge.staging.env outside version control.
Provide authorized staging secrets. The PostgreSQL URL must be direct TLS
(no transaction pooler). Set ARC_EDGE_EXPECTED_DB_HOST and
ARC_EDGE_EXPECTED_DB_NAME independently from the approved staging inventory;
configuration refuses a DSN with a different host or database name.
Media Redis must be a dedicated TLS noeviction store
separate from queue and cache. API_KEY_PEPPER must match the staging API.
Install a server certificate with IP SAN 127.0.0.1 and its trusted CA.
If ARC_EDGE_BROWSER_ORIGIN is configured, the same certificate must also
contain DNS SAN arc-edge.internal for the verified Nginx upstream. Ensure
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

## Bounded identity exhaustion (opt-in rehearsal)

The continuous eight-call Asterisk test passed in Actions run 46978008672.
The staged service may opt into the coordinated switches with
ARC_EDGE_TURNOVER_ENABLE=1 after its own CI gates. The example remains off.
The Connector's 64th reserved audio identity closes new bridge admission;
existing admitted calls and previously reserved sockets may drain, and
unclaimed provisional sockets expire. After a clean tunnel drain and no
physical admitted sockets, the Connector exits nonzero for operator review.
The launcher revokes and stops, rather than restarting automatically.
Backend health reports its own identity limit and remaining count; this is
not a combined admission counter. Different denial patterns may exhaust
another registry earlier; it will deny fresh identities, not evict tombstones.
Do not restart automatically, reset a journal, reuse a session whose bridge
is uncertain, or treat this as unlimited production capacity. Reconcile
uncertain entries and PBX state before a fresh explicitly approved instance.
The four simultaneous-call and 4096 unrelated AMI hangup bounds remain.

## Offline journal preflight

Stop the scoped staging service before inspection. Run as the same UID/GID
10001 using the existing environment and persistent journal volume:

```sh
docker compose -f docker/media-edge/compose.staging.yml stop
docker compose -f docker/media-edge/compose.staging.yml run --rm --no-deps --entrypoint python arc-media-edge /arc/connector/app/journal_inspect.py
```

The default JSON report contains counts only. Add `--show-identities --limit 20`
for opaque local review identifiers; keep this output private. No connector
authentication token or API call is needed by the inspector. The exact API
origin/business/PBX configuration selects the hashed journal filename. The
same exclusive process lock protects the inspection; it never creates a
missing journal or modifies states. Exit 0 means no unresolved local effects,
2 means review needed, 3 means uninitialized scope (verify it is intentionally
new), and 1 means inspection refused. A missing/partial schema, active process,
unsafe file or SQLite sidecar is not proof of clean state. Completed but
unacknowledged commands are reported separately; they are not replayed by
this tool. Stop/inspect is an explicit operator action, not an automated task.

In turnover mode the connector now refuses startup if either journal contains
uncertain effects after crash quarantine, under the same exclusive process
lock. Reconcile exact IDs against the authorized command record and PBX
state, preserve the original files, and escalate unresolved effects; there
is deliberately no automatic clear, state mutation, or replay command.
A count-only clean report is not proof that a PBX is idle or that staging is
ready. Existing default non-turnover behavior is unchanged.

## Connected staging preflight (no call dispatch)

After configuration and offline journal review, with the service stopped:

```sh
docker compose -f docker/media-edge/compose.staging.yml run --rm --no-deps arc-media-edge --preflight
```

This verifies the local TLS chain and IP hostname with an in-memory handshake,
checks free loopback HTTPS and AudioSocket ports and AMI TCP reachability,
checks the direct TLS PostgreSQL primary, authorization schema and exact
active PBX/business/token hash, and performs LISTEN/UNLISTEN continuity on a
fresh connection. Media Redis must answer PING and INFO with primary role
and noeviction policy. INFO must be allowed by the staging Redis ACL; a
provider that cannot report these fields fails this conservative gate.
No persistent writes, triggers, test keys, AMI actions or business API calls.
The service repeats PostgreSQL and media Redis checks at startup, including
an exact read-only public.alembic_version gate for the image's reviewed
migration head. A mismatch refuses startup; never auto-migrate. Counts of
matching notification trigger names are informational, not proof that the
triggers are trustworthy or installed; the production trigger migration is
still not implemented. This checks the media store only, not cache/queue
connectivity or their permissions. AMI login, business API routing, client
WSS ingress, journal review and actual call routing are separate gates.
Port availability is point-in-time only; do not start on an occupied PBX.
No secrets or endpoint URLs are printed. A successful report is not permission
to cut over production.

### Authenticated AMI and API preflight

The connected preflight now performs a bounded separate AMI Login with
Events off, correlated Ping/Pong, and Logoff on loopback. No Originate,
Hangup, command polling or dialplan action is sent. The new authenticated
GET /api/v1/telephony/connector/preflight endpoint checks the existing
connector credential and license, exact scope and a fresh random nonce;
it sends Cache-Control: no-store and never dispatches commands or writes
heartbeat state. The probe uses verified HTTPS and rejects redirects,
non-JSON, stale/wrong-scope and oversized replies. The staging Business API
must already contain this endpoint; an older deployed API will fail the gate.
Do not substitute GET commands/poll, which changes command state. This probe
is explicit (--preflight), not repeated on health checks. AMI action privileges,
actual API/WSS ingress, the shared control-plane MediaHub and command routing
are not proven by successful Login/Ping or this single HTTP endpoint.

## Same-process control-plane qualification

The private authenticated edge now exposes exactly one additional read-only
route, GET /api/v1/telephony/business/{business_id}/softphone/edge-status.
Use a session ApiKey, optionally a canonical session_id query parameter.
Fresh PostgreSQL permission/license/scope checks run in a bounded single
worker; the owner loop reports exact registered client identity and connector
readiness from the same MediaHub, with no-store. No generic API router,
internal snapshot, mutating REST or public proxy is mounted. The response
explicitly reports mutating_control_enabled=false and production_ready=false.
Wrong business, other sessions and revoked keys are rejected. The ordinary
inbound answer service also locks the session and call, requires the same PBX,
registered/ringing relay session, assigned user (or unassigned exact extension),
and a live ringing inbound call. This narrows unassigned queue-answer behavior;
queue authorization needs an explicit policy before exposing it. Existing nginx
snippets are for the legacy full API edge and MUST NOT be applied to this
private app. Next gate is scoped write routes, actual frontend/API origin
selection and a dedicated TLS ingress allowlist; no deployed route changes.

### Scoped session mutations (loopback qualification)

The private edge adds only POST /api/v1/telephony/business/{business_id}/softphone/sessions/{session_id}/heartbeat and DELETE on the same session path. Both require fresh session ApiKey permission and exact business/PBX/user/session. Heartbeat requires the registered socket credential snapshot, cannot resurrect expired or ended sessions, and accepts no arbitrary payload. DELETE locks the session, preserves the original terminal timestamp on retries, then unregisters its exact scoped client on the owner loop so lifecycle revalidation revokes its media fence. This does not confirm PBX hangup; no new telephony command is enqueued. A database or socket cleanup failure is reported as unconfirmed, never retried automatically. Status advertises session_control_actions only, call_dispatch_enabled=false. A single write worker is admitted at a time in addition to the status reader. CI exercises heartbeat, wrong credential/scope, terminal idempotence and Redis fence revocation with real PostgreSQL and synthetic ASGI sockets. Session creation, outbound/inbound dispatch, DTMF and public routing remain disabled. No deployment.

### Session creation (private scope)

POST /api/v1/telephony/business/{business_id}/softphone/sessions now shares the
single mutation worker with heartbeat and end. It accepts relay mode only
and bounded client_info; the primary extension must be active and belong to
the exact PBX/business. A scoped PBX row lock serializes creation. Capacity is
at most four (or the lower configured limit); a live session on the same user
or extension is rejected instead of replaced. Expired sessions with unresolved
call bindings still occupy capacity. Initial tickets expire after two minutes
unless the authenticated connected client extends the session. Only hashes are
stored, and the raw ticket is returned once with no-store. If the connector
changes while creation commits, the ticket is not disclosed; the unused
reservation expires. A lost reply is not retried automatically. Legacy writers
must not operate on the same staging scope; these checks are not a cross-service
unique constraint. CI adds duplicate/wrong-mode rejection, creation after end,
hash-only storage, real WS auth and exact cleanup. Call dispatch remains disabled.

### Outbound enqueue qualification (disabled by default)

The private edge accepts POST /api/v1/telephony/business/{business_id}/softphone/calls
with exactly session_id, request_id (canonical UUIDs), destination (numeric dial
string). The PBX settings must explicitly set arc_edge_outbound_enabled=true and
arc_edge_outbound_context to a dedicated reviewed staging dialplan context.
No production PBX setting has been changed. The active registered relay session,
exact current authenticated client and connector snapshots, primary active
extension and can_click_to_call flag are checked. The single mutation worker
locks the session; the request identity, new call, pending command and session
binding commit in one transaction. Same UUID/intent returns the original call;
changed intent or a second outstanding call is refused. No CRM auto-matching or
client-selected context/host is allowed in this qualified subset. The result
reports queued command state, never confirms AMI or media. The ordinary poll
checks fresh key, business permission, session/call and PBX policy for these
marked commands before dispatch, and strips internal authorization metadata.
A denied pending command is failed and not requeued; unresolved call/session
state needs explicit reconciliation. Poll must run the updated Business API;
older API versions do not enforce the new guard. A poll-to-AMI race remains;
this is not an atomic authorization across external PBX side effects. Status
continues to advertise call_dispatch_enabled=false as no deployment has been
qualified; outbound_route_available describes the optional route. Inbound,
DTMF, public ingress, production deployment and CRM matching remain separate.

### Inbound answer reservation (disabled by default)

POST /api/v1/telephony/business/{business_id}/softphone/calls/{call_id}/answer
accepts exactly session_id and request_id UUIDs. The PBX must explicitly set
arc_edge_inbound_enabled=true. Only an assigned user's exact primary active
relay extension and recent (<=60 seconds) ringing inbound leg are eligible;
shared/unassigned queue answering is deliberately refused. The channel and
Uniqueid come from persisted call state, never the client. Under session and
call row locks, the request reserves one redirect command and binds its audio
UUID without setting answered_at or status=answered. Exact retries return the
same command; prior answer reservations (including failed/expired ones) or a
changed intent are denied. Poll revalidates the original session API key,
PBX settings, live call and exact channel/Uniqueid before delivery. A changed
leg or ended session denies dispatch. Connector-side recent AMI evidence must
still authorize the exact inbound leg before Setvar/Redirect. These checks
are not atomic with the external PBX, and legacy writers must not share the
staging scope. CI adds positive and negative real PostgreSQL route/poll tests;
no actual PBX redirect is performed by those tests. Separate Asterisk E2E
remains the physical-media gate. No deployment or PBX opt-in was performed.

## Approved Redis target inventory

Before running `--check-config`, set `ARC_EDGE_EXPECTED_CACHE_TARGET`,
`ARC_EDGE_EXPECTED_QUEUE_TARGET` and `ARC_EDGE_EXPECTED_MEDIA_TARGET` from
independently approved staging inventory. Use canonical lowercase DNS or IPv4
`host:port` (explicit port, no scheme, credentials or trailing dot). The three
values must be distinct and match their respective managed TLS URLs exactly.
The validation is local and runs before opening network connections. Different
DNS endpoints do not prove separate physical stores; verify provider resource
identities, policies and isolation independently. Do not derive approvals by
copying the DSNs under review. Existing staging deployments must set these
three new variables before starting the updated edge.

## Runtime Redis isolation gate

The edge preflight and startup additionally verify the three authenticated TLS
Redis primaries have distinct standard INFO server run_id values. Queue and
media must both report noeviction. Cache may use an eviction policy. No
identity, credentials or raw INFO data are printed; only boolean results.
The check uses no Redis writes or CONFIG changes. A provider that hides INFO,
virtualizes runtime identities, or cannot provide the required policy must be
qualified separately before use. Distinct point-in-time run IDs are not proof
of physical isolation, failover behavior or a dedicated provider account.
