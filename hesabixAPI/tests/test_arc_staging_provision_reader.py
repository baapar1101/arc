import pytest
import arc_staging_provision_reader as gate


def fixture():
    return {"ARC_STAGING_PROVISION_READER": "1", "HESABIX_ENV_FILE": "/dev/null",
            "ARC_MIGRATION_DATABASE_URL": "postgresql://owner:synthetic-owner@db.example.invalid/staging",
            "ARC_STAGING_READER_DATABASE_URL": "postgresql://arc_connector_reader:" + "x"*40 + "@db.example.invalid/staging",
            "ARC_STAGING_EXPECTED_DB_HOST": "db.example.invalid",
            "ARC_STAGING_EXPECTED_DB_NAME": "staging", "ARC_STAGING_EXPECTED_DB_PORT": "5432"}


@pytest.mark.parametrize("patch", [
    {"ARC_STAGING_PROVISION_READER": "0"}, {"HESABIX_ENV_FILE": ".env"},
    {"VERCEL_ENV": "preview"}, {"ARC_DATABASE_URL": "runtime"},
    {"ARC_STAGING_EXPECTED_DB_HOST": "other.invalid"},
    {"ARC_STAGING_EXPECTED_DB_NAME": "other"},
    {"ARC_STAGING_READER_DATABASE_URL": "postgresql://owner:" + "x"*40 + "@db.example.invalid/staging"},
    {"ARC_STAGING_READER_DATABASE_URL": "postgresql://arc_connector_reader:short@db.example.invalid/staging"},
    {"ARC_STAGING_READER_DATABASE_URL": "postgresql://arc_connector_reader:" + "x"*40 + "@other.invalid/staging"},
])
def test_invalid_provisioning_never_connects(monkeypatch, patch):
    monkeypatch.setattr(gate, "connect_listener", lambda *_: pytest.fail("Connected"))
    with pytest.raises(ValueError):
        gate.provision(fixture() | patch)
