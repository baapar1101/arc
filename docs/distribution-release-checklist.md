# Distribution reconciliation release checklist

Scope: integration/reconcile-master-20261125, PR #8. The candidate changes inventory identity reconciliation, immutable route publication, shared transaction locks, and WooCommerce money precision.

## Gate before merging

- Check the exact candidate SHA and compare against the current master. Resolve any drift with normal commits, not force pushes.
- Require successful backend regressions, live PostgreSQL/SQL Server lock, publication and migration tests, WooCommerce money precision, Flutter widget and web preflight checks.
- Confirm the iOS build result separately. Linux tests cannot validate an Xcode/CocoaPods build.
- Confirm the intended deployment order and a recoverable database backup before merging. The current master workflow still automatically publishes web-dist and triggers the legacy Vercel deployment until this candidate is merged. The replacement workflow requires explicit manual dispatch from master and approval of arc-production; configure environment restrictions and credentials before release. A merge still publishes web-dist.
- Rehearse the full Alembic upgrade against a sanitized production-like clone; the CI tests for four distribution revisions use a minimal historical schema.
- Keep unrelated upstream PRs and branches intact.

## Deployment order

1. Record the current source SHA, database revision, backend version, web-dist build ID and Vercel production deployment ID.
2. Verify backup and restoration on a non-production database. Confirm the single expected migration head (20261201_000001_ai_skills_repair at the time of writing).
3. Coordinate the backend deployment and additive migrations before serving frontend code that calls new endpoints. Confirm the actual target database and migration revision with the operator.
4. Test health, plugin permissions, tenant isolation, legacy snapshot recovery and lot review in staging with synthetic records. Verify no warehouse movement is created by an identity-only correction.
5. Merge only when the gates are met and the rollout is coordinated. Check the resulting build and Vercel production version against the intended source revision.
6. Verify the production API and frontend are compatible; perform read-only smoke checks before enabling actual operational use.

## Recovery

- Preserve approval and remediation audit history. Do not delete audit rows to force a downgrade.
- The four migrations intentionally reject destructive downgrade after data is written. Prefer a compatible forward fix; restoration requires an operator-reviewed recovery plan.
- Do not reconstruct historical locked snapshots from mutable routes or automatically link ambiguous legacy lots.
- A web-only rollback is not a database rollback. Record and verify the frontend/backend compatibility before reverting either component.

The web preflight artifact is for build validation only. It uses example.invalid as its API endpoint and must never be promoted to production.

## Historical schema rehearsal in CI

The `Distribution PostgreSQL schema rehearsal` workflow restores only the schema and the Alembic revision table from the repository's existing bootstrap dump into an isolated PostgreSQL 17 service. It executes the actual startup migration script and checks the final revision and distribution schema. It does not restore customer, accounting or inventory data, upload the seed, or access the production database.

This is a historical-schema rehearsal, not a production backup/restore verification. A separately approved, sanitized production-like database with representative data is still needed before a coordinated production migration.

The rehearsal also seeds synthetic IRR currency and a small global chart of accounts (codes 101, 104, 107, 108, 202, 205, 20501, 602, 704 and 708), required by the historical year-end, received-loan, marketplace and both fixed-asset phases. IRR is inserted before the currency precision migration, which applies zero decimal places. These are CI fixtures, not a production repair or a replacement chart of accounts. The original migration prerequisites and failure behavior are preserved.

## Official AI skills repair and restore rehearsal

The historical accounting prompt migration now uses Alembic's existing connection with a savepoint instead of an independent database session. A forward-only repair revision `20261201_000001_ai_skills_repair` also detects missing official skills or incomplete compatibility reports on already upgraded databases. It skips a complete catalog, rejects duplicate official slugs and uses the existing canonical official seed for incomplete catalogs, preserving package IDs, pricing, visibility and user-created skills. Downgrade does not remove skill data.

CI backs up and restores only the synthetic migrated database, compares table counts, columns, indexes and reference rows, then simulates an incomplete skill catalog on the disposable restored database and upgrades from the prior revision. This does not authorize production data changes or substitute for an operator-verified production backup.

## Vercel account migration (2026-12-01)

The new production frontend project is `arc-crm` in the baapar1101 account (team `team_OFpaSntE2Rg4LnPFmGom2g8l`, project `prj_DfA2Ti0kG9dLUbYAMyOJW3ELXsq8`). Production URL: https://arc-crm-three.vercel.app. The initial READY deployment `dpl_7XGmv3tChnmUijFwo4CJGKDdq7qD` serves web-dist commit `1c4203e5fce7a1ad76596a5fa9636d0f493a11e2`, corresponding to source `d47308dbaed0579384de5cba6b7322cf6fa91787`. The backend remains https://tamastore.ir; the new project does not host the API or database.

The replacement deployment workflow is manual, restricted to master, and requires explicit backend/backup/staging confirmation. It checks the immutable distribution SHA, source ancestry, build marker and production API configuration before deploying to the exact new project through Vercel's Git deployment API. It verifies READY, commit metadata and the served version. This is a gated direct production deployment, not a staged promotion; an alias check failure can occur after the alias changes. Record the previous READY deployment before dispatch and retain a compatible rollback plan.

Before enabling the workflow, create the GitHub environment `arc-production`, restrict it to master, configure required reviewer approval (where supported by the plan), and configure the new-account deployment credential as environment secret `ARC_VERCEL_TOKEN`. Do not reuse the old account token. For a protected production alias, configure `ARC_VERCEL_AUTOMATION_BYPASS_SECRET` directly in that environment; do not disable Vercel protection or expose the secret. No environment secrets or GitHub protection settings are configured by the repository changes alone. The workflow has not been dispatched from master yet. Use Vercel's successful manual Git deployment until the new workflow is configured and reviewed.

### Live backend gate and automatic-build guard

Production dispatch now additionally requires `expected_backend_version`, the version reported by the operator-verified backend. Before accessing Vercel credentials, the preflight requests `https://tamastore.ir/api/v1/health`, requires a successful response with database status ok, Redis ok or disabled, overall status ok and the exact expected version. Unreachable endpoints, degraded status or version mismatches block deployment. A passing health check is not proof of the Alembic revision, actual backup recoverability, or tenant-specific feature compatibility; the separate operator confirmation remains mandatory.

Vercel automatic Git deployments are disabled in the source `vercel.json` and in future generated web-dist distributions. The project also has an ignored-build command for non-web-dist branches. On 2026-12-01, Vercel confirmed cancellation of integration deployment `dpl_BSsC89nUPmNpdM5vb4F7R453fhst` by that command, while the original production alias remained assigned to the stable READY deployment. No automatic production rollout was performed. The release workflow's no-secret CI exercises the health validator with synthetic healthy, degraded and mismatched responses, not the live backend.

### Backend backup archive safety

For Docker installations managed by `scripts/hesabix-backend`, the updated `backup` command writes into a private temporary file, checks that the archive is nonempty and readable with pg_restore, then publishes it atomically without overwriting an existing backup. It reports the SHA-256 checksum. The disposable PostgreSQL CI workflow checks partial dump, empty archive, corrupt archive, archive read failure, file permissions, filename collision and actual restore of a synthetic row. The read check on the operator's real backup does not replace restoration into an isolated database. Do not transfer production dumps or secrets to GitHub or this conversation. Confirm the actual installation and database target before running the command; the Docker-specific command is not a general instruction to modify an unverified host.
