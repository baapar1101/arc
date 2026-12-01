"""Shared inventory of leader-only scheduled jobs.

Imports are lazy so the scheduler can validate its configuration before loading
business services. Intervals preserve the existing API startup behavior.
"""
from importlib import import_module

JOBS = {
    "notification_outbox": ("app.services.notification_processor", "background_loop", (30,)),
    "task_notifications": ("app.services.task_notification_service", "task_notification_background_loop", (300,)),
    "sepidar_import": ("app.services.sepidar_import_service", "sepidar_import_background_loop", ()),
    "quick_sale_outbox": ("app.services.quick_sale_invoice_job_service", "quick_sale_invoice_outbox_loop", (0.5,)),
    "storage_cleanup": ("app.services.storage_background_jobs", "storage_cleanup_loop", (24,)),
    "storage_subscription": ("app.services.storage_background_jobs", "storage_subscription_check_loop", (6,)),
    "document_monetization": ("app.services.document_monetization_jobs", "document_monetization_loop", (10,)),
    "document_finalize": ("app.services.document_monetization_background_jobs", "document_monetization_finalize_periods_loop", (24,)),
    "tax_inquiry": ("app.services.tax_background_jobs", "tax_auto_inquiry_loop", (30,)),
    "ai_quota_reset": ("app.services.ai_background_jobs", "ai_quota_reset_loop", (24,)),
    "ai_chat_cleanup": ("app.services.ai_background_jobs", "ai_chat_cleanup_loop", (24,)),
    "ai_subscription": ("app.services.ai_background_jobs", "ai_subscription_check_loop", (6,)),
    "ai_eval": ("app.services.ai_background_jobs", "ai_eval_schedule_loop", (60,)),
    "announcement_retention": ("app.services.announcement_retention_jobs", "announcement_read_retention_loop", (24,)),
    "monitoring_metrics": ("app.services.monitoring_background_jobs", "monitoring_metrics_collection_loop", (60,)),
    "monitoring_status": ("app.services.monitoring_background_jobs", "monitoring_service_status_check_loop", (120,)),
    "expired_businesses": ("app.services.business_background_jobs", "check_expired_deleted_businesses_loop", (24,)),
    "membership_expiry": ("app.services.business_membership_background_jobs", "revoke_expired_business_memberships_loop", (60,)),
    "workflow_automation": ("app.services.workflow.workflow_background_jobs", "workflow_automation_background_loop", (60,)),
    "crm_automation": ("app.services.crm_background_jobs", "crm_automation_background_loop", (60,)),
    "office_automation": ("app.services.oa_background_jobs", "oa_automation_background_loop", (300,)),
    "customer_club": ("app.services.customer_club_background_jobs", "customer_club_background_loop", (300,)),
    "support_sla": ("app.services.support.support_background_jobs", "support_sla_breach_check_loop", (300,)),
    "support_subscription": ("app.services.support.support_background_jobs", "support_subscription_status_loop", (600,)),
    "fx_global_rates": ("app.services.fx_rate_background_jobs", "fx_global_rates_fetch_loop", (60,)),
    "fx_auto_sync": ("app.services.fx_auto_sync_background_jobs", "fx_auto_sync_loop", (60,)),
    "hscript_schedule": ("app.services.hscript_schedule_background_jobs", "hscript_schedule_loop", (60,)),
}

# Moderation has a separate local file lock and in-flight recovery semantics.
# It must be migrated independently, rather than automatically enabled here.
INLINE_MODERATION = ("app.workers.notification_moderation_worker", "run_worker_loop", (60,))


def resolve_jobs(names):
    """Resolve all callables before starting any task."""
    resolved = []
    for name in names:
        module, function, args = JOBS[name]
        resolved.append((name, getattr(import_module(module), function), args))
    return resolved
