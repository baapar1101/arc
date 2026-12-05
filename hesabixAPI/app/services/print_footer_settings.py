"""پاورقی PDF مشترک از تنظیمات عمومی چاپ (business_print_settings.document_type=all)."""

from __future__ import annotations

import datetime
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from adapters.db.models.business_print_settings import BusinessPrintSettings
from app.core.export_i18n import export_translator
from app.core.i18n import apply_format


def get_default_print_footer_flags(db: Session, business_id: int) -> Tuple[bool, bool]:
    row = (
        db.query(BusinessPrintSettings)
        .filter(
            BusinessPrintSettings.business_id == business_id,
            BusinessPrintSettings.document_type == "all",
        )
        .first()
    )
    if row is None:
        return (True, True)
    return (
        bool(getattr(row, "show_footer_print_time", True)),
        bool(getattr(row, "show_footer_preparer", True)),
    )


def build_print_meta_footer_line(
    db: Session,
    business_id: int,
    *,
    now: datetime.datetime,
    preparer_name: Optional[str],
    is_fa: bool,
    calendar_type: str,
    locale: str | None = None,
) -> str:
    """همان الگوی فاکتور تک‌صفحه: زمان چاپ | تهیه‌کننده."""
    from app.core.datetime_utils import format_generated_at_for_pdf

    _, tr = export_translator(locale, is_fa)
    show_t, show_p = get_default_print_footer_flags(db, business_id)
    parts: list[str] = []
    if show_t:
        cal = "jalali" if calendar_type == "jalali" else "gregorian"
        printed_at_str = format_generated_at_for_pdf(business_id, cal)
        if printed_at_str:
            footer_label = tr.t("UI_PRINTED_AT", default="Printed at")
            parts.append(f"{footer_label}: {printed_at_str}")
    name = (preparer_name or "").strip()
    if show_p and name:
        preparer_label = tr.t("UI_PREPARED_BY", default="Prepared by")
        parts.append(f"{preparer_label}: {name}")
    return " | ".join(parts)


def build_generated_at_pdf_footer(
    db: Session,
    business_id: int,
    *,
    formatted_generated_at: str,
    preparer_name: Optional[str],
    is_fa: bool,
    locale: str | None = None,
) -> str:
    """برای لیست‌ها و گزارش‌ها: «تولید شده در …» و اختیاری تهیه‌کننده."""
    _, tr = export_translator(locale, is_fa)
    show_t, show_p = get_default_print_footer_flags(db, business_id)
    parts: list[str] = []
    ts = (formatted_generated_at or "").strip()
    if show_t and ts:
        parts.append(apply_format(tr.t("UI_GENERATED_AT_TS", default="Generated at {ts}"), ts=ts))
    name = (preparer_name or "").strip()
    if show_p and name:
        pl = tr.t("UI_PREPARED_BY", default="Prepared by")
        parts.append(f"{pl}: {name}")
    return " | ".join(parts)


def build_report_title_and_time_footer(
    db: Session,
    business_id: int,
    *,
    title: str,
    time_part: str,
    preparer_name: Optional[str],
    is_fa: bool,
    locale: str | None = None,
) -> str:
    """مثل «عنوان گزارش • زمان» به‌همراه تهیه‌کننده."""
    _, tr = export_translator(locale, is_fa)
    show_t, show_p = get_default_print_footer_flags(db, business_id)
    t = (title or "").strip()
    tp = (time_part or "").strip()
    core_parts: list[str] = []
    if t:
        core_parts.append(t)
    if show_t and tp:
        core_parts.append(tp)
    head = " • ".join(core_parts) if core_parts else ""
    name = (preparer_name or "").strip()
    if show_p and name:
        pl = tr.t("UI_PREPARED_BY", default="Prepared by")
        return f"{head} | {pl}: {name}" if head else f"{pl}: {name}"
    return head


def merge_document_code_footer_with_meta(
    *,
    base_footer: str,
    meta_line: str,
) -> str:
    b = (base_footer or "").strip()
    m = (meta_line or "").strip()
    if b and m:
        return f"{b} | {m}"
    return b or m
