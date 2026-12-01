"""Publication contract on the master-based candidate; no production connections."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from adapters.api.v1.schema_models.distribution import DailyPlanPublishPayload
from adapters.db.models.distribution import (
    DistributionDailyPlanLock, DistributionRoute, DistributionRouteAssignment,
    DistributionBusinessSettings, DistributionRouteStop, DistributionCustomerProfile, DistributionTerritory,
    DistributionFieldVisit,
)
from adapters.db.models.person import Person
from app.core.responses import ApiError
from app.services import distribution_phase3_service as phase3
from app.services import distribution_service as svc

DAY = date(2026, 11, 23)


@pytest.fixture
def db(monkeypatch):
    live = os.getenv("TEST_PUBLICATION_DIALECT")
    if live:
        assert live in ("postgresql", "mssql")
        url = sa.engine.make_url(os.environ[
            "TEST_POSTGRES_URL" if live == "postgresql" else "TEST_MSSQL_URL"
        ])
        assert os.getenv("GITHUB_ACTIONS") == "true", "Live publication requires disposable CI services"
        assert url.host == "127.0.0.1" and url.database == (
            "postgres" if live == "postgresql" else "master"
        ), "Refusing non-CI database"
        engine = sa.create_engine(url, pool_pre_ping=True)
        assert engine.dialect.name == live
    else:
        engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    tables = (DistributionRoute.__table__, DistributionRouteAssignment.__table__, DistributionDailyPlanLock.__table__,
              DistributionBusinessSettings.__table__, DistributionRouteStop.__table__,
              DistributionCustomerProfile.__table__, DistributionTerritory.__table__,
              DistributionFieldVisit.__table__, Person.__table__)
    with engine.begin() as connection:
        assert not set(sa.inspect(connection).get_table_names()).intersection(
            ["businesses", *(table.name for table in tables)]
        ), "Refusing to overwrite existing tables"
        connection.execute(sa.text("CREATE TABLE businesses (id INTEGER PRIMARY KEY, default_phone_region VARCHAR(2))"))
        connection.execute(sa.text("INSERT INTO businesses VALUES (10, 'IR')"))
        for table in tables:
            connection.execute(CreateTable(table, include_foreign_key_constraints=[]))
    monkeypatch.setattr(svc, "_ensure_plugin", lambda *_a: None)
    monkeypatch.setattr(svc, "business_day_utc_bounds", lambda _bid, day: (
        datetime.combine(day, datetime.min.time()), datetime.combine(day, datetime.max.time()),
    ))
    with Session(engine) as session:
        session.add_all([
            DistributionRoute(id=1, business_id=10, code="A", name="Own active", is_active=True),
            DistributionRoute(id=2, business_id=11, code="B", name="Foreign active", is_active=True),
            DistributionRoute(id=3, business_id=10, code="C", name="Own inactive", is_active=False),
        ])
        session.flush()
        for route, user in [(1, 20), (1, 21), (2, 22), (3, 23)]:
            session.add(DistributionRouteAssignment(
                business_id=10, route_id=route, user_id=user,
                valid_from=date(2026, 11, 1),
            ))
        session.commit()
        yield session
    if live:
        with engine.begin() as connection:
            for table in reversed(tables):
                connection.execute(sa.schema.DropTable(table))
            connection.execute(sa.text("DROP TABLE businesses"))
    engine.dispose()


def test_default_publication_is_unlocked():
    assert DailyPlanPublishPayload().locked is False


def test_assignment_scope_excludes_foreign_and_inactive_routes(db):
    assert svc.assigned_user_ids_for_date(db, 10, DAY) == {20, 21}
    for uid in (22, 23, 999):
        with pytest.raises(ApiError):
            svc.publish_daily_plan(db, 10, 1, uid, DAY)
    assert db.query(DistributionDailyPlanLock).count() == 0


def test_bulk_respects_supervisor_scope_and_transaction_lock(db, monkeypatch):
    lock = Mock()
    monkeypatch.setattr(svc, "_serialize_distribution_plan_mutation", lock)
    monkeypatch.setattr(svc, "scoped_user_ids_for_ctx", lambda *_a: {20, 22})
    ctx = SimpleNamespace()
    result = svc.publish_daily_plans_for_date(db, 10, 1, DAY, ctx=ctx)
    lock.assert_called_once_with(db, 10)
    assert result["published_count"] == 1
    assert result["items"][0]["user_id"] == 20
    assert db.query(DistributionDailyPlanLock).one().is_locked is False


def test_single_authorization_is_preserved(db, monkeypatch):
    def deny(*args, **kwargs):
        assert kwargs["write"] is True
        raise ApiError("FORBIDDEN", "Denied by supervisor scope", http_status=403)
    monkeypatch.setattr(svc, "assert_user_visible_for_ctx", deny)
    with pytest.raises(ApiError) as error:
        svc.publish_daily_plan(db, 10, 1, 20, DAY, ctx=object())
    assert error.value.status_code == 403
    assert db.query(DistributionDailyPlanLock).count() == 0


def _add_plan_stop(db):
    person = Person(
        id=90, business_id=10, alias_name="Legacy Store",
        person_types='["customer"]',
    )
    stop = DistributionRouteStop(
        route_id=1, person_id=90, sort_order=1, weekday=DAY.weekday(),
    )
    db.add_all([person, stop])
    db.commit()
    return stop


def test_locked_publication_captures_immutable_snapshot_and_unpublish_restores_live_plan(db):
    stop = _add_plan_stop(db)
    result = svc.publish_daily_plan(db, 10, 1, 20, DAY, locked=True)
    assert result["published"] is True
    assert result["locked"] is True
    assert result["plan_snapshot_status"] == "available"
    row = db.query(DistributionDailyPlanLock).one()
    assert row.plan_snapshot["business_id"] == 10
    assert row.plan_snapshot["user_id"] == 20
    assert row.plan_snapshot["plan_date"] == DAY.isoformat()
    assert row.plan_snapshot["items"][0]["route_name"] == "Own active"
    assert row.plan_snapshot["items"][0]["person_name"] == "Legacy Store"

    db.get(DistributionRoute, 1).name = "Changed route"
    db.get(DistributionRouteStop, stop.id).sort_order = 9
    db.get(Person, 90).alias_name = "Changed customer"
    db.commit()

    locked_plan = svc.get_daily_plan(db, 10, 20, DAY)
    assert locked_plan["locked"] is True
    assert locked_plan["plan_snapshot_status"] == "valid"
    assert locked_plan["requires_republication"] is False
    assert locked_plan["items"][0]["route_name"] == "Own active"
    assert locked_plan["items"][0]["person_name"] == "Legacy Store"
    assert locked_plan["items"][0]["sort_order"] == 1

    svc.unpublish_daily_plan(db, 10, 20, DAY)
    live_plan = svc.get_daily_plan(db, 10, 20, DAY)
    assert live_plan["published"] is False
    assert live_plan["items"][0]["route_name"] == "Changed route"
    assert live_plan["items"][0]["person_name"] == "Changed customer"
    assert live_plan["items"][0]["sort_order"] == 9


def test_bulk_locked_publication_snapshots_all_assigned_visitors(db):
    _add_plan_stop(db)
    result = svc.publish_daily_plans_for_date(db, 10, 1, DAY, locked=True)
    assert result["published_count"] == 2
    rows = db.query(DistributionDailyPlanLock).order_by(DistributionDailyPlanLock.user_id).all()
    assert [row.user_id for row in rows] == [20, 21]
    assert all(row.is_locked and row.plan_snapshot for row in rows)
    assert [row.plan_snapshot["user_id"] for row in rows] == [20, 21]


def test_bulk_locked_publication_rolls_back_every_new_row_on_conflict(db):
    _existing_lock(db, user=21)
    with pytest.raises(ApiError) as error:
        svc.publish_daily_plans_for_date(db, 10, 1, DAY, locked=True)
    assert error.value.status_code == 409
    db.expire_all()
    assert db.query(DistributionDailyPlanLock).filter_by(user_id=20).count() == 0
    existing = db.query(DistributionDailyPlanLock).filter_by(user_id=21).one()
    assert existing.is_locked is True


def test_legacy_locked_plan_without_snapshot_requires_explicit_republication(db):
    _existing_lock(db)
    legacy = svc.get_daily_plan(db, 10, 20, DAY, include_recovery_status=True)
    assert legacy["published"] is True
    assert legacy["locked"] is True
    assert legacy["plan_snapshot_status"] == "missing"
    assert legacy["requires_republication"] is True
    assert legacy["items"] == []

    svc.unpublish_daily_plan(db, 10, 20, DAY)
    _add_plan_stop(db)
    svc.publish_daily_plan(db, 10, 1, 20, DAY, locked=True)
    rebuilt = svc.get_daily_plan(db, 10, 20, DAY)
    assert rebuilt["plan_snapshot_status"] == "valid"
    assert rebuilt["requires_republication"] is False
    assert rebuilt["items"][0]["person_name"] == "Legacy Store"


def test_invalid_legacy_snapshot_is_never_served_as_live_plan(db):
    _add_plan_stop(db)
    db.add(DistributionDailyPlanLock(
        business_id=10, user_id=20, plan_date=DAY, is_locked=True,
        published_by_user_id=1, published_at=datetime.utcnow(),
        plan_snapshot={
            "business_id": 11, "user_id": 20, "plan_date": DAY.isoformat(),
            "items": [], "scheduled_count": 0, "carried_over_count": 0,
        },
    ))
    db.commit()
    result = svc.get_daily_plan(db, 10, 20, DAY, include_recovery_status=True)
    assert result["locked"] is True
    assert result["plan_snapshot_status"] == "invalid"
    assert result["requires_republication"] is True
    assert result["items"] == []


def test_existing_locked_publication_requires_explicit_unpublish(db):
    db.add(DistributionDailyPlanLock(
        business_id=10, user_id=20, plan_date=DAY, is_locked=True,
        published_by_user_id=1, published_at=datetime.utcnow(),
    ))
    db.commit()
    with pytest.raises(ApiError) as error:
        svc.publish_daily_plan(db, 10, 1, 20, DAY)
    assert error.value.status_code == 409
    db.rollback()
    assert db.query(DistributionDailyPlanLock).one().is_locked is True
    svc.unpublish_daily_plan(db, 10, 20, DAY)
    assert db.query(DistributionDailyPlanLock).count() == 0
    svc.publish_daily_plan(db, 10, 1, 20, DAY)
    assert db.query(DistributionDailyPlanLock).one().is_locked is False


def _existing_lock(db, *, business=10, user=20, day=DAY):
    db.add(DistributionDailyPlanLock(
        business_id=business, user_id=user, plan_date=day, is_locked=True,
        published_by_user_id=1, published_at=datetime.utcnow(),
    ))
    db.commit()


def test_catalog_guards_respect_actual_lock_without_creating_settings(db):
    _existing_lock(db)
    with pytest.raises(ApiError) as error:
        svc.assert_plan_unlocked_for_route(db, 10, 1, DAY)
    assert error.value.status_code == 409
    svc.assert_plan_unlocked_for_route(db, 10, 1, date(2026, 11, 24))
    svc.assert_plan_unlocked_for_route(db, 11, 2, DAY)
    assert db.query(DistributionBusinessSettings).count() == 0


def test_locked_assignment_and_stop_mutations_fail_before_writes(db):
    _existing_lock(db)
    row = db.query(DistributionRouteAssignment).filter_by(business_id=10, user_id=20).one()
    for operation in (
        lambda: svc.delete_assignment(db, 10, row.id),
        lambda: svc.create_assignment(db, 10, dict(route_id=1, user_id=20, valid_from="2026-11-20")),
        lambda: svc.upsert_route_stop(db, 10, 1, dict(person_id=99)),
        lambda: svc.delete_route_stop(db, 10, 1, 99),
        lambda: svc.update_distribution_settings(db, 10, dict(carry_over_days=3)),
    ):
        with pytest.raises(ApiError) as error:
            operation()
        assert error.value.status_code == 409
        db.rollback()
    assert db.query(DistributionRouteAssignment).count() == 4
    assert db.query(DistributionBusinessSettings).count() == 0


def test_new_settings_are_committed_only_once(db, monkeypatch):
    original_commit = db.commit
    calls = []
    def commit():
        calls.append("commit")
        original_commit()
    monkeypatch.setattr(db, "commit", commit)
    svc.update_distribution_settings(db, 10, dict(carry_over_days=3))
    assert calls == ["commit"]
    assert db.query(DistributionBusinessSettings).one().carry_over_days == 3


def test_assignment_merge_has_no_intermediate_settings_commit(db, monkeypatch):
    # Use a route without a conflicting assignment; keep the new master's
    # same-visitor range merging and exclusive ownership logic intact.
    original_commit = db.commit
    calls = []
    def commit():
        calls.append("commit")
        original_commit()
    monkeypatch.setattr(db, "commit", commit)
    result = svc.create_assignment(db, 10, dict(
        route_id=3, user_id=23, valid_from="2026-11-15", valid_to="2026-11-30",
    ))
    assert result["merged"] is True
    assert calls == ["commit"]
    assert db.query(DistributionBusinessSettings).count() == 0


def test_route_optimizer_checks_lock_before_calculation(db, monkeypatch):
    _existing_lock(db)
    monkeypatch.setattr(phase3, "optimize_route_plan", lambda *_a: pytest.fail("locked plan must not be recalculated"))
    with pytest.raises(ApiError) as error:
        phase3.apply_route_optimize(db, 10, 1, DAY)
    assert error.value.status_code == 409


def test_optimizer_preserves_old_day_override(db, monkeypatch):
    route = db.get(DistributionRoute, 1)
    route.plan_sort_overrides = {"2026-01-01": {"3": 1}}
    db.commit()
    monkeypatch.setattr(phase3, "optimize_route_plan", lambda *_a: {
        "optimized": True, "items": [{"stop_id": 4, "optimized_sort": 1}],
    })
    assert phase3.apply_route_optimize(db, 10, 1, DAY)["persisted"] is True
    assert db.get(DistributionRoute, 1).plan_sort_overrides == {
        "2026-01-01": {"3": 1}, DAY.isoformat(): {"4": 1},
    }

def test_live_concurrent_locked_publication_has_exactly_one_winner(db):
    if db.get_bind().dialect.name == "sqlite":
        pytest.skip("Requires independent server transactions")
    _add_plan_stop(db)
    engine = db.get_bind()
    barrier = Barrier(2)

    def publish():
        with Session(engine) as session:
            barrier.wait(timeout=10)
            try:
                result = svc.publish_daily_plan(session, 10, 1, 20, DAY, locked=True)
                return result["locked"]
            except ApiError as exc:
                assert (exc.code, exc.status_code) == ("CONFLICT", 409)
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(publish) for _ in range(2)]
        assert sorted(f.result(timeout=25) for f in futures) == [False, True]
    db.expire_all()
    assert db.query(DistributionDailyPlanLock).count() == 1
    plan = svc.get_daily_plan(db, 10, 20, DAY)
    assert plan["plan_snapshot_status"] == "valid"
    assert plan["items"][0]["person_name"] == "Legacy Store"


def test_completed_visit_days_use_real_date_values(db):
    from app.services.distribution_field_ops_service import _completed_person_days
    _add_plan_stop(db)
    db.add_all([
        DistributionFieldVisit(business_id=10, person_id=90, user_id=20,
            status="completed", started_at=datetime(2026, 11, 23, 9)),
        DistributionFieldVisit(business_id=11, person_id=90, user_id=20,
            status="completed", started_at=datetime(2026, 11, 22, 9)),
    ])
    db.commit()
    assert _completed_person_days(db, 10, 20, date(2026, 11, 22), DAY) == {(90, DAY)}
