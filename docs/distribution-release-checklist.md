# Distribution reconciliation release checklist

Scope: integration/reconcile-master-20261125, PR #8. The candidate changes inventory identity reconciliation, immutable route publication, shared transaction locks, and WooCommerce money precision.

## Gate before merging

- Check the exact candidate SHA and compare against the current master. Resolve any drift with normal commits, not force pushes.
- Require successful backend regressions, live PostgreSQL/SQL Server lock, publication and migration tests, WooCommerce money precision, Flutter widget and web preflight checks.
- Confirm the iOS build result separately. Linux tests cannot validate an Xcode/CocoaPods build.
- Confirm the intended deployment order and a recoverable database backup before merging. The existing master build automatically publishes web-dist and triggers a production Vercel deployment; do not treat a merge as staging-only.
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
