# ARC dedicated loopback Redis staging package

This is an optional self-hosted rehearsal package for a dedicated, explicitly
approved Linux staging host. It is not a Vercel Redis replacement accessible
from the cloud by default. Do not deploy to a shared PBX or production host.
Do not start services until the host, disk capacity and operator are approved.

## Design

| Role | Host listener | Persistence | Memory policy |
| --- | --- | --- | --- |
| cache | 127.0.0.1:16379 | none | noeviction |
| queue | 127.0.0.1:16380 | AOF every second | noeviction |
| media | 127.0.0.1:16381 | AOF every second | noeviction |

Three independent Redis processes, distinct bridge networks, per-role ACL
and TLS key mounts, no cleartext Redis port, non-root UID/GID 10001, read-only
root, dropped capabilities and no automatic restart. Each Redis has a 192 MiB
maxmemory setting and 384 MiB container memory limit; these initial limits
are not capacity guarantees. Leave room for AOF rewrite, fragmentation and
other processes. AOF every second can lose recent writes; never assume
durability, replay safety, failover or high availability. Before any restart,
reconcile queued commands and media ownership using the approved ARC recovery
procedure. Never wipe data to make a test pass.

## Standalone operator artifact

Download the artifact from the successful workflow for the independently
reviewed full source commit. Obtain its archive SHA-256 from GitHub Actions
through a trusted channel. A checksum in the same untrusted archive is not
an independent trust anchor. Before extraction, compare the archive digest
using `sha256sum`; do not extract a mismatched archive. Review the ZIP
inventory for exactly the five allowed regular files (README.md, compose.yml,
redis.conf, host_inventory.py, test_host_inventory.py) and manifest.json.
Reject duplicate names, nested paths, symlinks and unexpected entries.
Extract into a new private directory, never over an existing installation.
Verify every file SHA-256 against manifest.json and confirm source_sha equals
the independently reviewed full commit. All three flags host_qualified,
deployment_authorized and production_ready must remain false.

From the verified extracted directory, the offline tests can be run with:

```sh
python3 -m unittest discover -s . -p test_host_inventory.py -v
```

After independent approval of the actual host, use the extracted tool:

```sh
ARC_REDIS_HOST_INVENTORY_CONFIRMED=1 python3 ./host_inventory.py /absolute/approved/staging-directory --profile hybrid
```

The full-repository invocation below is an alternative. The bundle is not
a complete Hybrid release: obtain the reviewed Hybrid deployment runbook
and Redis role preflight from the exact source commit separately. Never
substitute a moving branch for that reviewed commit.

## Read-only host screening

After independent approval of the exact Linux staging host, run the inventory
from the reviewed checkout (or use the standalone invocation above). Use the canonical absolute path of an existing
operator-owned staging work directory on the intended filesystem:

```sh
ARC_REDIS_HOST_INVENTORY_CONFIRMED=1 python3 docker/redis-staging/host_inventory.py /absolute/approved/staging-directory --profile hybrid
```

Use `--profile redis` only for Redis-only screening. The Redis profile
requires at least 2 logical CPUs, 2 GiB available memory and 4 GiB free disk;
the hybrid profile requires 2 logical CPUs, 4 GiB available memory and
8 GiB free disk. The hybrid profile checks ports 8000, 9444, 16379, 16380,
16381, 8443 and 9092, and requires AMI port 5038 to listen only on IPv4
loopback. The Redis-only profile checks its three Redis ports. Both profiles
check IPv4 and IPv6 TCP listeners, Docker CLI and OpenSSL availability.

Exit 0 means the preliminary local checks passed, 2 means one or more
checks failed, and 1 means the inventory was refused or incomplete.
Run before starting the relevant services. The work directory's free space
does not establish the Docker storage filesystem's capacity. CPU count and
available memory do not establish cgroup limits or load headroom. A free
port is a point-in-time observation, not a reservation. The confirmation
environment variable records an external operator decision; setting it
does not itself authorize access.

Retain the redacted JSON with the exact source SHA, host inventory timestamp
and independent approval record outside the repository. Do not commit
private host evidence or credentials. Even a passing screen deliberately
reports capacity qualification, Docker daemon, firewall, resource isolation
and deployment authorization as false. Complete those independent gates in
the hybrid deployment runbook before provisioning or startup.

## Operator preparation

Review the exact release and CI results. Copy compose.yml and redis.conf
unchanged into an exclusively owned directory outside Git on the approved
host. The operator prepares the following separately for each role (cache,
queue, media):

    <role>/tls/server.crt
    <role>/tls/server.key
    <role>/tls/ca.crt
    <role>/users.acl
    <role>/data/

Use separate strong random credentials from the approved secret store;
never reuse the synthetic CI passwords or production secrets. The ACL file
contains the default user enabled with the SHA-256 password hash and the
permissions needed for the ARC Redis client. For the initial isolated
rehearsal the syntax is:

    user default on #<64 lowercase hex password hash> ~* &* +@all

The hash placeholder is not a credential. Restrict the file and TLS private
key to mode 0600, owned by 10001:10001, and data directories to mode 0700 with
the same owner. Keep parent directories protected and traversable for the
intended service. Supply reviewed role-specific certificates whose SAN
includes 127.0.0.1 and a trusted CA. Do not mount a CA signing key. Ensure
the Redis tag, Compose project name and ports are not used by existing
services. The redis:7-alpine tag is mutable; qualify and record the actual
image digest before any non-disposable use.

Only on the approved host and after approval, use a dedicated Compose
project name, inspect the effective local Docker context and firewall
and validate the configuration using config --quiet. The CI workflow
creates and starts this package only on a disposable runner with synthetic
TLS certificates and role credentials, then removes the disposable files.
The actual host remains an independent gate.

## Connectivity restrictions

These listeners are intentionally IPv4 loopback only. They can serve a
Media Edge or a local operator process on the same host. They cannot be
reached from a Vercel-hosted Business API using localhost. Do NOT bind to
0.0.0.0 on the host, expose Redis directly on the Internet, disable TLS
verification, or configure public port forwarding to work around this
restriction. A separate approved private network path or suitable managed
Redis service is required for a cloud backend. The three processes are
separate instances, not separate physical failure domains.

Check the exact independently approved endpoint identities using
hesabixAPI/arc_staging_redis_role_preflight.py all. Configure fresh rediss
URLs, CA trust and expected targets in the approved local operator
environment only, not in Git. A successful read-only probe verifies
TLS, primary status, distinct runtime identities and queue/media
noeviction. It does not qualify the Vercel network, the database,
worker execution, live calls or Production.

The configuration disables selected administrative commands, including
CONFIG, FLUSHALL and FLUSHDB. This is defense in depth, not a complete
least-privilege ACL. Validate the actual RQ and media workloads against
this package before relying on it; the existing disposable Redis suite
uses separate test instances. Do not silently weaken restrictions to
resolve compatibility failures.

No resource has been purchased, no actual host has been provisioned, and
no credential is included in this template.
