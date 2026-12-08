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
gates. The postgres:17 test image and application dependency ranges are
not fully pinned; record exact versions before treating results as release
qualification. Sparse checkout excludes the archive from the working tree,
not necessarily all historical Git object transfers.
