"""Real two-session lock tests against PostgreSQL and SQL Server.

CI supplies disposable database services. Local runs skip a dialect when its
TEST_*_URL is not configured; no production database is ever used.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.services.inventory_lot_service import acquire_lot_stock_locks


DATABASES = [
    pytest.param("TEST_POSTGRES_URL", "postgresql", id="postgresql"),
    pytest.param("TEST_MSSQL_URL", "mssql", id="sql-server"),
]


def _engine(env_name: str, expected_dialect: str):
    url = os.getenv(env_name)
    if not url:
        pytest.skip(f"{env_name} is not configured")
    engine = create_engine(url, pool_size=4, max_overflow=2, pool_pre_ping=True)
    if engine.dialect.name != expected_dialect:
        engine.dispose()
        pytest.fail(f"{env_name} must use {expected_dialect}, got {engine.dialect.name}")
    return engine


def _key(business_id: int, warehouse_id: int, product_id: int, lot_id: int):
    return [(warehouse_id, product_id, lot_id)]


@pytest.mark.parametrize(("env_name", "dialect"), DATABASES)
def test_same_inventory_product_is_serialized_until_transaction_finishes(env_name, dialect):
    engine = _engine(env_name, dialect)
    key = f"live-lock:{uuid4().hex}"
    first = Session(engine)
    started = Event()
    acquired = Event()

    try:
        acquire_lot_stock_locks(first, 7001, _key(7001, 701, 801, 901))

        def waiter():
            with Session(engine) as second:
                started.set()
                acquire_lot_stock_locks(second, 7001, _key(7001, 701, 801, 902))
                acquired.set()
                second.rollback()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(waiter)
            assert started.wait(5), "second database session did not start"
            assert not acquired.wait(0.5), "same product/warehouse lock was not exclusive"
            first.commit()
            assert acquired.wait(10), "waiting transaction did not acquire the released lock"
            future.result(timeout=5)
    finally:
        first.rollback()
        first.close()
        engine.dispose()


@pytest.mark.parametrize(("env_name", "dialect"), DATABASES)
def test_inventory_locks_are_tenant_scoped(env_name, dialect):
    engine = _engine(env_name, dialect)
    first = Session(engine)
    acquired = Event()

    try:
        acquire_lot_stock_locks(first, 7101, _key(7101, 711, 811, 911))

        def waiter():
            with Session(engine) as second:
                acquire_lot_stock_locks(second, 7102, _key(7102, 711, 811, 911))
                acquired.set()
                second.rollback()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(waiter)
            assert acquired.wait(5), "different tenant was blocked by another tenant's inventory lock"
            future.result(timeout=5)
    finally:
        first.rollback()
        first.close()
        engine.dispose()


@pytest.mark.parametrize(("env_name", "dialect"), DATABASES)
@pytest.mark.parametrize("finish", ["commit", "rollback"])
def test_inventory_locks_release_on_commit_and_rollback(env_name, dialect, finish):
    engine = _engine(env_name, dialect)
    first = Session(engine)
    started = Event()
    acquired = Event()

    try:
        acquire_lot_stock_locks(first, 7201, _key(7201, 721, 821, 921))

        def waiter():
            with Session(engine) as second:
                started.set()
                acquire_lot_stock_locks(second, 7201, _key(7201, 721, 821, 922))
                acquired.set()
                second.rollback()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(waiter)
            assert started.wait(5), "second database session did not start"
            assert not acquired.wait(0.5), "transaction lock released before transaction end"
            getattr(first, finish)()
            assert acquired.wait(10), f"lock was not released after {finish}"
            future.result(timeout=5)
    finally:
        first.rollback()
        first.close()
        engine.dispose()


@pytest.mark.parametrize(("env_name", "dialect"), DATABASES)
def test_different_warehouses_do_not_share_inventory_lock(env_name, dialect):
    engine = _engine(env_name, dialect)
    first = Session(engine)
    acquired = Event()

    try:
        acquire_lot_stock_locks(first, 7301, _key(7301, 731, 831, 931))

        def waiter():
            with Session(engine) as second:
                acquire_lot_stock_locks(second, 7301, _key(7301, 732, 831, 931))
                acquired.set()
                second.rollback()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(waiter)
            assert acquired.wait(5), "independent warehouses unexpectedly shared a stock lock"
            future.result(timeout=5)
    finally:
        first.rollback()
        first.close()
        engine.dispose()
