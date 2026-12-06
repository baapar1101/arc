"""Long-running worker that polls the support IMAP mailbox."""

from __future__ import annotations

import logging
import os
import time

from adapters.db.session import get_db_session
from app.core.process_lock import InterProcessFileLock, default_lock_path
from app.services.support.support_mail_service import active_support_mailbox
from app.services.support.support_mail_worker_ops import poll_support_mailbox

logger = logging.getLogger(__name__)

_lock_file_path = default_lock_path("hesabix_support_mail_worker.lock")
_worker_lock: InterProcessFileLock | None = None


def _acquire_lock() -> bool:
    global _worker_lock
    lock_path = os.getenv("HESABIX_SUPPORT_MAIL_LOCKFILE", str(_lock_file_path))
    lock = InterProcessFileLock(lock_path)
    try:
        if not lock.acquire():
            return False
        lock.write_owner_pid()
        _worker_lock = lock
        return True
    except Exception as exc:
        logger.warning("Unable to acquire support-mail worker lock at %s: %s", lock_path, exc)
        lock.release()
        _worker_lock = None
        return False


def _release_lock() -> None:
    global _worker_lock
    if _worker_lock:
        _worker_lock.release()
        _worker_lock = None


def _poll_seconds() -> int:
    with get_db_session() as db:
        config = active_support_mailbox(db)
        if config is None:
            return 60
        return max(15, int(config.poll_seconds or 60))


def run_once() -> dict:
    with get_db_session() as db:
        return poll_support_mailbox(db)


def run_loop() -> None:
    if not _acquire_lock():
        logger.debug("Another support-mail worker is running")
        return
    try:
        logger.info("Starting support mail worker")
        while True:
            try:
                result = run_once()
                logger.info("support mail poll %s", result)
            except Exception:
                logger.exception("support mail worker iteration failed")
            time.sleep(_poll_seconds())
    finally:
        _release_lock()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_loop()
