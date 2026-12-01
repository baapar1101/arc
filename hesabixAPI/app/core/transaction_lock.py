"""قفل‌های تراکنشی نام‌دار برای سری‌کردن عملیات همزمان حساس."""

from __future__ import annotations

from hashlib import sha256

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.responses import ApiError


def acquire_transaction_lock(db: Session, key: str) -> None:
    """Hold a named exclusive lock until the caller commits or rolls back.

    Preserve existing PostgreSQL lock identities. SQL Server application locks
    are database-scoped and transaction-owned; hash the full UTF-8 key to fit
    the 255-character resource limit without truncating distinct long keys.
    SQLite is supported for isolated tests only, not concurrent coordination.
    """
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        return
    if dialect == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock((hashtext(CAST(:k AS text)))::bigint)"),
            {"k": key[:4000]},
        )
        return
    if dialect == "mssql":
        resource = "hesabix:transaction:" + sha256(key.encode("utf-8")).hexdigest()
        result = db.execute(
            text("""
                SET NOCOUNT ON;
                DECLARE @lock_result int;
                BEGIN TRY
                    EXEC @lock_result = sys.sp_getapplock
                        @Resource = :resource,
                        @LockMode = 'Exclusive',
                        @LockOwner = 'Transaction',
                        @LockTimeout = 10000,
                        @DbPrincipal = 'public';
                END TRY
                BEGIN CATCH
                    SET NOCOUNT OFF;
                    THROW;
                END CATCH;
                SET NOCOUNT OFF;
                SELECT @lock_result;
            """),
            {"resource": resource},
        ).scalar_one()
        if result not in (0, 1):
            raise ApiError(
                "CONFLICT",
                "Unable to obtain transaction lock; retry safely",
                http_status=409,
            )
        return
    raise ApiError(
        "SERVICE_UNAVAILABLE",
        "Transaction lock is unavailable for this database",
        http_status=503,
    )


def acquire_sms_rate_lock(db: Session, key: str) -> None:
    """سازگاری با فراخوان‌های قدیمی محدودکنندهٔ پیامک."""
    acquire_transaction_lock(db, key)
