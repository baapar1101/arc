#!/usr/bin/env python3
"""Derive Pashto from Persian FA strings for still-English app_ps.arb keys.

Uses ordered lexical substitutions (Afghan Pashto UI terms), preserving
Flutter placeholders copied from English.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from gen_ps_pro_strings import apply_glossary, protect_placeholders, restore_placeholders

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"
PH = re.compile(r"\{[^}]+\}")
ADMIN = (
    "aAdmin",
    "docStudio",
    "studioDesign",
    "aEmailSettings",
    "opEmail",
    "systemAdmin",
    "systemReport",
    "aSupportBillingStatsAdmin",
    "aDocumentMonetization",
    "aBusinessesListPage",
)

# Longest-first Persian/Dari → Pashto UI substitutions.
FA_PS: list[tuple[str, str]] = [
    ("پیش‌نمایش", "مخکتنه"),
    ("پیش نمایش", "مخکتنه"),
    ("بستن", "تړل"),
    ("نمایش", "ښودل"),
    ("ارسال", "لېږل"),
    ("باز کردن", "پرانیزل"),
    ("بارگذاری", "بارول"),
    ("کسب‌وکار", "سوداګرۍ"),
    ("کسب و کار", "سوداګرۍ"),
    ("سال مالی", "مالیه کال"),
    ("فاکتور", "فاکتور"),
    ("انبار", "ګدام"),
    ("گزارش‌ها", "راپورونه"),
    ("گزارش", "راپور"),
    ("تنظیمات", "تنظیمات"),
    ("کاربر", "کارن"),
    ("کاربران", "کاروونکي"),
    ("لطفاً", "مهرباني وکړئ"),
    ("لطفا", "مهرباني وکړئ"),
    ("خطا", "تېروتنه"),
    ("موفقیت", "بریالیتوب"),
    ("ویرایش", "سمول"),
    ("حذف", "ړنګول"),
    ("ذخیره", "ساتل"),
    ("لغو", "پرېښودل"),
    ("انتخاب", "ټاکل"),
    ("جستجو", "لټون"),
    ("افزودن", "زیاتول"),
    ("پرداخت", "تادیه"),
    ("دریافت", "ترلاسه"),
    ("فروش", "پلور"),
    ("خرید", "پیرود"),
    ("مالیات", "مالیه"),
    ("اشخاص", "اشخاص"),
    ("سند", "لاسوند"),
    ("اسناد", "لاسوندونه"),
    ("مبلغ", "مبلغ"),
    ("تاریخ", "نېټه"),
    ("وضعیت", "حالت"),
    ("تأیید", "تایید"),
    ("تایید", "تایید"),
    ("بارگذاری", "بارول"),
    ("ناموفق", "ناکام"),
    ("موفق", "بریالی"),
    ("می‌شود", "کېږي"),
    ("مي‌شود", "کېږي"),
    ("نمی‌شود", "نکېږي"),
    ("کنید", "کړئ"),
    ("کردن", "کول"),
    ("نیست", "نه دی"),
    ("است", "دی"),
    ("برای", "لپاره"),
    ("این", "دا"),
    ("آن", "هغه"),
    ("اگر", "که"),
    ("یا", "یا"),
    ("و ", "او "),
    ("از ", "له "),
    ("به ", "ته "),
    ("در ", "په "),
    ("با ", "سره "),
    ("یافت نشد", "ونه موندل شو"),
    ("یافت", "وموندل شو"),
    ("ایجاد", "جوړول"),
    ("شناسه", "پېژندنه"),
    ("شماره", "شمېره"),
    ("تعداد", "شمېر"),
    ("جدید", "نوی"),
    ("نام ", "نوم "),
    ("کد ", "کوډ "),
    ("روز", "ورځ"),
    ("نوع", "ډول"),
    ("قیمت", "بیه"),
    ("هزینه", "لګښت"),
    ("بدون", "پرته له"),
    ("همه", "ټول"),
    ("باید", "باید"),
    ("باشه", "وي"),
    ("باشد", "وي"),
    ("نشد", "نشو"),
    ("شده", "شوی"),
    ("شد", "شو"),
    ("پیش‌فرض", "تلواله"),
    ("پیش فرض", "تلواله"),
    ("اختیاری", "اختیاري"),
    ("قالب", "بڼه"),
    ("مانده", "پاتې"),
    ("اتصال", "نښلېدنه"),
    ("فایل", "فایل"),
    ("ثبت", "ثبت"),
    ("فعال", "فعال"),
    ("جمع", "مجموعه"),
    ("نرخ", "نرخ"),
    ("لینک", "لینک"),
    ("پیش‌فاکتور", "مخکینی فاکتور"),
    ("اشتراک‌گذاری", "شریکول"),
    ("برآورد", "اټکل"),
    ("انقضا", "پای"),
    ("سفارشی", "دودیز"),
    ("کاراکتر", "توری"),
    ("ثانیه", "ثانیه"),
    ("سافت‌فون", "سافټ‌فون"),
    ("داخلی", "داخلي"),
    ("پورت", "پورټ"),
    ("فعال بودن", "فعالوالی"),
    ("واحد", "واحد"),
]


def is_admin(key: str) -> bool:
    return any(key.startswith(p) for p in ADMIN)


def fa_to_ps(fa: str) -> str:
    protected, tokens = protect_placeholders(fa)
    out = protected
    for src, dst in sorted(FA_PS, key=lambda x: len(x[0]), reverse=True):
        out = out.replace(src, dst)
    out = restore_placeholders(out, tokens)
    return apply_glossary(out)


def main() -> None:
    with open(L10N / "app_en.arb", encoding="utf-8") as f:
        en = json.load(f)
    with open(L10N / "app_fa.arb", encoding="utf-8") as f:
        fa = json.load(f)
    with open(L10N / "app_ps.arb", encoding="utf-8") as f:
        ps = json.load(f)

    filled = 0
    for k, v in list(ps.items()):
        if k.startswith("@") or k not in en or is_admin(k):
            continue
        if not isinstance(v, str) or v != en[k] or not v.strip():
            continue
        fa_s = fa.get(k)
        if not isinstance(fa_s, str) or not fa_s.strip() or fa_s == en[k]:
            continue
        new = fa_to_ps(fa_s)
        # Keep EN placeholders if FA dropped them.
        en_ph = PH.findall(en[k])
        if en_ph and PH.findall(new) != en_ph:
            continue
        if new.strip() and new != en[k]:
            ps[k] = new
            filled += 1

    (L10N / "app_ps.arb").write_text(
        json.dumps(ps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"filled_from_fa": filled}))


if __name__ == "__main__":
    main()