# Clean schema research rehearsal (not a deployment path)

The historical Alembic root only backfills pre-existing document tables.
The second revision adds columns to users, which the root does not create.
Consequently an empty database cannot be initialized by simply upgrading
from base. This experiment evaluates current SQLAlchemy models on a new
disposable PostgreSQL 17 container with a loopback-only port and fixed
synthetic credentials. It does not use the historical dump, any Neon
database, live credential, business records, Alembic upgrade or stamp.

The script checks the explicit CI environment, fixed local target, fixture
marker, database ownership/role and empty catalog before model imports and
again before DDL. It imports the model registry used by Alembic, verifies
the migration graph head (without applying any revision), creates model
tables, inspects table/column inventory, confirms empty rows and absence
of the Alembic version table, counts indexes/constraints, and checks the
model/reflected metadata roundtrip (types included; server defaults not
compared). A difference fails the research gate and reports categories.
Errors are redacted to phase/type and optional SQLSTATE/catalog identifiers.
The container is disposable and removed by the CI trap.

This is only an ORM self-consistency experiment. It is not evidence of
equivalence to a migrated historical schema. In particular, migration-only
objects, SQL functions, triggers, views, extensions, reference data, server
defaults, permissions, application behavior, and future upgrade semantics
require separate review. Never stamp the current head or substitute this
script for an approved bootstrap. No live operation is authorized. A
passing research job does not satisfy the protected PostgreSQL operator
gates. The PostgreSQL test image is pinned to the digest observed in run 1; application dependency ranges remain unlocked. Record exact versions before release qualification. Sparse checkout excludes the archive from the working tree,
not necessarily all historical Git object transfers.

## Foreign-key diagnostic

Run 1 (48018291378) registered 439 tables and reached the disposable database, but failed with NoReferencedTableError during create_all. Before DDL the research tool now attempts to resolve every declared foreign key and reports source table, source column and target identifier for every missing table or column. It refuses DDL if any reference is unresolved. It does not create placeholder tables, remove foreign keys, or alter model imports to hide failures. Three synthetic tests cover resolved references, missing tables, and missing columns without connecting to a database.

## Clean schema and index roundtrip

Run 3 (48018881872), after registration of InvoiceItemLine, resolved all 1158 foreign keys and created 440 empty tables, 1841 indexes and 1852 constraints. No table or column inventory mismatch was reported. The Alembic roundtrip still failed on one add_index and one remove_index. The diagnostic now records the affected index/table names, column identifiers, uniqueness and expression count. It never emits SQL expressions or changes an index to silence a difference. The research gate remains failed until the differences are understood and corrected.

## Descending score index

Run 4 (48019190998) identified both index differences as the same nonunique
single-column index, ping_pong_scores.idx_ping_pong_score. The ORM used
postgresql_ops={'score': 'DESC'}, although postgresql_ops is for operator
classes. Replace it with an explicit descending SQLAlchemy expression
on the mapped score column, retaining its name and intended order. Before
the unchanged Alembic comparison, independently verify the PostgreSQL
catalog shows a valid, ready, nonunique, nonpartial single-key B-tree
index on score with the descending option set. No migration or existing
database index is modified. CI must confirm both the catalog check and
zero metadata differences; this remains a research-only change.

## Synthetic reference subset

Run 5 (48019548028) confirmed zero ORM metadata differences and a valid
descending score index. The next experiment applies the exact existing
synthetic pre-migration reference seed (Git blob 6512521b5a11a6546de125f4e37df3dceb085f7c)
inside the verified disposable fixture only. It reproduces the explicit
IRR decimal precision adjustment from revision 20260425_000001, not the
whole migration. The transaction-boundary wrapper refuses a changed seed.
Two committed sequential runs must leave identical row identities and
values: one synthetic IRR currency with zero decimal places and rounding
enabled, ten global accounts with the expected codes and parent link,
and no data in any other model table. No revision is stamped.
This is a subset/idempotency test, not complete reference-data coverage,
concurrency safety, business readiness, or migration equivalence.

## ORM transactional smoke

Run 6 (48019963913) verified the synthetic reference subset and two-run
idempotency. The next rehearsal configures every registered SQLAlchemy
mapper and exercises selected user, business, permission, currency and
account ORM paths on the same isolated fixture. It verifies a duplicate
email rejection (SQLSTATE 23505), JSON and enum roundtrip, relationship
loading, and the real PingPongRepository insert/commit/query/statistics
paths. Repository commits use SQLAlchemy create_savepoint join mode inside
an externally controlled transaction; an outer rollback removes all
synthetic business/user/score rows. A fresh connection verifies that only
the original reference subset remains, with identical values/identities
and no migration stamp. PostgreSQL sequences may advance on rolled-back
inserts; the disposable fixture is removed, not reused. This is a narrow
ORM smoke, not HTTP API, auth, tenancy isolation, full accounting, or
production readiness qualification. No application server is started.

## Selected authenticated API router rehearsal

Run 7 (48020440641) confirmed 440 configured mappers, relationship and
repository operations, and rollback of all synthetic non-reference rows.
The next gate mounts the real currencies and ping-pong routers in a
minimal in-process FastAPI TestClient with only the database dependency
overridden to join a guarded disposable fixture transaction. The actual
API key hash lookup and authentication dependency, request validation,
repository, and response serialization are used. Redis must be disabled.
Four randomly generated synthetic keys are inserted for active, revoked,
expired and inactive cases, plus one unknown key used only for rejection;
no live keys or passwords are used. Test currency read, missing/unknown/
revoked/expired/inactive authentication failures, no-score 404, invalid
payload 422, two writes, best score, stats and leaderboard. Verify exactly
two score rows, then roll back and compare committed reference rows from
a fresh connection. No public listener, full application startup, real
Redis, deployment middleware, tenant authorization or full CRM API
qualification is implied. No migration stamp.

## Two-tenant CRM and accounting rehearsal

Run 8 (48020946127) verified all 13 selected authenticated API scenarios.
This additional final experiment uses actual application sessions, including
the independent connections opened by the business-access decorators.
Two synthetic tenants with separate owners and a read-only member of A are
committed to the marked disposable fixture after the previous rollback
tests. Selected real account list and CRM lead list/summary routes must
return only the requested authorized tenant's private records plus global
accounts where appropriate. Forged cross-tenant headers/paths and member
writes must be rejected. An owner creates one CRM process and stage;
another tenant's stage lookup must return 404. Verify committed process
and lead counts and absence of migration stamp. This experiment does NOT
roll back the committed fixture data: the existing CI container removal
trap disposes the whole synthetic database. Never reuse it. No real
tenants, external API, live credentials, deployment middleware, full
accounting posting or general authorization proof. Router imports that
change the qualified metadata inventory fail closed before fixture writes.

Run 9 (48021435140) preserved the previous schema/ORM/authentication
passes but stopped before tenant fixture writes. Importing the selected
CRM and account routers registered seven additional tables from four
existing model modules: credit, document_numbering, quick_sales_settings,
system_setting. Register those existing classes centrally and require
their core columns. Import the selected routers before any DDL and
fail if their import changes the canonical table inventory; retain the
late tenant gate as a second check. Do not silently allow late tables.
The next run must requalify the expanded schema, relationships and all
previous and new API checks. This is not a full application model
inventory proof. Alembic emitted a table-cycle warning in run 9; its
zero-diff result is not exhaustive foreign-key or historical equivalence
evidence. Server defaults remain outside the comparison.

## Independent foreign-key catalog contract

Run 10 (48021798689) confirmed 447 tables/mappers, 1171 declared FK
column references, 1866 indexes, 1878 constraints, zero reported Alembic
differences, seven unit tests and all 27 selected HTTP scenarios.
Alembic still warned about cyclic dependencies. Therefore the research
gate now compares a multiset of every ORM foreign-key constraint
against pg_constraint/pg_attribute, independent of table sorting.
It preserves source/target schema, table, ordered composite columns,
update/delete actions, match type, deferrability, initial deferral and
validation state. Missing, extra, duplicate or changed definitions fail
closed; generated constraint names are intentionally not compared.
Three synthetic tests cover composite definitions, multiplicity and
semantic changes. The catalog check does not establish equivalence with
historical migrations, compare every non-FK constraint, or prove
runtime behavior for all cyclic relationships. No live access or stamp.

## Server-default qualification

Run 11 (48022179410) passed ten unit tests and all 27 selected HTTP
scenarios. The independent catalog comparison found exactly 1171 FK
constraints and 1171 FK column references, with no missing, extra or
unvalidated constraints. Alembic's cycle warning remains visible.
The next gate independently checks that each explicit modeled
server default, identity or generated column has the corresponding
kind in pg_attribute/pg_attrdef, then enables Alembic's PostgreSQL
server-default comparison on the same disposable fixture. All earlier
type, index and FK checks remain active. Default differences are
reported by schema/table/column only; no expressions or values are
printed. PostgreSQL's Alembic comparator may evaluate expressions
when comparing defaults, so this must never be run against a live
database. This is ORM roundtrip coverage, not proof of equivalence to
historical defaults, exhaustive expression semantics, or sequence
state. Implicit serial defaults are not counted as explicit modeled
defaults. The existing CI fixture is destroyed after each run.

## Migration-only object review inventory

Run 12 (48022644690) verified 241 explicit modeled server defaults with
zero catalog presence or Alembic default differences, 12 unit tests and
all 27 HTTP cases. The source tree contains 246 migration Python files.
A static AST inventory now scans migration sources without importing or
executing them. It reports candidate file names, categories, Alembic call
counts and dynamic call counts, never SQL literal contents. It excludes
downgrade bodies, but can over-report docstrings and unused helpers and
miss dynamic/indirect SQL or unusual syntax. It is not a SQL parser,
migration graph replay, or reconstruction of final head.
Revision 20260622_000002 explicitly creates pg_trgm and ten performance
indexes. The disposable database now reports presence of the extension
and missing candidate index names, without altering the schema or
claiming that an index name proves identical semantics. Later migrations
may remove or replace these objects; review the effective history.
The year-end account seed and loan facility seed also demonstrate that
the 11-row synthetic reference subset is incomplete. Candidate inventory
is informational within the research test; historical equivalence and
live authorization remain false regardless of its output. No historical
archive or external database is accessed.

## Rollback-only reviewed performance overlay

Run 13 (48023166164) scanned 246 migration files, reporting 167 candidate
files and all ten reviewed performance indexes plus pg_trgm absent.
The next experiment checks the exact reviewed migration Git blob
15757ea1ddb470c609f1bbeccfe372fa83631fa8, reports literal mentions of
those object names elsewhere in the migration source, and reproduces
only the reviewed extension and ten index definitions in a separate
transaction on the same disposable database. Descending indexes use
explicit PostgreSQL DESC syntax. Check index inventory, table, method,
ordered keys, descending flags, validity, uniqueness, expression,
predicate and GIN operator class, and run a trivial pg_trgm similarity
check. Roll back and verify the original index and extension inventory
before continuing the previous ORM and API checks. This is not a
permanent overlay, full migration replay, workload benchmark, or proof
of effective historical head. The JSON-to-integer expression must also
be separately tested with representative data before real use.
The optional vector migration 20260626_000002 is distinct: report
availability, installed state and embedding_vector column presence;
do not install pgvector or claim its JSON fallback is qualified.
No live database, archive, migration stamp or production action.

## Historical expression index data contract

Run 14 (48023654706) successfully installed pg_trgm, validated ten
index definitions, checked similarity and restored the original catalog
after rollback. No other literal mentions of these names were found
in migration sources. The pinned fixture did not provide pgvector.
The next test inserts a synthetic owner, business, currency, fiscal
year and documents within the same rollback-only overlay. It checks
integer and numeric-string person_id lookup, absent and null values,
and search result correctness. Five invalid cases must reproduce the
historical index's SQLSTATE 22P02/22003 rejection in nested savepoints.
It also drops and attempts to recreate the expression index within a
savepoint over a deliberately incompatible existing document: the
expected build failure must roll back both the drop and the bad row.
The outer rollback must remove the extension, indexes and all synthetic
rows. A successful test documents a compatibility risk, not approval to
deploy that index or evidence that historical data is clean. No index
definition is weakened and no application validation is modified.
No query-plan or workload performance claim, live database or stamp.

## Safe integer expression candidate (not a deployment change)

Run 15 (48024088984) confirmed seven accepted document cases, five
rejections (22P02/22003), failed index build over incompatible data,
and full outer rollback. The next experiment uses a nested savepoint
to replace the historical expression index temporarily with a candidate
calling a schema-qualified, strict, immutable, security-invoker PL/pgSQL
function. It uses the native int4 cast and catches only invalid text
and numeric overflow, returning NULL. It is deliberately parallel
unsafe because exception handling uses subtransactions. Test native
cast parity for signs, whitespace, padding, bounds and null, building
the candidate over five incompatible rows, preserving stored JSON,
subsequent insertion/update, and matching valid keys. The old raw-cast
query must still fail on incompatible data, demonstrating that application
query changes and a policy for malformed IDs are required before adopting
the candidate. Nested rollback removes the candidate routine, index
and rows and restores the historical index. No permanent migration,
application query rewrite, performance or parallel execution claim.
The candidate ignores invalid values for numeric lookup; this is a
semantic decision requiring review, not data remediation.

## Application query dependency inventory

Run 16 (48024473455) confirmed all ten native cast parity cases, five
preserved malformed values, successful candidate writes/updates and
rollback. The legacy raw cast query still fails over incompatible JSON.
The next step inventories all Python files under app and adapters using
AST and a bounded lexical window. It identifies raw SQL casts and JSON
access, SQLAlchemy conversion candidates, Python int conversion and JSON
access candidates, and nearby conversion references. Reports only relative
file names, line numbers and fixed categories. Syntax/encoding failures
are explicitly listed and fail the inventory step. Four synthetic tests
cover SQL, ORM and Python patterns, unrelated fields and scan coverage.
This is not a complete call graph: aliases, constructed SQL, imported
helpers, other languages and indirect flows may evade detection, while
comments and unrelated nearby expressions may over-report. A candidate
is not proof of an unsafe query. Review consumers individually before
choosing a production data policy or rewriting queries. CI triggers
also cover app/adapters source changes. No application code or historical
migration is changed, no live access or deployment is authorized.

## Alias-aware application dependency review

Run 17 (48024877703) parsed 1358/1358 backend Python files, found
22 candidate files and 66 category/line hits, and passed 19 unit tests
and 27 HTTP cases. Zero direct ORM conversion hits was a detector
limitation, not evidence of safe application queries. Manual review
of the emitted candidates confirmed direct SQLAlchemy integer casts
through JSONB aliases at adapters/api/v1/invoices.py:2800 and :2954
(invoice search/filter), app/services/document_list_sort.py:48
(counterparty ordering), and app/services/warehouse_service.py
(counterparty lookup). The revised scanner propagates scope-local
simple assignment aliases to a fixed point and emits explicit
alias conversion categories. Three tests cover real JSONB alias
patterns, indirect Python conversion, and function scope isolation.
Assignments are conservatively unioned across branches; this is
not sound data-flow analysis and cannot prove absence of other
consumers. No application query changed. A coordinated query/index
migration and explicit malformed-value policy remain required before
adopting the candidate. Historical equivalence remains false.

## Shared guarded SQLAlchemy query expression

Run 18 (48025399004) identified all four confirmed alias ORM conversion
sites, 53 Python conversion candidates in the expanded inventory,
30 candidate files, all 1358 parsed files, 22 unit tests and 27 HTTP
scenarios. The new research-only app/core/document_person_id_expression.py
helper uses a CASE guarded by pg_catalog.pg_input_is_valid(text,
'pg_catalog.int4'), which requires PostgreSQL 16+. It preserves native
int4 conversion for valid inputs and returns NULL for invalid values.
Two compilation tests verify the SQL structure and JSON extraction.
The existing rollback fixture tests 21 scalar inputs and 13 actual
document rows against the separately tested native-cast wrapper,
including nulls, unusual integer syntax, overflow, and equality filters.
The wrapper is a test oracle only; the new expression does not call it.
Actual validator volatility and server major version are reported.
This is a query candidate, not an immutable index expression. No
application caller is wired to it yet. Existing historical index write
rejection is not resolved, and index matching, query plans, PostgreSQL
version compatibility, tenant-aware joins, sorting, application policy
and coordinated rollout still need qualification. No migration or
live database change; historical equivalence remains false.

## Guard the cast operand, not the cast branch

Run 19 (48025874769) passed 24 unit tests and the schema, FK, default
and historical/candidate index checks, but failed in the guarded SQL
expression phase with SQLSTATE 22P02. The validator was present on
PostgreSQL 17 and reported STABLE (s) volatility. The suspected cause
is planning-time constant folding of the integer cast inside a CASE
arm; the previous receipt did not distinguish the exact failing case.
Move the integer cast outside CASE so the cast operand is validated
text or NULL, rather than placing a potentially invalid constant cast
inside the branch. Retain the original native reference and scalar,
document and filter assertions. Add explicit literal-rendered parity
checks for all 21 synthetic values and safe numbered case diagnostics.
No application consumer is changed. A green compilation test alone
does not qualify this correction, and the STABLE validator still does
not qualify as an immutable index expression. Re-run all existing
gates before considering integration.

## Selected application consumer wiring

Run 20 (48026322843) passed the corrected operand-guard expression:
21 parameterized inputs, 21 literal inputs, 13 document cases, 24
unit tests and 27 HTTP cases. This commit replaces the four confirmed
raw casts in invoices.py (search and filter), document_list_sort.py
and warehouse_service.py with the shared guarded expression in the
research branch. The existing business join conditions remain intact.
Pre-DDL router inventory checks also import invoices and the two
services and refuse unexpected model registrations. The existing
candidate savepoint now tests real invoice text-search helpers with
both default and explicit expressions, ORM equality filtering, ascending
and descending counterparty sorting with NULLS LAST, and real warehouse
party search including JSON name fallback and tenant boundaries.
Synthetic rows include a second tenant, valid numeric/string IDs,
malformed and overflowing IDs, missing IDs and foreign references.
No full invoice endpoint, simultaneous search+sort, posting, cache,
or performance regression qualification is implied. The historical
index still rejects invalid writes outside the temporary overlay.
PostgreSQL 16+ is required for these changed queries. Do not merge or
deploy without explicit malformed-data policy, supported-version review,
coordinated index migration and application regression evidence.
No live database or migration stamp.

## Combined invoice search, sorting and pagination

Run 21 (48026846569) verified all ten selected consumer scenarios,
eight synthetic documents, 24 unit tests and 27 HTTP cases on the
447-table fixture. Source review found that counterparty search and
counterparty ordering each join the same unaliased Person entity.
Their combination risks duplicate FROM names. Use a separate
SQLAlchemy alias for the ordering join, retaining both tenant predicates
and the existing name precedence, NULLS LAST and descending document-ID
tie breaker. Six additional scenarios exercise the real search and
ordering helpers together: ascending and descending party search,
default search retaining malformed/foreign IDs, count and paginated
results, foreign-tenant rejection and a combined person filter.
The extra join is a correctness-first choice, not a query-plan
optimization. The tests use synthetic rows in the existing rollback
fixture, not the complete HTTP invoice endpoint or export rendering.
The historical expression index still requires a coordinated rollout.
No database migration, live writes, production deployment or stamp.

## Synthetic query plan comparison

Run 22 (48027259254) passed six combined search/sort/filter/pagination
scenarios, ten earlier consumer scenarios, 24 unit tests and 27 HTTP
cases. Distribution run 48027259466 passed both jobs.
The next experiment creates 6000 synthetic document rows in the
existing rollback-only candidate savepoint, 3000 per tenant, with
selective valid IDs and malformed values. ANALYZE the disposable
tables and compare the actual guarded SQLAlchemy equality query with
the previously qualified function-index expression. Verify exact
matching row IDs and 30 results for both, then verify the actual
combined search/order helper's first 25 rows are unique and scoped
to the expected tenant/person. Capture EXPLAIN ANALYZE BUFFERS JSON
summaries (node types, index names, rows, costs, shared blocks,
planning/execution times), never SQL expressions or document values.
No forced plan or timing threshold: this is a small synthetic
diagnostic with warm caches and no production statistics, not a
benchmark or proof of performance. The existing savepoint/outer
rollback removes all synthetic rows and objects. No migration,
live credentials, database change or stamp is authorized.

## Tenant composite index strategy

Run 23 (48027774294) passed the 6000-row workload, exact 30-row
filter parity and 25-row page. Guarded CASE used ix_documents_business_id
(1.836 ms, cost 209.35, 54 shared hits), the single-column function index
used ix_documents_person_id_safe_candidate (0.020 ms, cost 11.13,
33 shared hits), and combined search/sort took 10.584 ms with two
hash joins. These are single warm-fixture measurements, not production
benchmarks. Distribution run 48027774279 passed both jobs.
The new nested savepoint changes all 3000 other-tenant workload rows
to contain the same person ID as the selected tenant's 30 matches,
without changing the selected tenant's data. Compare the original
partial function index to a full B-tree (business_id, safe int4
expression) after replacing the original candidate index temporarily.
Validate the composite catalog, exact scoped results, plans and
relation size, including a query without the partial predicate.
Report actual index usage without forcing the planner. Restore the
original index and the other tenant's data by nested rollback.
This compares both key structure and partial/full coverage, not an
isolated causal measurement of key order. No data policy, production
index selection, routine migration or application wiring is approved.
The existing STABLE guarded query is still independent of the
research-only function. No live writes or historical equivalence.

## Atomic index transition and downgrade design

Run 24 (48028277837) verified the tenant-skew composite strategy:
30 identical scoped results despite 3000 other-tenant matching IDs;
single partial index 0.369 ms / 90112 bytes / 86 shared hits, full
composite 0.028 ms / 81920 bytes / 33 shared hits, with the composite
also used without the partial predicate. Estimated costs were 88.22
and 328.72 respectively; single warm measurements and the updated
versus freshly built index sizes are not controlled benchmarks.
Distribution 48028277820 passed both jobs. Prefer the full composite
as the next research candidate, not as an approved production index.
The new rollback-only rehearsal starts with the historical index.
It acquires a write-blocking table lock, creates a separately named
versioned candidate routine and index, verifies routine semantics
flags, revocation of PUBLIC EXECUTE, and valid index before dropping
the old index. Demonstrate that old-index coexistence still rejects
malformed values; after cutover all five synthetic invalid cases
can be stored and valid lookups are unchanged. Downgrade checks for
incompatible IDs under a write-blocking lock and refuses without
changing schema or data. Only the five newly inserted fixture rows
are removed to test a compatible downgrade, then the entire experiment
rolls back. No live cleanup or automatic downgrade. This is blocking
transactional DDL, not concurrent index creation or a lock-duration
test. Runtime application-role EXECUTE grants and cross-role writes
are not qualified; an explicit least-privilege grant must precede
any application cutover. Application callers still use guarded CASE,
not the versioned candidate. No Alembic revision or stamp, no production
approval, no live credentials. Further rollout and complete reference
data/historical schema qualification remain required.

## Separate clean downgrade from delete/rebuild diagnostic

Run 25 (48028855470) verified create-before-drop, function ACL,
historical write rejection, five malformed inserts and the unsafe
downgrade refusal. It failed at index_transition_compatible_restore
with 22P02 after the fixture rows were deleted inside the same
transaction. The precise failing DDL step was not recorded; MVCC
tuple visibility during index creation is a hypothesis, not proven.
Qualify a genuinely clean downgrade before inserting incompatible
rows, in a separate savepoint, and assert the candidate state is
restored afterward. Keep refusal with incompatible rows mandatory.
Reproduce deletion/rebuild in another savepoint, first asserting
zero visible incompatible rows, then recording success or the
specific conversion rejection and DDL step; unexpected errors
still fail. Always roll back this diagnostic and require all five
malformed synthetic rows and candidate objects to remain intact.
This does not establish that a committed cleanup or VACUUM would
make downgrade safe, nor approve either operation. No live cleanup,
routine role change, Alembic revision or deployment. Runtime role
qualification remains deferred until the transition gate passes.

## Restricted runtime-role qualification

Run 26 (48029314520) passed the transition and clean downgrade.
The delete/rebuild diagnostic confirmed zero visible incompatible
rows but SQLSTATE 22P02 at create_legacy_index; savepoint rollback
preserved all candidate objects and rows. Both Distribution jobs
(48029314585) passed. The next fixture provisions a fixed NOLOGIN
arc_clean_runtime role through the local container administrator,
with no administrative attributes and no membership in the owner.
Only the fixture owner can SET ROLE to it; the owner retains its
existing non-superuser guard. The role test temporarily grants
schema USAGE, document SELECT/INSERT/UPDATE and document sequence
USAGE. Verify explicit function call denial before EXECUTE grant;
record actual insert/index maintenance behavior without EXECUTE
rather than assume the result. After explicit EXECUTE grant, verify
function results, valid and malformed inserts, indexed lookup and
updates under the restricted role. Verify denial of user table read,
document DELETE, schema CREATE and candidate DROP INDEX. Roll back
all grants and writes and assert original identity and permissions.
This is a SET LOCAL ROLE simulation, not a login test or full
application privilege audit. No RLS or tenant isolation is claimed
from these table grants; application tenant predicates remain
necessary. The NOLOGIN role exists only in the disposable container.
No actual application role is selected or modified, no live access,
migration revision, historical equivalence or deployment approval.

## CI-only Alembic Operations draft

Run 27 (48029831963) verified the restricted role: explicit function
calls and document INSERT without EXECUTE were denied (42501);
after grant, reads/writes/updates succeeded, all four prohibited
operations were rejected, and identity/grants/rows rolled back.
Both Distribution jobs (48029832288) passed.
The new arc_person_id_index_migration_draft.py is intentionally outside
migrations/versions. It calls the actual Alembic Operations API in the
same disposable transaction, rechecks the fixture identity, requires
PostgreSQL 16+ and a fixed NOLOGIN role, sets a five-second lock timeout,
checks historical index expression/predicate/catalog, creates the
versioned function, revokes PUBLIC and grants runtime EXECUTE before
creating the composite index, checks readiness then drops the old index.
Downgrade refuses malformed visible values under a write-blocking lock
and must create the historical index before removing candidate objects.
An independent clean upgrade/downgrade and dirty refusal run within
savepoints; final schema/row inventory and absence of alembic_version
must hold. This is not an Alembic revision, graph upgrade or stamp.
No automatic retry after a failed legacy CREATE INDEX, no online
migration or lock-duration benchmark, no actual runtime role mapping.
The previous 42501 test establishes the importance of EXECUTE even
for index maintenance. The active Alembic head and query wiring remain
unchanged. No live access, approval, archive restore or deployment.


## Managed staging readiness audit (2026-12-08)

The direct-runtime login/write gates, mandatory isolated revision mapping,
locked preflight and downgrade privilege revalidation passed in clean-schema
runs 53, 55, 57, 59, 60 and 62. Run 62 (48091789603) verified two downgrade
role-drift refusals; Distribution 301 (48091789311) passed.

Read-only Neon catalog inspection on project arc-staging-postgres showed
both staging and arc-restore-rehearsal-6695d52-20261208 ready on PostgreSQL
17.12. Both arc_staging databases reported zero public ordinary/partitioned
tables, no documents table, no alembic_version, no legacy/candidate person
index and no candidate function. The only listed PostgreSQL login is
arc_staging_owner; its current/session identity matches and it has CREATEDB,
CREATEROLE, REPLICATION and BYPASSRLS, but not SUPERUSER. It is NOT the
restricted runtime role from CI. The restore branch reports vector 0.8.7
available but not installed, along with pgcrypto and uuid-ossp available
but not installed. Availability is not proof of installation permission,
extension behavior or application compatibility. No credentials, user data,
role creation, extension installation, schema changes or stamps were used.

### Release decision: empty target, not historical index cutover

Do not apply the isolated candidate revision to either empty branch.
The historical root assumes existing tables; neither a full upgrade from
base nor stamping a model-created schema at head is an approved bootstrap.
The clean-model rehearsal is evidence of internal consistency, not of
historical equivalence. Keep the active graph unchanged and the
ARC_PERSON_INDEX_ENABLED flag false until the baseline is qualified.

The following gates are required in sequence:
1. Establish a reviewed empty-database baseline definition, including
   effective migration-only objects, complete approved reference data,
   extension requirements and future revision semantics. Do not reuse
   synthetic CI reference names as production seed values.
2. Qualify the baseline in disposable PostgreSQL; compare against an
   independently authenticated historical schema source if available.
   Account for extension and function privileges, catalog definitions,
   constraints, triggers, views, sequences, defaults and indexes.
3. Choose an explicit migration identity, restricted application login
   and grant role for the managed provider. Verify effective privileges and
   provider-specific inherited roles through separately authenticated
   sessions; do not assume the CI role attributes fit Neon.
4. Rehearse extension installation and embedding behavior in a disposable
   target. Select pgvector or a qualified JSON fallback based on actual
   capabilities and application parity, not an absent extension alone.
5. Obtain approval for a specific disposable managed branch and reviewed
   bootstrap artifact; confirm target identity and emptiness immediately
   before writes. Verify full schema, reference data, ACLs, version
   semantics and runtime operations; no stamp by assumption.
6. Only after these gates pass, prepare the staging migration/deployment
   plan, recovery checkpoint, lock budget, backend feature flag and
   end-to-end smoke tests. The historical person-index transition remains
   a separate conditional operation for a database that actually has its
   exact historical baseline.

The audit is a point-in-time observation, not authorization or a deployment
receipt. No Neon or Vercel resources were modified. No official Alembic
revision was added to the active graph.
