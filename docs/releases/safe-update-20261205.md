# Hesabix upstream update and Sepidar repair — 2026-12-05

Integrates upstream `0e3a86648460c6b9aaa11acda6f4c555a4fece1d` into fork master `d47308dbaed0579384de5cba6b7322cf6fa91787`, retaining the fork's platform administration, Payamresan configuration, source-managed edit guards, project membership controls, wallet locks and payroll approval policies.

## Sepidar repair

The source reader completed all 379 tables, but native conversion stopped at `ACC.Voucher/5351`. Reconciliation incorrectly classified deleted receipt/payment headers as master-data deletions. Receipt/payment headers are now supported only through the owner-reviewed reconciliation flow. Surviving payment methods, settlements, native aliases and other plugin dependencies still block unsafe archival.

Archived source payments are included when rebuilding managed invoice links. Before-images also retain linked surviving documents. Existing source identities, native document IDs and audit history are preserved; no replacement or reversal journal is fabricated.

Approval previews now serialize persisted transaction rows and canonical exact NUMERIC values. Reloading ORM objects must not invalidate an unchanged monetary preview. The regression was reproduced with equal `100` / `100.00` amounts and is covered by the final PostgreSQL suite.

The rehearsed archival scope comprises four destination documents (`90676`, `92625`, `92650`, `92695`), one warehouse document (`93956`) and seven retired source mappings. Source data can legitimately grow during deployment: the maintenance script requires the identical archival identities, replacements and before-image hash, validates all current dependencies, and submits the fresh preview hash under the source-import lock. The application's stale-preview protection remains intact.

## Validation

- **489 backend tests passed:** 145 financial/Sepidar/payroll cases; 339 cases across 33 changed or safety-related test files; five real PostgreSQL marketplace revenue cases including rollback, replay and concurrent transfers.
- **359 Flutter tests passed, one skipped.** Flutter analysis had no errors; the production web release build succeeded. Localization was regenerated with the tested Flutter runtime. Widget fixtures bind the same locale as the application bootstrap.
- The backup was restored to isolated PostgreSQL copies. Migration and repeat migration preserved financial counters, wallets, reviewed account configuration and approval settings.
- A complete source sync on the refreshed copy succeeded. Repetition made no duplicate native changes. A read-only comparison matched all 5,360 active source vouchers and 16,329 source ledger rows, including amounts, dates and links.
- Candidate API health, anonymous-access rejection and imports under `www-data` succeeded. Production Python dependency versions were preserved.

These are selected release and regression suites, not a claim that the entire repository test collection was executed. The previous update's broad diagnostic failures are not silently reported as passing.

## Production boundaries

SQL Server remains read-only. Existing Sepidar-issued vouchers are mirrored through stable identities; no independently generated addon financial document is approved or issued. `contracting` and `fixed_assets` remain disabled. Owner/manager approval requirements and wallet balances are verified separately from the expected source-native reconciliation changes.

Deployment requires a fresh database/frontend backup, exact source verification, rehearsal gates, service health checks and retained old code. The existing frontend directory is preserved; hashed assets are published before the index. A failure before reconciliation commits permits code rollback. After audited source reconciliation commits, healthy code and financial history are retained for focused verification retries rather than restoring an old database over live data.

Private backup manifests, deployment state, the audited production reconciliation and final source comparisons establish the actual production outcome. They contain no authorization to price unpriced warehouse rows or post addon journals.
