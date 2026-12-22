from app.core.i18n import (
	SUPPORTED_LOCALES,
	canonical_locale,
	catalog_language,
	negotiate_locale,
	Translator,
)


def test_canonical_locale_aliases():
	assert canonical_locale("fa-IR") == "fa"
	assert canonical_locale("fa_AF") == "fa-AF"
	assert canonical_locale("prs") == "fa-AF"
	assert canonical_locale("ar-SA") == "ar"
	assert canonical_locale("tr-TR") == "tr"
	assert canonical_locale("ps-AF") == "ps"
	assert canonical_locale("ckb-IQ") == "ckb"
	assert canonical_locale("en-US") == "en"


def test_negotiate_locale_does_not_collapse_dari_to_fa():
	assert negotiate_locale("fa-AF,en;q=0.8") == "fa-AF"
	assert negotiate_locale("fa-IR") == "fa"
	assert negotiate_locale("ps,fa;q=0.8") == "ps"
	assert negotiate_locale("ar") == "ar"
	assert negotiate_locale("tr") == "tr"
	assert negotiate_locale("ckb") == "ckb"
	assert negotiate_locale("de,fr") == "en"


def test_supported_locales_include_new_languages():
	for code in ("fa", "fa-AF", "ps", "ar", "tr", "ckb", "en"):
		assert code in SUPPORTED_LOCALES


def test_catalog_language_underscore():
	assert catalog_language("fa-AF") == "fa_AF"
	assert catalog_language("ckb") == "ckb"


def test_translator_falls_back_for_missing_key():
	tr = Translator("tr")
	assert tr.locale == "tr"
	assert tr.t("OK") in {"OK", "Tamam"}


def test_row_number_label_is_distinct_from_boolean_no():
	assert Translator("fa").t("UI_ROW_NUMBER") == "ردیف"
	assert Translator("fa").t("UI_NO") == "خیر"
	assert Translator("fa-AF").t("UI_ROW_NUMBER") == "ردیف"
	assert Translator("en").t("UI_ROW_NUMBER") == "No."
	assert Translator("en").t("UI_NO") == "No"
	assert Translator("ar").t("UI_ROW_NUMBER") == "م"
	assert Translator("ar").t("UI_NO") == "لا"
