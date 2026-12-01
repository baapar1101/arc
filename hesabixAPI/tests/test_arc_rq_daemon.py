"""Fail-closed daemon configuration; no real queue consumption."""
import pytest
from app.core.settings import Settings
from arc_rq_daemon import validate_daemon_configuration


def settings(**changes):
    data = dict(
        arc_database_url="postgresql://arc:synthetic@db.example.invalid/arc_preview",
        arc_cache_redis_url="rediss://default:synthetic@cache.example.invalid",
        arc_queue_redis_url="rediss://default:synthetic@queue.example.invalid",
        arc_private_blob_required=True,
    )
    data.update(changes)
    return Settings(_env_file=None, **data)


def environment(**changes):
    data = dict(
        ARC_RQ_DAEMON_ENABLED="1",
        ARC_WORKER_EXPECTED_DB_HOST="db.example.invalid",
        ARC_WORKER_EXPECTED_DB_NAME="arc_preview",
        HESABIX_BACKGROUND_JOBS_ENABLED="false",
    )
    data.update(changes)
    return data


def test_explicit_managed_target():
    url = validate_daemon_configuration(settings(), environment())
    assert url.database == "arc_preview"
    assert url.query["sslmode"] == "verify-full"


@pytest.mark.parametrize("changes", [
    {"ARC_RQ_DAEMON_ENABLED": "0"},
    {"ARC_WORKER_EXPECTED_DB_HOST": "other.example.invalid"},
    {"ARC_WORKER_EXPECTED_DB_NAME": ""},
    {"ARC_WORKER_EXPECTED_DB_NAME": "other"},
    {"HESABIX_BACKGROUND_JOBS_ENABLED": "true"},
])
def test_blocked_environment(changes):
    with pytest.raises(ValueError):
        validate_daemon_configuration(settings(), environment(**changes))


@pytest.mark.parametrize("changes", [
    {"arc_database_url": None},
    {"arc_cache_redis_url": None},
    {"arc_private_blob_required": False},
    {"arc_queue_redis_url": "rediss://default:synthetic@cache.example.invalid"},
])
def test_blocked_services(changes):
    with pytest.raises(ValueError):
        validate_daemon_configuration(settings(**changes), environment())
