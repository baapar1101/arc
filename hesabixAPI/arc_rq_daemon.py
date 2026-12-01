"""Opt-in managed RQ daemon. Never started by the HTTP container."""
import logging
import os

from app.core.settings import get_settings

EXPECTED_REVISION = "20261201_000001_ai_skills_repair"


def validate_daemon_configuration(settings, env):
    if env.get("ARC_RQ_DAEMON_ENABLED") != "1":
        raise ValueError("Managed RQ daemon is not enabled")
    if settings.arc_database_url is None:
        raise ValueError("Managed database is required")
    from app.core.managed_database import managed_postgres_url
    from app.core.managed_redis import managed_redis_endpoints
    url = managed_postgres_url(settings.arc_database_url.get_secret_value(),
                               root_cert=settings.arc_db_ssl_root_cert)
    expected_host = env.get("ARC_WORKER_EXPECTED_DB_HOST")
    expected_name = env.get("ARC_WORKER_EXPECTED_DB_NAME")
    if not expected_host or not expected_name or url.host != expected_host or url.database != expected_name:
        raise ValueError("Managed database does not match approved worker target")
    managed_redis_endpoints(settings)
    if env.get("HESABIX_BACKGROUND_JOBS_ENABLED", "").lower() != "false":
        raise ValueError("Embedded background loops must be disabled")
    if not settings.arc_private_blob_required:
        raise ValueError("Private persistent storage is required")
    return url


def verify_database(url):
    import sqlalchemy as sa
    from sqlalchemy.pool import NullPool
    engine = sa.create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as conn:
            conn.execute(sa.text("SET TRANSACTION READ ONLY"))
            if conn.scalar(sa.text("SELECT current_database()")) != url.database:
                raise ValueError("Database identity mismatch")
            if conn.execute(sa.text("SELECT version_num FROM public.alembic_version")).scalars().all() != [EXPECTED_REVISION]:
                raise ValueError("Database revision mismatch")
            if conn.scalar(sa.text("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()")) is not True:
                raise ValueError("Database TLS not verified")
    finally:
        engine.dispose()


def main():
    try:
        settings = get_settings()
        url = validate_daemon_configuration(settings, os.environ)
        from app.core.production_security import validate_production_security
        if settings.environment.lower() not in {"production", "prod"}:
            raise ValueError("Production security configuration is required")
        validate_production_security(settings)
        verify_database(url)
        from app.core.queue import (
            get_redis_connection, QUEUE_HIGH_PRIORITY, QUEUE_DEFAULT,
            QUEUE_EMAIL, QUEUE_REPORTS, QUEUE_EXPORTS, QUEUE_LOW_PRIORITY, QUEUE_TAX,
        )
        from rq import Worker
        connection = get_redis_connection()
        if connection is None:
            raise ValueError("Managed queue unavailable")
        try:
            # RQ owns SIGTERM handling. Only a trusted, dedicated job store may be attached.
            worker = Worker([QUEUE_HIGH_PRIORITY, QUEUE_DEFAULT, QUEUE_EMAIL,
                             QUEUE_REPORTS, QUEUE_EXPORTS, QUEUE_TAX, QUEUE_LOW_PRIORITY],
                            connection=connection)
            worker.work()
        finally:
            connection.close()
        return 0
    except Exception:
        logging.getLogger(__name__).error("Managed RQ daemon blocked or stopped; check configuration and service readiness.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
