"""تبدیل مارک‌داون پنل AI به متن تلگرام/بله."""
from __future__ import annotations

from app.services.messenger_ai_format import (
    MESSENGER_PARSE_MODE,
    format_ai_message_for_messenger,
    html_to_plain,
    messenger_plain_text,
    send_formatted_ai_text,
)

_SAMPLE = """درخواست شما لیست اشخاص کسب‌وکار ۶۲۶۲ است؛ با جست‌وجوی اشخاص در سیستم لیست را می‌گیرم.
بابک، وقت بخیر.

## خلاصه

از `search_persons` برای **کسب‌وکار ۶۲۶۲** (مرتب‌سازی بر اس **کد شخص**): **۱۹** طرف‌حساب، **۱** صفحه — منبع: خروجی همین ابزار، واحد مانده **ریال (IRR)**.

---

## جزئیات — لیست اشخاص

```table
{"title":"اشخاص کسب‌وکار 6262","columns":[{"key":"code","label":"کد","align":"right"},{"key":"name","label":"نام","align":"right"},{"key":"types","label":"نوع","align":"right"},{"key":"mobile","label":"موبایل","align":"right"},{"key":"balance","label":"مانده (ریال)","align":"right"},{"key":"status","label":"وضعیت","align":"right"},{"key":"id","label":"person_id","align":"right"}],"rows":[{"code":"1","name":"مبین امین","types":"مشتری","mobile":"09166564639","balance":"-6,531,250,000","status":"بدهکار","id":"164649"},{"code":"2","name":"حامی فرزندان آفتاب دامغان","types":"مشتری","mobile":"09123443297","balance":"0","status":"بالانس","id":"164787"},{"code":"5","name":"علی سروری","types":"مشتری","mobile":"—","balance":"0","status":"بدون تراکنش","id":"166760"}]}
```

**نکته:** در کدینگ اشخاص، کد **۹** و **۱** در این فهرست نیستند.

---

## ریسک / تفسیر کوتاه

- **۹** نفر با وضعیت **بدهکار** در لیست بالا دیده می‌شوند؛ فعلا تغییری انجام نده
"""


class _Provider:
    def __init__(self, *, fail_html: bool = False):
        self.sent: list[dict] = []
        self.fail_html = fail_html

    def send_text(self, chat_id, text, parse_mode=None, reply_markup=None):
        self.sent.append(
            {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": parse_mode,
                "reply_markup": reply_markup,
            }
        )
        if self.fail_html and parse_mode == MESSENGER_PARSE_MODE:
            return False
        return True


def test_panel_table_becomes_readable_cards():
    html = format_ai_message_for_messenger(_SAMPLE)
    plain = html_to_plain(html)

    assert "```table" not in html
    assert '"columns"' not in html
    assert "```" not in html
    assert "##" not in html
    assert "**" not in html
    assert "`search_persons`" not in html

    assert "<b>خلاصه</b>" in html
    assert "<code>search_persons</code>" in html
    assert "<b>کسب‌وکار ۶۲۶۲</b>" in html
    assert "<b>اشخاص کسب‌وکار 6262</b>" in html
    assert "<b>1. مبین امین</b>" in html
    assert "کد: 1" in html
    assert "موبایل: 09166564639" in html
    assert "مانده (ریال): -6,531,250,000" in html
    assert "وضعیت: بدهکار" in html
    assert "2. حامی فرزندان آفتاب دامغان" in html
    assert "علی سروری" in html
    assert "موبایل: —" not in html
    assert "• " in html
    assert "۹ نفر" in plain
    assert "────────" in html


def test_pipe_markdown_table_becomes_cards():
    raw = (
        "نتیجه:\n"
        "| نام | مبلغ |\n"
        "| --- | --- |\n"
        "| علی احمدی | ۱۵۰۰ |\n"
        "| شرکت الف | ۹۸۰ |\n"
    )
    html = format_ai_message_for_messenger(raw)
    assert "|" not in html
    assert "علی احمدی" in html
    assert "مبلغ: ۱۵۰۰" in html
    assert "شرکت الف" in html


def test_headers_array_table():
    raw = """```table
{"title":"۵ بدهکار برتر","headers":["نام","مانده"],"rows":[["علی احمدی",1500000],["شرکت الف",980000]]}
```"""
    html = format_ai_message_for_messenger(raw)
    assert "علی احمدی" in html
    assert "1,500,000" in html
    assert "شرکت الف" in html
    assert "```" not in html


def test_chart_becomes_labeled_list():
    raw = """گزارش:

```chart
{"type":"bar","title":"فروش ماهانه","labels":["فروردین","اردیبهشت"],"values":[1200000,980000],"unit":"ریال"}
```
"""
    html = format_ai_message_for_messenger(raw)
    assert "```chart" not in html
    assert "<b>فروش ماهانه (ریال)</b>" in html
    assert "• فروردین: 1,200,000" in html
    assert "• اردیبهشت: 980,000" in html


def test_html_special_chars_are_escaped():
    raw = 'نام **<script>** در `a<b>`\n```table\n{"headers":["نام"],"rows":[["علی & رضا"]]}\n```'
    html = format_ai_message_for_messenger(raw)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "a&lt;b&gt;" in html
    assert "علی &amp; رضا" in html


def test_unparseable_table_json_is_dropped():
    raw = "متن قبل\n```table\n{not-json\n```\nمتن بعد"
    html = format_ai_message_for_messenger(raw)
    assert "not-json" not in html
    assert "متن قبل" in html
    assert "متن بعد" in html


def test_table_row_cap():
    rows = [{"name": f"شخص {i}", "code": str(i)} for i in range(40)]
    import json

    raw = "```table\n" + json.dumps(
        {
            "title": "لیست",
            "columns": [
                {"key": "code", "label": "کد"},
                {"key": "name", "label": "نام"},
            ],
            "rows": rows,
        },
        ensure_ascii=False,
    ) + "\n```"
    html = format_ai_message_for_messenger(raw)
    assert "شخص 0" in html
    assert "شخص 29" in html
    assert "شخص 30" not in html
    assert "و 10 ردیف دیگر" in html


def test_send_uses_html_parse_mode_and_keeps_buttons_on_last_chunk():
    provider = _Provider()
    ok = send_formatted_ai_text(
        provider,
        99,
        _SAMPLE,
        reply_markup={"inline_keyboard": [[{"text": "x"}]]},
    )
    assert ok is True
    assert provider.sent
    assert all(item["parse_mode"] == MESSENGER_PARSE_MODE for item in provider.sent)
    assert provider.sent[-1]["reply_markup"] is not None
    if len(provider.sent) > 1:
        assert all(item["reply_markup"] is None for item in provider.sent[:-1])
    joined = "\n".join(item["text"] for item in provider.sent)
    assert "مبین امین" in joined
    assert "```table" not in joined


def test_send_falls_back_to_plain_when_html_rejected():
    provider = _Provider(fail_html=True)
    ok = send_formatted_ai_text(provider, 1, "## خلاصه\nاز `search_persons`")
    assert ok is True
    assert provider.sent[0]["parse_mode"] == MESSENGER_PARSE_MODE
    assert provider.sent[1]["parse_mode"] is None
    assert "<b>" not in provider.sent[1]["text"]
    assert "خلاصه" in provider.sent[1]["text"]
    assert "search_persons" in provider.sent[1]["text"]


def test_plain_helper_strips_tags():
    plain = messenger_plain_text("## عنوان\n**پررنگ**")
    assert "<" not in plain
    assert "عنوان" in plain
    assert "پررنگ" in plain
