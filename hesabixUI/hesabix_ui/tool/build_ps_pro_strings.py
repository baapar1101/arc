#!/usr/bin/env python3
"""Build ps_pro_strings.json: Afghan Pashto for pro_* keys (from en/fa in pro_missing.json)."""
from __future__ import annotations

import json
import re
from pathlib import Path

SRC = Path("/tmp/pro_missing.json")
OUT = Path(__file__).resolve().parent / "ps_pro_strings.json"

PH_RE = re.compile(r"\{[^}]+\}")

# Longest phrases first (Persian business copy from fa → Afghan Pashto UI style).
_PHRASES: list[tuple[str, str]] = [
    ("کالا/خدمت", "توکي/خدمات"),
    ("کالاها و خدمات", "توکي او خدمات"),
    ("کالا و خدمات", "توکي او خدمات"),
    ("کالا/خدمت", "توکي/خدمات"),
    ("ویژگی‌های کالا و خدمات", "د توکو او خدماتو ځانګړتیاوې"),
    ("باندل‌های کالا", "د توکو بنډلونه"),
    ("سفارش‌های تولید", "د تولید امرونه"),
    ("محصولات فیزیکی", "فزیکي توکي"),
    ("فقط کالاهای با موجودی", "یوازې توکي چې موجودي لري"),
    ("فقط کالاهایی که موجودی آن‌ها کنترل می‌شود", "یوازې هغه توکي چې موجودي یې کنټرولېږي"),
    ("فقط کالاهای با قیمت پایه", "یوازې توکي چې بنسټیزه بیه لري"),
    ("فقط کالاهایی که قیمت پایه دارند", "یوازې هغه توکي چې بنسټیزه بیه لري"),
    ("شناسه کالا", "د توکي پېژند"),
    ("نام کالا", "د توکي نوم"),
    ("عکس کالا", "د توکي انځور"),
    ("کپی کالا با موفقیت ثبت شد", "د توکي کاپي په بریالیتوب سره ثبت شوه"),
    ("کالا/خدمت با موفقیت حذف شد", "توکی/خدمت په بریالیتوب سره حذف شو"),
    ("پیش‌فاکتور", "مخکینۍ فاکتور"),
    ("اطلاعات کلی", "عمومي معلومات"),
    ("موجودی کالا در انبارها", "د توکي موجودي په ګدامونو کې"),
    ("بازرگانی و قیمت", "سوداګري او بیه"),
    ("حواله انبار", "ګدام لاسوند"),
    ("حوالهٔ انبار", "ګدام لاسوند"),
    ("طرف تجاری", "سوداګریز طرف"),
    ("ارز پایه", "بنسټیز ارز"),
    ("میانگین موزون", "وزني اوسط"),
    ("تأمین‌کننده", "عرضه کوونکی"),
    ("تأمین‌کنندگان", "عرضه کوونکي"),
    ("تأمین", "عرضه"),
    ("در حال بارگذاری", "په بارولو کې"),
    ("در حال دریافت", "په ترلاسه کولو کې"),
    ("بارگذاری مجدد", "بیا بارول"),
    ("داده‌ای نیست", "معلومات نشته"),
    ("خطا در", "تېروتنه په"),
    ("با موفقیت", "په بریالیتوب سره"),
    ("لطفاً", "مهرباني وکړئ"),
    ("آیا از حذف", "ایا تاسو ډاډه یاست چې حذف کړئ"),
    ("اطمینان دارید", "ډاډه یاست"),
    ("وارد کنید", "ولیکئ"),
    ("انتخاب کنید", "وټاکئ"),
    ("جستجو", "پلټنه"),
    ("جست‌وجو", "پلټنه"),
    ("افزودن", "اضافه کول"),
    ("ویرایش", "سمول"),
    ("حذف", "حذف"),
    ("ثبت شد", "ثبت شو"),
    ("ثبت نشده", "ثبت شوی نه دی"),
    ("موجودی", "موجودي"),
    ("انبار", "ګدام"),
    ("انبارها", "ګدامونه"),
    ("کالاها", "توکي"),
    ("کالای", "د توکي"),
    ("کالا", "توکی"),
    ("محصول", "توکی"),
    ("محصولات", "توکي"),
    ("فاکتور", "فاکتور"),
    ("خرید", "پیرود"),
    ("فروش", "پلور"),
    ("قیمت", "بیه"),
    ("مقدار", "مقدار"),
    ("مبلغ", "مبلغ"),
    ("تخفیف", "تخفیف"),
    ("مالیات", "مالیه"),
    ("مالیاتی", "مالی"),
    ("بودجه", "بودیجه"),
    ("سفارش", "امر"),
    ("سفارش‌ها", "امرونه"),
    ("درخواست", "غوښتنه"),
    ("درخواست‌ها", "غوښتنې"),
    ("قرارداد", "قرارداد"),
    ("قراردادها", "قراردادونه"),
    ("قراردادی", "قرارداد"),
    ("تولید", "تولید"),
    ("پروژه", "پروژه"),
    ("پروژه‌های", "پروژې"),
    ("ویژگی", "ځانګړتیا"),
    ("ویژگی‌های", "ځانګړتیاوې"),
    ("دسته", "کټګوري"),
    ("دسته‌ها", "کټګورۍ"),
    ("زیردسته", "فرعي کټګوري"),
    ("همه دسته‌ها", "ټولې کټګورۍ"),
    ("تأیید", "تایید"),
    ("تأییدشده", "تاییدشوي"),
    ("مدیر", "مدیر"),
    ("کاربر", "کارن"),
    ("شخص", "شخص"),
    ("مشتری", "پیرودونکی"),
    ("تامین‌کننده", "عرضه کوونکی"),
    ("رسید", "رسید"),
    ("پذیرفته", "منل شوی"),
    ("مردود", "ردشوي"),
    ("پیشنهاد", "وړاندیز"),
    ("استعلام", "استعلام"),
    ("مناقصه", "مناقصه"),
    ("روز", "ورځ"),
    ("هفته", "اونۍ"),
    ("ماه", "میاشت"),
    ("سال", "کال"),
    ("انتخاب", "ټاکل"),
    ("فعال", "فعال"),
    ("غیرفعال", "غیرفعال"),
    ("الزامی", "اړین"),
    ("اختیاری", "اختیاري"),
    ("نیست", "نشته"),
    ("هیچ", "هیڅ"),
    ("هنوز", "لا تر اوسه"),
    ("ابتدا", "لومړی"),
    ("دوباره", "بیا"),
    ("مجدد", "بیا"),
    ("تنظیمات", "تنظیمات"),
    ("ثبت", "ثبت"),
    ("کد", "کوډ"),
    ("شناسه", "پېژند"),
    ("نام", "نوم"),
    ("عنوان", "سرلیک"),
    ("توضیحات", "توضیحات"),
    ("یادداشت", "یادښت"),
    ("پیوست", "ضمیمه"),
    ("فایل", "فایل"),
    ("قالب", "قالب"),
    ("اکسل", "اکسل"),
    ("پیش‌فرض", "تلواله"),
    ("سیستم", "سیستم"),
    ("اکنون", "اوس"),
    ("بعداً", "وروسته"),
    ("انجام شد", "ترسره شو"),
    ("ممنوع", "منع"),
    ("بله/خیر", "هو/نه"),
    ("خیر", "نه"),
    ("بله", "هو"),
    ("مثال:", "بېلګه:"),
    ("مانده", "پاتې"),
    ("جمع", "مجموع"),
    ("کل", "ټول"),
    ("حداقل", "لږترلږه"),
    ("حداکثر", "اعظمي"),
    ("سقف", "سقف"),
    ("کسر", "کسر"),
    ("تحویل", "سپارنه"),
    ("پرداخت", "تادیه"),
    ("کیفیت", "کیفیت"),
    ("امتیاز", "نمره"),
    ("رتبه", "رتبه"),
    ("واحد", "واحد"),
    ("واحد سازمانی", "سازماني واحد"),
    ("مرکز هزینه", "د لګښت مرکز"),
    ("پروژه جدید", "نوې پروژه"),
    ("داشبورد", "ډشبورډ"),
    ("Excel", "اکسل"),
    ("PDF", "PDF"),
    ("HTTPS", "HTTPS"),
    ("FEFO", "FEFO"),
    ("BOM", "BOM"),
    ("WIP", "WIP"),
    ("QC", "QC"),
    ("RFQ", "RFQ"),
    ("FIFO", "FIFO"),
]

# Per-key fixes where fa→ps heuristics are insufficient (keyed by localization key).
_KEY_OVERRIDES: dict[str, str] = {
    "productsAndServices": "توکي/خدمات",
    "product": "توکی",
    "productType": "توکی",
    "productsServicesTab": "توکي او خدمات",
    "productImportHowToBody": (
        "۱) قالب ډاونلوډ کړئ.\n"
        "۲) یوازې د توکو پاڼه ډک کړئ؛ نورې پاڼې موجودې ارزښتونه لیست کوي.\n"
        "۳) نمونې کرښه سم یا حذف کړئ.\n"
        "۴) لومړی ازموینه وګورئ، بیا واقعي راوړنه وکړئ."
    ),
    "productImportHint": (
        "داخلي پېژند اړین نه دی. د کټګورۍ لاره له قالب څخه ولیکئ لکه "
        "«مواد اولیه > پلاستیک». د تازه کولو پر مهال خالي ځای معنی لري چې هغه ساحه مه بدلوئ."
    ),
    "productPhotoCameraSecureContext": (
        "د کیمرا کارولو لپاره Hesabix د HTTPS له لارې پرانیزئ، یا یو فایل وټاکئ."
    ),
    "productCommercialPricingNoAccessHint": (
        "د دې ټب لیدو لپاره د فاکتورونو د لیدلو اجازه اړینه ده. له خپل مدیر څخه invoices.view وغواړئ."
    ),
    "procGoodsOrService": "goods یا service",
    "procOrderOrInvoice": "order یا invoice",
    "procAcceptConditionalOrReject": "accept، conditional یا reject",
    "procSmallStandardOrEnterprise": "small، standard یا enterprise",
    "procProspectiveReviewApprovedSuspendedOrEnded": "prospective، review، approved، suspended یا ended",
    "procRfqOrTender": "rfq یا tender",
    "procurementPluginInactive": (
        "د پېر او تدارکاتو پلگین په دې سوداګرۍ کې فعال نه دی."
    ),
    "productPublicCatalogSubtitle": (
        "کله چې فعال وي، د کټالوګ پروفایل ساحې (لنډیز، مسلکي کتنه، مشخصات، اړیکه) "
        "د عامه کټالوګ API له لارې د عرضې شبکې ته ښکاره کېږي."
    ),
}


def fa_to_ps(fa: str) -> str:
    out = fa
    for src, dst in _PHRASES:
        out = out.replace(src, dst)
    return out


def split_by_ph(text: str) -> list[str]:
    return re.split(r"(\{[^}]+\})", text)


def convert_entry(key: str, entry: dict[str, str]) -> str:
    if key in _KEY_OVERRIDES:
        return _KEY_OVERRIDES[key]
    en = entry["en"]
    fa = entry.get("fa", en)
    # Convert fa body; preserve placeholders from English order.
    en_parts = split_by_ph(en)
    fa_parts = split_by_ph(fa)
    if len(en_parts) == len(fa_parts) and PH_RE.findall(en) == PH_RE.findall(fa):
        out_parts: list[str] = []
        for ep, fp in zip(en_parts, fa_parts, strict=True):
            if PH_RE.fullmatch(ep or ""):
                out_parts.append(ep)
            else:
                segment = fp if fp.strip() else ep
                out_parts.append(fa_to_ps(segment))
        return "".join(out_parts)
    return fa_to_ps(fa)


def main() -> None:
    with open(SRC, encoding="utf-8") as f:
        src = json.load(f)

    out: dict[str, str] = {}
    bad_ph: list[str] = []
    for key in sorted(src):
        entry = src[key]
        ps = convert_entry(key, entry)
        if PH_RE.findall(entry["en"]) != PH_RE.findall(ps):
            bad_ph.append(key)
            # Force placeholders from English template
            ps = entry["en"]
            for ph in PH_RE.findall(entry["en"]):
                ps = ps  # noqa: B023 — fallback below
            parts = split_by_ph(entry["en"])
            rebuilt = []
            fa = entry.get("fa", "")
            fa_parts = split_by_ph(fa)
            if len(parts) == len(fa_parts):
                for ep, fp in zip(parts, fa_parts, strict=True):
                    rebuilt.append(ep if PH_RE.fullmatch(ep or "") else fa_to_ps(fp))
                ps = "".join(rebuilt)
            if PH_RE.findall(entry["en"]) != PH_RE.findall(ps):
                ps = entry["en"]  # last resort keep en (should not happen)
        out[key] = ps

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    still_bad = [k for k in sorted(src) if PH_RE.findall(src[k]["en"]) != PH_RE.findall(out[k])]
    report = {
        "count": len(out),
        "required": len(src),
        "all_keys_present": len(out) == len(src),
        "placeholder_mismatches": still_bad,
        "placeholder_ok_count": len(out) - len(still_bad),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()