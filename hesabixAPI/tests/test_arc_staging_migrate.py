import pytest
import arc_staging_migrate as gate


def fixture():
    return {"ARC_STAGING_MIGRATE": "1", "HESABIX_ENV_FILE": "/dev/null",
            "ARC_MIGRATION_DATABASE_URL": "postgresql://owner:synthetic-secret@db.example.invalid/staging",
            "ARC_STAGING_EXPECTED_DB_HOST": "db.example.invalid",
            "ARC_STAGING_EXPECTED_DB_NAME": "staging",
            "ARC_STAGING_EXPECTED_DB_PORT": "5432",
            "ARC_STAGING_EXPECTED_BASE_REVISION": "base"}


@pytest.mark.parametrize("patch", [
    {"ARC_STAGING_MIGRATE": "0"}, {"HESABIX_ENV_FILE": ".env"},
    {"VERCEL_ENV": "preview"}, {"VERCEL_ENV": "production"},
    {"ARC_DATABASE_URL": "runtime"}, {"ARC_STAGING_EXPECTED_DB_HOST": "other.invalid"},
    {"ARC_STAGING_EXPECTED_DB_NAME": "other"}, {"ARC_STAGING_EXPECTED_DB_PORT": "5433"},
    {"ARC_STAGING_EXPECTED_BASE_REVISION": ""},
    {"ARC_STAGING_EXPECTED_BASE_REVISION": gate.EXPECTED_EDGE_REVISION},
])
def test_invalid_configuration_never_connects(monkeypatch, patch):
    monkeypatch.setattr(gate, "connect_listener", lambda *_: pytest.fail("Connected"))
    with pytest.raises(ValueError):
        gate.migrate(fixture() | patch)


def test_child_scope_and_exact_revision(monkeypatch):
    env = fixture()
    url, _ = gate.validate(env)
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "unrelated")
    monkeypatch.setenv("PGOPTIONS", "unsafe")
    def run(argv, **kwargs):
        assert argv[-2:] == ["upgrade", gate.EXPECTED_EDGE_REVISION]
        assert "synthetic-secret" not in str(argv)
        assert kwargs["env"]["ARC_DATABASE_URL"] == env["ARC_MIGRATION_DATABASE_URL"]
        assert kwargs["env"]["ARC_MIGRATION_DATABASE_URL"] == env["ARC_MIGRATION_DATABASE_URL"]
        assert "BLOB_READ_WRITE_TOKEN" not in kwargs["env"]
        assert "PGOPTIONS" not in kwargs["env"]
        assert kwargs["check"] is True
    monkeypatch.setattr(gate.subprocess, "run", run)
    gate.upgrade(url, env["ARC_MIGRATION_DATABASE_URL"])
