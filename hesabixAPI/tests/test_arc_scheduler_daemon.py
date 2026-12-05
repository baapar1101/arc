import asyncio
from types import SimpleNamespace
import pytest

from app.core.scheduled_jobs import JOBS, INLINE_MODERATION
from arc_scheduler_daemon import selected_jobs, supervise


def test_inventory():
    assert len(JOBS) == 27
    assert JOBS["quick_sale_outbox"][2] == (0.5,)
    assert JOBS["task_notifications"][2] == (300,)
    assert INLINE_MODERATION[1] == "run_worker_loop"


@pytest.mark.parametrize("env", [
    {},
    {"ARC_SCHEDULER_ENABLED": "1"},
    {"ARC_SCHEDULER_ENABLED": "1", "ARC_SCHEDULER_JOBS": "unknown"},
    {"ARC_SCHEDULER_ENABLED": "1", "ARC_SCHEDULER_JOBS": "tax_inquiry,tax_inquiry"},
    {"ARC_SCHEDULER_ENABLED": "1", "ARC_SCHEDULER_JOBS": "quick_sale_outbox"},
])
def test_unapproved_job_never_runs(env):
    with pytest.raises(ValueError):
        selected_jobs(env)


class Lock:
    def __init__(self, health, acquired=True):
        self.health = iter(health)
        self.acquired = acquired
        self.closed = False

    def acquire(self):
        return self.acquired

    def healthy(self):
        return next(self.health, False)

    def close(self):
        self.closed = True


@pytest.mark.asyncio
async def test_lost_lock_stops_running_job_before_close():
    lock = Lock([True, True, False])
    events = []
    async def job():
        events.append("started")
        try:
            await asyncio.Event().wait()
        finally:
            assert not lock.closed
            events.append("stopped")
    result = await supervise(lock, [("fixture", job, ())], asyncio.Event(), 0.01)
    assert result is False
    assert lock.closed and events == ["started", "stopped"]


@pytest.mark.asyncio
async def test_contended_lock_does_not_start_jobs():
    lock = Lock([], acquired=False)
    async def job():
        pytest.fail("contended scheduler started")
    assert await supervise(lock, [("fixture", job, ())], asyncio.Event(), 0.01) is False
