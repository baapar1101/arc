"""
بلوک prompt زبان برای چت AI — هماهنگ‌سازی پاسخ و متن تحلیل/تفکر با زبان کاربر.
"""
from __future__ import annotations

import re
from typing import Optional

from app.core.i18n import SUPPORTED_LOCALES, canonical_locale

_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LATIN_WORD = re.compile(r"[a-zA-Z]{2,}")
_PASHTO_LETTERS = re.compile(r"[ټډړږښګڼۍ]")
_KURDISH_LETTERS = re.compile(r"[ێڵڕڤ]")
_TURKISH_LETTERS = re.compile(r"[ğüşıöçĞÜŞİÖÇ]")
_ARABIC_MARKERS = re.compile(r"[ةى]")

ARABIC_SCRIPT_LANGS = frozenset({"fa", "fa-AF", "ps", "ar", "ckb"})
CHAT_LANGUAGES = frozenset(SUPPORTED_LOCALES)

_LANGUAGE_LABELS = {
    "fa": "فارسی",
    "fa-AF": "دری",
    "ps": "پښتو",
    "ar": "العربية",
    "tr": "Türkçe",
    "ckb": "کوردی",
    "en": "English",
}

_THINKING_PLACEHOLDERS = {
    "fa": "در حال تحلیل داده‌ها و انتخاب گام بعدی…",
    "fa-AF": "در حال تحلیل داده‌ها و انتخاب گام بعدی…",
    "ps": "اومتوکې شنل کېږي او بل ګام ټاکل کېږي…",
    "ar": "جارٍ تحليل البيانات واختيار الخطوة التالية…",
    "tr": "Veriler analiz ediliyor ve sonraki adım seçiliyor…",
    "ckb": "داتا شیدەکرێت و هەنگاوی داهاتوو هەڵدەبژێردرێت…",
    "en": "Analyzing data and choosing the next step…",
}


def normalize_language_code(language: Optional[str]) -> str:
    if not language:
        return "fa"
    canonical = canonical_locale(language)
    if canonical in CHAT_LANGUAGES:
        return canonical
    return "fa"


def detect_message_language(text: Optional[str]) -> Optional[str]:
    """تشخیص زبان پیام. اسکریپت عربی به‌صورت پیش‌فرض فارسی نیست."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    arabic_chars = len(_ARABIC_SCRIPT.findall(stripped))
    latin_words = len(_LATIN_WORD.findall(stripped))
    if arabic_chars >= 2:
        if _PASHTO_LETTERS.search(stripped):
            return "ps"
        if _KURDISH_LETTERS.search(stripped):
            return "ckb"
        if _ARABIC_MARKERS.search(stripped) and not re.search(r"[پچژگ]", stripped):
            return "ar"
        return "fa"
    if latin_words >= 1 and arabic_chars == 0:
        if _TURKISH_LETTERS.search(stripped):
            return "tr"
        return "en"
    if latin_words >= 2 and arabic_chars < 2:
        if _TURKISH_LETTERS.search(stripped):
            return "tr"
        return "en"
    return None


def resolve_effective_chat_language(
    *,
    ctx_language: Optional[str] = None,
    preferred_language: Optional[str] = None,
    user_message: Optional[str] = None,
) -> str:
    """زبان مؤثر چت: متن آخرین پیام کاربر > ترجیح حافظه > locale درخواست."""
    from_message = detect_message_language(user_message)
    if from_message in CHAT_LANGUAGES:
        return from_message
    if preferred_language:
        pref = canonical_locale(preferred_language)
        if pref in CHAT_LANGUAGES:
            return pref
    return normalize_language_code(ctx_language)


def _label(lang: str) -> str:
    return _LANGUAGE_LABELS.get(lang, lang)


USER_VISIBLE_SPEECH_BLOCK = """
## گفتار قابل‌مشاهده (الزامی)

نام تابع‌ها در این پرامپت فقط برای انتخاب ابزار است. در هر متنی که کاربر می‌بیند — جملهٔ قبل از ابزار، استدلال و پاسخ نهایی — نام تابع و شناسهٔ عددی دیتابیس نیاید.

- کار را به زبان کاربر بگو. به‌جای search_persons بگو «لیست اشخاص را می‌گیرم». به‌جای get_person_balance بگو «ماندهٔ شخص را می‌خوانم». به‌جای search_invoices بگو «فاکتورها را می‌گیرم».
- کسب‌وکار را با نامش بگو، نه با شناسه.
- شخص را با نام مستعار (alias_name) بگو، نه با id.
- سند، فاکتور، رسید و چک را با شمارهٔ سند یا شمارهٔ فاکتور بگو، نه با شناسهٔ ردیف.
- کالا، انبار، صندوق و حساب بانکی را با نام بگو. کد حسابداری اگر خودش شمارهٔ قابل‌خواندن است مانعی ندارد.
- اگر نتیجه فقط شناسه دارد و نام یا شماره در آن نیست، شناسه را نشان نده و بگو آن مشخصه را نداری.
- شناسه را فقط داخل آرگومان ابزار به کار ببر.
""".strip()


def build_business_anchor(name: str | None) -> str:
    """معرفی کسب‌وکار برای مدل، بدون واداشتن او به گفتن شناسه."""
    title = (name or "").strip()
    if title:
        head = f"کسب‌وکار فعلی: {title}."
    else:
        head = "کسب‌وکار فعلی از همین گفت‌وگو مشخص است."
    return (
        f"\n\n{head}\n"
        "شناسه عددی این کسب‌وکار فقط برای فراخوانی ابزار است و در هیچ متنی که کاربر می‌بیند نیاید.\n"
        "نیازی به پرسیدن شناسه کسب‌وکار نیست؛ ابزارها روی همین کسب‌وکار اجرا می‌شوند."
    )


def build_language_context_prompt_block(language: str = "fa") -> str:
    """بلوک پویا per-request برای تأکید زبان مکالمه."""
    lang = normalize_language_code(language)
    label = _label(lang)
    if lang == "en":
        return """
## User language and reasoning display (mandatory — highest priority)

- **Current conversation language: English** (derived from the user's latest message when possible).
- All user-visible text must be in English: final answer, pre-tool narration, **reasoning/thinking**, step summaries, findings, and analysis-panel content.
- **Reasoning text is streamed live to the user** — write every reasoning token in English. Do not think in Persian or mix languages in the reasoning channel.
- Tool/API field names may stay English; explain results in English.
- If the user switches language in a later message, switch all output including reasoning to that language.
""".strip()
    if lang == "tr":
        return f"""
## Kullanıcı dili ve akıl yürütme gösterimi (zorunlu — en yüksek öncelik)

- **Geçerli konuşma dili: {label}**
- Kullanıcının gördüğü tüm metin {label} olmalıdır: nihai yanıt, araç anlatımı, **akıl yürütme/reasoning**, adım özetleri ve analiz paneli.
- **Reasoning metni canlı yayınlanır** — her token {label} olsun; dilleri karıştırma.
- API alan adları İngilizce kalabilir; açıklama {label} olsun.
""".strip()
    if lang == "ar":
        return f"""
## لغة المستخدم وعرض التفكير (إلزامي — أعلى أولوية)

- **لغة المحادثة الحالية: {label}**
- يجب أن يكون كل النص الظاهر للمستخدم بالعربية: الإجابة النهائية، السرد، **التفكير/الاستدلال**، ملخص الخطوات ولوحة التحليل.
- **نص التفكير يُعرض مباشرة** — اكتب كل توكن بالعربية ولا تخلط اللغات.
- أسماء حقول API يمكن أن تبقى بالإنجليزية؛ الشرح بالعربية.
""".strip()
    if lang == "ps":
        return f"""
## د کارن ژبه او د استدلال ښودنه (جبري — لوړ لومړیتوب)

- **اوسنۍ د خبرو ژبه: {label}**
- ټول د کارن لید وړ متن باید په پښتو وي: وروستی ځواب، روایت، **استدلال**، د پړاو لنډیزونه او د تحلیل پینل.
- **د استدلال متن ژوندی ښودل کېږي** — هر ټوکن په پښتو ولیکه.
- د API ساحې نومونه انګلیسي پاتې کېدای شي؛ تشریح پښتو وي.
""".strip()
    if lang == "ckb":
        return f"""
## زمانی بەکارهێنەر و پیشاندانی بیرکردنەوە (ناچاری — بەرزترین پێشینە)

- **زمانی ئێستای گفتوگۆ: {label}**
- هەموو دەقی بینراو دەبێت بە کوردی سۆرانی بێت: وەڵامی کۆتایی، گێڕانەوە، **بیرکردنەوە**، پوختەی هەنگاو و پانێڵی شیکاری.
- **دەقی بیرکردنەوە ڕاستەوخۆ پیشان دەدرێت** — هەر تۆکنێک بە کوردی بنووسە.
- ناوی خانەکانی API دەتوانێت ئینگلیزی بمێنێتەوە؛ ڕوونکردنەوە کوردی بێت.
""".strip()
    if lang == "fa-AF":
        return """
## زبان کاربر و نمایش تفکر (الزامی — بالاترین اولویت)

- **زبان مکالمهٔ فعلی: دری**
- تمام متن‌های قابل‌مشاهده باید به دری باشد: پاسخ نهایی، narration، **استدلال/تفکر**، خلاصهٔ مراحل، یافته‌ها و پنل تحلیل.
- **متن reasoning به‌صورت زنده نمایش داده می‌شود** — هر توکن تفکر را دری بنویس.
- نام فیلد API می‌تواند انگلیسی بماند؛ توضیح دری باشد.
""".strip()
    return """
## زبان کاربر و نمایش تفکر (الزامی — بالاترین اولویت)

- **زبان مکالمهٔ فعلی: فارسی** (در صورت امکان از آخرین پیام کاربر استخراج شده).
- تمام متن‌های قابل‌مشاهده باید فارسی باشد: پاسخ نهایی، narration، **استدلال/تفکر (reasoning)**، خلاصهٔ مراحل، یافته‌ها و پنل تحلیل.
- **متن reasoning به‌صورت زنده در UI نمایش داده می‌شود** — هر توکن تفکر را فارسی بنویس؛ تفکر یا استدلال انگلیسی ممنوع است.
- نام فیلد API می‌تواند انگلیسی بماند؛ توضیح و تحلیل فارسی باشد.
- اگر کاربر در پیام بعدی انگلیسی نوشت، همهٔ خروجی‌ها از جمله reasoning را انگلیسی کن.
""".strip()


def build_force_synthesis_user_content(
    language: str,
    explored_context: str,
) -> str:
    """پیام user برای نوبت اجباری سنتز پس از جمع شواهد."""
    lang = normalize_language_code(language)
    label = _label(lang)
    if lang == "en":
        return (
            "[force_synthesis]\n"
            "Based on the tool data below, write a direct, readable **English** "
            "final answer for the user. Do not call tools again:\n\n"
            + explored_context
        )
    if lang == "tr":
        return (
            "[force_synthesis]\n"
            f"Aşağıdaki araç verilerine göre kullanıcı için doğrudan, okunabilir bir **{label}** "
            "nihai yanıt yaz. Bir daha araç çağırma:\n\n"
            + explored_context
        )
    if lang == "ar":
        return (
            "[force_synthesis]\n"
            "استنادًا إلى بيانات الأدوات أدناه، اكتب إجابة نهائية مباشرة وواضحة **بالعربية**. "
            "لا تستدعِ أدوات مرة أخرى:\n\n"
            + explored_context
        )
    if lang == "ps":
        return (
            "[force_synthesis]\n"
            "د لاندې اوزار معلوماتو له مخې د کارن لپاره مستقیم، لوستل کېدونکی **پښتو** ځواب ولیکه. "
            "بیا اوزار مه وهه:\n\n"
            + explored_context
        )
    if lang == "ckb":
        return (
            "[force_synthesis]\n"
            "بەپێی داتای خوارەوە وەڵامێکی ڕاستەوخۆ و خوێنراوە بە **کوردی** بنووسە. "
            "ئامراز دووبارە مەخوازە:\n\n"
            + explored_context
        )
    dari = "دری" if lang == "fa-AF" else "فارسی"
    return (
        "[force_synthesis]\n"
        "بر اساس داده‌های زیر که از ابزارها جمع‌آوری شده، یک "
        f"پاسخ نهایی مستقیم، خوانا و **{dari}** برای کاربر بنویس. "
        "دیگر از فراخوانی ابزار استفاده نکن:\n\n"
        + explored_context
    )


def build_agent_synthesize_continue_message(language: str) -> str:
    """پیام continue وقتی متن planning است ولی شواهد جمع شده."""
    lang = normalize_language_code(language)
    if lang == "en":
        return (
            "[agent_synthesize]\n"
            "Based on the data already collected from tools, write a direct, "
            "readable final answer for the user. Do not plan or announce tool "
            "calls — deliver the answer now."
        )
    if lang == "tr":
        return (
            "[agent_synthesize]\n"
            "Toplanan araç verilerine göre kullanıcıya doğrudan, okunabilir "
            "nihai yanıtı yaz. Planlama veya yeni araç çağrısı yok."
        )
    if lang == "ar":
        return (
            "[agent_synthesize]\n"
            "استنادًا إلى البيانات المجمعة من الأدوات، اكتب إجابة نهائية مباشرة "
            "وواضحة. لا تخطط ولا تعلن استدعاء أدوات."
        )
    if lang == "ps":
        return (
            "[agent_synthesize]\n"
            "د راټولو شویو اوزار معلوماتو له مخې مستقیم ځواب ولیکه. "
            "نور پلان یا اوزار مه وهه."
        )
    if lang == "ckb":
        return (
            "[agent_synthesize]\n"
            "بەپێی داتای کۆکراوە وەڵامی کۆتایی ڕاستەوخۆ بنووسە. "
            "پلاندانان یان خواستنی ئامرازی تر مەکە."
        )
    return (
        "[agent_synthesize]\n"
        "بر اساس داده‌هایی که از ابزارها جمع شد، "
        "یک پاسخ نهایی مستقیم و خوانا برای کاربر "
        "بنویس. دیگر برنامه‌ریزی یا توضیح قصد "
        "فراخوانی ابزار نده."
    )


def build_history_summary_system_prompt(language: str = "fa") -> str:
    """system prompt خلاصهٔ تاریخچه — هم‌زبان مکالمه."""
    lang = normalize_language_code(language)
    label = _label(lang)
    if lang == "en":
        return (
            "Summarize the prior conversation between the user and the Hesabix "
            "accounting assistant in **English**. Keep only facts, numbers, "
            "preferences, sales/financial goals, and important decisions. "
            "At most 15 short bullets. Do not guess."
        )
    if lang == "tr":
        return (
            f"Önceki konuşmayı **{label}** olarak özetle. Yalnızca olgular, "
            "sayılar, tercihler, satış/finans hedefleri ve önemli kararları tut. "
            "En fazla 15 kısa madde. Tahmin etme."
        )
    if lang in ARABIC_SCRIPT_LANGS - {"fa", "fa-AF"}:
        return (
            f"مکالمهٔ قبلی را به زبان **{label}** خلاصه کن. "
            "فقط حقایق، اعداد، ترجیحات، اهداف فروش/مالی و تصمیم‌های مهم را نگه دار. "
            "حداکثر ۱۵ بولت کوتاه. از حدس زدن خودداری کن."
        )
    return (
        "توضیحات مکالمهٔ قبلی بین کاربر و دستیار حسابداری را به **فارسی** خلاصه کن. "
        "فقط حقایق، اعداد، ترجیحات، اهداف فروش/مالی و تصمیم‌های مهم را نگه دار. "
        "حداکثر ۱۵ بولت کوتاه. از حدس زدن خودداری کن."
    )


def visible_reasoning_markdown(reasoning_text: str, expected_language: str) -> str:
    """متن تفکر قابل‌نمایش برای UI — انگلیسیِ خام را برای زبان‌های غیرلاتین پنهان می‌کند."""
    text = (reasoning_text or "").strip()
    lang = normalize_language_code(expected_language)
    placeholder = _THINKING_PLACEHOLDERS.get(lang, _THINKING_PLACEHOLDERS["fa"])
    if lang not in ARABIC_SCRIPT_LANGS:
        return text or placeholder
    if not text:
        return placeholder
    detected = detect_message_language(text)
    latin_only = bool(_LATIN_WORD.search(text) and not _ARABIC_SCRIPT.search(text))
    if detected == "en" or (detected is None and latin_only):
        return placeholder
    return text


def reasoning_language_mismatch(
    reasoning_text: str,
    expected_language: str,
) -> bool:
    """آیا reasoning با زبان مورد انتظار ناهماهنگ است؟ (برای log/monitor)"""
    detected = detect_message_language(reasoning_text)
    if not detected or len((reasoning_text or "").strip()) < 24:
        return False
    expected = normalize_language_code(expected_language)
    if expected in {"fa", "fa-AF"} and detected == "fa":
        return False
    return detected != expected
