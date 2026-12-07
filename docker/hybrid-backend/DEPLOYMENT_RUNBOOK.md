# Hybrid staging deployment runbook

Status: restricted connector rehearsal; not the full CRM backend.
No automatic deployment or authorization is supplied by this document.
Keep the Vercel platform-only deployments, production PBX and production
resources unchanged. Use the [Media Edge gate policy](../media-edge/DEPLOYMENT_RUNBOOK.md)
and exact reviewed commit before any real host operation.

## 1. Host and independent resource approval

Require a dedicated Linux staging host, approved local Docker daemon,
disposable PBX/business scope, maintenance window and operator.
Inspect listeners and firewall before starting anything. Fixed loopback
ports are 8000 (read-only API), 9444 (its TLS proxy), 16379/16380/16381
(Redis), 8443 (Media Edge) and 9092 (AudioSocket); AMI 5038 must identify
the approved local Asterisk. The three Redis containers and the two
application containers have a combined memory limit of 2688 MiB,
excluding Nginx, Asterisk, OS, build and database client overhead.
The existing 2 GiB host inventory floor is insufficient as a sizing
guarantee for the combined deployment. Check available memory, disk
and AOF rewrite headroom independently.

## 2. Redis and PostgreSQL

Follow [the local Redis package instructions](../redis-staging/README.md).
Verify the actual image digest and fresh independent role credentials
and TLS trust. Keep Redis listeners on loopback; do not expose them
to Vercel or the Internet. Require the three-role read-only probe and
successful package CI. Persistent queue and media state must be
reconciled before a restart; controlled restart CI is not evidence of
crash durability or permission to replay jobs.

Require an independently approved, migrated dedicated staging PostgreSQL
with the reviewed exact Alembic revision and dedicated unprivileged
connector reader role. Owner/migration credentials are forbidden at
runtime. The real database bootstrap remains an operator prerequisite,
not part of this runbook. Never bypass a denied action or use a shared
database. Require private Blob inventory and fresh staging-only
credentials; the read-only API preflight validates credential format,
not the Blob roundtrip.

## 3. Build and offline config

From the reviewed source root on the approved local host:

    docker build -f docker/hybrid-backend/Dockerfile -t arc-hybrid-rehearsal:staging .
    docker image inspect --format '{{.Id}} {{.Config.User}}' arc-hybrid-rehearsal:staging

Record the actual image ID and require 10001:10001. The mutable base
image and unpinned dependencies mean a rebuild is not necessarily
identical to CI. Copy compose.staging.yml and hybrid.staging.env.example
to a private directory outside Git, renaming the env file to
hybrid.staging.env (0600). Supply the independently approved values
and the readable, reviewed postgres-ca.crt and redis-ca.crt in certs/.
The Redis CA must validate the certificates on all three local roles.
Keep the rehearsal flag disabled until explicit approval. Never put
credentials in Git, shell arguments, logs or a shared receipt.

After approval to validate the configuration (not to start the service),
set ARC_HYBRID_REHEARSAL=1 in the private env file, leave every restrictive
flag intact, and run from that private directory:

    docker compose -p arc-hybrid-staging -f compose.staging.yml config --quiet
    docker compose -p arc-hybrid-staging -f compose.staging.yml run --rm --no-deps arc-hybrid-rehearsal --check-config

Require ARC_HYBRID_CONFIG_VALID. This does not check certificate trust
against live peers or establish datastore connectivity. Do not print
resolved Compose configuration. Verify the image and actual Compose
settings privately, including host network, read-only root and no
automatic restart.

## 4. Connected read-only rehearsal

Only after independent G0-G3 approvals, the clean journal review portion
of G4, and explicit authorization for connected read-only checks, start
only this scoped service with the approved Compose project. The full
Media Edge G4 connected preflight must follow successful qualification of
this API; do not require it before starting the isolated read-only API. Its lifespan runs the real PostgreSQL and Redis probes
and checks the reader role before accepting requests. Local health
GET /__arc/staging must report ready=true, business_api_enabled=false
and production_ready=false. If not, stop the scoped service and
investigate without weakening a gate.

Generate a dedicated Nginx configuration using render_ingress.py
with the reviewed staging hostname and separate private TLS/state
directories. Require a valid hostname certificate, protected key,
writable state/body and state/proxy directories and nginx -t success.
Run a separate non-root proxy process, never change the existing
production Nginx. Listener is 127.0.0.1:9444 and upstream is
127.0.0.1:8000 over local HTTP. The local trust boundary is the
dedicated host, not an encrypted upstream socket.

The isolated API configuration expects a canonical HTTPS origin with
no explicit port. A real Media Edge integration therefore also needs
an approved private hostname and routing plan (for example a separately
qualified HTTPS 443 ingress to the local proxy). The 9444 fixture does
not establish such a route. Do not modify DNS, firewall, certificates
or public bindings merely to make the rehearsal pass.

Check the actual connector nonce response, wrong credential rejection,
wrong scope rejection and certificate failure. No command polling,
call dispatch, WebSocket upgrade, or business routes are authorized.
The CI integration test uses actual edge HTTP client, TLS proxy and
read-only ASGI routes but mocks datastore startup and authorization;
live dependency qualification remains mandatory.

## 5. Stop and evidence

Stop only the approved private proxy and scoped Hybrid Compose service,
confirm listener shutdown, and retain the journal, state and redacted
evidence. Never run compose down -v, wipe Redis, automatically roll
back schema or retry uncertain telephony effects. Stop on wrong
target, stale receipt, failed startup or unknown state.

Record exact source SHA, actual image IDs, CI run IDs, independent
scope and approval, local port checks, dependency receipts and test
outcomes. Do not record tokens, DSNs, phone numbers or customer data
in shared evidence. No full CRM business worker or write-capable API
is supplied by this package. A complete local rehearsal is not
authorization to enable either. The full business deployment needs
separate design, runtime role and explicit approval.
