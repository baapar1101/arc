"""Notification retry ownership tests on a disposable PostgreSQL schema."""
from datetime import datetime, timedelta
from types import SimpleNamespace
import os
import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker

from app.core.settings import get_settings
from adapters.db.models.notification import NotificationOutbox, NotificationDeliveryAttempt
from app.services import notification_processor as processor
from app.services.notification_service import NotificationService

pytestmark = pytest.mark.skipif(os.getenv("ARC_NOTIFICATION_CI") != "1",
                                reason="requires disposable PostgreSQL fixture")


@pytest.fixture
def store(monkeypatch):
    url = sa.engine.make_url(get_settings().postgresql_dsn)
    assert url.host == "127.0.0.1" and url.database == "rehearsal"
    schema = "arc_notify_ci_" + uuid.uuid4().hex
    engine = sa.create_engine(url)
    factory = sessionmaker(bind=engine.execution_options(
        schema_translate_map={None: schema}), expire_on_commit=False)
    with engine.begin() as conn:
        conn.execute(sa.text(f"CREATE SCHEMA {schema}"))
        for table in ("notification_outbox", "notification_delivery_attempts"):
            conn.execute(sa.text(f"CREATE TABLE {schema}.{table} (LIKE public.{table} INCLUDING ALL)"))
        # Copied PostgreSQL SERIAL defaults can refer to the public sequence.
        # Replace it with a private synthetic sequence before using the ORM.
        identity = conn.scalar(sa.text("SELECT is_identity FROM information_schema.columns WHERE table_schema = :schema AND table_name = 'notification_delivery_attempts' AND column_name = 'id'"), {"schema": schema})
        if identity != "YES":
            conn.execute(sa.text(f"CREATE SEQUENCE {schema}.attempt_id"))
            conn.execute(sa.text(f"ALTER TABLE {schema}.notification_delivery_attempts ALTER COLUMN id SET DEFAULT nextval('{schema}.attempt_id')"))
    with factory.begin() as db:
        db.add(NotificationOutbox(id=1, user_id=123, channel="email",
            event_key="ci.synthetic", payload={"message": "synthetic"},
            status="failed", retry_count=1,
            next_attempt_at=datetime.utcnow() - timedelta(seconds=1)))
    def service(db):
        svc = NotificationService.__new__(NotificationService)
        svc.db = db
        user = SimpleNamespace()
        svc.user_repo = SimpleNamespace(db=SimpleNamespace(get=lambda *_: user),
                                        model_class=object)
        svc.templates = SimpleNamespace(get=lambda **kw: None)
        svc.user_settings = SimpleNamespace(get=lambda **kw: None)
        svc._render_template = lambda value, context: value
        svc.email = SimpleNamespace(send=lambda **kw: True)
        return svc
    monkeypatch.setattr(processor, "NotificationService", service)
    def state():
        with factory() as db:
            row = db.get(NotificationOutbox, 1)
            attempts = db.execute(sa.select(NotificationDeliveryAttempt)).scalars().all()
            return row.status, row.next_attempt_at, row.retry_count, [a.success for a in attempts]
    try:
        yield SimpleNamespace(factory=factory, state=state)
    finally:
        with engine.begin() as conn:
            conn.execute(sa.text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()


def test_locked_row_not_claimed_by_other_session(store):
    with store.factory() as first, store.factory() as second:
        first.execute(sa.select(NotificationOutbox).where(NotificationOutbox.id == 1).with_for_update())
        assert processor.NotificationProcessor(second).claim_due() is None
        first.rollback()
        assert processor.NotificationProcessor(second).claim_due().id == 1
    assert store.state() == ("retrying", None, 1, [])


def test_durable_claim_survives_worker_exit(store):
    with store.factory() as first:
        assert processor.NotificationProcessor(first).claim_due().id == 1
    with store.factory() as second:
        assert processor.NotificationProcessor(second).process_once() == 0
    assert store.state() == ("retrying", None, 1, [])


def test_success_commits_attempt_and_outcome_together(store):
    with store.factory() as db:
        assert processor.NotificationProcessor(db).process_once() == 1
    assert store.state() == ("sent", None, 1, [True])


def test_provider_false_quarantines_ambiguous_retry(store):
    with store.factory() as db:
        worker = processor.NotificationProcessor(db)
        worker.svc.email.send = lambda **kw: False
        assert worker.process_once() == 1
        assert worker.process_once() == 0
    assert store.state() == ("review_required", None, 2, [False])


def test_exception_after_acceptance_is_not_requeued(store):
    delivered = []
    with store.factory() as db:
        worker = processor.NotificationProcessor(db)
        def send(**kw):
            delivered.append(True)
            raise RuntimeError("synthetic provider disconnect")
        worker.svc.email.send = send
        assert worker.process_once() == 0
        assert worker.process_once() == 0
    assert delivered == [True]
    assert store.state() == ("review_required", None, 1, [])


def test_attempt_log_is_not_committed_separately(store):
    with store.factory() as db:
        worker = processor.NotificationProcessor(db)
        assert worker.claim_due().id == 1
        worker.svc._log_attempt(outbox_id=1, channel="email", success=True, error_message=None)
        # The separate reader cannot see a half-written success.
        assert store.state() == ("retrying", None, 1, [])
        db.rollback()
    assert store.state() == ("retrying", None, 1, [])
