# ARC staging release gates

This checklist describes an isolated rehearsal, not authorization to deploy
to customer infrastructure or to migrate production. CI success is necessary
but not sufficient. Use a dedicated staging Linux host and synthetic PBX,
a separate business, distinct managed TLS database/cache/queue/media stores,
and an exact approved source commit.

## Gate order (stop on a failed or unknown gate)

1. Record the reviewed full Git SHA and passing CI results (including Android
   and compiled Dart browser). Build the API and edge images from that exact
   source. For the web distribution record both its distribution SHA and its
   originating source SHA; they are not expected to be identical.
2. Inspect the Vercel API and UI preview deployment records. Confirm target is
   Preview, project identities, source provenance, and dedicated staging
   environment bindings. A READY state alone is not sufficient. Do not reuse
   a production API/DB or enable the softphone feature on a shared deployment.
3. Verify approved staging DNS, local Linux host, synthetic business/PBX,
   direct managed PostgreSQL and dedicated noeviction media Redis. Configure
   ARC_EDGE_EXPECTED_DB_HOST and ARC_EDGE_EXPECTED_DB_NAME from the inventory,
   not by blindly copying the supplied DSN. Record only redacted evidence.
4. Back up the dedicated staging database and rehearse restore into a
   separate database before any reviewed migration. Verify exact Alembic
   head; never migrate as part of service startup.
5. With the edge stopped, run offline journal inspection, --check-config,
   then --preflight. Confirm both IP and DNS upstream certificate identities
   when browser ingress is enabled. These checks perform no call dispatch.
   An uninitialized journal is acceptable only for a verified new scope.
6. Start the edge only after explicit staging approval, verify loopback
   health and authenticated connector; validate Nginx configuration before
   starting its dedicated listener. Keep AMI, AudioSocket, connector and
   multiplex routes off the public network.
7. Create a protected preview UI from the same source with the exact
   HTTPS edge origin and explicit staging business/PBX defines. Use only
   synthetic test users. Validate session creation, one-use WSS, PCM,
   inbound/outbound, DTMF, Hangup, revoke/restart and Android lifecycle.
   A CDR is not evidence of physical call termination.
8. Stop the edge and ingress on any uncertainty. Preserve the journal;
   never replay uncertain commands. Keep the current production aliases,
   deployment configuration and database unchanged.

The Linux host, staging credentials, certificates and dedicated PBX must
be provisioned by an authorized operator. The repository does not contain
them. Do not paste credentials into chat or CI logs.

## Source-pinned web build

Use `hesabixUI/hesabix_ui/tool/build_arc_staging_web.sh` only after approval.
Set ARC_STAGING_SOURCE_SHA, ARC_STAGING_UI_ORIGIN, ARC_STAGING_API_ORIGIN,
ARC_STAGING_EDGE_ORIGIN, ARC_STAGING_BUSINESS_ID and ARC_STAGING_PBX_ID
from the independently approved staging inventory. The script builds only,
rejects known shared/production aliases and writes build/web/arc-release.json.
The runtime refuses the legacy API fallback and mismatched UI origin.
The receipt is not a trusted deployment attestation or approval. No Vercel
credentials, automatic deployment or production promotion are used.

The ARC staging web build qualification workflow exercises negative configuration
gates before any Flutter invocation and compiles the exact PR source using
reserved .invalid origins and synthetic scope. It verifies the release receipt
and existing origin rules. It neither deploys nor uploads a deployable preview;
no credentials or actual staging resources are involved. A passing workflow
is build qualification only, not infrastructure or runtime approval.

## Read-only CI qualification

From an authorized checkout with GitHub CLI already authenticated, run
`python3 tools/release/arc_release_ci.py --sha FULL_REVIEWED_SHA --pr 10`.
The tool checks the exact PR head before and after reading paginated Actions
records. All eleven required workflow IDs must have a successful latest
pull-request run for that exact SHA. A missing, failed, skipped or pending
run blocks qualification; old SHA successes never substitute. Exit 0 is CI
qualification only, 2 is blocked, and 1 is an inspection failure. This tool
never creates deployments or changes credentials, branches or infrastructure.
If GitHub recreates a workflow, review its new numeric ID explicitly. GitHub
CI success does not establish isolated infrastructure or production readiness.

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

## Staging API dependency preflight (not a deployment)

Run `python arc_staging_api_preflight.py` from the API directory in an approved
staging secret environment. This does not import app.main, start workers or
serve any business endpoint. Require ARC_STAGING_API_PREFLIGHT=1,
HESABIX_ENV_FILE=/dev/null, HESABIX_BACKGROUND_JOBS_ENABLED=false, production
security settings (ENVIRONMENT=production is a security profile, not a Vercel
production target), and a Preview deployment if VERCEL_ENV is present.
Set ARC_STAGING_UI_ORIGIN, ARC_STAGING_API_ORIGIN, ARC_STAGING_EDGE_ORIGIN,
ARC_STAGING_EXPECTED_DB_HOST, ARC_STAGING_EXPECTED_DB_NAME,
ARC_STAGING_EXPECTED_DB_PORT and ARC_STAGING_EXPECTED_{CACHE,QUEUE,MEDIA}_TARGET
from independent inventory. Set exact UI CORS, API MCP origin, private Blob
required, bounded pool timeout and staging-only secrets. Do not supply migration
credentials to the API runtime. The read-only report verifies TLS database
identity/revision and Redis runtime separation/policies. Blob token presence
is not proof of store isolation. app.main startup also activates realtime
subscribers and the AI supervisor even with leader jobs disabled; those require
separate review before any business API deployment. No live API is enabled by
this preflight. Provider-level isolation and outbound integration controls
remain external release gates.


## Opt-in HTTP-only API startup

ARC_STAGING_HTTP_ONLY=1 is a staging-only profile for app.main's startup
callback. It requires the independent staging API configuration guard and
successful read-only database/Redis preflight at startup. The callback skips
the cache invalidation, CRM chat, support and task fanout subscribers, the AI
supervisor, leader jobs and inline moderation. Configuration errors or a failed
probe stop startup; no fallback to legacy startup. Unset/0 preserves the
existing startup behavior. The Vercel container still runs vercel_entry:app,
not app.main. This profile does not prove import-time isolation, outbound
integration safety, worker/file durability, HTTP route isolation or business
API readiness. Do not deploy app.main based on this profile alone.

## Narrow connector authentication rehearsal

The independent `arc_staging_connector_readonly:create_app` factory is an
optional next step after infrastructure qualification. It imports no app.main
and registers exactly two GET routes: /__arc/staging and the scoped connector
preflight. It requires ARC_STAGING_CONNECTOR_READONLY=1, ARC_STAGING_HTTP_ONLY=1,
explicit ARC_STAGING_BUSINESS_ID and ARC_STAGING_PBX_ID, and all previous
preflight settings. Connector authentication uses direct TLS, exact migration
revision, read-only SQL and scoped token hash comparison. Command polling,
heartbeat, events, business endpoints, webhooks, documentation and WebSocket
routes are absent. This is an ingress surface restriction, not a general
network egress sandbox. Test credentials and scope only. The Vercel Dockerfile
and deployed entrypoint remain unchanged; no application deployment is
performed by this commit. Actual provider isolation, protection and live TLS
connector testing remain required before deploying the candidate.

## Exact source checkout evidence

All eleven required workflows explicitly check out the PR head SHA, not the
GitHub-generated merge commit. Every job verifies git rev-parse HEAD before
its tests. The read-only release gate requires the successful named SHA step
in every job of the latest successful run attempt (two jobs for Distribution
and Connector, one for each other workflow). Older runs lacking this evidence
are not qualifying. This qualifies source code only, not integration with a
new base commit; review and test the resulting merge separately before any
promotion. Manual workflow_dispatch runs remain non-qualifying.

## Staging web artifact integrity and routing

The staging-only finalizer removes the legacy production preconnect/DNS hints
from the built HTML and rejects other direct references to that production URL
in index.html. It generates local Vercel filesystem-first SPA routing (API,
WS and missing assets are not proxied or rewritten to HTML), no-store,
no-referrer, noindex, nosniff and frame denial headers. The v2 receipt binds
all output files except the receipt itself to SHA-256 digests and the reviewed
source SHA. Run the verify command before copying or deploying the artifact.
This is local integrity evidence, not a signed attestation or live Vercel
routing test. It does not provide comprehensive browser egress isolation,
CSP, provider isolation or protection against a compromised artifact producer.
Legacy production HTML and hosting settings remain unchanged. Live protected
preview verification of routing, headers and browser traffic is mandatory.

## Browser network policy (staging only)

Artifact receipt v3 includes independently supplied UI/API/Edge origins. The
finalizer generates an enforcing CSP with default-src none, explicit HTTPS
and WSS API/Edge connect sources, local scripts/fonts and no embedded frames
or browser form actions. Inline scripts/styles and Wasm compilation remain
allowed for Flutter compatibility; unrestricted JS eval is not allowed.
Chromium CI exercises the exact generated response header using intercepted
synthetic requests: UI/API/Edge allowed; unapproved origin refused before
network dispatch. This is not full Flutter rendering/interaction qualification,
a Vercel deployment test, a complete XSS defense, or an outbound firewall.
Top-level navigation, native apps, backend egress and provider isolation need
separate controls. Live preview smoke tests must verify Flutter login/rendering,
WebSocket behavior, headers and permitted destinations before any promotion.

## Android dependency repository routing

CI restricts Google Maven and its existing Google mirror to Android, AndroidX
and Google-specific Android-related groups, including repositories declared by
Flutter plugins. General Apache Commons and Kotlin artifacts must not be
resolved from that mirror. The app's explicit mirror declarations have the same
content filter. This addresses the observed HTTP 502 during geolocator_android
and package_info_plus buildscript resolution. No SDK/plugin version changes,
repository credentials or validation bypass. Remote repository availability
remains outside the project's control; a successful device run is still required.

## Actual PostgreSQL TLS connector authorization rehearsal

The managed PostgreSQL workflow now creates a separate disposable database
and a dedicated SELECT-only role with synthetic credentials. The API request
handler is exercised with real certificate-verified TLS, revision checks,
read-only SQL, scoped credentials, disabled PBX, deleted business, token
rotation and revision drift. The reader must also be unable to UPDATE the
PBX table. The fixture has a minimal synthetic schema. The integrated test now executes
the actual startup gate with a dedicated TLS PostgreSQL database and three
separate TLS Redis primaries (cache, queue and media). It verifies the health
endpoint only becomes ready after startup, rejects a new instance with live
revision drift, and restores synthetic fixture rows on teardown. Redis
readiness is bounded and the three containers are cleaned up together.
Blob credential presence remains synthetic; there is no external Blob access.
This is not a live provider or full migrated-schema qualification. No Vercel environment changes or storage
provisioning are performed by this rehearsal.

## Individual managed Redis role qualification

Before the three-role release preflight, an operator may check a dedicated
cache, queue or media endpoint independently. Verify provider ownership,
dedicated staging inventory and fresh credential rotation first. From the
reviewed hesabixAPI checkout on an isolated operator runner, configure
HESABIX_ENV_FILE=/dev/null, ARC_STAGING_REDIS_ROLE_PREFLIGHT=1 and
ARC_STAGING_REDIS_INVENTORY_CONFIRMED=1. The latter records operator
confirmation, not automatic proof of provider isolation. Supply the selected
role's ARC_CACHE_REDIS_URL, ARC_QUEUE_REDIS_URL or ARC_MEDIA_REDIS_URL
through a secure secret mechanism, its corresponding credential-free
ARC_STAGING_EXPECTED_CACHE_TARGET, ARC_STAGING_EXPECTED_QUEUE_TARGET or
ARC_STAGING_EXPECTED_MEDIA_TARGET as independently verified host:port,
and ARC_REDIS_SSL_ROOT_CERT if the provider requires a custom CA. Never
include credentials in command arguments or logs. Leave VERCEL_ENV unset
or preview. Run:

```sh
python arc_staging_redis_role_preflight.py cache
```

Replace cache with queue or media as appropriate. Only PING and INFO are
used after authenticated certificate- and hostname-verified TLS connection;
queue/media must report noeviction. The tool emits boolean evidence and
never prints credentials or runtime IDs. Providers without a standard
runtime identity or required INFO access remain unqualified. No test keys,
CONFIG changes, worker startup or deployment are performed. The individual
result never confirms cross-role isolation, and cannot replace the existing
three-endpoint release gate or independent provider inventory. CI runs this
probe on all three disposable TLS roles and rejects a mismatched expected
target and unconfirmed inventory.

## Dedicated staging Blob rehearsal

Run arc_staging_blob_preflight.py only from a reviewed isolated preview runtime
with ARC_STAGING_BLOB_PREFLIGHT=1, VERCEL_ENV=preview and HESABIX_ENV_FILE=/dev/null.
Supply ARC_STAGING_EXPECTED_BLOB_STORE_ID (the private Blob hostname label),
ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS (comma-separated independently inventoried
production/shared hostname labels) and ARC_STAGING_BLOB_READ_WRITE_TOKEN via a
secret, not a command line. The guard rejects ambient Blob RW/OIDC credentials
and mismatched token/store identities before any SDK call. The unique synthetic
probe uses explicit token, private access, no overwrite, expected private URL,
bounded digest-checked read, and deletion of only the generated probe key.
Cleanup success means the delete request succeeded, not instant CDN eviction.
Token format is intentionally restricted to the reviewed RW token format.
Store ownership, privacy and forbidden-store inventory must be verified by the
operator independently; CI substitutes SDK calls and does not establish real
provider isolation. This command is not wired into the deployed Vercel entry
or the connector startup; no storage resource creation or deployment occurs.

## Combined operator dependency rehearsal

`python arc_staging_release_preflight.py` requires ARC_STAGING_RELEASE_PREFLIGHT=1
and all API and dedicated Blob preflight settings, with VERCEL_ENV=preview.
Do not set ambient Blob/OIDC credentials in this invocation. The API guard
accepts the locally validated dedicated Blob credential in explicit Blob mode;
legacy preflight behavior is unchanged otherwise. It checks all local guards,
then reads database and Redis identity/policy evidence, then performs the
unique synthetic private Blob roundtrip only on success. No app.main import,
no background workers, no deployment, promotion or migration. Output is
boolean point-in-time dependency evidence, not a signed receipt or approval.
Provider inventory, backend firewall and actual preview verification remain
required independently. Do not run this on shared production resources.


## Dedicated PostgreSQL connector reader qualification

The isolated connector factory checks actual database privileges at startup
and again before authentication. It refuses owners/elevated roles, role
memberships, effective database CREATE or TEMPORARY, non-system schema CREATE,
table or column write privileges and sequence mutation privileges. This is a
read-only connector gate, not a role configuration for the full business API.
Provider-specific permissions, callable SQL functions, other databases,
network egress and dedicated provider identity still require separate review.

On the independently verified dedicated staging database only:

1. Rotate any credentials exposed in conversation. Keep the owner/migration
   credential outside application runtime. Do not deploy with the owner DSN.
2. Restore only historical schema and the Alembic revision row, with
   --no-owner --no-acl --exit-on-error. Use the synthetic global reference
   data in the PostgreSQL CI workflow, then apply the reviewed single-head
   migrations. Do not restore customer records or stamp an empty schema.
3. As the database owner, create arc_connector_reader through SQL with
   LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS.
   Assign its fresh password through a secure provider/psql workflow.
   Do not grant provider administrator memberships. Revoke PUBLIC CONNECT
   and TEMPORARY on the dedicated database, grant CONNECT to the reader,
   revoke PUBLIC CREATE on public, grant USAGE on public and SELECT on
   public.alembic_version, public.businesses and
   public.telephony_pbx_connections only. Audit inherited grants before
   use. These changes are inappropriate on a shared/live database.
4. Set ARC_DATABASE_URL to the reader's direct TLS DSN as a Preview-only
   secret; keep ARC_MIGRATION_DATABASE_URL absent. Qualify the live reader
   role and exact migration revision before deploying the restricted factory.

The Redis endpoint inventory treats cache, queue and media as separate TLS
instances. A single Redis URL cannot be reused for all three, including
through different logical databases. Store fresh credentials directly in
Preview-only secrets and verify provider inventory separately.

PostgreSQL privilege checks use CASE guards on pg_class.relkind: SQL AND
predicates do not guarantee evaluation order. An index is not a sequence,
and must never be passed to has_sequence_privilege. The TLS fixture includes
both ordinary indexed tables and a real sequence, and checks that temporarily
granted sequence USAGE blocks authentication until revoked. No privilege
check is skipped.

## Explicit empty database schema bootstrap

On an isolated operator runner (not Vercel runtime), install the reviewed ARC
API dependencies and compatible PostgreSQL client tools. Set
ARC_STAGING_SCHEMA_BOOTSTRAP=1, HESABIX_ENV_FILE=/dev/null, the fresh
ARC_MIGRATION_DATABASE_URL secret, independent expected DB host/name/port,
ARC_DB_SSL_ROOT_CERT, and the independently reviewed archive SHA-256 in
ARC_STAGING_SEED_SHA256. Leave ARC_DATABASE_URL unset. Run from hesabixAPI:
`python arc_staging_schema_bootstrap.py --archive /path/to/reviewed.dump`.
The guard checks TLS, database owner and empty schema, takes a cooperative
advisory lock, restores schema and only the Alembic revision table, then runs
the same synthetic reference SQL as CI. No password is placed in subprocess
arguments or emitted in failure output. Do not run against a shared database.
The archive must be trusted; its schema may contain executable SQL. The three
phases are not atomic together: discard/recreate a partially restored staging
database, never rerun on nonempty data. The tool does not run Alembic or create
roles; review the single exact migration head and run the separately reviewed
upgrade with the owner secret outside runtime. CI exercises the bootstrap and
nonempty refusal against disposable PostgreSQL, followed by the existing real
Alembic upgrade. No live Neon operation is performed by this change.

## Guarded operator migration

After successful empty-schema bootstrap, use an isolated operator runner,
not a Vercel environment. Set ARC_STAGING_MIGRATE=1, HESABIX_ENV_FILE=/dev/null,
ARC_MIGRATION_DATABASE_URL, approved database host/name/port and CA as above.
Unset ARC_DATABASE_URL and VERCEL_ENV. Set ARC_STAGING_EXPECTED_BASE_REVISION=base
only for an independently verified empty alembic_version table; otherwise set
the reviewed single baseline revision. Run `python arc_staging_migrate.py`.
The command checks the exact reviewed single head, direct TLS owner,
matching baseline and empty businesses table, and takes the cooperative
bootstrap/migration lock. It upgrades to the fixed revision (never merge
or stamp), with an isolated child environment, then checks actual database
identity and revision. No child output or DSN is emitted. Empty businesses
is not proof that other tables contain no customer data; independent provider
inventory and schema-only provenance remain required. A failure may leave a
partially upgraded database; inspect privately rather than blindly retrying.
CI exercises the command on a disposable database and refuses a second run.
No live migration is performed by CI.

## Explicit connector reader provisioning

After schema bootstrap and exact migration verification, on the isolated
operator runner set ARC_STAGING_PROVISION_READER=1, HESABIX_ENV_FILE=/dev/null,
ARC_MIGRATION_DATABASE_URL, ARC_STAGING_READER_DATABASE_URL (fresh
arc_connector_reader login with a unique 32–128 character URL-safe password),
expected DB host/name/port and CA. Leave ARC_DATABASE_URL and VERCEL_ENV unset.
Run `python arc_staging_provision_reader.py`. This is a dedicated database
operation: it refuses existing roles, nonempty businesses and wrong targets.
It revokes PUBLIC database CONNECT/TEMP and schema CREATE, then grants only
CONNECT, schema USAGE and SELECT on the three connector tables, in one
transaction. It verifies the fresh reader login and actual privilege gate
after commit. If that verification fails, privileges/role may already be
committed; inspect privately and repair rather than retry. Other databases,
provider grants, callable functions, and customer-data absence still need
independent review. Do not run on shared databases. CI exercises this on its
migrated disposable schema; no live provider changes are made by CI.

## Restricted runtime entrypoint separation

The full business application `app.main` refuses staging HTTP-only,
connector-readonly, API preflight, or release preflight flags before importing
business routers or database session modules. The check is repeated at app
creation and before normal startup. An HTTP-only rehearsal must use the
isolated factory `arc_staging_connector_readonly:create_app` with uvicorn
`--factory`; setting a startup flag on the full business app is not isolation.
Normal deployments without rehearsal flags retain their existing startup.
The isolated platform-preview Dockerfile remains unchanged. This does not
establish firewall/egress isolation or authorize a real deployment.

## Web artifact export and filesystem safety

After all staging-web CI tests succeed, the workflow re-verifies and uploads
the synthetic-origin web output as a short-lived Actions artifact named
arc-staging-web-synthetic-rehearsal-<source SHA>. This output is for inspection
and offline rehearsal only, not a live Vercel deployment: it is compiled for
example.invalid origins. The finalizer now rejects symlink roots, file and
directory symlinks, hard-linked files and special files before reading or
modifying any generated file. Configuration and SHA checks precede writes.
Use an exclusively owned, nonconcurrently modified build directory; this
validation is not a race-proof filesystem sandbox. For real staging, rebuild
with independently approved real UI/API/Edge origins and verify the receipt;
never replace origins in compiled JavaScript or publish a synthetic build.

## Dedicated real-origin platform-only web rehearsal

The staging-web workflow additionally builds a platform-only Flutter artifact
with the planned dedicated CRM staging alias and the existing verified
isolated API deployment hostname. It disables the Media Edge compile flag,
requires empty edge/scope variables, and emits a v4 profile-bound receipt.
CSP allows only self and the exact API HTTPS origin (no explicit WSS origins).
Chromium policy requests are intercepted locally; this is not a full Flutter
boot or live CORS test. The UI alias must be confirmed after staging deployment;
unique deployment URLs intentionally fail the compiled UI-origin guard. The
artifact is not the full CRM: the API returns 503 for business routes and has
no live database. No credentials or deployment token are provided to CI, and
no deployment is performed. Full telephony still requires a reviewed edge,
independent managed services and live qualification. The real-origin artifact
must be rebuilt if either hostname changes; never patch compiled JS.

The real-origin build runs in a new detached worktree at the same verified
source SHA, outside the first Flutter checkout. Flutter dependency resolution
and generated files may change tracked paths; the second build must never
inherit those changes. The clean-checkout gate remains mandatory and now
emits explicit failure diagnostics. The first synthetic artifact and the
second real-origin artifact are exported from separate directories.

## Dedicated Blob provider inventory and activation

A provider-side store name conflict is not proof of a safe resource. If
`arc-staging-private-blob` already exists, inspect that existing resource in
the approved Vercel team Storage dashboard. Record its immutable provider
resource ID, actual private Blob endpoint store identifier, access mode,
region, and linked project/environment inventory. Do not create a duplicate
under another name solely to resolve a conflict. Do not repurpose an existing
shared store or automatically attach it to the API project.

Before any live rehearsal, the operator must establish that the approved
store is private, dedicated to staging, and not linked to production or a
shared environment. Independently inventory the forbidden production/shared
Blob store identifiers. The identifier used by the runtime gate is the
lowercase private Blob endpoint/token store identifier, not necessarily the
Vercel dashboard resource ID. Never infer either from the display name.

In the approved operator or Preview environment only, configure
`ARC_STAGING_EXPECTED_BLOB_STORE_ID`,
`ARC_STAGING_FORBIDDEN_BLOB_STORE_IDS` (nonempty comma-separated independent
inventory), and a fresh `ARC_STAGING_BLOB_READ_WRITE_TOKEN` using secure
credential entry. Do not paste credentials into chat, Git, documentation or
CI logs. Do not copy production credentials. The dedicated gate refuses
ambient BLOB_READ_WRITE_TOKEN, BLOB_STORE_ID and VERCEL_OIDC_TOKEN; do not
remove that guard to accommodate a provider default. Use a separately
approved operator environment if the runtime injects ambient credentials.

The offline inventory and provider metadata alone do not qualify the store.
After provider isolation and credential approval, run
`python arc_staging_blob_preflight.py` from hesabixAPI with
`ARC_STAGING_BLOB_PREFLIGHT=1`, `VERCEL_ENV=preview` and
`HESABIX_ENV_FILE=/dev/null`. The rehearsal writes only a unique synthetic
object, verifies its exact private identity and contents, and requests
cleanup of that object. A cleanup failure is a failed rehearsal; inspect
only the known probe object through the authorized operator process. Never
perform a prefix or store-wide deletion. A successful receipt is not a
business API release approval or proof of provider-level isolation.

Leave ARC_PREVIEW_BLOB_SMOKE disabled until the dedicated gate is qualified
and the exact updated backend build passes release checks. Keep the database,
Redis, Media Edge and production release gates independent.
