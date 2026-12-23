from app.services.voice.voice_speak import voice_utterance


def test_voice_speaks_the_summary_not_the_tool_narration():
	raw = (
		"درخواست شما بدهی است. ابتدا ابزار را پیدا می‌کنم.\n"
		"اسکیمای `get_creditors_report` در کاتالوگ مجاز نبود.\n"
		"گزارش را دوباره فراخوانی می‌کنم.\n\n"
		"بابک،\n\n"
		"## خلاصه\n"
		"فقط ۲ بدهی قابل پرداخت دیده می‌شود. جمع مبلغ ۵۰٬۰۰۰ ریال است.\n\n"
		"## یافته‌ها\n"
		"جدول طولانی که نباید خوانده شود.\n"
	)
	uttered = voice_utterance(raw)
	assert "ابزار" not in uttered.speak
	assert "get_creditors_report" not in uttered.speak
	assert "یافته" not in uttered.display
	assert "جدول طولانی" not in uttered.speak
	assert "۲ بدهی" in uttered.speak
	assert "۵۰٬۰۰۰ ریال" in uttered.display


def test_voice_drops_leading_progress_when_there_is_no_heading():
	raw = "گزارش را می‌گیرم.\n\nمانده صندوق ۱۲ میلیون ریال است."
	uttered = voice_utterance(raw)
	assert uttered.speak.startswith("مانده صندوق")
	assert "می‌گیرم" not in uttered.speak
	assert uttered.offer_delivery is False


def test_voice_speaks_only_the_first_two_sentences():
	raw = "بیست کار باز است. همه معوق هستند. جدول کامل روی صفحه است. فایل هم ساخته شد."
	uttered = voice_utterance(raw)
	assert uttered.speak == "بیست کار باز است. همه معوق هستند."
	assert "فایل هم ساخته شد" in uttered.display


def test_voice_keeps_a_table_on_screen_and_speaks_the_summary():
	raw = (
		"## خلاصه\n"
		"دو ردیف بدهی.\n\n"
		"| نام | مبلغ |\n"
		"| --- | --- |\n"
		"| الف | ۱۰۰۰ |\n"
	)
	uttered = voice_utterance(raw)
	assert "دو ردیف" in uttered.speak
	assert "الف" not in uttered.speak
	assert "|" not in uttered.speak
	assert "| نام |" in uttered.display
	assert uttered.offer_delivery is True
