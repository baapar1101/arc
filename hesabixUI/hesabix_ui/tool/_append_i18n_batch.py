"""Append in-app, amount-to-words, and person-status ARB keys for all locales."""
from __future__ import annotations

import json
from pathlib import Path

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"


def append_keys(path: Path, keys: dict[str, object]) -> int:
    text = path.read_text(encoding="utf-8")
    existing = json.loads(text)
    added = {k: v for k, v in keys.items() if k not in existing}
    if not added:
        return 0
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    items = list(added.items())
    lines = []
    for idx, (k, v) in enumerate(items):
        comma = "," if idx < len(items) - 1 else ""
        lines.append(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}{comma}")
    path.write_text(head + "\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")
    return len(added)


EN = {
    "inAppBehaviorTitle": "In-app alert behavior",
    "inAppBehaviorSubtitle": "Controls banners and optional sounds when a new in-app notification arrives.",
    "inAppModeSilent": "Silent",
    "inAppModeSilentHint": "Banner without sound.",
    "inAppModeDnd": "Do not disturb",
    "inAppModeDndHint": "No banners or sounds until you change this mode.",
    "inAppSoundToggle": "Play sound for new alerts",
    "inAppSoundPickerLabel": "Alert tone",
    "inAppPreview": "Preview",
    "inAppWebSoundHint": "Some browsers block audio until you click or tap the page once.",
    "inAppSoundDefault": "Default (tone 1)",
    "inAppSoundToneP0": "Tone {p0}",
    "@inAppSoundToneP0": {"placeholders": {"p0": {"type": "String"}}},
    "inAppModeNormalHint": "Show a banner and optional sound.",
    "personStatusSettled": "Settled",
    "personStatusNoTransaction": "No transaction",
    "atwZero": "zero",
    "atwNegative": "negative",
    "atwAnd": "and",
    "atwHundredths": "hundredths",
    "atwHundred": "hundred",
    "atwOne": "one",
    "atwTwo": "two",
    "atwThree": "three",
    "atwFour": "four",
    "atwFive": "five",
    "atwSix": "six",
    "atwSeven": "seven",
    "atwEight": "eight",
    "atwNine": "nine",
    "atwTen": "ten",
    "atwEleven": "eleven",
    "atwTwelve": "twelve",
    "atwThirteen": "thirteen",
    "atwFourteen": "fourteen",
    "atwFifteen": "fifteen",
    "atwSixteen": "sixteen",
    "atwSeventeen": "seventeen",
    "atwEighteen": "eighteen",
    "atwNineteen": "nineteen",
    "atwTwenty": "twenty",
    "atwThirty": "thirty",
    "atwForty": "forty",
    "atwFifty": "fifty",
    "atwSixty": "sixty",
    "atwSeventy": "seventy",
    "atwEighty": "eighty",
    "atwNinety": "ninety",
    "atwH1": "one hundred",
    "atwH2": "two hundred",
    "atwH3": "three hundred",
    "atwH4": "four hundred",
    "atwH5": "five hundred",
    "atwH6": "six hundred",
    "atwH7": "seven hundred",
    "atwH8": "eight hundred",
    "atwH9": "nine hundred",
    "atwScale1": "thousand",
    "atwScale2": "million",
    "atwScale3": "billion",
    "atwScale4": "trillion",
    "atwScale5": "quadrillion",
    "atwScale6": "quintillion",
    "atwScale7": "sextillion",
    "atwScale8": "septillion",
}

FA = {
    "inAppBehaviorTitle": "رفتار هشدار درون‌برنامه‌ای",
    "inAppBehaviorSubtitle": "نحوهٔ نمایش و صدا هنگام رسیدن ناتیفیکیشن جدید.",
    "inAppModeSilent": "سکوت",
    "inAppModeSilentHint": "اعلان بدون صدا.",
    "inAppModeDnd": "مزاحم نشوید",
    "inAppModeDndHint": "تا تغییر حالت، هیچ اعلان یا صدایی نمایش داده نمی‌شود.",
    "inAppSoundToggle": "پخش صدا برای اعلان‌های جدید",
    "inAppSoundPickerLabel": "زنگ هشدار",
    "inAppPreview": "پیش‌پخش",
    "inAppWebSoundHint": "برخی مرورگرها تا اولین کلیک یا لمس روی صفحه، صدا را مسدود می‌کنند.",
    "inAppSoundDefault": "پیش‌فرض (زنگ ۱)",
    "inAppSoundToneP0": "زنگ {p0}",
    "@inAppSoundToneP0": {"placeholders": {"p0": {"type": "String"}}},
    "inAppModeNormalHint": "اعلان و در صورت انتخاب، صدا.",
    "personStatusSettled": "تسویه",
    "personStatusNoTransaction": "بدون تراکنش",
    "atwZero": "صفر",
    "atwNegative": "منفی",
    "atwAnd": "و",
    "atwHundredths": "صدم",
    "atwHundred": "صد",
    "atwOne": "یک",
    "atwTwo": "دو",
    "atwThree": "سه",
    "atwFour": "چهار",
    "atwFive": "پنج",
    "atwSix": "شش",
    "atwSeven": "هفت",
    "atwEight": "هشت",
    "atwNine": "نه",
    "atwTen": "ده",
    "atwEleven": "یازده",
    "atwTwelve": "دوازده",
    "atwThirteen": "سیزده",
    "atwFourteen": "چهارده",
    "atwFifteen": "پانزده",
    "atwSixteen": "شانزده",
    "atwSeventeen": "هفده",
    "atwEighteen": "هجده",
    "atwNineteen": "نوزده",
    "atwTwenty": "بیست",
    "atwThirty": "سی",
    "atwForty": "چهل",
    "atwFifty": "پنجاه",
    "atwSixty": "شصت",
    "atwSeventy": "هفتاد",
    "atwEighty": "هشتاد",
    "atwNinety": "نود",
    "atwH1": "یکصد",
    "atwH2": "دویست",
    "atwH3": "سیصد",
    "atwH4": "چهارصد",
    "atwH5": "پانصد",
    "atwH6": "ششصد",
    "atwH7": "هفتصد",
    "atwH8": "هشتصد",
    "atwH9": "نهصد",
    "atwScale1": "هزار",
    "atwScale2": "میلیون",
    "atwScale3": "میلیارد",
    "atwScale4": "بیلیون",
    "atwScale5": "بیلیارد",
    "atwScale6": "تریلیون",
    "atwScale7": "کواژیلیون",
    "atwScale8": "کوانتیلیون",
}

AR = {
    "inAppBehaviorTitle": "سلوك التنبيه داخل التطبيق",
    "inAppBehaviorSubtitle": "التحكم في الشريط والصوت عند وصول إشعار جديد.",
    "inAppModeSilent": "صامت",
    "inAppModeSilentHint": "شريط بلا صوت.",
    "inAppModeDnd": "عدم الإزعاج",
    "inAppModeDndHint": "لا شريط ولا صوت حتى تغيّر هذا الوضع.",
    "inAppSoundToggle": "تشغيل صوت للتنبيهات الجديدة",
    "inAppSoundPickerLabel": "نغمة التنبيه",
    "inAppPreview": "معاينة",
    "inAppWebSoundHint": "بعض المتصفحات تحجب الصوت حتى تنقر الصفحة مرة.",
    "inAppSoundDefault": "افتراضي (نغمة ١)",
    "inAppSoundToneP0": "نغمة {p0}",
    "@inAppSoundToneP0": {"placeholders": {"p0": {"type": "String"}}},
    "inAppModeNormalHint": "عرض شريط مع صوت اختياري.",
}

TR = {
    "inAppBehaviorTitle": "Uygulama içi uyarı davranışı",
    "inAppBehaviorSubtitle": "Yeni bildirim geldiğinde banner ve isteğe bağlı ses.",
    "inAppModeSilent": "Sessiz",
    "inAppModeSilentHint": "Sessiz banner.",
    "inAppModeDnd": "Rahatsız etme",
    "inAppModeDndHint": "Bu mod değişene kadar banner veya ses yok.",
    "inAppSoundToggle": "Yeni uyarılar için ses çal",
    "inAppSoundPickerLabel": "Uyarı sesi",
    "inAppPreview": "Önizleme",
    "inAppWebSoundHint": "Bazı tarayıcılar sayfaya bir kez tıklayana kadar sesi engeller.",
    "inAppSoundDefault": "Varsayılan (ton 1)",
    "inAppSoundToneP0": "Ton {p0}",
    "@inAppSoundToneP0": {"placeholders": {"p0": {"type": "String"}}},
    "inAppModeNormalHint": "Banner ve isteğe bağlı ses göster.",
}

PS = {
    "inAppBehaviorTitle": "د دننه اپ خبرتیا چلند",
    "inAppBehaviorSubtitle": "کله چې نوې خبرتیا راشي بینر او غږ کنټرولوي.",
    "inAppModeSilent": "چوپ",
    "inAppModeSilentHint": "بینر پرته له غږ.",
    "inAppModeDnd": "مه خفه کوه",
    "inAppModeDndHint": "تر دې چې حالت بدل کړئ بینر یا غږ نشته.",
    "inAppSoundToggle": "د نوو خبرتیاوو لپاره غږ وغږوه",
    "inAppSoundPickerLabel": "د خبرتیا زنگ",
    "inAppPreview": "مخکې کتل",
    "inAppWebSoundHint": "ځینې براوزرونه تر لومړي کلیک غږ بندوي.",
    "inAppSoundDefault": "تلواله (زنگ ۱)",
    "inAppSoundToneP0": "زنگ {p0}",
    "@inAppSoundToneP0": {"placeholders": {"p0": {"type": "String"}}},
    "inAppModeNormalHint": "بینر او اختیاري غږ وښیه.",
}

CKB = {
    "inAppBehaviorTitle": "ڕەفتاری ئاگاداری ناو بەرنامە",
    "inAppBehaviorSubtitle": "کاتێک ئاگاداری نوێ دێت بانەر و دەنگ کۆنتڕۆڵ دەکات.",
    "inAppModeSilent": "بێدەنگ",
    "inAppModeSilentHint": "بانەر بەبێ دەنگ.",
    "inAppModeDnd": "بێزارم مەکە",
    "inAppModeDndHint": "تا ئەم دۆخە بگۆڕیت بانەر یان دەنگ نییە.",
    "inAppSoundToggle": "بۆ ئاگاداری نوێ دەنگ لێبدە",
    "inAppSoundPickerLabel": "زەنگی ئاگاداری",
    "inAppPreview": "پێشبینین",
    "inAppWebSoundHint": "هەندێک وێبگەڕ تا یەکەم کلیک دەنگ دەگرن.",
    "inAppSoundDefault": "بنەڕەتی (زەنگی ١)",
    "inAppSoundToneP0": "زەنگی {p0}",
    "@inAppSoundToneP0": {"placeholders": {"p0": {"type": "String"}}},
    "inAppModeNormalHint": "بانەر و دەنگی دڵخواز پیشان بدە.",
}

for loc, keys in (
    ("en", EN),
    ("fa", FA),
    ("ar", AR),
    ("tr", TR),
    ("ps", PS),
    ("ckb", CKB),
):
    n = append_keys(L10N / f"app_{loc}.arb", keys)
    print(loc, n)
