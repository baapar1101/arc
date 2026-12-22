"""اجرای بدون کاربر حاضر: هویت زمان‌بند، جلوگیری از اجرای تکراری اسلات."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from adapters.db.models.business import Business
from adapters.db.models.workflow import Workflow, WorkflowExecution


def resolve_workflow_actor_user_id(
    db: Session,
    *,
    business_id: int,
    explicit_user_id: Optional[int] = None,
    workflow: Optional[Workflow] = None,
) -> Optional[int]:
    """کاربر اجرا: مقدار صریح، بعد سازندهٔ ورک‌فلو، بعد مالک کسب‌وکار."""
    if explicit_user_id:
        return int(explicit_user_id)
    if workflow is not None and workflow.created_by_user_id:
        return int(workflow.created_by_user_id)
    business = db.get(Business, int(business_id))
    if business and business.owner_id:
        return int(business.owner_id)
    return None


def scheduled_slot_already_recorded(
    db: Session,
    *,
    workflow_id: int,
    slot_key: str,
    lookback_hours: int = 6,
) -> bool:
    """اگر همین اسلات cron قبلاً برای این ورک‌فلو اجرا شده باشد True."""
    if not slot_key:
        return False
    since = datetime.utcnow() - timedelta(hours=max(1, int(lookback_hours)))
    stmt = (
        select(WorkflowExecution)
        .where(
            WorkflowExecution.workflow_id == int(workflow_id),
            WorkflowExecution.created_at >= since,
        )
        .order_by(WorkflowExecution.id.desc())
        .limit(40)
    )
    for execution in db.execute(stmt).scalars():
        trigger_data = execution.trigger_data or {}
        if isinstance(trigger_data, dict) and trigger_data.get("scheduled_slot") == slot_key:
            return True
    return False


def action_error_message(result: Any, fallback: str) -> str:
    if isinstance(result, dict):
        err = result.get("error") or result.get("message")
        if err:
            return str(err)
    return fallback
