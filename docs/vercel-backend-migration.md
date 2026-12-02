# ARC — Vercel migration and release gates

Baseline: PR #8 head f8fee54f9696ad1de68e26bb8dc64f94f17a7825. Keep the current frontend and tamastore.ir backend available until the final approved cutover. This branch must not be merged into master solely because a container builds.

## Phase 1 — isolated HTTP platform validation
- Vercel project arc-api (prj_IiP4n28OaEFGAclrpFE7zANAHpoW), baapar1101s-projects.
- Build hesabixAPI/Dockerfile.vercel from the feature/vercel-backend branch; preserve the existing Compose Dockerfiles.
- Native WeasyPrint dependencies included. Startup runs vercel_entry:app, not app.main.
- GET /__arc/platform must return 200, mode isolated-platform-preview, business_api_enabled=false, production_ready=false. Business paths must return 503. No live database, migrations, workers, payment integrations, or customer data. Do not point a frontend at this deployment.
- Confirm container build, native libraries, protected access, and actual runtime response. The project may have a production alias for its own preview-only application; that is NOT ARC's business production release.

## Phase 2 — managed PostgreSQL 17
- Provision a dedicated non-production Neon/PostgreSQL instance via Vercel Marketplace. Do not reuse existing live stores. Review plan, region, costs, size/extension limits, provider terms and network access.
- Add secure DSN handling with TLS certificate verification, distinct direct migration and bounded application connections; preserve local DB_* compatibility. Review SQLAlchemy pool and connection listeners before using transaction pooling.
- Restore schema/synthetic references, run Alembic on a separate controlled runner, verify 20261201_000001_ai_skills_repair and accounting invariants. No automatic migration on cold start.

## Phase 3 — Redis and private files
- Dedicated Redis instance with TLS; test cache, RQ, distributed rate limits and locks. Keep queue/cache namespaces separated.
- Private Blob or compatible object storage: implement authenticated read/write/delete and signed download/upload flows; preserve business ownership, metadata, quotas, attachment integrity and migration mappings. Local /tmp only for ephemeral scratch. Verify large uploads, PDF output, backups and cross-instance persistence.

## Phase 4 — runtime and workers
- Adapt actual app.main runtime startup, disabling embedded periodic loops in HTTP replicas. Audit startup jobs and background tasks, ensure single scheduling/lease and idempotent retry semantics.
- Run queue and notification workers as dedicated Vercel Daemons if available on the chosen plan. Daemons beta are production-only within their own project; use separate synthetic stores and disable all outbound email/SMS/payment/tax hooks before testing.
- Test real-time notification, voice and softphone WebSocket semantics; verify Python/container protocol support and duration/reconnection. If any persistent media/voice service cannot run correctly on Vercel, document and resolve via compatible managed service before declaring VPS independence.
- Require secure app settings and preserved production encryption/pepper keys through protected secret configuration (never via Git or chat).

## Phase 5 — integration and production cutover
- Run full API regression, auth and tenant isolation, invoices, accounting totals, task management, inventory, files, WebSocket and worker tests on a synthetic environment; build a separate Flutter preview against the new API only after success.
- Obtain operator-approved consistent database dump, verified restore, private file/voice volume inventory and checksums from tamas. Do not use historical seed as customer data. Preserve encryption keys and review integration/webhook secrets and trusted endpoints.
- Rehearse restore with real backup in a private isolated environment, compare row counts and financial totals, reconcile file hashes. Plan write freeze, final incremental transfer, verify consistency and avoid split-brain.
- Confirm commercial plan eligibility and cost approval. Establish protected release workflow, alerting, and rollback/forward-repair plan. Stage and verify exact source and deployment, then switch Frontend/API and webhook destinations. Retain old infrastructure until validation and retention requirements are satisfied.
- Production release gate: no unresolved feature regressions, verified real data/file migration, tested restore, healthy API/DB/cache/worker/storage, approved cutover. A 200 platform preview is never a substitute.

## Known blockers
- Actual tamas backup and file volume access unavailable; no customer data has been migrated.
- Neon and Redis are not installed for this project at initial assessment. Provisioning and paid plan changes require dashboard actions when connector cannot do them or terms/cost approval is needed.
- Daemon eligibility and all voice/telephony behavior not yet proven. Vercel Hobby is non-commercial; do not operate business production on it.

## Scheduler migration safety gate

The 27 original leader-only loops are now registered with the same intervals; the optional moderation loop remains separate. The managed scheduler supervisor uses a dedicated TLS PostgreSQL connection and session advisory lock. The managed job audit allowlist is intentionally empty. A connection loss or completed/failed task stops the supervisor rather than acquiring a new lock in place. Advisory locks cannot fence writes or external side effects during a partition. Each job needs a repeatability, interrupted-work recovery, transactional claim/fencing (where applicable), and outbound side-effect review before being enabled. Do not activate the example daemon configuration on a paid or live environment. Existing API startup retains the legacy local lock and job registry; no production traffic switch is approved.


## Voice and media deployment gate

The isolated preview at commit 44b0ce355828e8b0d149ecb57d954178eb458f6c returned HTTP 200 and reported ws_probe_enabled=true. This is not an external WSS upgrade test. ASGI text/binary/reconnect and TLS Redis Pub/Sub tests passed.

The candidate distributed voice admission module uses one direct PostgreSQL session per admitted voice connection, with bounded per-user slots. It must remain disconnected from the live VoiceSessionGuard until a cancellation/usage-accounting audit and connection-capacity budget pass. All replicas must use the same per-user limit; a lost lock does not fence external STT/TTS or billing side effects. Test on isolated PostgreSQL only.

Softphone media_edge.py and media_hub.py explicitly depend on one process holding client sockets, connector tunnels and bridge state. A one-worker container is not a guarantee that Vercel routes all requests and connections to the same instance. Retain the existing media edge until a dedicated media service or a distributed routing/ownership design is validated end to end. Test authenticated connector/client pairing, tenant isolation, reconnect, call teardown, binary/PCM transport, active-call recovery and duplicate event suppression. Do not switch telephony routing or enable production voice based on the synthetic transport probe.

The remaining real WSS check requires an authorized WebSocket client able to reach the protected preview. HTTP fetches alone do not establish upgrade or sustained-connection behavior. Disable the temporary preview probe after verification.


### Media ownership rehearsal

The existing single-node Softphone handler now checks the authenticated socket generation, business/PBX scope, frame direction, and target session before dispatching incoming media or control. A bridge identifier cannot be reassigned across sessions. These are local checks, not a complete concurrent routing or call-recovery guarantee.

The candidate MediaOwnershipRegistry stores only a tenant/PBX-scoped opaque owner generation with an expiring lease. Redis SET NX PX claims ownership; atomic compare-and-renew/release prevents a previous generation from altering a replacement lease. CI uses disposable TLS Redis. Do not use an evicting cache or the RQ store for media ownership in production. A dedicated non-evicting control store, secure node-to-node transport, generation checks at the recipient, bounded heartbeat/shutdown, and durable PBX command idempotency are still required. Expiring leases alone do not fence external effects. No production gateway or live media routing has been enabled.


### Distributed routing rehearsal

The candidate MediaRouter uses a dedicated node channel, with an atomic Redis owner comparison and publish for the source and destination leases. Receivers validate both current owner generations and the exact local target lease again. Only PCM16 payloads up to 4096 bytes and non-mutating ping/pong controls are supported; the JSON envelope is limited to 8192 bytes. Tests use independent TLS Redis clients and synthetic audio bytes, and reject cross-tenant/PBX/session routing and stale owner generations. Pub/Sub acknowledgement counts subscribers, not delivery to a socket, and missed frames are not replayed. Redis Lua requires both ownership keys on the same non-sharded primary (or an explicitly redesigned same-slot key layout). Do not route real audio through the shared cache/queue. Dedicated non-evicting Redis, service ACLs, authenticated socket binding, lease lifecycle, backpressure/latency and call recovery remain unverified. Mutating PBX controls are intentionally excluded until durable command idempotency and fencing are implemented. No changes to production media routing or data.


### Durable PBX command dispatch

The existing telephony_commands table is reused, with transaction-scoped per-business/PBX locks for polling and acknowledgement. Sent commands are not automatically replayed because HTTP response loss cannot establish whether the connector executed them. First terminal acknowledgement wins; pending commands cannot be acknowledged. Optional caller request_id UUIDs are supported by DTMF (REST and WebSocket) and call-control REST, scoped to business, PBX and user. Same UUID with changed intent conflicts; old clients without a UUID still generate independent commands. DTMF requires an owned matching session/call or a call assigned to the caller. The frontend has not yet been changed to persist request UUIDs across retries. Existing PBX/connector behavior and live bridge state have not been tested; durable connector-side deduplication, uncertain-delivery reconciliation and distributed call-state/bridge lifecycle still block activation. No schema migration or production routing change is included.


### Flutter command identities

The Flutter TelephonyApi now attaches a UUID to each call-control and DTMF REST intent. A transport attempt uses the same immutable top-level request body; callers may explicitly pass requestId to reuse an intent identity. Deliberate repeated keypad presses are separate intents. SoftphoneEngine no longer enqueues the same DTMF through both WebSocket and REST.

ARC_TELEPHONY_IDEMPOTENT_RETRY is a compile-time Dart define, false by default. Enable only for a deployment verified to enforce request_id idempotency on every relevant backend replica. The opt-in path performs at most one retry of a transport exception without an HTTP response, while the original authenticated store/key/business remain current. It never retries an HTTP rejection or cancellation. No offline command queue or automatic replay after reconnect/restart is introduced. A new user action is not automatically treated as a retry of an earlier uncertain command.

The existing hangup_media WebSocket path is separate from the REST command journal and still requires lifecycle reconciliation; a shared request UUID on REST alone does not make the direct media-tunnel hangup exactly-once. Originate/answer and other legacy command paths are also outside this frontend request-identity change. Do not enable the retry build define or publish a production frontend until backend rollout and integrated call lifecycle tests pass.


### Hangup and bridge generation integration

MediaHub now rejects conflicting activation identities on an existing bridge and supports conditional stop by current bridge/audio/call/socket identity under its local lock. The legacy hangup_media client handler no longer trusts supplied AMI channels and requires a current bridge. Connector bridge.failed requires a bridge or AudioSocket identity and is checked against the current bridge. The REST command path verifies session hints against the scoped call/PBX; a previously unbound inbound ringing call can be rejected through its authorized call channels without binding another media session. Connector hangup rejects known conflicting call/audio identities before mutating state.

Flutter ARC_TELEPHONY_DURABLE_HANGUP (false by default) selects only the durable REST command queue for known call IDs, reports transport errors without falling back to direct tunnel commands, and suppresses overlapping hangup UI invocations. It is a rehearsal option, NOT ready to enable: a queued ACK is not a confirmed PBX termination; the connector must propagate identity-scoped completion to MediaHub, and the client must reconcile pending termination rather than merely clearing the local view. Legacy direct controls/disconnect teardown remain and are not exactly-once. The local identity checks do not fence a later concurrent operation or establish distributed media routing. Test concurrent bridge replacement, pre-answer cancellation, command expiry, lost ACK, and real PBX teardown before activating either feature flag.


### Hangup observation and local media detach

The scoped GET /business/{business_id}/calls/{call_id}/hangup-status/{command_id} endpoint requires call-control permission, call scope, the original command creator, tenant, PBX and call identity. It distinguishes pending/expired/sent/delivery_uncertain/acked/failed, a correlated ami_confirmed acknowledgement and a recorded terminal call event. It always reports pbx_termination_verified=false because the existing event ingestion does not establish termination of every channel/leg. The query does not change persisted state or expose raw result payloads.

The experimental Flutter durable hangup path now retains the request UUID for repeated taps on the same in-memory call/session, queries a known command instead of submitting again, and observes at most six GETs per invocation. A change in session/call/auth key or disposal stops processing results. It displays the dispatch observation and does not clear the call based on command acceptance. An ambiguous first POST can still be retried with the original UUID, subject to server-side identity enforcement; this memory is not a durable offline queue. The build flag remains false by default.

Connector emits a best-effort bridge.media_detached observation only for a known matching local audio/call/session after local mapping removal. The authenticated current tunnel may detach only that exact generation. MediaHub releases local media without sending another bridge.stop, retains call identity, and emits a generation-scoped media-detach notification. Flutter stops local media for the matching bridge/call, not the call itself. The bounded 4096-entry local detached UUID guard is not durable or shared and cannot fence delayed events across restart/replicas. A missed detach event, incomplete PBX leg evidence, concurrent AMI actions and durable completion/reconciliation remain blockers. No new feature flag is enabled; no production deployment is authorized by these tests.


### Async distributed media gateway rehearsal

The new MediaGateway is a standalone async adapter for the future media-edge process; no production WebSocket handler calls it. It uses a new per-instance node UUID, confirmed node-channel subscription, exact local connection binding objects, conservative monotonic lease deadlines, atomic compare/publish, receive-side validation of both owners, and compare/delete on unbind or bounded shutdown. A Redis exception or cancellation during I/O invalidates all local handles; there is no fallback or restart of a failed gateway generation. Abandoned leases expire. The caller must pump receive(), renew each binding before its deadline and close the adapter/client; this is not yet an automatically supervised background worker. Limits: 64 bindings per node, 30s lease default, at most 2s Redis I/O budget, 100ms receive poll. No arbitrary PBX commands, live audio, or socket delivery are enabled. Delivery is a validated packet and exact binding, not a guarantee of delivery to the socket; an actual caller must bind authenticated sockets, enforce current call/bridge generation, serialize delivery against teardown and handle subscription gaps. Redis failover, lost messages, lease expiry races and throughput remain unverified.

ARC_MEDIA_REDIS_URL must be a separate TLS endpoint from both managed cache and queue; there is no legacy fallback. Provision a dedicated noeviction non-sharded primary with restricted service access (endpoint separation does not itself prove physical isolation or noeviction). CI adds an independent disposable TLS Redis on loopback port 16381 for synthetic two-node binding, replacement, cleanup and injected I/O failure/cancellation tests. No managed media store has been provisioned and no flags have been enabled.

The protected arc-api preview built from validated commit 678e825bb6d450ab9a09b1fe3795c9d390feb1a6 returned HTTP 200 /__arc/platform with matching source and business_api_enabled=false, database_verified=false and production_ready=false. It validates the isolated container only, not the distributed gateway or real call handling.


### Gateway supervisor rehearsal

GatewaySupervisor owns a single MediaGateway generation and one asyncio receive/renew task. Batch renew_all compares each lease generation in a bounded non-transactional pipeline and uses a conservative monotonic deadline; any missing/expired/failed renewal stops the entire local generation. Default renewal interval is one third of the lease duration (10 seconds for 30-second leases). The supervisor pumps the Redis subscription and offers a pull-based delivery queue of 32 entries by default, dropping oldest entries at capacity and discarding deliveries older than 250ms **since local receipt**, or whose local binding is no longer current. This is not an end-to-end latency bound or source freshness guarantee. No actual socket writer is started. Callers must not bypass the supervisor to use its underlying gateway concurrently for lifecycle operations.

A lost lease or receive failure stops admission and clears queued deliveries. Shutdown requests cooperative termination, then cancels a worker that exceeds the grace interval (2 x I/O timeout + 1 second); it waits for task cleanup. Compare-and-delete never removes a replacement owner's lease. I/O failures may leave orphan leases until TTL. The caller owns the Redis client and must close it after supervisor shutdown. In-flight external operations and a stalled event loop are not fenced by local checks; no hard shutdown guarantee is asserted. Recreate a fresh gateway only after teardown and authenticate new sockets. The policy deliberately fails the whole node on a single lost lease rather than keeping a partially trusted generation; this may interrupt unrelated media sessions.

Tests use the separate disposable TLS Redis to exercise automatic renewal beyond the original TTL, two-node synthetic PCM, replacement preservation, bounded/expired queues, receive failure and immediate shutdown. No production WebSocket route is wired, no real media is sent, no third managed Redis is provisioned, and no automatic reconnection/replay is enabled. Before integration, bind the exact authenticated socket and current call/bridge generation, revalidate ownership before actual delivery, handle socket close and task cancellation, and rehearse disconnect/failover/backpressure under load.


### Authenticated WebSocket adapter rehearsal

The Supervisor CI originally failed during pytest collection because the helper was imported as a top-level module. The package-qualified import fixed the collection error and Redis CI on 5a0d5f5d3294c4a4c40d547b559db524ac5e07aa completed successfully.

The v2 media envelope adds a canonical bridge UUID and rejects duplicate JSON fields. The v1 codec remains supported by the isolated transport; the new WebSocket adapter only accepts v2 PCM matching its server-authorized tenant, PBX, session, bridge and direction. The adapter is not mounted anywhere in the business API. Its host must provide a trusted token-consuming authenticator, issue the short-lived SocketGrant from server state, and prevent credentials or grant replay. Synthetic ASGI tests supply one-time in-memory grants. No production authentication, session ticket, user revocation or PBX credential integration is claimed.

Each rehearsal WebSocket handles exactly one immutable bridge grant for its lifetime. It accepts a bounded text token as its first frame, then only even-sized nonempty binary PCM up to 4096 bytes. No HSXM multiplexing, mutating call controls or legacy fallback. A second connection with an occupied Redis lease is rejected. A binding-specific queue selection preserves other local bindings' messages. Both remote owner generations and the local message age are rechecked immediately before delivery. The socket adapter uses a single writer, bounded writes, a cancellable single receive task and compare-delete cleanup. It closes when the grant expires, ownership fails, or the supervisor stops. A Redis lease check and a WebSocket write are not atomic; this is not external PBX fencing. Real bridge authorization, active-call generation validation, revocation, multi-session connector protocol, distributed call state and disconnect handling must be integrated and verified before routing actual calls.

CI uses real Starlette ASGI WebSocket state machines and disposable TLS Redis, not a deployed public WSS endpoint. Added tests for token rejection, duplicate socket admission, two-node binary PCM, bridge-generation mismatch, rejection of call-control text, ownership loss, final source-owner revalidation, and binding-specific queue isolation. Production API routing, database, and deployment remain unchanged.


### Distributed bridge authority and one-time grants

The isolated BridgeGrantStore creates an immutable per-session bridge authority with tenant, PBX, call, user and a newly generated bridge UUID. It uses SET NX PX (default TTL 120 seconds), compare-renew, and compare-delete. It never overwrites a current generation. Only a trusted call lifecycle coordinator may open or renew a fence; the candidate does not yet implement that coordinator or a durable authoritative bridge table. A Redis restart or failover is not a durable fencing guarantee.

A grant issuer may issue a random 256-bit bearer token for a specific role and current fence, with a maximum 15-second ticket TTL. Only the SHA-256 token digest is used as the Redis key; no raw user API key, media ticket, connector secret or plaintext grant token is stored. GETDEL consumes once across nodes; validation failure or ambiguous consumption must not replay. Consumed grants have a conservative local deadline of at most 60 seconds, additionally capped by the observed fence TTL. The fenced rehearsal socket requires an authorization callback and checks revocation at admission and approximately every 250ms when able to run. Fenced publication checks source lease, target lease and exact bridge value in one Lua operation; final delivery checks all three on the same primary. The old unfenced transport is retained for isolated compatibility tests only. No WebSocket write is atomic with Redis; a frame already in flight cannot be retracted. The generation is not a PBX-side fencing token.

The unmounted gateway_authorization module uses the existing ARC authenticated AuthContext, softphone permission, membership/plugin checks, live PBX/user, scoped relay session and nonterminal assigned call, and media ticket validation to authorize the client issuer. It uses the existing connector authenticator for the tunnel issuer. It deliberately rejects unassigned calls and non-relay/ended/expired sessions. These checks validate current DB records at issuance; they do not demonstrate that the new Redis generation corresponds to an already established physical bridge. The host must arrange authenticated issuance, trusted generation establishment, revocation on DB/call/token/permission changes, bounded admission and monitoring. There is no production ticket endpoint or automatic live revocation wired to ARC events.

Tests add concurrent cross-node ticket consumption, expiry, stale generation renewal/revocation, atomic publish rejection, revalidation of queued media, real synthetic ASGI socket revocation and isolated PostgreSQL call/session authorization (membership/plugin/permission and user activity checks use controlled test doubles). No managed service provision, production switch, actual PBX calls, or Vercel release was performed.


### Bridge lifecycle coordinator rehearsal

BridgeLifecycleCoordinator owns a bounded set of local handles. Activation requires a trusted immutable observation of a bridge and an async fresh-state validator, checks authorization before and after claiming a newly generated Redis fence with NX, and never resumes a fence by automatic discovery. The observed legacy bridge UUID and AudioSocket UUID remain separate from the new authorization-generation UUID. Ticket issuance checks the active local handle, fresh bridge validation, a host-provided authenticated role check and bridge validation again. The explicit run() loop performs periodic revalidation and compare-renewal; tick() can also be called by an owner. End, validation failure, expiry, shutdown and failed renewal stop the local handle. Revocation is compare-delete, so stale handles cannot delete a successor. Redis errors or ambiguous writes may leave a fence until TTL; local invalidation does not guarantee immediate remote revocation. Defaults: 15-second fence TTL, one-second wait between validation passes, one-second validation timeout and at most four tracked bridges. These are rehearsal limits, not a measured SLA or production capacity. No automatic reactivation after failure. A trusted caller can explicitly activate a new generation only after checking evidence again.

MediaHub exposes a local read-only capture of the current active bridge, exact client/tunnel/bridge objects and immutable IDs, and a helper that rejects a replaced object. This is local observed state, not proof that all physical Asterisk channels remain valid. gateway_authorization.validate_lifecycle_binding checks fresh PostgreSQL call/session/user/PBX/membership/plugin/softphone permission and call scope using an authenticated context supplied by the host. The host must compose the DB and media observations into the async validator, obtain fresh authenticated context, avoid blocking the event loop, and integrate explicit revoke events. No production route or startup task calls this coordinator; no persistent bridge authority table, global DB/Redis transaction, token-rotation event integration or external PBX fencing is claimed. Existing call handlers are unchanged. Synthetic tests cover renewal beyond initial TTL, revocation, generation replacement, validator exceptions, shutdown, DB scope/permission changes, and local tunnel replacement. Production integration and realistic concurrency/failover rehearsal remain prerequisites.
