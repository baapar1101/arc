"""Real PostgreSQL claim/ownership tests with synthetic invoice boundary.

Run ONLY against the disposable migration CI database. No business tables,
external providers, or real invoice creation are used.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import ModuleType, SimpleNamespace
import os
import sys
import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker

from app.core.settings import get_settings
from adapters.db import session as db_session
from adapters.db.models.quick_sale_invoice_job import QuickSaleInvoiceJob
from app.services import quick_sale_invoice_job_service as jobs

pytestmark = pytest.mark.skipif(os.getenv("ARC_QUICK_SALE_CI") != "1",
                                reason="requires disposable migrated PostgreSQL fixture")


@pytest.fixture
def fixture(monkeypatch):
    url = sa.engine.make_url(get_settings().postgresql_dsn)
    assert url.host == "127.0.0.1" and url.database == "rehearsal"
    schema = "arc_outbox_ci_" + uuid.uuid4().hex
    engine = sa.create_engine(url)
    scoped = engine.execution_options(schema_translate_map={None: schema})
    factory = sessionmaker(bind=scoped, expire_on_commit=False)
    with engine.begin() as conn:
        conn.execute(sa.text(f"CREATE SCHEMA {schema}"))
        conn.execute(sa.text(f"CREATE TABLE {schema}.quick_sale_invoice_jobs (LIKE public.quick_sale_invoice_jobs INCLUDING ALL)"))
        conn.execute(sa.text(f"CREATE TABLE {schema}.invoice_fixture (request_id text PRIMARY KEY, id integer NOT NULL, code text NOT NULL)"))
    @contextmanager
    def get_db():
        with factory() as db:
            yield db
    monkeypatch.setattr(db_session, "get_db_session", get_db)
    def find(db, business_id, request_id):
        row = db.execute(sa.text(f"SELECT id, code FROM {schema}.invoice_fixture WHERE request_id = :rid"), {"rid": request_id}).first()
        return SimpleNamespace(id=row.id, code=row.code) if row else None
    monkeypatch.setattr(jobs, "find_quick_sale_invoice", find)
    fake = ModuleType("app.services.invoice_service")
    def create_invoice(**kwargs):
        raise AssertionError("Unexpected invoice creation")
    fake.create_invoice = create_invoice
    monkeypatch.setitem(sys.modules, "app.services.invoice_service", fake)
    with factory.begin() as db:
        db.add(QuickSaleInvoiceJob(id=1, business_id=101, user_id=201,
            request_id="synthetic-request", payload={}, status="queued",
            attempt_count=0, available_at=datetime.utcnow() - timedelta(seconds=1)))
    def state():
        with factory() as db:
            row = db.get(QuickSaleInvoiceJob, 1)
            return row.status, row.attempt_count, row.invoice_id, row.error_code
    def expire():
        with factory.begin() as db:
            row = db.get(QuickSaleInvoiceJob, 1)
            row.locked_until = datetime.utcnow() - timedelta(seconds=1)
    def insert_invoice(db):
        db.execute(sa.text(f"INSERT INTO {schema}.invoice_fixture VALUES ('synthetic-request', 42, 'CI-42')"))
    try:
        yield SimpleNamespace(state=state, expire=expire, factory=factory, fake=fake, insert_invoice=insert_invoice)
    finally:
        with engine.begin() as conn:
            conn.execute(sa.text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()


def test_stale_attempt_cannot_process_or_fail_new_owner(fixture):
    assert jobs._claim_one_job() == (1, 1)
    fixture.expire()
    assert jobs._claim_one_job() == (1, 2)
    jobs._process_job(1, 1)
    jobs._record_job_failure(1, 1, RuntimeError("stale"))
    assert fixture.state() == ("processing", 2, None, None)
    with fixture.factory.begin() as db:
        fixture.insert_invoice(db)
    jobs._process_job(1, 2)
    jobs._record_job_failure(1, 1, RuntimeError("stale"))
    assert fixture.state() == ("completed", 2, 42, None)


def test_exhausted_lease_reconciles_committed_invoice(fixture):
    with fixture.factory.begin() as db:
        row = db.get(QuickSaleInvoiceJob, 1)
        row.status = "processing"
        row.attempt_count = jobs.MAX_ATTEMPTS
        row.locked_until = datetime.utcnow() - timedelta(seconds=1)
        fixture.insert_invoice(db)
    assert jobs.process_quick_sale_invoice_jobs_once()
    assert fixture.state() == ("completed", jobs.MAX_ATTEMPTS + 1, 42, None)


def test_postcommit_failure_recovers_invoice(fixture):
    def create_invoice(**kwargs):
        fixture.insert_invoice(kwargs["db"])
        kwargs["db"].commit()
        raise RuntimeError("synthetic post-commit failure")
    fixture.fake.create_invoice = create_invoice
    assert jobs.process_quick_sale_invoice_jobs_once()
    assert fixture.state() == ("completed", 1, 42, None)
    assert not jobs.process_quick_sale_invoice_jobs_once()


def test_exhausted_attempt_without_invoice_fails_closed(fixture):
    with fixture.factory.begin() as db:
        row = db.get(QuickSaleInvoiceJob, 1)
        row.status = "processing"
        row.attempt_count = jobs.MAX_ATTEMPTS
        row.locked_until = datetime.utcnow() - timedelta(seconds=1)
    assert jobs.process_quick_sale_invoice_jobs_once()
    assert fixture.state() == ("failed", jobs.MAX_ATTEMPTS + 1, None, "QUICK_SALE_WORKER_RETRIES_EXHAUSTED")
