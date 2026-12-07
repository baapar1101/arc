"""Managed scheduler runner, disabled until a per-job migration audit passes."""
import asyncio
import logging
import os
import signal

from app.core.scheduled_jobs import JOBS, resolve_jobs

logger = logging.getLogger(__name__)


def selected_jobs(env):
    if env.get("ARC_SCHEDULER_ENABLED") != "1":
        raise ValueError("Scheduler disabled")
    names = tuple(x.strip() for x in env.get("ARC_SCHEDULER_JOBS", "").split(",") if x.strip())
    if not names or len(set(names)) != len(names) or any(name not in JOBS for name in names):
        raise ValueError("Explicit, unique known job selection required")
    # Do not run business jobs merely because an environment variable enables them.
    # Add individual entries only after restart, idempotency and side-effect audits.
    audited_jobs = frozenset()
    if not set(names) <= audited_jobs:
        raise ValueError("Selected jobs have not completed managed-runtime audits")
    return names


async def supervise(lock, jobs, stop, heartbeat_seconds=2):
    """Run registered coroutines only under a healthy lock.

    A returned/failed job or lost lock stops the whole process. No reacquisition.
    Callers must terminate if cancellation cannot complete before releasing a lock.
    """
    if not lock.acquire():
        return False
    tasks = []
    try:
        if not lock.healthy():
            return False
        tasks = [asyncio.create_task(function(*args), name=name)
                 for name, function, args in jobs]
        while not stop.is_set():
            if not lock.healthy() or any(task.done() for task in tasks):
                return False
            try:
                await asyncio.wait_for(stop.wait(), timeout=heartbeat_seconds)
            except TimeoutError:
                pass
        return True
    finally:
        for task in tasks:
            task.cancel()
        if tasks:
            done, pending = await asyncio.wait(tasks, timeout=10)
            if pending:
                # Do not release leadership while an uncooperative task is still
                # executing in this process. This does not fence external writes.
                os._exit(1)
            for task in done:
                if not task.cancelled():
                    task.exception()
        lock.close()


async def run():
    from app.core.settings import get_settings
    from app.core.production_security import validate_production_security
    from arc_rq_daemon import validate_daemon_configuration, verify_database
    from app.core.scheduler_lock import SchedulerLock

    names = selected_jobs(os.environ)
    settings = get_settings()
    env = dict(os.environ, ARC_RQ_DAEMON_ENABLED="1")
    url = validate_daemon_configuration(settings, env)
    if settings.environment.lower() not in {"production", "prod"}:
        raise ValueError("Production security configuration required")
    validate_production_security(settings)
    verify_database(url)
    jobs = resolve_jobs(names)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    return await supervise(SchedulerLock(url), jobs, stop)


if __name__ == "__main__":
    try:
        raise SystemExit(0 if asyncio.run(run()) else 1)
    except Exception:
        logger.error("Managed scheduler blocked or stopped; verify audit and readiness gates.")
        raise SystemExit(1)
