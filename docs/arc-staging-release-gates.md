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
