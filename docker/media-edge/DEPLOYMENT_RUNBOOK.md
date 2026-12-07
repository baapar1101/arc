# ARC Media Edge — dedicated Linux staging deployment runbook

**Status: operator procedure, not deployment authorization.** This procedure
does not provision a host, database, Redis, PBX, DNS, firewall, or TLS
credentials. Every gate must pass for the same approved host, scope and
reviewed release. Unknown, failed, or stale evidence is a stop condition.

## G0 — Independent approvals and release identity

Record privately the approved dedicated Linux host, disposable staging
business/PBX IDs, operator, approved maintenance window, and exact source
commit. Confirm that the host and PBX have no customer calls or production
routes, that the network namespace being inspected is the host namespace,
and that the staging API, PostgreSQL and three Redis resources are distinct
from production. Never use an existing PBX merely because SSH is available.

Require the release CI gates in [the release policy](../../docs/arc-staging-release-gates.md)
for the exact reviewed source. Retain the Media Edge offline qualification
receipt from that source; check the source SHA, seven synthetic config cases,
network disabled, and the successful host inventory unit test step. A CI
receipt proves an offline rehearsal only, not a live host or connected
preflight. Record the final image ID built on the approved host separately:
a source rebuild can differ from the CI image because the base image and
transitive dependencies are not fully digest-pinned.

**Stop:** missing host approval, shared PBX, unqualified source, unavailable
infrastructure, or existing uncertain call effects. Do not use an alternative
database credential or bypass a denied operator action.

## G1 — Local host inventory (read-only)

Use an approved checkout at the reviewed full SHA. Have the operator prepare
a canonical private directory on the dedicated host, outside version control.
For example, /opt/arc-media-edge is a proposed path, not a discovered host.
Keep all operational files and journals outside the checkout. Place a
byte-for-byte copy of the reviewed compose.staging.yml in that directory so
relative env_file and bind mounts refer to the same directory checked below.

Required layout:

    /opt/arc-media-edge/
        compose.staging.yml
        edge.staging.env
        certs/
            edge.crt
            edge.key
            edge-ca.crt
            postgres-ca.crt
            redis-ca.crt
        journal/

The env file must be private, the journal private and writable by UID/GID
10001, and the TLS key private and owned by UID/GID 10001. The approved
operator must verify the certificate chain, validity and required SANs
(IP 127.0.0.1 and DNS arc-edge.internal for browser ingress). Do not create
or replace existing journal state to satisfy a permission check.

This runbook uses the template ports exactly: HTTPS 8443, AudioSocket
9092, AMI 5038. Check the actual private configuration against these
values; the inventory tool deliberately does not parse the credential
file and cannot validate custom port overrides. Confirm the approved
local Docker context/daemon is on this same host, Docker Compose is
available, and inspect the actual firewall and routing rules separately.

From the reviewed repository root, with the service stopped:

```sh
ARC_EDGE_HOST_INVENTORY_CONFIRMED=1 \
  python3 docker/media-edge/host_readiness.py /opt/arc-media-edge
```

Exit 0: local inventory passed; 1: refused; 2: unmet local conditions.
Require all checks true in the count/boolean-only report. The initial
resource floors (2 logical CPUs, 2 GiB available RAM, 4 GiB free disk)
are not a sizing guarantee. A TCP table snapshot does not establish
process identity, firewall protection or absence of future conflicts.
Confirm the AMI listener is the approved local Asterisk instance.
Docker CLI presence is not proof of daemon availability. Never point
Docker at a remote context to make a local check pass.

## G2 — Independently qualified infrastructure

Before passing any credentials to a process, retain evidence of the
approved direct TLS staging PostgreSQL identity, migrated schema and
dedicated runtime role; three separately inventoried Redis resources with
distinct endpoints and authenticated runtime identities, and noeviction
for queue and media; and a staging business API containing the reviewed
connector preflight endpoint. The currently deployed platform-only API
returns 503 for business routes and cannot pass the connected API gate.

Use only fresh approved staging credentials from the secret store.
Do not copy production credentials, use an owner/migration credential
as runtime identity, expose tokens in command arguments or report files,
or print a resolved Compose config containing secret values. Retain the
independent expected target inventory. Check the exact browser/API origins
and approved business and PBX IDs. Leave turnover disabled until its
separate rehearsal is qualified. No new credential or resource is
authorized by this document.

## G3 — Build and validate the isolated container

Run on the approved local Linux staging host only, from the verified
repository checkout, after G0-G2. Ensure the selected Docker tag is not
used by another deployment; preserve the previous reviewed image ID and
journal before any replacement. No production container is to be stopped.

```sh
docker build -f docker/media-edge/Dockerfile -t arc-media-edge:staging .
docker image inspect --format '{{.Id}} {{.Config.User}}' arc-media-edge:staging
```

Record the image ID and require user 10001:10001. Verify the copied
Compose file against the reviewed checkout, then from the private
directory:

```sh
cd /opt/arc-media-edge
docker compose -f compose.staging.yml config --quiet
docker compose -f compose.staging.yml run --rm --no-deps arc-media-edge --check-config
```

Require ARC_EDGE_CONFIG_VALID. This validates configuration without
opening datastore or AMI connections. Verify the effective service
policy privately: host network, non-root UID/GID, read-only root,
dropped capabilities, no-new-privileges, no public port publishing,
no automatic restart and only the intended certificate/journal mounts.
The runtime host network is intentional for local Asterisk and does
not enforce an egress firewall.

## G4 — Journal review and connected preflight

Require an explicitly stopped scoped service, no concurrent connector,
and an approved journal history. Inspect the existing persistent journal
with the offline inspector in [README.md](README.md). Exit 0 is clean
local evidence; 2 requires reconciliation; 3 requires independent
confirmation of an intentionally new scope; 1 is a refusal. Do not erase,
rename or replace journals to retry uncertain effects. Preserve pending
and unacknowledged records.

With separate authorization for the connected checks, use the reviewed
read-only connected preflight in README.md. It verifies TLS, database
release and scoped connector identity, Redis isolation, authenticated
AMI Login/Ping/Logoff, and the staging API nonce response. It must not
dispatch calls. A missing business API, credential, or schema is a hard
stop. Do not substitute command polling for the API preflight.

## G4a — Offline evidence index consistency

Keep a private, exclusively owned evidence index outside Git. Review the
actual underlying receipts independently. Assign an opaque 32-character
lowercase hex scope identifier to the approved host/business/PBX tuple;
it is not an authorization token. Use the actual reviewed commit and
local image ID. The index is a JSON object with schema
arc-edge-evidence-v1, target staging, source_sha, scope_id, image_id
and gates (an array). Every gate row contains gate, source_sha, scope_id,
image_id, observed_at (UTC YYYY-MM-DDTHH:MM:SSZ), receipt_sha256 (distinct
SHA-256 of its privately reviewed evidence record), and passed (boolean).
Use the nine gate names in evidence_readiness.py. A review record may
bind earlier CI evidence to the current approved scope and image only
after checking the underlying exact source and build records; do not
retimestamp stale observations or invent receipt hashes.

Run from the reviewed checkout, with independently obtained expected
identities (not copied from the index under review):

```sh
python3 docker/media-edge/evidence_readiness.py "$PRIVATE_EVIDENCE_INDEX" \
  --sha "$REVIEWED_SHA" --scope "$APPROVED_SCOPE_ID" --image-id "$LOCAL_IMAGE_ID"
```

Exit 0 means the index is structurally complete and fresh; 2 means
missing, failed or expired records; 1 means the index is refused.
The initial age limits are 24 hours for CI, 1 hour for PostgreSQL and
Redis, 15 minutes for host, scope isolation, API and container checks,
and 5 minutes for journal review and connected preflight. Any material
change invalidates earlier evidence regardless of age. Keep clocks
synchronized. The tool checks identity labels, timestamps and digest
syntax only; it does NOT open or authenticate underlying receipts,
verify their contents, inspect live infrastructure or authorize startup.
It deliberately returns deployment_authorized=false and
production_ready=false even on a complete index. The operator must
independently verify underlying receipts and explicitly authorize G5.
Do not wire this command's exit code directly to service startup.

## G4b — Verify the actual reviewed receipt files

For the file-integrity check, maintain a separate private directory owned
by the reviewing operator, mode 0700, with exactly index.json and one
<gate>.json file for each of the nine gates in evidence_readiness.py.
Each receipt is a reviewed envelope: the same gate row as in the index,
without receipt_sha256, plus schema=arc-edge-reviewed-receipt-v1 and
target=staging. The index row digest must be SHA-256 of the exact receipt
file bytes, including whitespace. Preserve the actual underlying reviewed
observations separately; an envelope is not an authenticated observation.
Use files mode 0600, not links. The tool refuses extra files, missing
receipts, oversized files, duplicate JSON keys and unexpected fields.

After independent review, retain the exact index digest in the private
change record separately from the evidence directory. Do not compute
the expected digest from an untrusted index immediately before checking
it. Use the separately approved source/scope/image identities and digest:

```sh
python3 docker/media-edge/receipt_integrity.py "$PRIVATE_EVIDENCE_DIR" \
  --index-sha256 "$REVIEWED_INDEX_SHA256" \
  --sha "$REVIEWED_SHA" --scope "$APPROVED_SCOPE_ID" --image-id "$LOCAL_IMAGE_ID"
```

Exit 0 means file integrity, strict envelope consistency and freshness
passed; 2 means intact files record failed or expired evidence; 1 means
refusal (including missing files). This is an offline Linux check, not
a signature or a deployment authorization. The index digest is meaningful
only if independently retained and trusted. Keep the directory and its
parents under exclusive operator control throughout review; it is not
a race-proof filesystem snapshot. Receipt content truth, live provider
state and explicit G5 approval are still independent gates.

## G5 — Controlled start, private health, ingress

Only after all prior gates and explicit operator start approval, follow
the scoped Compose start procedure in README.md. Confirm the private
loopback health check succeeds and the correct connector authenticates.
Keep public ingress disabled. Preserve the previous known-good image
and journal. Do not use automatic restarts or automatic command replay.

A separate ingress review under [INGRESS.md](INGRESS.md) must approve
the exact dedicated hostname, TLS chain, firewall routing, business path
allowlist, origin, WSS authentication, no automatic retries and redacted
logging. Never apply legacy production proxy snippets. Obtain separate
approval for synthetic end-to-end call qualification; do not use customer
numbers or customer PBX routes. A successful private health check is not
proof of call routing or production readiness.

## G6 — Stop / recovery / evidence

For failed startup, stale authorization, wrong identity, lost fencing,
unexpected exposure, or uncertain AMI effects, stop only the approved
staging service via the scoped Compose stop command in README.md.
Confirm private listener shutdown and preserve the journal, image ID
and redacted logs. Reconcile exact uncertain effects against authorized
PBX state before restarting or restoring a previous reviewed image.
Do not reset state, replay uncertain commands, or roll back database
schema automatically. A previous image must be compatible with the
current schema and journal and pass the relevant gates again.

Retain a private change record with each gate, timestamp, approved
source SHA, CI run/artifact ID, local image ID, boolean outcomes,
operator approval and any failure disposition. Do not include raw
credentials, DSNs, session tickets, phone numbers or journal identities
in shared receipts. A missing gate cannot be reported as passed.

Current project state: offline Media Edge code and package checks exist;
dedicated live host, connected staging database and three Redis stores,
Business API availability, and real ingress/call qualification remain
separate unresolved gates. Production readiness remains false.
