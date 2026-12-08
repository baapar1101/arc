# ARC staging PostgreSQL operator handoff

This runbook documents the isolated operator workflow in PR #11. It is not
authorization to merge, migrate, restore over the original branch, or enable
business traffic. The full release gates on the reviewed source still apply.

## Exact source and target

- Reviewed source: `6695d527e974f1e15223c32a049af2c99ebfd6a9`
- Neon project: `sweet-snow-07074826`, database: `arc_staging`
- Original branch: `br-calm-hall-bc5gmmtt`
- Expected migration head: `20261201_000001_ai_skills_repair`
- Workflow: `.github/workflows/arc-staging-postgres-operator.yml`
- Disposable database qualification: [CI 47829298890](https://github.com/baapar1101/arc/actions/runs/47829298890)
- Archive metadata inspection: [CI 48002515877](https://github.com/baapar1101/arc/actions/runs/48002515877)

The inspection reported SHA-256
`1e5f5033565cfd44fbce7e0c5e460a97dce3f267fb5f0958fda76a0af51fac82`,
126 TABLE DATA entries, one public alembic_version entry and 125 excluded
entries. This is archive identity and metadata evidence only. An independent
reviewer must approve the exact archive, schema-only restore scope, revision
row and synthetic reference SQL before dispatch. Do not assume a schema-only
restore is harmless; review executable schema objects and dependencies.

## Pre-dispatch independent gates

1. Verify the project, primary branch, empty database and dedicated migration
   owner. Rotate previously exposed credentials; never use a production DSN.
2. Review the existing backup and separate restore evidence. On 2026-12-08
   snapshot `snap-quiet-hat-bc2d27m5` was created before bootstrap; separate
   branch `br-late-surf-bc7fvhyx` was restored without finalizing or replacing
   the original. Snapshot expiry is 2026-12-15 06:30 UTC. Recheck availability,
   expiry, target identity, and restore evidence at execution time; obtain a
   fresh backup and restore rehearsal if stale, changed, or expired. These
   receipts cover the empty pre-bootstrap state, not migrated business data.
3. In GitHub Settings > Environments configure
   `arc-staging-db-operator` **before** merging the operator workflow.
   Restrict deployment branches to master; require independent reviewers,
   prevent self-review and administrative bypass where supported. Verify
   protections are actually available on the repository plan. If not, stop.
4. Configure the environment-scoped secret `ARC_MIGRATION_DATABASE_URL`
   through the approved secret-management path. Use the direct, TLS-verified
   dedicated staging owner connection. Never put its value in a commit,
   command arguments, workflow inputs, screenshots or application environment.
   Ensure no repository/organization secret with the same name can bypass
   the intended environment approval boundary.
5. Review the pinned source, workflow, current PR diff and CI. Record the
   independent archive approval, backup identity, restore evidence and
   explicit staging change authorization outside the repository. Do not
   infer approval from a passing PR or merely setting an input value.

## Dispatch only after all gates and explicit authorization

Merge the reviewed operator workflow into master only after the protected
environment is verified. Use the workflow's **Run workflow** action on
master. First run `operation=inspect` and confirm source and digest.
For the separately authorized bootstrap, enter:

- `operation`: `bootstrap`
- `confirm_target`: `arc_staging@sweet-snow-07074826`
- `approved_seed_sha256`: the independently approved archive digest
  (do not copy the inspection hash as a substitute for review).

The inspect job must succeed; the protected bootstrap job must require
the designated reviewer. If no approval is requested, cancel before
execution and investigate. Never bypass or weaken the gate. Reviewers
must confirm the backup is still valid and the target unchanged.

The guarded workflow restores historical schema and only the Alembic
version table data, inserts reviewed synthetic reference rows, then runs
the pinned Alembic upgrade. These phases are not one atomic transaction.

## After execution

Verify the exact target, expected head, empty business table and schema
using approved read-only operator checks. Save redacted results with the
workflow run ID. On failure or uncertain execution, stop; do not rerun,
stamp the revision, wipe the database, or finalize a snapshot restore.
Use a separately approved discard/recreate or recovery plan for the
dedicated staging target. Keep the original and restore branch untouched
until retention and cleanup are approved.

Reader provisioning is separate. Verify fresh staging-only nonowner
credentials and the exact permitted table/privilege set using the reviewed
reader provisioning script. Never deploy the migration owner's DSN to
Vercel or the hybrid runtime. Redis, Blob, host and business release gates
remain independent. A successful migration is not production readiness.
