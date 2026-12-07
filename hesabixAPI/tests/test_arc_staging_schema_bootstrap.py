import hashlib
import pytest
import arc_staging_schema_bootstrap as gate


@pytest.fixture
def config(tmp_path):
    archive = tmp_path / "synthetic.dump"
    archive.write_bytes(b"synthetic archive")
    env = {"ARC_STAGING_SCHEMA_BOOTSTRAP": "1", "HESABIX_ENV_FILE": "/dev/null",
           "VERCEL_ENV": "preview",
           "ARC_MIGRATION_DATABASE_URL": "postgresql://owner:synthetic-secret@db.example.invalid/staging",
           "ARC_STAGING_EXPECTED_DB_HOST": "db.example.invalid",
           "ARC_STAGING_EXPECTED_DB_PORT": "5432", "ARC_STAGING_EXPECTED_DB_NAME": "staging",
           "ARC_STAGING_SEED_SHA256": hashlib.sha256(archive.read_bytes()).hexdigest()}
    return env, archive


@pytest.mark.parametrize("patch", [
    {"ARC_STAGING_SCHEMA_BOOTSTRAP": "0"}, {"VERCEL_ENV": "production"},
    {"HESABIX_ENV_FILE": ".env"}, {"ARC_DATABASE_URL": "runtime"},
    {"ARC_STAGING_EXPECTED_DB_HOST": "other.invalid"},
    {"ARC_STAGING_EXPECTED_DB_NAME": "other"},
    {"ARC_STAGING_EXPECTED_DB_PORT": "5433"},
    {"ARC_STAGING_SEED_SHA256": "0"*64},
])
def test_local_guards(config, monkeypatch, patch):
    env, archive = config
    monkeypatch.setattr(gate, "connect_listener", lambda *_: pytest.fail("Connected"))
    with pytest.raises(ValueError):
        gate.bootstrap(env | patch, archive)


def test_restore_never_passes_password_in_argv_or_full_data(config, monkeypatch):
    env, archive = config
    url = gate.validate(env, archive)
    calls = []
    monkeypatch.setenv("PGOPTIONS", "unsafe")
    def run(argv, **kwargs):
        calls.append(argv)
        assert "synthetic-secret" not in str(argv)
        assert kwargs["env"]["PGPASSWORD"] == "synthetic-secret"
        assert kwargs["env"]["PGSSLMODE"] == "verify-full"
        assert "PGOPTIONS" not in kwargs["env"]
        assert kwargs["check"] and kwargs["timeout"]
    monkeypatch.setattr(gate.subprocess, "run", run)
    gate.restore(archive, url)
    assert len(calls) == 3
    assert "--schema-only" in calls[0]
    assert "--data-only" in calls[1] and "--table=alembic_version" in calls[1]
    assert all("--clean" not in x for x in calls)
    assert calls[2][0] == "psql"
