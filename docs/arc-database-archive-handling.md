# ARC database archive handling

The public repository contains a previously tracked historical PostgreSQL
archive under backup/. The existing .gitignore entry cannot remove tracked
objects or historical Git blobs. Archive metadata inspection does not
establish that the archive is safe to distribute. Treat the contents as
unclassified pending an independent confidential review.

## Immediate containment and review

- The repository owner should assess whether temporarily restricting public
  access is appropriate, considering downstream users, forks and deployment
  integrations. A visibility change does not recall existing downloads.
- Review the archive in an approved isolated environment, without restoring
  into production, printing records, uploading raw data to CI artifacts, or
  sharing the archive with another service. Review executable schema objects,
  data scope, credentials and personal/customer information.
- If exposure is confirmed, follow the organization's incident process,
  rotate affected credentials, assess access history and applicable
  notification obligations. Do not put evidence containing records in GitHub.
- Obtain explicit approval before deleting tracked files, rewriting history,
  force-pushing, changing visibility, or coordinating fork/cache cleanup.
  Those operations are not performed by this change.

## Future archive prevention

The archive-guard workflow checks added, copied, modified, renamed or
type-changed paths in pull requests against the backup directory and common
database file extensions. It does not inspect file contents, prove absence
of secrets, block direct pushes, or scan existing history. It can flag
legitimate fixtures; review exceptions narrowly rather than disabling the
guard. The workflow uses sparse checkout to avoid checking out backup
files, but Git fetch can still transfer historical objects.

Require this check in the applicable branch protection or ruleset after
review and successful CI. Configure protections independently; merging
this workflow alone does not enforce them. Maintain a separate private
secret-scanning and data-classification process.

## Migration dependency

The reviewed staging operator workflow and historical PostgreSQL rehearsal
currently depend on the pinned archive. Do not remove it from the checkout
until a reviewed schema-only/synthetic-reference replacement has been
qualified and all relevant build and migration workflows have been
updated. Keep any approved original archive in an appropriately restricted
storage location with documented access and retention. Do not publish a
replacement archive before independent review; schema-only SQL can itself
contain sensitive definitions or executable objects.

## Verified dependency inventory (2026-12-08)

Review baseline: master `d4e2da60b5606686d3fc61d242078c3f577a2755`;
platform release candidate `6695d527e974f1e15223c32a049af2c99ebfd6a9`.
This is a bounded inventory, not an exhaustive history or image scan.

| Path | Observed dependency | Required replacement qualification |
| --- | --- | --- |
| docker/paas/postgres.Dockerfile | Copies the historical dump into the initialization image | Remove embedded archive; review operator-supplied approved seed or a reviewed synthetic initialization image |
| .dockerignore | Allows the historical dump into Docker build context | Deny archives after dependent builds are migrated |
| docker/backend/bootstrap-seed.sh | Restores the entire supplied dump into an empty database | Explicit approved data scope, immutable digest and guarded schema/reference bootstrap |
| deploy.sh | Historical full seed restore and revision extraction | Qualify replacement installer and existing-install compatibility |
| .github/workflows/validate-arc-managed-postgresql.yml (RC) | Historical archive schema bootstrap; synthetic post-migration backup/restore | Re-run exact-source PostgreSQL TLS, baseline, migration, reader and restore qualification |
| .github/workflows/validate-distribution-schema-rehearsal.yml (RC) | Schema-only and Alembic version restore from historical archive | Re-run distribution schema and restore qualification |
| PostgreSQL operator PR #11 | Pins historical seed and separately guarded operations | Independently review new immutable source and backup evidence before changing the pin |

Do not infer that any historical image was published or that customer data
is present solely from the Dockerfile. Inventory existing image registries,
build caches and artifact retention privately if exposure is confirmed.

## Private candidate extraction tool

Use `scripts/arc_private_schema_export.py` only on an independently
approved, isolated POSIX operator machine with Python 3.11+ and a trusted
local pg_restore executable compatible with the archive. Disable network
access and external synchronization at the host level. The tool itself is
not a network sandbox. Place an authorized copy of the exact historical
archive in an operator-owned private directory (0700, archive 0600), outside
all Git worktrees. Use a separate existing private output directory.

```sh
ARC_PRIVATE_SCHEMA_REVIEW_CONFIRMED=1 python3 scripts/arc_private_schema_export.py \
  /absolute/private-input/reviewed-source.dump /absolute/private-output
```

The tool verifies the pinned SHA-256 against a private copy, extracts schema
and Alembic version SQL separately without a database connection, and
writes a digest manifest with all approval flags false. It prints only a
status marker. The new arc-schema-review-* directory contains potentially
sensitive and executable SQL; keep it private. The tool does not guarantee
secure erasure of temporary copies, content classification or SQL safety.
Never run or publish the SQL until independently reviewed. A synthetic
unit-test job mocks pg_restore; it is not actual archive qualification.

## Replacement acceptance criteria

1. In an authorized offline environment, derive a candidate schema-only
   export and independently inspect every definition, including functions,
   extensions, views, triggers, comments and grants. Never classify this
   as sanitized solely because table rows were excluded.
2. Retain only the reviewed baseline revision and explicit synthetic
   reference data; reconcile all required reference migrations. The RC
   reference seed file is `hesabixAPI/scripts/arc_staging_reference_seed.sql`.
   It contains synthetic global currency and account fixtures; it is not
   a complete schema or a replacement for the full historical dump.
3. Verify the candidate in a disposable database: empty business/user
   data, required schema, exact migration head, restricted reader privileges,
   distribution regressions and backup/restore into a separate database.
   Record exact source, artifact SHA-256 and redacted verification.
4. Qualify Docker PaaS, Compose and installer paths separately before
   changing defaults. Do not publish an initialization image containing
   an unreviewed archive.
5. After independent approval of the replacement, update the operator and
   CI pins together, enforce archive exclusion from build contexts and
   plan removal of the tracked archive. Historical Git objects and remote
   caches require a separate, explicitly authorized remediation plan.

No existing archive is removed and no live database changes are performed
by this policy. Its purpose is to reduce new exposure while an authorized
operator decides the containment and migration plan.
