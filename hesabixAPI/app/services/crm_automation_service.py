# noqa: D100
"""سرویس اتوماسیون فروش CRM.

شامل:
- امتیازدهی سرنخ (lead scoring)
- تخصیص خودکار round-robin
- تعیین SLA سرنخ
- توالی‌های خودکار (sequences) و پردازش آن‌ها
- یادآوری پیگیری، وظایف سررسید گذشته و نقض SLA
- علامت‌گذاری فرصت‌های راکد

کانال‌های اعلان مرتبط با ایران: تلگرام، بله، پیامک و داخل‌برنامه‌ای (WhatsApp پیاده‌سازی نمی‌شود).

کلیدهای رویداد نوتیفیکیشن که این ماژول استفاده می‌کند (در صورت نبود قالب، پیام داخل‌برنامه‌ای ساخته می‌شود):
- crm.follow_up_due
- crm.task_overdue
- crm.lead_sla_breach
- crm.deal_stale
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, date
from typing import Any, Dict, List, Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from adapters.db.models.crm import (
    Lead,
    Deal,
    CrmActivity,
    CrmProcessStage,
    CrmSequence,
    CrmSequenceStep,
    CrmSequenceEnrollment,
    CrmReminderDedup,
)
from adapters.db.models.business import Business
from adapters.db.models.person import Person
from adapters.db.models.business_crm_settings import BusinessCrmSettings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# تنظیمات
# ---------------------------------------------------------------------------


def _get_settings(db: Session, business_id: int) -> BusinessCrmSettings:
    from app.services.crm_chat_service import get_or_create_crm_settings

    return get_or_create_crm_settings(db, business_id)


# ---------------------------------------------------------------------------
# امتیازدهی سرنخ
# ---------------------------------------------------------------------------

DEFAULT_SCORE_RULES: Dict[str, Any] = {
    "has_mobile": 10,
    "has_email": 10,
    "has_company": 15,
    "stage_multiplier": 2,
    "source_weights": {},
}


def compute_lead_score(lead: Lead, rules: Optional[Dict[str, Any]] = None) -> int:
    """موتور ساده امتیازدهی سرنخ بر اساس فیلدهای موجود و قوانین کسب‌وکار."""
    r = dict(DEFAULT_SCORE_RULES)
    if rules:
        r.update({k: v for k, v in rules.items() if v is not None})
    score = 0
    try:
        if lead.mobile:
            score += int(r.get("has_mobile", 10))
        if lead.email:
            score += int(r.get("has_email", 10))
        if lead.company_name:
            score += int(r.get("has_company", 15))
        source_weights = r.get("source_weights") or {}
        if lead.source_code and lead.source_code in source_weights:
            score += int(source_weights[lead.source_code])
        # امتیاز بر اساس ترتیب مرحله (هرچه جلوتر، امتیاز بیشتر)
        stage = getattr(lead, "stage", None)
        if stage is not None and stage.order_index is not None:
            score += int(stage.order_index) * int(r.get("stage_multiplier", 2))
    except Exception:
        logger.exception("compute_lead_score failed")
    return max(0, score)


def apply_lead_score(db: Session, business_id: int, lead: Lead) -> int:
    settings = _get_settings(db, business_id)
    score = compute_lead_score(lead, settings.score_rules)
    lead.score = score
    return score


# ---------------------------------------------------------------------------
# تخصیص خودکار round-robin
# ---------------------------------------------------------------------------


def apply_auto_assign(db: Session, business_id: int, lead: Lead) -> Optional[int]:
    """در صورت فعال بودن، سرنخ بدون مسئول را به‌صورت گردشی به یک کاربر تخصیص می‌دهد."""
    if lead.assigned_to_user_id:
        return lead.assigned_to_user_id
    settings = _get_settings(db, business_id)
    if not settings.auto_assign_enabled:
        return None
    user_ids = settings.auto_assign_user_ids or []
    if not isinstance(user_ids, list) or not user_ids:
        return None
    cursor = int(settings.auto_assign_cursor or 0) % len(user_ids)
    chosen = user_ids[cursor]
    lead.assigned_to_user_id = int(chosen)
    settings.auto_assign_cursor = (cursor + 1) % len(user_ids)
    return int(chosen)


# ---------------------------------------------------------------------------
# SLA سرنخ
# ---------------------------------------------------------------------------


def set_lead_sla(db: Session, business_id: int, lead: Lead) -> Optional[datetime]:
    """تعیین مهلت SLA برای اولین تماس بر اساس تنظیمات کسب‌وکار."""
    settings = _get_settings(db, business_id)
    hours = int(settings.lead_sla_hours or 0)
    if hours <= 0:
        return None
    lead.sla_due_at = datetime.utcnow() + timedelta(hours=hours)
    return lead.sla_due_at


# ---------------------------------------------------------------------------
# ابزار اعلان
# ---------------------------------------------------------------------------


def _resolve_target_user_id(db: Session, business_id: int, assigned_to_user_id: Optional[int]) -> Optional[int]:
    if assigned_to_user_id:
        return int(assigned_to_user_id)
    b = db.get(Business, business_id)
    if b and getattr(b, "owner_id", None):
        return int(b.owner_id)
    return None


def _notify(
    db: Session,
    *,
    user_id: Optional[int],
    event_key: str,
    title: str,
    message: str,
    business_id: int,
    entity_type: str,
    entity_id: int,
    deep_link: Optional[str] = None,
) -> bool:
    """ارسال اعلان با NotificationService؛ در نبود قالب هم پیام داخل‌برنامه‌ای ساخته می‌شود."""
    if not user_id:
        return False
    try:
        from app.services.notification_service import NotificationService

        context = {
            "subject": title,
            "title": title,
            "message": message,
            "business_id": business_id,
            "entity_type": entity_type,
            "entity_id": entity_id,
        }
        if deep_link:
            context["deep_link"] = deep_link
            context["action_url"] = deep_link
        return NotificationService(db).send(
            user_id=int(user_id),
            event_key=event_key,
            context=context,
            preferred_channels=["inapp", "telegram", "bale", "sms", "email"],
        )
    except Exception:
        logger.exception("crm _notify failed event=%s", event_key)
        return False


def _send_customer_sms(db: Session, mobile: Optional[str], text: str) -> bool:
    """ارسال پیامک مستقیم به مشتری (نه کاربر سامانه) با تنظیمات مرکزی پیامک."""
    if not mobile or not text:
        return False
    try:
        from app.services.system_settings_service import get_effective_notifications_settings
        from app.services.providers.sms_provider import SmsProvider
        from app.utils.phone_utils import normalize_phone_number

        cfg = get_effective_notifications_settings(db)
        sms = SmsProvider(
            provider_name=cfg.get("sms_provider_name"),
            api_key=cfg.get("sms_api_key"),
            sender=cfg.get("sms_sender"),
            username=cfg.get("sms_provider_username"),
            password=cfg.get("sms_provider_password"),
            is_flash=cfg.get("sms_is_flash", False),
        )
        if not sms.is_configured():
            return False
        ok, _ = sms.send_text_with_error(to_phone=normalize_phone_number(mobile), text=text)
        return bool(ok)
    except Exception:
        logger.exception("crm _send_customer_sms failed")
        return False


# ---------------------------------------------------------------------------
# جلوگیری از ارسال تکراری
# ---------------------------------------------------------------------------


def _already_sent(db: Session, business_id: int, entity_type: str, entity_id: int, reminder_key: str) -> bool:
    row = (
        db.query(CrmReminderDedup.id)
        .filter(
            CrmReminderDedup.business_id == business_id,
            CrmReminderDedup.entity_type == entity_type,
            CrmReminderDedup.entity_id == entity_id,
            CrmReminderDedup.reminder_key == reminder_key,
        )
        .first()
    )
    return row is not None


def _claim_reminder(db: Session, business_id: int, entity_type: str, entity_id: int, reminder_key: str) -> bool:
    """Commit a unique claim before dispatching an external notification.

    The historical dedup row (including sent_at) is now a reservation for
    these reminder paths, not proof of delivery. An interrupted or ambiguous
    send keeps its reservation: automatically retrying could send twice.
    Only call from the dedicated worker session, without pending writes.
    """
    from sqlalchemy.dialects.postgresql import insert

    if db.new or db.dirty or db.deleted:
        raise RuntimeError("CRM reminder claim requires a clean worker session")
    stmt = (
        insert(CrmReminderDedup)
        .values(business_id=business_id, entity_type=entity_type,
                entity_id=entity_id, reminder_key=reminder_key)
        .on_conflict_do_nothing(
            index_elements=["business_id", "entity_type", "entity_id", "reminder_key"]
        )
        .returning(CrmReminderDedup.id)
    )
    try:
        claimed = db.execute(stmt).scalar_one_or_none() is not None
        db.commit()
        return claimed
    except Exception:
        db.rollback()
        raise


def _dispatch_reminder(db: Session, *, reminder_key: str, recovery=None, **notification) -> bool:
    """Opt-in recovery adapter; default worker path remains unchanged.

    The adapter must provide reserve and record_report on a SQLAlchemy
    connection. No auto-provisioning, automatic retry or fallback to the
    legacy path is allowed when an explicitly supplied adapter fails.
    """
    if not notification.get("user_id"):
        return False
    identity = (notification["business_id"], notification["entity_type"],
                notification["entity_id"], reminder_key)
    if recovery is None:
        if not _claim_reminder(db, *identity):
            return False
        ok = _notify(db, **notification)
        if not ok:
            logger.warning("CRM reminder delivery unconfirmed; claim retained for review")
        return bool(ok)

    if db.new or db.dirty or db.deleted:
        raise RuntimeError("CRM recovery requires a clean worker session")
    try:
        claim = recovery.reserve(db.connection(), *identity)
        db.commit()
    except Exception:
        db.rollback()
        raise
    if claim is None:
        return False

    # The reservation is already durable. Even an unexpected sender error
    # must not erase it or cause a second dispatch.
    try:
        ok = _notify(db, **notification) is True
    except Exception:
        logger.warning("CRM reminder sender raised; outcome unconfirmed")
        ok = False
    # NotificationService commits its own durable writes. Never commit
    # incidental pending work as part of reporting the result.
    db.rollback()
    try:
        if not recovery.record_report(db.connection(), claim, reported_success=ok):
            raise RuntimeError("CRM recovery report transition refused")
        db.commit()
    except Exception:
        db.rollback()
        logger.warning("CRM reminder outcome not recorded; durable claim retained")
        raise
    return ok


def _mark_sent(db: Session, business_id: int, entity_type: str, entity_id: int, reminder_key: str) -> None:
    db.add(
        CrmReminderDedup(
            business_id=business_id,
            entity_type=entity_type,
            entity_id=entity_id,
            reminder_key=reminder_key,
        )
    )


# ---------------------------------------------------------------------------
# توالی‌ها (Sequences)
# ---------------------------------------------------------------------------


def enroll_in_sequence(
    db: Session,
    business_id: int,
    sequence_id: int,
    entity_type: str,
    entity_id: int,
) -> CrmSequenceEnrollment:
    from app.core.responses import ApiError

    if entity_type not in ("lead", "deal"):
        raise ApiError("CRM_SEQ_INVALID_ENTITY", "entity_type باید lead یا deal باشد.", http_status=400)
    seq = (
        db.query(CrmSequence)
        .filter(and_(CrmSequence.id == sequence_id, CrmSequence.business_id == business_id))
        .first()
    )
    if not seq or not seq.is_active:
        raise ApiError("CRM_SEQ_NOT_FOUND", "توالی یافت نشد یا غیرفعال است.", http_status=404)

    # اعتبارسنجی وجود موجودیت
    if entity_type == "lead":
        ent = db.query(Lead.id).filter(Lead.id == entity_id, Lead.business_id == business_id).first()
    else:
        ent = db.query(Deal.id).filter(Deal.id == entity_id, Deal.business_id == business_id).first()
    if not ent:
        raise ApiError("NOT_FOUND", "موجودیت مورد نظر یافت نشد.", http_status=404)

    # جلوگیری از ثبت‌نام تکراری فعال
    existing = (
        db.query(CrmSequenceEnrollment)
        .filter(
            CrmSequenceEnrollment.business_id == business_id,
            CrmSequenceEnrollment.sequence_id == sequence_id,
            CrmSequenceEnrollment.entity_type == entity_type,
            CrmSequenceEnrollment.entity_id == entity_id,
            CrmSequenceEnrollment.status == "active",
        )
        .first()
    )
    if existing:
        return existing

    first_step = (
        db.query(CrmSequenceStep)
        .filter(CrmSequenceStep.sequence_id == sequence_id)
        .order_by(CrmSequenceStep.step_order.asc())
        .first()
    )
    now = datetime.utcnow()
    enrollment = CrmSequenceEnrollment(
        business_id=business_id,
        sequence_id=sequence_id,
        entity_type=entity_type,
        entity_id=entity_id,
        status="active",
        current_step_order=0,
        next_run_at=(now + timedelta(hours=int(first_step.delay_hours or 0))) if first_step else None,
    )
    if not first_step:
        enrollment.status = "completed"
        enrollment.completed_at = now
    db.add(enrollment)
    db.flush()
    return enrollment


def cancel_sequence_enrollments(
    db: Session,
    business_id: int,
    *,
    entity_type: str,
    entity_id: int,
    reason: str,
    when: str,
) -> int:
    """توقف ثبت‌نام فعال. when برابر reply یا close است و به پرچم توالی نگاه می‌کند."""
    rows = (
        db.query(CrmSequenceEnrollment)
        .filter(
            CrmSequenceEnrollment.business_id == business_id,
            CrmSequenceEnrollment.entity_type == entity_type,
            CrmSequenceEnrollment.entity_id == entity_id,
            CrmSequenceEnrollment.status == "active",
        )
        .all()
    )
    now = datetime.utcnow()
    stopped = 0
    for row in rows:
        sequence = row.sequence or db.get(CrmSequence, row.sequence_id)
        if when == "reply" and sequence is not None and not sequence.stop_on_reply:
            continue
        if when == "close" and sequence is not None and not sequence.stop_on_close:
            continue
        row.status = "cancelled"
        row.completed_at = now
        row.next_run_at = None
        row.last_error = reason[:1000]
        stopped += 1
    return stopped


def stop_sequences_for_customer_reply(
    db: Session,
    business_id: int,
    *,
    lead_id: int | None = None,
    person_id: int | None = None,
) -> int:
    stopped = 0
    if lead_id:
        stopped += cancel_sequence_enrollments(
            db, business_id, entity_type="lead", entity_id=int(lead_id), reason="customer_reply", when="reply"
        )
    if person_id:
        lead_ids = [
            row[0]
            for row in db.query(Lead.id).filter(Lead.business_id == business_id, Lead.person_id == person_id).all()
        ]
        deal_ids = [
            row[0]
            for row in db.query(Deal.id).filter(Deal.business_id == business_id, Deal.person_id == person_id).all()
        ]
        for item_id in lead_ids:
            stopped += cancel_sequence_enrollments(
                db, business_id, entity_type="lead", entity_id=int(item_id), reason="customer_reply", when="reply"
            )
        for item_id in deal_ids:
            stopped += cancel_sequence_enrollments(
                db, business_id, entity_type="deal", entity_id=int(item_id), reason="customer_reply", when="reply"
            )
    return stopped


def _execute_sequence_step(db: Session, enrollment: CrmSequenceEnrollment, step: CrmSequenceStep) -> str | None:
    """اجرای یک گام از توالی."""
    from app.services.document_numbering_service import generate_document_code

    business_id = enrollment.business_id
    config = step.action_config or {}
    now = datetime.utcnow()

    lead: Optional[Lead] = None
    deal: Optional[Deal] = None
    if enrollment.entity_type == "lead":
        lead = db.query(Lead).filter(Lead.id == enrollment.entity_id, Lead.business_id == business_id).first()
    else:
        deal = db.query(Deal).filter(Deal.id == enrollment.entity_id, Deal.business_id == business_id).first()

    if enrollment.entity_type == "lead" and not lead:
        return
    if enrollment.entity_type == "deal" and not deal:
        return

    action = step.action_type

    if action == "create_task":
        assigned = (lead.assigned_to_user_id if lead else deal.assigned_to_user_id)
        created_by = assigned or _resolve_target_user_id(db, business_id, None)
        if not created_by:
            return
        due_in = int(config.get("due_in_hours", 24) or 24)
        try:
            code_val = generate_document_code(db, business_id, "crm_activity", date.today())
        except Exception:
            code_val = f"SEQ-{enrollment.id}-{step.id}"
        task = CrmActivity(
            business_id=business_id,
            person_id=(deal.person_id if deal else (lead.person_id if lead else None)),
            lead_id=(lead.id if lead else None),
            deal_id=(deal.id if deal else None),
            code=code_val,
            activity_type="task",
            subject=config.get("subject") or "پیگیری توالی خودکار",
            description=config.get("description"),
            activity_date=now,
            is_task=True,
            status="open",
            due_at=now + timedelta(hours=due_in),
            assigned_to_user_id=assigned,
            priority=config.get("priority", "normal"),
            created_by_user_id=created_by,
        )
        db.add(task)

    elif action == "send_sms":
        from app.services.crm_sequence_runtime import render_sequence_sms, sms_send_allowed

        sequence = enrollment.sequence or db.get(CrmSequence, enrollment.sequence_id)
        cap = int(sequence.sms_daily_cap) if sequence is not None and sequence.sms_daily_cap else None
        today_key = f"seq_sms:{enrollment.sequence_id}:{date.today().isoformat()}:"
        sent_today = (
            db.query(CrmReminderDedup)
            .filter(
                CrmReminderDedup.business_id == business_id,
                CrmReminderDedup.reminder_key.like(f"{today_key}%"),
            )
            .count()
        )
        if not sms_send_allowed(sent_today, cap):
            return "deferred"
        mark_key = f"{today_key}{enrollment.id}:{step.id}"
        if _already_sent(db, business_id, enrollment.entity_type, enrollment.entity_id, mark_key):
            return None
        mobile = None
        values = {"code": enrollment.entity_id}
        if lead:
            mobile = lead.mobile
            values.update({"name": lead.name, "company": lead.company_name, "mobile": lead.mobile, "code": lead.code})
        elif deal:
            person = db.get(Person, deal.person_id) if deal.person_id else None
            mobile = person.mobile if person else None
            values.update(
                {
                    "name": person.alias_name if person else deal.title,
                    "title": deal.title,
                    "mobile": mobile,
                    "code": deal.code,
                }
            )
        text = render_sequence_sms(config.get("message") or config.get("text") or "", values)
        if _send_customer_sms(db, mobile, text):
            _mark_sent(db, business_id, enrollment.entity_type, enrollment.entity_id, mark_key)

    elif action == "notify_assignee":
        assigned = (lead.assigned_to_user_id if lead else deal.assigned_to_user_id)
        target = _resolve_target_user_id(db, business_id, assigned)
        title = config.get("title") or "یادآوری توالی CRM"
        message = config.get("message") or "گام توالی خودکار برای پیگیری فرا رسید."
        section = "leads" if enrollment.entity_type == "lead" else "deals"
        _notify(
            db,
            user_id=target,
            event_key="crm.follow_up_due",
            title=title,
            message=message,
            business_id=business_id,
            entity_type=enrollment.entity_type,
            entity_id=enrollment.entity_id,
            deep_link=f"/business/{business_id}/crm/{section}/{enrollment.entity_id}",
        )

    elif action == "update_lead_stage" and lead:
        stage_id = config.get("stage_id")
        if stage_id:
            stage = (
                db.query(CrmProcessStage)
                .filter(
                    CrmProcessStage.id == int(stage_id),
                    CrmProcessStage.process_definition_id == lead.process_definition_id,
                )
                .first()
            )
            if stage and stage.id != lead.stage_id:
                old_stage_id = lead.stage_id
                lead.stage_id = stage.id
                from app.services.workflow.workflow_trigger_service import trigger_lead_stage_changed

                trigger_lead_stage_changed(
                    db,
                    business_id,
                    lead_id=lead.id,
                    old_stage_id=old_stage_id,
                    new_stage_id=stage.id,
                    user_id=None,
                )

    elif action == "update_deal_stage" and deal:
        stage_id = config.get("stage_id")
        if stage_id:
            stage = (
                db.query(CrmProcessStage)
                .filter(
                    CrmProcessStage.id == int(stage_id),
                    CrmProcessStage.process_definition_id == deal.process_definition_id,
                )
                .first()
            )
            if stage and stage.id != deal.stage_id:
                if stage.is_win or stage.is_lost:
                    from app.services import crm_close_reason_service

                    reason_type = "won" if stage.is_win else "lost"
                    reason_code = config.get("won_reason_code") if stage.is_win else config.get("lost_reason_code")
                    if not reason_code or not crm_close_reason_service.is_valid_reason_code(
                        db, business_id, reason_type, str(reason_code)
                    ):
                        raise ValueError("sequence stage move to win/loss requires a valid reason code")
                    if stage.is_win:
                        deal.won_reason_code = str(reason_code)
                    else:
                        deal.lost_reason_code = str(reason_code)
                old_stage_id = deal.stage_id
                deal.stage_id = stage.id
                deal.stage_entered_at = now
                from app.services.workflow.workflow_trigger_service import trigger_deal_stage_changed

                trigger_deal_stage_changed(
                    db,
                    business_id,
                    deal_id=deal.id,
                    old_stage_id=old_stage_id,
                    new_stage_id=stage.id,
                    user_id=None,
                )


# Fixed, non-sensitive cancellation markers. A processing claim is never reset.
_SEQUENCE_CANCEL_REASONS = {
    "manual": "manual_stop",
    "reply": "customer_reply",
    "close": "deal_closed",
}


def cancel_sequence_candidate(db: Session, *, business_id: int, enrollment_id: int,
                              entity_type: str, entity_id: int, when: str) -> str:
    """Research-only cancellation of one explicitly scoped enrollment.

    The caller owns discovery/retry for locked rows. No legacy scheduler or
    HTTP endpoint is wired to this candidate. After a dispatch claim commits,
    cancellation cannot promise that an in-flight external action is stopped.
    """
    from sqlalchemy import select

    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Sequence cancellation requires a fresh dedicated session")
    if any(type(v) is not int or v <= 0 for v in (business_id,enrollment_id,entity_id)):
        raise ValueError("Explicit positive cancellation identity required")
    if entity_type not in ("lead","deal") or when not in _SEQUENCE_CANCEL_REASONS:
        raise ValueError("Unsupported cancellation scope")
    if when == "close" and entity_type != "deal":
        raise ValueError("Close cancellation requires a deal")
    try:
        enr=db.execute(select(CrmSequenceEnrollment).where(
            CrmSequenceEnrollment.id==enrollment_id,
            CrmSequenceEnrollment.business_id==business_id,
            CrmSequenceEnrollment.entity_type==entity_type,
            CrmSequenceEnrollment.entity_id==entity_id,
            CrmSequenceEnrollment.status.in_(("active","candidate_ready","processing")),
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if enr is None:
            db.rollback()
            return "not_cancellable_or_locked"
        sequence=db.get(CrmSequence,enr.sequence_id)
        model=Lead if entity_type=="lead" else Deal
        entity=db.execute(select(model.id).where(
            model.id==entity_id,model.business_id==business_id,
        )).scalar_one_or_none()
        business=db.get(Business,business_id)
        if (sequence is None or sequence.business_id!=business_id or entity is None
                or business is None or business.deleted_at is not None):
            db.rollback()
            return "unsupported_or_ineligible"
        if ((when=="reply" and not sequence.stop_on_reply)
                or (when=="close" and not sequence.stop_on_close)):
            db.rollback()
            return "policy_disabled"
        reason=_SEQUENCE_CANCEL_REASONS[when]
        if enr.status=="processing":
            if enr.last_error in {"cancel_requested:"+r for r in _SEQUENCE_CANCEL_REASONS.values()}:
                db.rollback()
                return "already_requested"
            if enr.last_error is not None or enr.next_run_at is not None:
                db.rollback()
                return "unsupported_or_ineligible"
            enr.last_error="cancel_requested:"+reason
            result="cancel_requested"
        else:
            enr.status="cancelled"
            enr.completed_at=datetime.utcnow()
            enr.next_run_at=None
            enr.last_error=reason
            result="cancelled"
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def tick_notification_sequence_candidate(db: Session, *, business_id: int, enrollment_id: int,
                                ready_status: str = "active", dispatch=None) -> str:
    """Opt-in research path for one due lead notification step.

    Uses a dedicated clean worker session, never called by the existing
    scheduler. A durable natural-key claim plus processing state precedes
    dispatch. An unconfirmed outcome is not automatically retried. Only
    business-owner recipients are qualified here; other actions and recipient
    policies need independent review. No provider delivery guarantee.
    """
    from sqlalchemy import select, update
    from sqlalchemy.dialects.postgresql import insert

    if ready_status not in ("active","candidate_ready"):
        raise ValueError("Unsupported sequence readiness state")
    if ready_status=="candidate_ready" and not callable(dispatch):
        raise TypeError("Explicit notification adapter required")
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Sequence claim requires a fresh dedicated worker session")
    if type(business_id) is not int or business_id <= 0 or type(enrollment_id) is not int or enrollment_id <= 0:
        raise ValueError("Explicit sequence business and enrollment identity required")
    now = datetime.utcnow()
    from app.services.crm_sequence_lifecycle_candidate import candidate_can_run

    try:
        if ready_status=="candidate_ready" and not candidate_can_run(db,business_id):
            db.rollback()
            return "scheduler_disabled_or_locked"
        enr = db.execute(select(CrmSequenceEnrollment).where(
            CrmSequenceEnrollment.id == enrollment_id,
            CrmSequenceEnrollment.business_id == business_id,
            CrmSequenceEnrollment.status == ready_status,
            CrmSequenceEnrollment.next_run_at <= now,
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if enr is None:
            db.rollback()
            return "not_due_or_locked"
        sequence = db.get(CrmSequence, enr.sequence_id)
        business = db.get(Business, business_id)
        lead = db.execute(select(Lead).where(
            Lead.id == enr.entity_id, Lead.business_id == business_id,
        )).scalar_one_or_none() if enr.entity_type == "lead" else None
        if (sequence is None or sequence.business_id != business_id or not sequence.is_active
                or business is None or business.deleted_at is not None or not business.owner_id
                or lead is None or lead.person_id is not None
                or lead.assigned_to_user_id not in (None, business.owner_id)
                or not _follow_up_enabled(db, business_id)):
            db.rollback()
            return "unsupported_or_ineligible"
        steps = db.execute(select(CrmSequenceStep).where(
            CrmSequenceStep.sequence_id == sequence.id,
            CrmSequenceStep.step_order > enr.current_step_order,
        ).order_by(CrmSequenceStep.step_order, CrmSequenceStep.id).limit(3)).scalars().all()
        if (not steps or steps[0].action_type != "notify_assignee"
                or (len(steps)>1 and steps[0].step_order == steps[1].step_order)):
            db.rollback()
            return "unsupported_or_ineligible"
        step = steps[0]
        prior_order = enr.current_step_order
        next_order = step.step_order
        following_delay = max(0,int(steps[1].delay_hours or 0)) if len(steps)>1 else None
        seq_id = sequence.id
        entity_id = lead.id
        config = step.action_config or {}
        notification = dict(user_id=business.owner_id,event_key="crm.follow_up_due",
            title=config.get("title") or "یادآوری توالی CRM",
            message=config.get("message") or "گام توالی خودکار برای پیگیری فرا رسید.",
            business_id=business_id,entity_type="lead",entity_id=entity_id,
            deep_link=f"/business/{business_id}/crm/leads/{entity_id}")
        # Stable for the enrollment and logical step order, even if a
        # definition's physical step ID is replaced.
        claim_key = f"seq_notify:{enrollment_id}:{next_order}"
        claim = db.execute(insert(CrmReminderDedup).values(
            business_id=business_id,entity_type="lead",entity_id=entity_id,
            reminder_key=claim_key,
        ).on_conflict_do_nothing(index_elements=[
            "business_id","entity_type","entity_id","reminder_key",
        ]).returning(CrmReminderDedup.id)).scalar_one_or_none()
        if claim is None:
            db.rollback()
            return "already_claimed"
        if ready_status=="candidate_ready":
            from app.services.crm_sequence_processing_recovery_candidate import record_processing_claim
            record_processing_claim(db,business_id=business_id,enrollment_id=enrollment_id,
                sequence_id=seq_id,entity_id=entity_id,prior_order=prior_order,
                step_order=next_order,dedup_id=claim,action_type="notify_assignee")
        enr.status = "processing"
        enr.next_run_at = None
        enr.last_error = None
        db.commit()
    except Exception:
        db.rollback()
        raise

    # A crash or result-write failure after the commit leaves processing,
    # which neither this candidate nor the ordinary active-only scheduler
    # will reclaim. Cancellation can mark the in-flight claim but cannot
    # revoke dispatch after the claim has committed.
    try:
        ok = (dispatch(dict(notification)) if dispatch is not None else _notify(db, **notification)) is True
    except Exception:
        logger.warning("Sequence notification result unconfirmed")
        ok = False
    db.rollback()
    finished = datetime.utcnow()
    values = {"status":"review_required","last_error":"notification_outcome_unconfirmed"}
    if ok:
        values = {"status":"completed" if following_delay is None else ready_status,
                  "current_step_order":next_order,"last_error":None,
                  "completed_at":finished if following_delay is None else None,
                  "next_run_at":None if following_delay is None else finished+timedelta(hours=following_delay)}
    try:
        scope=(
            CrmSequenceEnrollment.id == enrollment_id,
            CrmSequenceEnrollment.business_id == business_id,
            CrmSequenceEnrollment.sequence_id == seq_id,
            CrmSequenceEnrollment.entity_type == "lead",
            CrmSequenceEnrollment.entity_id == entity_id,
            CrmSequenceEnrollment.status == "processing",
            CrmSequenceEnrollment.current_step_order == prior_order,
        )
        # Serialize outcome recording against a concurrent cancellation.
        current=db.execute(select(CrmSequenceEnrollment).where(*scope)
            .with_for_update().execution_options(populate_existing=True)).scalar_one_or_none()
        if current is None:
            raise RuntimeError("Sequence outcome compare-and-set refused")
        cancellation=current.last_error
        requested=cancellation in {"cancel_requested:"+r for r in _SEQUENCE_CANCEL_REASONS.values()}
        if cancellation is not None and not requested:
            raise RuntimeError("Unknown processing marker; outcome refused")
        if requested:
            reason=cancellation.split(":",1)[1]
            if ok:
                values=dict(status="cancelled",current_step_order=next_order,
                            completed_at=finished,next_run_at=None,last_error=reason)
            else:
                values=dict(status="review_required",next_run_at=None,
                            last_error="notification_outcome_unconfirmed_after_cancel:"+reason)
        result=db.execute(update(CrmSequenceEnrollment).where(*scope).values(**values))
        if result.rowcount != 1:
            raise RuntimeError("Sequence outcome compare-and-set refused")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return ("cancelled_after_dispatch" if requested and ok else
            "reported_success" if ok else "review_required")



def tick_task_sequence_candidate(db: Session, *, business_id: int, enrollment_id: int,
                                ready_status: str = "active") -> str:
    """Research-only, transactional lead task action; no external side effects.

    One transaction owns the enrollment lock, natural-key claim, task insert,
    and step advancement. Existing claims or task-code collisions are never
    adopted as proof of success. The ordinary scheduler is not wired here.
    """
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert

    if ready_status not in ("active","candidate_ready"):
        raise ValueError("Unsupported sequence readiness state")
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Task sequence requires a fresh dedicated worker session")
    if type(business_id) is not int or business_id <= 0 or type(enrollment_id) is not int or enrollment_id <= 0:
        raise ValueError("Explicit sequence business and enrollment identity required")
    now = datetime.utcnow()
    from app.services.crm_sequence_lifecycle_candidate import candidate_can_run

    try:
        if ready_status=="candidate_ready" and not candidate_can_run(db,business_id):
            db.rollback()
            return "scheduler_disabled_or_locked"
        enr = db.execute(select(CrmSequenceEnrollment).where(
            CrmSequenceEnrollment.id == enrollment_id,
            CrmSequenceEnrollment.business_id == business_id,
            CrmSequenceEnrollment.status == ready_status,
            CrmSequenceEnrollment.next_run_at <= now,
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if enr is None:
            db.rollback()
            return "not_due_or_locked"
        sequence = db.get(CrmSequence, enr.sequence_id)
        business = db.get(Business, business_id)
        lead = db.execute(select(Lead).where(
            Lead.id == enr.entity_id, Lead.business_id == business_id,
        )).scalar_one_or_none() if enr.entity_type == "lead" else None
        if (sequence is None or sequence.business_id != business_id or not sequence.is_active
                or business is None or business.deleted_at is not None or not business.owner_id
                or lead is None or lead.person_id is not None
                or lead.assigned_to_user_id not in (None, business.owner_id)
                or not _follow_up_enabled(db, business_id)):
            db.rollback()
            return "unsupported_or_ineligible"
        steps = db.execute(select(CrmSequenceStep).where(
            CrmSequenceStep.sequence_id == sequence.id,
            CrmSequenceStep.step_order > enr.current_step_order,
        ).order_by(CrmSequenceStep.step_order, CrmSequenceStep.id).limit(2)).scalars().all()
        if (not steps or steps[0].action_type != "create_task"
                or (len(steps) > 1 and steps[0].step_order == steps[1].step_order)):
            db.rollback()
            return "unsupported_or_ineligible"
        step = steps[0]
        config = step.action_config if step.action_config is not None else {}
        if not isinstance(config, dict):
            db.rollback()
            return "invalid_config"
        subject = config.get("subject") or "پیگیری توالی خودکار"
        description = config.get("description")
        due_hours = config.get("due_in_hours", 24)
        priority = config.get("priority", "normal")
        if (not isinstance(subject, str) or not subject.strip() or len(subject) > 255
                or (description is not None and not isinstance(description, str))
                or type(due_hours) is not int or not 0 <= due_hours <= 8760
                or priority not in ("low", "normal", "high", "urgent")):
            db.rollback()
            return "invalid_config"
        next_order = step.step_order
        following_delay = max(0, int(steps[1].delay_hours or 0)) if len(steps) > 1 else None
        claim_key = f"seq_task:{enrollment_id}:{next_order}"
        claim = db.execute(insert(CrmReminderDedup).values(
            business_id=business_id, entity_type="lead", entity_id=lead.id,
            reminder_key=claim_key,
        ).on_conflict_do_nothing(index_elements=[
            "business_id", "entity_type", "entity_id", "reminder_key",
        ]).returning(CrmReminderDedup.id)).scalar_one_or_none()
        if claim is None:
            db.rollback()
            return "already_claimed"
        # Research-only stable code; deliberately does not call the legacy
        # document numbering helper or attach a pre-existing activity.
        task = CrmActivity(
            business_id=business_id, lead_id=lead.id,
            code=f"SEQ-TASK-{enrollment_id}-{next_order}",
            activity_type="task", subject=subject, description=description,
            activity_date=now, is_task=True, status="open",
            due_at=now + timedelta(hours=due_hours),
            assigned_to_user_id=lead.assigned_to_user_id,
            priority=priority, created_by_user_id=business.owner_id,
        )
        db.add(task)
        db.flush()
        enr.current_step_order = next_order
        enr.last_error = None
        enr.status = "completed" if following_delay is None else ready_status
        enr.completed_at = now if following_delay is None else None
        enr.next_run_at = None if following_delay is None else now + timedelta(hours=following_delay)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return "task_created"



def tick_lead_stage_sequence_candidate(db: Session, *, business_id: int, enrollment_id: int,
                                ready_status: str = "active") -> str:
    """Research-only lead stage action with a transactional workflow intent.

    The rehearsal installs the candidate outbox separately. No workflow engine,
    provider, scheduler, or migration is invoked. A missing outbox fails closed.
    Only non-terminal lead transitions are qualified; deal closure is separate.
    """
    from sqlalchemy import select, text
    from sqlalchemy.dialects.postgresql import insert
    from adapters.db.models.crm import CrmProcessDefinition

    if ready_status not in ("active","candidate_ready"):
        raise ValueError("Unsupported sequence readiness state")
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Stage sequence requires a fresh dedicated worker session")
    if type(business_id) is not int or business_id <= 0 or type(enrollment_id) is not int or enrollment_id <= 0:
        raise ValueError("Explicit sequence business and enrollment identity required")
    now = datetime.utcnow()
    from app.services.crm_sequence_lifecycle_candidate import candidate_can_run

    try:
        if ready_status=="candidate_ready" and not candidate_can_run(db,business_id):
            db.rollback()
            return "scheduler_disabled_or_locked"
        enr = db.execute(select(CrmSequenceEnrollment).where(
            CrmSequenceEnrollment.id == enrollment_id,
            CrmSequenceEnrollment.business_id == business_id,
            CrmSequenceEnrollment.status == ready_status,
            CrmSequenceEnrollment.next_run_at <= now,
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if enr is None:
            db.rollback()
            return "not_due_or_locked"
        sequence = db.get(CrmSequence, enr.sequence_id)
        business = db.get(Business, business_id)
        if (sequence is None or sequence.business_id != business_id or not sequence.is_active
                or business is None or business.deleted_at is not None or not business.owner_id
                or enr.entity_type != "lead" or not _follow_up_enabled(db, business_id)):
            db.rollback()
            return "unsupported_or_ineligible"
        lead = db.execute(select(Lead).where(
            Lead.id == enr.entity_id, Lead.business_id == business_id,
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if (lead is None or lead.person_id is not None
                or lead.assigned_to_user_id not in (None, business.owner_id)):
            db.rollback()
            return "unsupported_or_ineligible"
        process = db.execute(select(CrmProcessDefinition).where(
            CrmProcessDefinition.id == lead.process_definition_id,
            CrmProcessDefinition.business_id == business_id,
            CrmProcessDefinition.process_type == "lead_funnel",
            CrmProcessDefinition.is_active.is_(True),
        )).scalar_one_or_none()
        steps = db.execute(select(CrmSequenceStep).where(
            CrmSequenceStep.sequence_id == sequence.id,
            CrmSequenceStep.step_order > enr.current_step_order,
        ).order_by(CrmSequenceStep.step_order, CrmSequenceStep.id).limit(2)).scalars().all()
        if (process is None or not steps or steps[0].action_type != "update_lead_stage"
                or (len(steps) > 1 and steps[0].step_order == steps[1].step_order)):
            db.rollback()
            return "unsupported_or_ineligible"
        step = steps[0]
        config = step.action_config
        target_id = config.get("stage_id") if isinstance(config, dict) else None
        if type(target_id) is not int or target_id <= 0:
            db.rollback()
            return "invalid_config"
        stages = db.execute(select(CrmProcessStage).where(
            CrmProcessStage.process_definition_id == process.id,
            CrmProcessStage.id.in_([lead.stage_id, target_id]),
        )).scalars().all()
        by_id = {stage.id: stage for stage in stages}
        old = by_id.get(lead.stage_id)
        target = by_id.get(target_id)
        if old is None or target is None or old.is_win or old.is_lost or target.is_win or target.is_lost:
            db.rollback()
            return "unsupported_or_ineligible"
        allowed = old.allow_transition_to
        if allowed is not None and (not isinstance(allowed, list)
                or any(not isinstance(item, str) for item in allowed)):
            db.rollback()
            return "invalid_config"
        changed = old.id != target.id
        if changed and allowed and target.stage_code not in allowed:
            db.rollback()
            return "transition_denied"
        next_order = step.step_order
        following_delay = max(0, int(steps[1].delay_hours or 0)) if len(steps) > 1 else None
        claim = db.execute(insert(CrmReminderDedup).values(
            business_id=business_id, entity_type="lead", entity_id=lead.id,
            reminder_key=f"seq_stage:{enrollment_id}:{next_order}",
        ).on_conflict_do_nothing(index_elements=[
            "business_id","entity_type","entity_id","reminder_key",
        ]).returning(CrmReminderDedup.id)).scalar_one_or_none()
        if claim is None:
            db.rollback()
            return "already_claimed"
        if changed:
            lead.stage_id = target.id
            db.flush()
            db.execute(text("""INSERT INTO public.crm_sequence_stage_outbox
                (business_id,enrollment_id,step_order,lead_id,old_stage_id,new_stage_id,created_at)
                VALUES (:business_id,:enrollment_id,:step_order,:lead_id,:old_stage_id,:new_stage_id,:created_at)"""),
                dict(business_id=business_id,enrollment_id=enrollment_id,step_order=next_order,
                     lead_id=lead.id,old_stage_id=old.id,new_stage_id=target.id,created_at=now))
        enr.current_step_order = next_order
        enr.last_error = None
        enr.status = "completed" if following_delay is None else ready_status
        enr.completed_at = now if following_delay is None else None
        enr.next_run_at = None if following_delay is None else now + timedelta(hours=following_delay)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return "stage_changed" if changed else "no_change"




def _lock_deal_close_siblings_candidate(db: Session, *, business_id: int,
                                         deal_id: int, closing_enrollment_id: int):
    """Lock existing stop-on-close siblings without waiting on another worker.

    Caller holds the closing enrollment and deal locks. Any missing lock
    aborts the entire closure transaction. Legacy active siblings are not
    adopted: the legacy scheduler may already hold a stale ORM snapshot.
    Enrollment creation and configuration edits must be coordinated before
    rollout; this helper does not install a database-wide admission fence.
    """
    from sqlalchemy import select

    scope=(CrmSequenceEnrollment.business_id==business_id,
           CrmSequenceEnrollment.entity_type=="deal",
           CrmSequenceEnrollment.entity_id==deal_id,
           CrmSequenceEnrollment.id!=closing_enrollment_id,
           CrmSequenceEnrollment.status.in_(("active","candidate_ready","processing")),
           CrmSequence.business_id==business_id,
           CrmSequence.stop_on_close.is_(True))
    query=select(CrmSequenceEnrollment.id).join(
        CrmSequence,CrmSequence.id==CrmSequenceEnrollment.sequence_id).where(*scope)
    ids=list(db.execute(query.order_by(CrmSequenceEnrollment.id)).scalars())
    if not ids:
        return None,[]
    siblings=db.execute(select(CrmSequenceEnrollment).join(
        CrmSequence,CrmSequence.id==CrmSequenceEnrollment.sequence_id).where(
        *scope,CrmSequenceEnrollment.id.in_(ids)
    ).order_by(CrmSequenceEnrollment.id).with_for_update(
        of=CrmSequenceEnrollment,skip_locked=True
    ).execution_options(populate_existing=True)).scalars().all()
    if [row.id for row in siblings]!=ids:
        return "closure_busy",[]
    if any(row.status=="active" for row in siblings):
        return "closure_cohort_conflict",[]
    markers={"cancel_requested:"+r for r in _SEQUENCE_CANCEL_REASONS.values()}
    for row in siblings:
        if row.status=="processing" and (
                row.next_run_at is not None or row.completed_at is not None
                or (row.last_error is not None and row.last_error not in markers)):
            return "closure_cohort_conflict",[]
    return None,siblings



def tick_deal_stage_sequence_candidate(db: Session, *, business_id: int, enrollment_id: int,
                                ready_status: str = "active") -> str:
    """Research-only deal transition/closure with durable workflow intent.

    Closed, invoiced, or already-terminal deals are excluded. No invoice,
    workflow execution, or reason seeding. Terminal transitions complete this
    enrollment and cancel existing isolated stop-on-close siblings atomically.
    In-flight claims retain their status and any prior cancellation marker.
    """
    from sqlalchemy import select, text
    from sqlalchemy.dialects.postgresql import insert
    from adapters.db.models.crm import CrmProcessDefinition, CrmCloseReason

    if ready_status not in ("active","candidate_ready"):
        raise ValueError("Unsupported sequence readiness state")
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Deal sequence requires a fresh dedicated worker session")
    if type(business_id) is not int or business_id <= 0 or type(enrollment_id) is not int or enrollment_id <= 0:
        raise ValueError("Explicit sequence business and enrollment identity required")
    now = datetime.utcnow()
    from app.services.crm_sequence_lifecycle_candidate import candidate_can_run

    try:
        if ready_status=="candidate_ready" and not candidate_can_run(db,business_id):
            db.rollback()
            return "scheduler_disabled_or_locked"
        if db.execute(text("SHOW transaction_isolation")).scalar_one()!="read committed":
            raise RuntimeError("Deal closure candidate requires READ COMMITTED")
        enr = db.execute(select(CrmSequenceEnrollment).where(
            CrmSequenceEnrollment.id == enrollment_id,
            CrmSequenceEnrollment.business_id == business_id,
            CrmSequenceEnrollment.status == ready_status,
            CrmSequenceEnrollment.next_run_at <= now,
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if enr is None:
            db.rollback()
            return "not_due_or_locked"
        sequence = db.get(CrmSequence, enr.sequence_id)
        business = db.get(Business, business_id)
        if (sequence is None or sequence.business_id != business_id or not sequence.is_active
                or business is None or business.deleted_at is not None or not business.owner_id
                or enr.entity_type != "deal" or not _follow_up_enabled(db, business_id)):
            db.rollback()
            return "unsupported_or_ineligible"
        deal = db.execute(select(Deal).where(
            Deal.id == enr.entity_id, Deal.business_id == business_id,
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if (deal is None or deal.closed_at is not None or deal.document_id is not None
                or deal.assigned_to_user_id not in (None, business.owner_id)):
            db.rollback()
            return "unsupported_or_ineligible"
        if db.execute(select(Person.id).where(
            Person.id == deal.person_id, Person.business_id == business_id,
        )).scalar_one_or_none() is None:
            db.rollback()
            return "unsupported_or_ineligible"
        process = db.execute(select(CrmProcessDefinition).where(
            CrmProcessDefinition.id == deal.process_definition_id,
            CrmProcessDefinition.business_id == business_id,
            CrmProcessDefinition.process_type == "sales_pipeline",
            CrmProcessDefinition.is_active.is_(True),
        )).scalar_one_or_none()
        steps = db.execute(select(CrmSequenceStep).where(
            CrmSequenceStep.sequence_id == sequence.id,
            CrmSequenceStep.step_order > enr.current_step_order,
        ).order_by(CrmSequenceStep.step_order, CrmSequenceStep.id).limit(2)).scalars().all()
        if (process is None or not steps or steps[0].action_type != "update_deal_stage"
                or (len(steps) > 1 and steps[0].step_order == steps[1].step_order)):
            db.rollback()
            return "unsupported_or_ineligible"
        step = steps[0]
        config = step.action_config
        target_id = config.get("stage_id") if isinstance(config, dict) else None
        if type(target_id) is not int or target_id <= 0:
            db.rollback()
            return "invalid_config"
        stages = db.execute(select(CrmProcessStage).where(
            CrmProcessStage.process_definition_id == process.id,
            CrmProcessStage.id.in_([deal.stage_id, target_id]),
        )).scalars().all()
        by_id = {stage.id: stage for stage in stages}
        old, target = by_id.get(deal.stage_id), by_id.get(target_id)
        if old is None or target is None or old.is_win or old.is_lost or (target.is_win and target.is_lost):
            db.rollback()
            return "unsupported_or_ineligible"
        allowed = old.allow_transition_to
        if allowed is not None and (not isinstance(allowed, list)
                or any(not isinstance(item, str) for item in allowed)):
            db.rollback()
            return "invalid_config"
        changed = old.id != target.id
        if changed and allowed and target.stage_code not in allowed:
            db.rollback()
            return "transition_denied"
        closure = "won" if target.is_win else "lost" if target.is_lost else None
        reason = config.get(f"{closure}_reason_code") if closure else None
        if closure:
            if (not isinstance(reason, str) or not reason.strip() or len(reason) > 50
                    or config.get("lost_reason_code" if closure == "won" else "won_reason_code") is not None
                    or db.execute(select(CrmCloseReason.id).where(
                        CrmCloseReason.business_id == business_id,
                        CrmCloseReason.reason_type == closure,
                        CrmCloseReason.code == reason,
                        CrmCloseReason.is_active.is_(True),
                    )).scalar_one_or_none() is None):
                db.rollback()
                return "invalid_close_reason"
        elif config.get("won_reason_code") is not None or config.get("lost_reason_code") is not None:
            db.rollback()
            return "invalid_config"
        siblings=[]
        if closure:
            refusal,siblings=_lock_deal_close_siblings_candidate(db,business_id=business_id,
                deal_id=deal.id,closing_enrollment_id=enrollment_id)
            if refusal is not None:
                db.rollback()
                return refusal
        next_order = step.step_order
        following_delay = (max(0, int(steps[1].delay_hours or 0))
                           if len(steps) > 1 and closure is None else None)
        claim = db.execute(insert(CrmReminderDedup).values(
            business_id=business_id, entity_type="deal", entity_id=deal.id,
            reminder_key=f"seq_deal_stage:{enrollment_id}:{next_order}",
        ).on_conflict_do_nothing(index_elements=[
            "business_id","entity_type","entity_id","reminder_key",
        ]).returning(CrmReminderDedup.id)).scalar_one_or_none()
        if claim is None:
            db.rollback()
            return "already_claimed"
        if changed:
            deal.stage_id = target.id
            deal.stage_entered_at = now
            if closure:
                deal.closed_at = now
                deal.won_reason_code = reason if closure == "won" else None
                deal.lost_reason_code = reason if closure == "lost" else None
            db.flush()
            db.execute(text("""INSERT INTO public.crm_sequence_deal_stage_outbox
                (business_id,enrollment_id,step_order,deal_id,old_stage_id,new_stage_id,
                 closure_kind,reason_code,created_at)
                VALUES (:business_id,:enrollment_id,:step_order,:deal_id,:old_stage_id,:new_stage_id,
                        :closure_kind,:reason_code,:created_at)"""),
                dict(business_id=business_id,enrollment_id=enrollment_id,step_order=next_order,
                     deal_id=deal.id,old_stage_id=old.id,new_stage_id=target.id,
                     closure_kind=closure,reason_code=reason,created_at=now))
        for sibling in siblings:
            if sibling.status=="processing":
                if sibling.last_error is None:
                    sibling.last_error="cancel_requested:deal_closed"
            else:
                sibling.status="cancelled"
                sibling.completed_at=now
                sibling.next_run_at=None
                sibling.last_error="deal_closed"
        enr.current_step_order = next_order
        enr.last_error = None
        enr.status = "completed" if following_delay is None else ready_status
        enr.completed_at = now if following_delay is None else None
        enr.next_run_at = None if following_delay is None else now + timedelta(hours=following_delay)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return "deal_closed" if closure else "stage_changed" if changed else "no_change"



def tick_sms_sequence_candidate(db: Session, *, business_id: int, enrollment_id: int,
                                dispatch, ready_status: str = "active") -> str:
    """Research-only lead SMS reservation with an explicitly supplied adapter.

    Counts attempts reserved in a UTC day, including uncertain outcomes.
    Only positive finite caps are supported. All cooperating candidate workers
    serialize quota reads and inserts by sequence under READ COMMITTED.
    This is not a provider delivery cap, consent check, or mixed-mode rollout.
    """
    from sqlalchemy import select, update, text, func
    from sqlalchemy.dialects.postgresql import insert
    from app.services.crm_sequence_runtime import render_sequence_sms

    if ready_status not in ("active","candidate_ready"):
        raise ValueError("Unsupported sequence readiness state")
    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("SMS sequence requires a fresh dedicated worker session")
    if any(type(v) is not int or v<=0 for v in (business_id,enrollment_id)):
        raise ValueError("Explicit positive SMS sequence identity required")
    if not callable(dispatch):
        raise TypeError("Explicit SMS dispatch adapter required")
    from app.services.crm_sequence_lifecycle_candidate import candidate_can_run

    try:
        if ready_status=="candidate_ready" and not candidate_can_run(db,business_id):
            db.rollback()
            return "scheduler_disabled_or_locked"
        if db.execute(text("SHOW transaction_isolation")).scalar_one()!="read committed":
            raise RuntimeError("SMS quota candidate requires READ COMMITTED")
        now=datetime.utcnow()
        enr=db.execute(select(CrmSequenceEnrollment).where(
            CrmSequenceEnrollment.id==enrollment_id,
            CrmSequenceEnrollment.business_id==business_id,
            CrmSequenceEnrollment.status==ready_status,
            CrmSequenceEnrollment.next_run_at<=now,
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if enr is None:
            db.rollback()
            return "not_due_or_locked"
        seq_id=enr.sequence_id
        # Fixed namespace plus globally unique integer sequence ID. Transaction
        # lock ends at commit/rollback, before any external callback.
        if db.execute(text("SELECT pg_catalog.pg_try_advisory_xact_lock(1095910227,:sid)"),
                      {"sid":seq_id}).scalar_one() is not True:
            db.rollback()
            return "quota_busy"
        sequence=db.get(CrmSequence,seq_id)
        business=db.get(Business,business_id)
        lead=db.execute(select(Lead).where(
            Lead.id==enr.entity_id,Lead.business_id==business_id,
        )).scalar_one_or_none() if enr.entity_type=="lead" else None
        if (sequence is None or sequence.business_id!=business_id or not sequence.is_active
                or business is None or business.deleted_at is not None or not business.owner_id
                or lead is None or lead.person_id is not None
                or lead.assigned_to_user_id not in (None,business.owner_id)
                or not isinstance(lead.mobile,str) or not lead.mobile.strip()
                or not _follow_up_enabled(db,business_id)):
            db.rollback()
            return "unsupported_or_ineligible"
        cap=sequence.sms_daily_cap
        if type(cap) is not int or cap<=0:
            db.rollback()
            return "invalid_cap"
        steps=db.execute(select(CrmSequenceStep).where(
            CrmSequenceStep.sequence_id==seq_id,
            CrmSequenceStep.step_order>enr.current_step_order,
        ).order_by(CrmSequenceStep.step_order,CrmSequenceStep.id).limit(2)).scalars().all()
        if (not steps or steps[0].action_type!="send_sms"
                or (len(steps)>1 and steps[0].step_order==steps[1].step_order)):
            db.rollback()
            return "unsupported_or_ineligible"
        step=steps[0]
        config=step.action_config
        template=(config.get("message") or config.get("text")) if isinstance(config,dict) else None
        if not isinstance(template,str) or not template.strip() or len(template)>1000:
            db.rollback()
            return "invalid_config"
        message=render_sequence_sms(template,{"name":lead.name,"company":lead.company_name,
                                             "mobile":lead.mobile,"code":lead.code})
        if not message or len(message)>1000:
            db.rollback()
            return "invalid_config"
        mobile=lead.mobile
        prior_order=enr.current_step_order
        next_order=step.step_order
        entity_id=lead.id
        following_delay=max(0,int(steps[1].delay_hours or 0)) if len(steps)>1 else None
        # Stable across day changes; day is recorded in sent_at at reservation.
        prefix=f"seq_sms_candidate:{seq_id}:"
        claim_key=f"{prefix}{enrollment_id}:{next_order}"
        existing=db.execute(select(CrmReminderDedup.id).where(
            CrmReminderDedup.business_id==business_id,CrmReminderDedup.entity_type=="lead",
            CrmReminderDedup.entity_id==entity_id,CrmReminderDedup.reminder_key==claim_key,
        )).scalar_one_or_none()
        if existing is not None:
            db.rollback()
            return "already_claimed"
        reserved_at=db.execute(text("SELECT pg_catalog.clock_timestamp() AT TIME ZONE 'UTC'")).scalar_one()
        day_start=reserved_at.replace(hour=0,minute=0,second=0,microsecond=0)
        reserved=db.scalar(select(func.count()).select_from(CrmReminderDedup).where(
            CrmReminderDedup.business_id==business_id,
            CrmReminderDedup.reminder_key.startswith(prefix,autoescape=True),
            CrmReminderDedup.sent_at>=day_start,
            CrmReminderDedup.sent_at<day_start+timedelta(days=1),
        ))
        if reserved>=cap:
            db.rollback()
            return "quota_exhausted"
        claim=db.execute(insert(CrmReminderDedup).values(
            business_id=business_id,entity_type="lead",entity_id=entity_id,
            reminder_key=claim_key,sent_at=reserved_at,
        ).on_conflict_do_nothing(index_elements=[
            "business_id","entity_type","entity_id","reminder_key",
        ]).returning(CrmReminderDedup.id)).scalar_one_or_none()
        if claim is None:
            db.rollback()
            return "already_claimed"
        if ready_status=="candidate_ready":
            from app.services.crm_sequence_processing_recovery_candidate import record_processing_claim
            record_processing_claim(db,business_id=business_id,enrollment_id=enrollment_id,
                sequence_id=seq_id,entity_id=entity_id,prior_order=prior_order,
                step_order=next_order,dedup_id=claim,action_type="send_sms")
        enr.status="processing"
        enr.next_run_at=None
        enr.last_error=None
        db.commit()
    except Exception:
        db.rollback()
        raise
    try:
        ok=dispatch(mobile,message) is True
    except Exception:
        ok=False
    finished=datetime.utcnow()
    values=dict(status="review_required",last_error="sms_outcome_unconfirmed")
    if ok:
        values=dict(status="completed" if following_delay is None else ready_status,
                    current_step_order=next_order,last_error=None,
                    completed_at=finished if following_delay is None else None,
                    next_run_at=None if following_delay is None else finished+timedelta(hours=following_delay))
    try:
        scope=(CrmSequenceEnrollment.id==enrollment_id,
               CrmSequenceEnrollment.business_id==business_id,
               CrmSequenceEnrollment.sequence_id==seq_id,
               CrmSequenceEnrollment.entity_type=="lead",
               CrmSequenceEnrollment.entity_id==entity_id,
               CrmSequenceEnrollment.status=="processing",
               CrmSequenceEnrollment.current_step_order==prior_order)
        current=db.execute(select(CrmSequenceEnrollment).where(*scope)
            .with_for_update().execution_options(populate_existing=True)).scalar_one_or_none()
        if current is None:
            raise RuntimeError("SMS outcome compare-and-set refused")
        marker=current.last_error
        requested=marker in {"cancel_requested:"+r for r in _SEQUENCE_CANCEL_REASONS.values()}
        if marker is not None and not requested:
            raise RuntimeError("Unknown SMS processing marker; outcome refused")
        if requested:
            reason=marker.split(":",1)[1]
            if ok:
                values=dict(status="cancelled",current_step_order=next_order,
                            completed_at=finished,next_run_at=None,last_error=reason)
            else:
                values=dict(status="review_required",next_run_at=None,
                            last_error="sms_outcome_unconfirmed_after_cancel:"+reason)
        result=db.execute(update(CrmSequenceEnrollment).where(*scope).values(**values))
        if result.rowcount!=1:
            raise RuntimeError("SMS outcome compare-and-set refused")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return ("cancelled_after_dispatch" if requested and ok else
            "reported_success" if ok else "review_required")



def tick_one_sequence_candidate(db: Session, *, business_id: int, enrollment_id: int,
                                notify_dispatch, sms_dispatch) -> str:
    """Route only an explicitly isolated, candidate_ready enrollment.

    Discovery is read-only; the selected handler revalidates its own step
    and locks the enrollment. Never adopt active legacy enrollments or
    finalize a missing/unsupported action by guessing.
    """
    from sqlalchemy import select

    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Unified sequence scheduler requires a fresh session")
    if any(type(v) is not int or v<=0 for v in (business_id,enrollment_id)):
        raise ValueError("Explicit positive sequence identity required")
    if not callable(notify_dispatch) or not callable(sms_dispatch):
        raise TypeError("Explicit isolated dispatch adapters required")
    from app.services.crm_sequence_lifecycle_candidate import candidate_can_run
    try:
        if not candidate_can_run(db,business_id):
            return "scheduler_disabled_or_locked"
        row=db.execute(select(CrmSequenceEnrollment.sequence_id,
            CrmSequenceEnrollment.current_step_order).where(
            CrmSequenceEnrollment.id==enrollment_id,
            CrmSequenceEnrollment.business_id==business_id,
            CrmSequenceEnrollment.status=="candidate_ready",
            CrmSequenceEnrollment.next_run_at<=datetime.utcnow(),
        )).one_or_none()
        if row is None:
            return "not_due_or_locked"
        actions=db.execute(select(CrmSequenceStep.step_order,CrmSequenceStep.action_type)
            .where(CrmSequenceStep.sequence_id==row.sequence_id,
                   CrmSequenceStep.step_order>row.current_step_order)
            .order_by(CrmSequenceStep.step_order,CrmSequenceStep.id).limit(2)).all()
        if not actions or (len(actions)>1 and actions[0].step_order==actions[1].step_order):
            return "unsupported_or_ineligible"
        action=actions[0].action_type
    finally:
        db.rollback()
    kwargs=dict(business_id=business_id,enrollment_id=enrollment_id,ready_status="candidate_ready")
    if action=="notify_assignee":
        return tick_notification_sequence_candidate(db,**kwargs,dispatch=notify_dispatch)
    if action=="create_task":
        return tick_task_sequence_candidate(db,**kwargs)
    if action=="update_lead_stage":
        return tick_lead_stage_sequence_candidate(db,**kwargs)
    if action=="update_deal_stage":
        return tick_deal_stage_sequence_candidate(db,**kwargs)
    if action=="send_sms":
        return tick_sms_sequence_candidate(db,**kwargs,dispatch=sms_dispatch)
    return "unsupported_or_ineligible"


def _schedule_sequence_refusal_candidate(db: Session, *, business_id: int,
                                         snapshot, outcome: str, selected_at: datetime) -> str:
    """Reschedule only an unchanged ready row; never reopen a committed claim."""
    from sqlalchemy import select

    if db.in_transaction() or db.new or db.dirty or db.deleted:
        raise RuntimeError("Sequence scheduling requires a fresh session")
    delays={"quota_busy":30,"closure_busy":30,"closure_cohort_conflict":900,
            "unsupported_or_ineligible":900,
            "invalid_config":1800,"invalid_cap":1800,
            "invalid_close_reason":1800,"transition_denied":1800}
    if outcome not in delays and outcome not in ("quota_exhausted","already_claimed","error"):
        return "not_applicable"
    from app.services.crm_sequence_lifecycle_candidate import candidate_can_run
    try:
        if not candidate_can_run(db,business_id):
            db.rollback()
            return "scheduler_disabled_or_locked"
        enr=db.execute(select(CrmSequenceEnrollment).where(
            CrmSequenceEnrollment.id==snapshot.id,
            CrmSequenceEnrollment.business_id==business_id,
            CrmSequenceEnrollment.sequence_id==snapshot.sequence_id,
            CrmSequenceEnrollment.entity_type==snapshot.entity_type,
            CrmSequenceEnrollment.entity_id==snapshot.entity_id,
            CrmSequenceEnrollment.current_step_order==snapshot.current_step_order,
            CrmSequenceEnrollment.next_run_at==snapshot.next_run_at,
            CrmSequenceEnrollment.last_error==snapshot.last_error,
            CrmSequenceEnrollment.status=="candidate_ready",
            CrmSequenceEnrollment.next_run_at<=datetime.utcnow(),
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalar_one_or_none()
        if enr is None:
            db.rollback()
            return "stale_or_locked"
        now=datetime.utcnow()
        if outcome in ("already_claimed","error"):
            # An existing claim or unknown exception must not become a retry.
            enr.status="review_required"
            enr.next_run_at=None
            enr.last_error="scheduler_"+outcome
            result="quarantined"
        else:
            if outcome=="quota_exhausted":
                next_day=selected_at.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
                # If midnight elapsed while processing the batch, avoid
                # postponing an already eligible next-day attempt by a day.
                enr.next_run_at=max(next_day,now+timedelta(seconds=30))
            else:
                enr.next_run_at=now+timedelta(seconds=delays[outcome])
            enr.last_error="scheduler_"+outcome
            result="rescheduled"
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def tick_sequence_batch_candidate(session_factory, *, business_id: int, limit: int=100,
                                  notify_dispatch, sms_dispatch) -> dict:
    """Bounded research batch; fresh transaction per enrollment.

    Skip currently locked rows during discovery. Known no-effect refusals
    receive bounded backoff; historical claims and unexpected errors are
    quarantined only if the original ready snapshot is unchanged.
    No legacy adoption, actual provider integration, or recurring job.
    """
    from sqlalchemy import select

    if type(business_id) is not int or business_id<=0 or type(limit) is not int or not 1<=limit<=500:
        raise ValueError("Explicit business and bounded batch size required")
    if not callable(notify_dispatch) or not callable(sms_dispatch):
        raise TypeError("Explicit isolated dispatch adapters required")
    selected_at=datetime.utcnow()
    with session_factory() as db:
        if db.in_transaction() or db.new or db.dirty or db.deleted:
            raise RuntimeError("Unified sequence scheduler requires a fresh session")
        from app.services.crm_sequence_lifecycle_candidate import candidate_can_run
        try:
            if not candidate_can_run(db,business_id):
                return dict(selected=0,outcomes={},scheduling={})
            rows=db.execute(select(CrmSequenceEnrollment.id,CrmSequenceEnrollment.sequence_id,
                CrmSequenceEnrollment.entity_type,CrmSequenceEnrollment.entity_id,
                CrmSequenceEnrollment.current_step_order,CrmSequenceEnrollment.next_run_at,
                CrmSequenceEnrollment.last_error).where(
                CrmSequenceEnrollment.business_id==business_id,
                CrmSequenceEnrollment.status=="candidate_ready",
                CrmSequenceEnrollment.next_run_at<=selected_at,
            ).order_by(CrmSequenceEnrollment.next_run_at,CrmSequenceEnrollment.id)
             .limit(limit).with_for_update(skip_locked=True)).all()
        finally:
            db.rollback()
    outcomes={}
    scheduling={}
    for row in rows:
        try:
            with session_factory() as db:
                result=tick_one_sequence_candidate(db,business_id=business_id,enrollment_id=row.id,
                    notify_dispatch=notify_dispatch,sms_dispatch=sms_dispatch)
        except Exception:
            # Do not replay a possibly committed dispatch or expose raw errors.
            result="error"
        outcomes[result]=outcomes.get(result,0)+1
        try:
            with session_factory() as db:
                disposition=_schedule_sequence_refusal_candidate(db,business_id=business_id,
                    snapshot=row,outcome=result,selected_at=selected_at)
        except Exception:
            disposition="schedule_error"
        if disposition!="not_applicable":
            scheduling[disposition]=scheduling.get(disposition,0)+1
    return dict(selected=len(rows),outcomes=outcomes,scheduling=scheduling)


def tick_sequences(db: Session) -> Dict[str, int]:
    """پردازش ثبت‌نام‌های سررسیده در توالی‌ها."""
    now = datetime.utcnow()
    stats = {"processed": 0, "completed": 0, "errors": 0}
    enrollments = (
        db.query(CrmSequenceEnrollment)
        .filter(
            CrmSequenceEnrollment.status == "active",
            CrmSequenceEnrollment.next_run_at.isnot(None),
            CrmSequenceEnrollment.next_run_at <= now,
        )
        .limit(500)
        .all()
    )
    for enr in enrollments:
        try:
            next_step = (
                db.query(CrmSequenceStep)
                .filter(
                    CrmSequenceStep.sequence_id == enr.sequence_id,
                    CrmSequenceStep.step_order > enr.current_step_order,
                )
                .order_by(CrmSequenceStep.step_order.asc())
                .first()
            )
            if not next_step:
                enr.status = "completed"
                enr.completed_at = now
                stats["completed"] += 1
                continue
            sequence = enr.sequence or db.get(CrmSequence, enr.sequence_id)
            if enr.entity_type == "deal" and sequence is not None and sequence.stop_on_close:
                deal = db.get(Deal, enr.entity_id)
                if deal is not None and deal.closed_at is not None:
                    enr.status = "cancelled"
                    enr.completed_at = now
                    enr.next_run_at = None
                    enr.last_error = "deal_closed"
                    continue
            outcome = _execute_sequence_step(db, enr, next_step)
            if outcome == "deferred":
                enr.next_run_at = now + timedelta(hours=1)
                enr.last_error = "sms_daily_cap"
                continue
            enr.current_step_order = next_step.step_order
            enr.last_error = None
            stats["processed"] += 1
            # زمان‌بندی گام بعدی
            following = (
                db.query(CrmSequenceStep)
                .filter(
                    CrmSequenceStep.sequence_id == enr.sequence_id,
                    CrmSequenceStep.step_order > enr.current_step_order,
                )
                .order_by(CrmSequenceStep.step_order.asc())
                .first()
            )
            if following:
                enr.next_run_at = now + timedelta(hours=int(following.delay_hours or 0))
            else:
                enr.status = "completed"
                enr.completed_at = now
                enr.next_run_at = None
                stats["completed"] += 1
        except Exception as e:
            stats["errors"] += 1
            enr.last_error = str(e)[:1000]
            logger.exception("tick_sequences enrollment=%s failed", enr.id)
    try:
        db.commit()
    except Exception:
        db.rollback()
    return stats


# ---------------------------------------------------------------------------
# یادآوری پیگیری، وظایف سررسید گذشته و نقض SLA
# ---------------------------------------------------------------------------

def _follow_up_enabled(db: Session, business_id: int) -> bool:
    # A reminder worker must not create settings or assume consent when
    # settings are absent. A database error aborts this job rather than
    # silently enabling delivery.
    from sqlalchemy import select

    return db.execute(
        select(BusinessCrmSettings.follow_up_notify_enabled)
        .where(BusinessCrmSettings.business_id == business_id)
    ).scalar_one_or_none() is True


def process_follow_up_reminders(db: Session, *, recovery=None) -> Dict[str, int]:
    """یادآوری پیگیری سرنخ/فرصت، وظایف سررسید گذشته و نقض SLA سرنخ."""
    now = datetime.utcnow()
    horizon = now + timedelta(hours=1)
    stats = {"follow_up": 0, "task_overdue": 0, "sla_breach": 0}

    # --- پیگیری سرنخ‌ها (تبدیل‌نشده و باز) ---
    lead_rows = (
        db.query(Lead)
        .filter(
            Lead.next_follow_up_at.isnot(None),
            Lead.next_follow_up_at <= horizon,
            Lead.person_id.is_(None),
        )
        .limit(500)
        .all()
    )
    for lead in lead_rows:
        if not _follow_up_enabled(db, lead.business_id):
            continue
        key = f"follow_up:{lead.next_follow_up_at.isoformat()}"
        target = _resolve_target_user_id(db, lead.business_id, lead.assigned_to_user_id)
        ok = _dispatch_reminder(
            db, reminder_key=key, recovery=recovery,
            user_id=target,
            event_key="crm.follow_up_due",
            title="یادآوری پیگیری سرنخ",
            message=f"زمان پیگیری سرنخ «{lead.name}» فرا رسیده است.",
            business_id=lead.business_id,
            entity_type="lead",
            entity_id=lead.id,
            deep_link=f"/business/{lead.business_id}/crm/leads/{lead.id}",
        )
        if ok:
            stats["follow_up"] += 1

    # --- پیگیری فرصت‌های فروش (باز) ---
    deal_rows = (
        db.query(Deal)
        .filter(
            Deal.next_follow_up_at.isnot(None),
            Deal.next_follow_up_at <= horizon,
            Deal.closed_at.is_(None),
        )
        .limit(500)
        .all()
    )
    for deal in deal_rows:
        if not _follow_up_enabled(db, deal.business_id):
            continue
        key = f"follow_up:{deal.next_follow_up_at.isoformat()}"
        target = _resolve_target_user_id(db, deal.business_id, deal.assigned_to_user_id)
        ok = _dispatch_reminder(
            db, reminder_key=key, recovery=recovery,
            user_id=target,
            event_key="crm.follow_up_due",
            title="یادآوری پیگیری فرصت فروش",
            message=f"زمان پیگیری فرصت فروش «{deal.title}» فرا رسیده است.",
            business_id=deal.business_id,
            entity_type="deal",
            entity_id=deal.id,
            deep_link=f"/business/{deal.business_id}/crm/deals/{deal.id}",
        )
        if ok:
            stats["task_overdue"] += 0
            stats["follow_up"] += 1

    # --- وظایف سررسید گذشته ---
    task_rows = (
        db.query(CrmActivity)
        .filter(
            CrmActivity.is_task.is_(True),
            CrmActivity.status == "open",
            CrmActivity.due_at.isnot(None),
            CrmActivity.due_at < now,
        )
        .limit(500)
        .all()
    )
    for task in task_rows:
        if not _follow_up_enabled(db, task.business_id):
            continue
        key = f"task_overdue:{task.due_at.isoformat()}"
        target = _resolve_target_user_id(db, task.business_id, task.assigned_to_user_id or task.created_by_user_id)
        ok = _dispatch_reminder(
            db, reminder_key=key, recovery=recovery,
            user_id=target,
            event_key="crm.task_overdue",
            title="وظیفه سررسید گذشته",
            message=f"وظیفه «{task.subject or task.code}» از موعد گذشته است.",
            business_id=task.business_id,
            entity_type="activity",
            entity_id=task.id,
            deep_link=(
                f"/business/{task.business_id}/crm/deals/{task.deal_id}"
                if task.deal_id
                else f"/business/{task.business_id}/crm/leads/{task.lead_id}"
                if task.lead_id
                else f"/business/{task.business_id}/crm/tasks"
            ),
        )
        if ok:
            stats["task_overdue"] += 1

    # --- نقض SLA سرنخ (اولین تماس انجام نشده) ---
    sla_rows = (
        db.query(Lead)
        .filter(
            Lead.sla_due_at.isnot(None),
            Lead.sla_due_at < now,
            Lead.first_touched_at.is_(None),
            Lead.person_id.is_(None),
        )
        .limit(500)
        .all()
    )
    for lead in sla_rows:
        if not _follow_up_enabled(db, lead.business_id):
            continue
        key = f"sla_breach:{lead.sla_due_at.isoformat()}"
        target = _resolve_target_user_id(db, lead.business_id, lead.assigned_to_user_id)
        ok = _dispatch_reminder(
            db, reminder_key=key, recovery=recovery,
            user_id=target,
            event_key="crm.lead_sla_breach",
            title="نقض SLA سرنخ",
            message=f"مهلت اولین تماس با سرنخ «{lead.name}» نقض شده است.",
            business_id=lead.business_id,
            entity_type="lead",
            entity_id=lead.id,
            deep_link=f"/business/{lead.business_id}/crm/leads/{lead.id}",
        )
        if ok:
            stats["sla_breach"] += 1

    try:
        db.commit()
    except Exception:
        db.rollback()
    return stats


def flag_stale_deals(db: Session, *, recovery=None) -> Dict[str, int]:
    """اعلان فرصت‌های راکد، جدا برای هر کسب‌وکاری که اعلان پیگیری را روشن کرده است."""
    now = datetime.utcnow()
    stats = {"stale": 0}
    settings_rows = (
        db.query(BusinessCrmSettings)
        .filter(BusinessCrmSettings.follow_up_notify_enabled.is_(True))
        .all()
    )
    for settings in settings_rows:
        stale_days = int(settings.stale_deal_days or 0)
        if stale_days <= 0:
            continue
        deals = (
            db.query(Deal)
            .filter(Deal.business_id == settings.business_id, Deal.closed_at.is_(None))
            .order_by(Deal.updated_at.asc())
            .limit(200)
            .all()
        )
        for deal in deals:
            try:
                reference = deal.stage_entered_at or deal.updated_at or deal.created_at
                if not reference:
                    continue
                if (now - reference).days < stale_days:
                    continue
                key = f"deal_stale:{deal.stage_id}"
                target = _resolve_target_user_id(db, deal.business_id, deal.assigned_to_user_id)
                ok = _dispatch_reminder(
                    db, reminder_key=key, recovery=recovery,
                    user_id=target,
                    event_key="crm.deal_stale",
                    title="فرصت فروش راکد",
                    message=f"فرصت فروش «{deal.title}» بیش از {stale_days} روز در یک مرحله باقی مانده است.",
                    business_id=deal.business_id,
                    entity_type="deal",
                    entity_id=deal.id,
                    deep_link=f"/business/{deal.business_id}/crm/deals/{deal.id}",
                )
                if ok:
                    stats["stale"] += 1
            except Exception:
                logger.exception("flag_stale_deals deal=%s failed", deal.id)

    try:
        db.commit()
    except Exception:
        logger.exception("flag_stale_deals commit failed")
        db.rollback()
    return stats
