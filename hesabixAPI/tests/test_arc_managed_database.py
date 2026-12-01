"""Managed PostgreSQL settings, TLS and backward compatibility."""
import pytest
from sqlalchemy.engine import make_url

from app.core.managed_database import managed_postgres_url
from app.core.settings import Settings


def test_legacy_url_unchanged():
    settings = Settings(_env_file=None, db_user="legacy", db_password="local% pass",
                        db_host="localhost", db_port=5432, db_name="legacy")
    assert settings.postgresql_dsn == "postgresql+psycopg2://legacy:local%25+pass@localhost:5432/legacy"
    assert settings.migration_postgresql_dsn == settings.postgresql_dsn


def test_runtime_and_migration_urls_are_distinct_and_verified():
    settings = Settings(_env_file=None,
        arc_database_url="postgresql://runtime:secret%40word@db.example.invalid/runtime?sslmode=require",
        arc_migration_database_url="postgresql://migration:another%25word@db.example.invalid/migration?channel_binding=require",
    )
    runtime = make_url(settings.postgresql_dsn)
    migration = make_url(settings.migration_postgresql_dsn)
    assert runtime.username == "runtime" and runtime.password == "secret@word"
    assert migration.username == "migration" and migration.password == "another%word"
    for url in (runtime, migration):
        assert url.drivername == "postgresql+psycopg2"
        assert url.query["sslmode"] == "verify-full"
        assert url.query["sslrootcert"] == "/etc/ssl/certs/ca-certificates.crt"
    assert migration.query["channel_binding"] == "require"
    assert "secret@word" not in repr(settings)


def test_missing_migration_dsn_fails_closed():
    settings = Settings(_env_file=None, arc_database_url="postgresql://u:p@db.example.invalid/db")
    with pytest.raises(ValueError, match="ARC_MIGRATION_DATABASE_URL"):
        _ = settings.migration_postgresql_dsn


@pytest.mark.parametrize("url", [
    "sqlite:///db",
    "postgresql://u:DO_NOT_LOG@db.example.invalid/db?sslmode=disable",
    "postgresql://u:DO_NOT_LOG@db.example.invalid/db?sslmode=prefer",
    "postgresql://u:DO_NOT_LOG@db-pooler.example.invalid/db",
    "postgresql://u:DO_NOT_LOG@db.example.invalid/db?host=other.invalid",
    "postgresql://u:DO_NOT_LOG@db.example.invalid/db?sslrootcert=/tmp/untrusted",
    "postgresql://u:DO_NOT_LOG@db.example.invalid/db?sslmode=require&sslmode=disable",
    "postgresql://u@db.example.invalid/db",
    "not a URL DO_NOT_LOG",
])
def test_invalid_dsn_is_rejected_without_echoing_secret(url):
    with pytest.raises(ValueError) as exc:
        managed_postgres_url(url, root_cert="/trusted/ca.crt")
    assert "DO_NOT_LOG" not in str(exc.value)
