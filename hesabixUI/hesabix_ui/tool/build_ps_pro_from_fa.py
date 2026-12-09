#!/usr/bin/env python3
"""Build ps_pro_strings.json: Afghan Pashto UI from en (placeholders) + fa (wording)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from gen_ps_pro_strings import GLOSSARY_SUBS, apply_glossary

SRC = Path("/tmp/pro_missing.json")
CHECKPOINT = Path("/tmp/ps_pro_checkpoint.json")
OUT = Path(__file__).resolve().parent / "ps_pro_strings.json"

PH_RE = re.compile(r"\{[^}]+\}")

# Longest-first Persian → Afghan Pashto (inventory / procurement UI).
FA_PS: list[tuple[str, str]] = [
    ("شناسه‌های تأییدکنندگان به ترتیب، با ویرگول", "د تایید کوونکي کاروونکي پیژندپاڼې په ترتیب سره، د کامې په واسطه جلا شوي"),
    ("شناسه تأییدکنندگان، با ویرگول", "د تایید کوونکي کارونکي پیژندپاڼې، د کامې په واسطه جلا شوي"),
    ("در انتظار تأیید", "د تایید په تمه"),
    ("تأیید همین حالا", "همدا اوس تایید کړئ"),
    ("تأیید و ثبت تعهد", "تایید او ژمنه ثبتول"),
    ("جانشین تأییدکننده", "د تایید استازی"),
    ("مسیر تأیید", "د تایید لاره"),
    ("وزن مؤثر", "پلي شوی وزن"),
    ("مقدار پذیرفته", "منل شوی مقدار"),
    ("انتخاب برنده", "برنده ټاکل"),
    ("دلیل انتخاب", "د ټاکنې دلیل"),
    ("بازگشت به فهرست", "لیست ته بېرته"),
    ("مدرک جدید", "نوی سند اضافه کړئ"),
    ("قلم جدید", "نوې کرښه اضافه کړئ"),
    ("پیوست", "نښلن"),
    ("مانده", "شتون"),
    ("پیشنهاد", "وړاندیز"),
    ("افزایش بودجه", "د بودیجې زیاتوالی"),
    ("ردیف بودجه", "د بودیجې کرښه"),
    ("بودجه اجباری", "بودیجه اړینه ده"),
    ("انتقال بودجه", "د بودیجې لیږد"),
    ("هشدار بودجه", "د بودیجې خبرداری"),
    ("لغو مقدار باز", "خلاص مقدار لغوه کول"),
    ("لغو رویداد", "پیښه لغوه کول"),
    ("قراردادهای رو به انقضا", "په ۳۰ ورځو کې پای ته رسېدونکي قراردادونه"),
    ("شناسه سند پرداخت هسته", "د اصلي تادیې لاسوند پېژندپاڼه"),
    ("مراکز هزینه", "د لګښت مرکزونه"),
    ("مرکز هزینه", "د لګښت مرکز"),
    ("ساخت درخواست", "درخواست جوړول"),
    ("تبدیل به سفارش", "امر جوړول"),
    ("متن جلسه", "د کمیټې یادښتونه"),
    ("کالا/خدمت", "توکی/خدمت"),
    ("کالاها و خدمات", "توکي او خدمات"),
    ("کالا", "توکی"),
    ("کالاه", "توکي"),
    ("محصول", "توکی"),
    ("انبار", "ګدام"),
    ("موجودی", "موجودي"),
    ("فاکتور", "فاکتور"),
    ("سفارش", "امر"),
    ("سفارش‌ها", "امرونه"),
    ("تأمین‌کننده", "عرضه کوونکی"),
    ("تأمین کننده", "عرضه کوونکی"),
    ("مشتری", "پیرودونکی"),
    ("تامین‌کننده", "عرضه کوونکی"),
    ("خرید", "پیرود"),
    ("فروش", "پلور"),
    ("پیرود", "پیرود"),
    ("مقدار", "مقدار"),
    ("مبلغ", "مبلغ"),
    ("قیمت", "قیمت"),
    ("بودجه", "بودیجه"),
    ("قرارداد", "قرارداد"),
    ("قراردادها", "قراردادونه"),
    ("پروژه", "پروژه"),
    ("پروژه‌های", "پروژې"),
    ("تولید", "تولید"),
    ("تدارکات", "تدارکات"),
    ("رسید", "رسید"),
    ("حواله", "ګدام لاسوند"),
    ("انبارها", "ګدامونه"),
    ("ویژگی", "ځانګړتیا"),
    ("ویژگی‌های", "ځانګړتیاوې"),
    ("دسته", "کټګورۍ"),
    ("دسته‌ها", "کټګورۍ"),
    ("زیردسته", "فرعي کټګورۍ"),
    ("بارگذاری", "بارول"),
    ("در حال بارگذاری", "په بارولو کې"),
    ("خطا در", "تېروتنه په"),
    ("خطا", "تېروتنه"),
    ("لطفاً", "مهرباني وکړئ"),
    ("شناسه", "پېژندپاڼه"),
    ("کد", "کوډ"),
    ("نام", "نوم"),
    ("عنوان", "سرلیک"),
    ("تاریخ", "نېټه"),
    ("روز", "ورځ"),
    ("هفته", "اونۍ"),
    ("ماه", "میاشت"),
    ("سال", "کال"),
    ("مجموع", "مجموعه"),
    ("تأیید", "تایید"),
    ("ثبت", "ثبتول"),
    ("حذف", "حذف"),
    ("ویرایش", "سمون"),
    ("افزودن", "اضافه کول"),
    ("جست‌وجو", "لټون"),
    ("جستجو", "لټون"),
    ("انتخاب", "ټاکل"),
    ("فعال‌سازی", "فعالول"),
    ("غیرفعال", "غیرفعال"),
    ("اختیاری", "اختیاري"),
    ("الزامی", "اړین"),
    ("اجباری", "اړین"),
    ("موفقیت", "بریالیتوب"),
    ("با موفقیت", "په بریالیتوب سره"),
    ("آیا", "ایا"),
    ("اطمینان دارید", "ډاډه یاست"),
    ("نیست", "نشته"),
    ("هنوز", "تر اوسه"),
    ("هیچ", "هیڅ"),
    ("همه", "ټول"),
    ("فقط", "یوازې"),
    ("برای", "د"),
    ("برای مشاهده", "د کتلو لپاره"),
    ("دسترسی", "لاسرسی"),
    ("مجوز", "اجازه"),
    ("تنظیمات", "تنظیمات"),
    ("داشبورد", "ډشبورډ"),
    ("استعلام", "بیعت پوښتنه"),
    ("درخواست", "درخواست"),
    ("درخواست‌ها", "درخواستونه"),
    ("پیش‌فاکتور", "مخکینۍ فاکتور"),
    ("پیشنهاد خرید", "بیا پیرود وړاندیز"),
    ("نقطه سفارش", "بیا امر نقطه"),
    ("بارکد", "بارکوډ"),
    ("سریال", "سریال"),
    ("ضریب تبدیل", "بدلون ضریب"),
    ("زمان تحویل", "رسولو وخت"),
    ("مالیات", "مالیه"),
    ("تخفیف", "تخفیف"),
    ("طرف تجاری", "سوداګریز لوری"),
    ("شخص", "شخص"),
    ("کاربر", "کارونکی"),
    ("فایل", "فایل"),
    ("پیوست‌ها", "نښلنونه"),
    ("علت", "دلیل"),
    ("دلیل", "دلیل"),
    ("نوع", "ډول"),
    ("وضعیت", "حالت"),
    ("توضیحات", "توضیحات"),
    ("یادداشت", "یادښت"),
    ("مثال", "بېلګه"),
    ("حداقل", "لږترلږه"),
    ("حداکثر", "ډېرترډېر"),
    ("بیشتر از", "څخه زیات"),
    ("نمی‌تواند", "نشي کولی"),
    ("باید", "باید"),
    ("عدد", "عدد"),
    ("صحیح", "بشپړ"),
    ("معتبر", "معتبر"),
    ("منفی", "منفي"),
    ("فعال", "فعال"),
    ("غیرفعال‌سازی", "غیرفعالول"),
    ("فرمول", "فورمول"),
    ("مواد", "مواد"),
    ("مصرف", "مصرف"),
    ("خروجی", "محصولات"),
    ("لات", "لات"),
    ("بچ", "بیچ"),
    ("انقضا", "پای ته رسېدنه"),
    ("تولیدشده", "تولید شوی"),
    ("برنامه", "پروګرام"),
    ("اولویت", "لومړیتوب"),
    ("نسخه", "نسخه"),
    ("کپی", "کاپي"),
    ("اکسل", "اکسل"),
    ("قالب", "کينډۍ"),
    ("ردیف", "کرښه"),
    ("ردیف‌های", "کرښې"),
    ("جدول", "جدول"),
    ("فیلتر", "فیلټر"),
    ("خروجی", "صادرول"),
    ("واحد", "واحد"),
    ("واحده", "واحدونه"),
    ("گرم", "ګرام"),
    ("کیلوگرم", "کیلوګرام"),
    ("لیتر", "لیتر"),
    ("متر", "متر"),
    ("ثانیه", "ثانیه"),
    ("دقیقه", "دقیقه"),
    ("ساعت", "ساعت"),
    ("نیم", "نیم"),
    ("نیم ", "نیمه "),
    (" و ", " او "),
    ("،", "،"),
    ("؟", "؟"),
    ("۔", "."),
    ("\u200c", ""),  # ZWNJ cleanup
]

# Keys in checkpoint with known-good fixes over machine output.
CHECKPOINT_OVERRIDES: dict[str, str] = {
    "procAmountP0P1": "مبلغ {p0} — {p1}",
    "procAmountP0ThisNoticeIsNotAnAccountingDocument": "مبلغ {p0}. دا خبرتیا د حسابداري لاسوند نده.",
    "procAward": "برنده ټاکل",
    "procAwardReason": "د ټاکنې دلیل",
    "procBackToTheList": "لیست ته بېرته",
    "procAvailableP0": "شتون {p0}",
    "procAddDocument": "نوی سند اضافه کړئ",
    "procApprove": "تایید",
}


def fa_to_ps_base(fa: str) -> str:
    out = fa
    for fa_part, ps_part in sorted(FA_PS, key=lambda x: len(x[0]), reverse=True):
        out = out.replace(fa_part, ps_part)
    return out


def align_placeholders(en: str, ps: str) -> str:
    en_ph = PH_RE.findall(en)
    if not en_ph:
        return ps
    ps_ph = PH_RE.findall(ps)
    if en_ph == ps_ph:
        return ps
    # Replace ps placeholders in order with en placeholders when counts match.
    if len(ps_ph) == len(en_ph):
        for old, new in zip(ps_ph, en_ph):
            ps = ps.replace(old, new, 1)
        return ps
    # Strip all placeholders from ps and re-insert from en by splitting en on placeholders.
    text_only = PH_RE.sub("", en)
    # Simple fallback: translate structure from en parts
    parts = re.split(r"(\{[^}]+\})", en)
    if len(parts) > 1:
        rebuilt: list[str] = []
        for part in parts:
            if PH_RE.fullmatch(part or ""):
                rebuilt.append(part)
            elif part:
                # use fa-derived pashto chunk if we have full fa sentence — skip
                rebuilt.append(part)
        if PH_RE.findall("".join(rebuilt)) == en_ph:
            return "".join(rebuilt)
    return ps


def en_fa_to_ps(en: str, fa: str) -> str:
    ps = fa_to_ps_base(fa)
    ps = apply_glossary(ps)
  # English fragments in fa (accept, conditional, etc.)
    for pat, repl in GLOSSARY_SUBS:
        ps = pat.sub(repl, ps)
    ps = align_placeholders(en, ps)
    # Ensure every en placeholder appears in ps
    en_ph = PH_RE.findall(en)
    for ph in en_ph:
        if ph not in ps:
            # append missing at end as last resort
            ps = ps.replace(ph, ph) if ph in en else f"{ps} {ph}".strip()
    # If still missing, rebuild from en template with fa_to_ps on static segments
    if PH_RE.findall(en) != PH_RE.findall(ps):
        parts = re.split(r"(\{[^}]+\})", en)
        seg_ps: list[str] = []
        fa_parts = re.split(r"(\{[^}]+\})", fa)
        fa_static = [p for p in fa_parts if not PH_RE.fullmatch(p or "")]
        fi = 0
        for part in parts:
            if PH_RE.fullmatch(part or ""):
                seg_ps.append(part)
            elif part:
                chunk = fa_static[fi] if fi < len(fa_static) else part
                fi += 1
                seg_ps.append(apply_glossary(fa_to_ps_base(chunk)))
        ps = "".join(seg_ps)
    return ps


def translate_from_en_only(en: str) -> str:
    """Fallback when fa is empty or conversion failed."""
    return apply_glossary(en)


def main() -> None:
    with open(SRC, encoding="utf-8") as f:
        src = json.load(f)

    overrides: dict[str, str] = {}
    if CHECKPOINT.exists():
        overrides = json.load(open(CHECKPOINT, encoding="utf-8"))

    keys = sorted(src.keys())
    out: dict[str, str] = {}

    for key in keys:
        en = src[key]["en"]
        fa = src[key].get("fa", en)
        if key in CHECKPOINT_OVERRIDES:
            ps = CHECKPOINT_OVERRIDES[key]
        elif key in overrides and not overrides[key].strip().startswith("بازگشت"):
            ps = overrides[key]
            ps = align_placeholders(en, apply_glossary(ps))
        else:
            ps = en_fa_to_ps(en, fa)
        out[key] = ps

    bad: list[str] = []
    for key in keys:
        en = src[key]["en"]
        if PH_RE.findall(en) != PH_RE.findall(out[key]):
            bad.append(key)

    # Fix placeholder mismatches: force en placeholder tokens into output
    for key in bad:
        en = src[key]["en"]
        en_ph = PH_RE.findall(en)
        ps = out[key]
        # remove wrong braces from ps
        ps_clean = PH_RE.sub("", ps)
        parts = re.split(r"(\{[^}]+\})", en)
        rebuilt: list[str] = []
        static_i = 0
        static_chunks = [p for p in parts if not PH_RE.fullmatch(p or "")]
        for part in parts:
            if PH_RE.fullmatch(part or ""):
                rebuilt.append(part)
            elif part:
                if static_i < len(static_chunks):
                    chunk_en = static_chunks[static_i]
                    static_i += 1
                    fa = src[key].get("fa", "")
                    # map static en fragment to fa fragment heuristically
                    if chunk_en in en and fa:
                        idx = en.index(chunk_en)
                        fa_frag = fa[idx : idx + len(chunk_en)] if len(fa) >= idx + len(chunk_en) else chunk_en
                    else:
                        fa_frag = chunk_en
                    rebuilt.append(apply_glossary(fa_to_ps_base(fa_frag)))
                else:
                    rebuilt.append(apply_glossary(fa_to_ps_base(part)))
        candidate = "".join(rebuilt)
        if PH_RE.findall(en) == PH_RE.findall(candidate):
            out[key] = candidate
        else:
            # last resort: english with glossary on product terms
            out[key] = translate_from_en_only(en)

    bad = [k for k in keys if PH_RE.findall(src[k]["en"]) != PH_RE.findall(out[k])]

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "count": len(out),
                "placeholder_mismatches": bad,
                "placeholder_mismatch_count": len(bad),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()