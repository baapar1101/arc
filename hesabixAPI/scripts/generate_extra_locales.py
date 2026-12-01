#!/usr/bin/env python3
"""Generate gettext catalogs for fa-AF, ps, ar, tr, and ckb from the English PO."""
from __future__ import annotations

import os

from babel.messages.catalog import Catalog, Message
from babel.messages.pofile import read_po, write_po

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EN_PO = os.path.join(_ROOT, "locales", "en", "LC_MESSAGES", "messages.po")
_FA_PO = os.path.join(_ROOT, "locales", "fa", "LC_MESSAGES", "messages.po")

# msgid → {lang: msgstr}. Missing keys keep the English msgstr so catalogs are complete.
TRANSLATIONS: dict[str, dict[str, str]] = {
    "OK": {"ar": "حسنًا", "tr": "Tamam", "ps": "ښه", "ckb": "باشە"},
    "HTTP_ERROR": {
        "ar": "فشل الطلب",
        "tr": "İstek başarısız",
        "ps": "غوښتنه ناکامه شوه",
        "ckb": "داواکاری سەرکەوتوو نەبوو",
    },
    "VALIDATION_ERROR": {
        "ar": "خطأ في التحقق",
        "tr": "Doğrulama hatası",
        "ps": "د تایید تېروتنه",
        "ckb": "هەڵەی پشتڕاستکردنەوە",
    },
    "BANK_ACCOUNT_NOT_FOUND": {
        "ar": "حساب البنك غير موجود",
        "tr": "Banka hesabı bulunamadı",
        "ps": "بانکي حساب ونه موندل شو",
        "ckb": "هەژماری بانک نەدۆزرایەوە",
    },
    "BANK_ACCOUNT_CREATED": {
        "ar": "تم إنشاء حساب البنك بنجاح",
        "tr": "Banka hesabı oluşturuldu",
        "ps": "بانکي حساب جوړ شو",
        "ckb": "هەژماری بانک دروست کرا",
    },
    "BANK_ACCOUNT_UPDATED": {
        "ar": "تم تحديث حساب البنك بنجاح",
        "tr": "Banka hesabı güncellendi",
        "ps": "بانکي حساب تازه شو",
        "ckb": "هەژماری بانک نوێکرایەوە",
    },
    "BANK_ACCOUNT_DELETED": {
        "ar": "تم حذف حساب البنك بنجاح",
        "tr": "Banka hesabı silindi",
        "ps": "بانکي حساب ړنګ شو",
        "ckb": "هەژماری بانک سڕایەوە",
    },
    "FORBIDDEN": {
        "ar": "الوصول مرفوض",
        "tr": "Erişim reddedildi",
        "ps": "لاسرسی رد شوه",
        "ckb": "دەستگەیشتن ڕەتکرایەوە",
    },
    "DOCUMENT_NOT_FOUND": {
        "ar": "المستند غير موجود",
        "tr": "Belge bulunamadı",
        "ps": "لاسوند ونه موندل شو",
        "ckb": "بەڵگەنامە نەدۆزرایەوە",
    },
    "INVOICE_CREATED": {
        "ar": "تم إنشاء الفاتورة بنجاح",
        "tr": "Fatura oluşturuldu",
        "ps": "پته جوړه شوه",
        "ckb": "پسوولە دروست کرا",
    },
    "INVOICE_UPDATED": {
        "ar": "تم تحديث الفاتورة بنجاح",
        "tr": "Fatura güncellendi",
        "ps": "پته تازه شوه",
        "ckb": "پسوولە نوێکرایەوە",
    },
    "INVOICE_DELETED": {
        "ar": "تم حذف الفاتورة بنجاح",
        "tr": "Fatura silindi",
        "ps": "پته ړنګه شوه",
        "ckb": "پسوولە سڕایەوە",
    },
    "INVOICE": {"ar": "فاتورة", "tr": "Fatura", "ps": "پته", "ckb": "پسوولە"},
    "INVOICE_LIST": {
        "ar": "قائمة الفواتير",
        "tr": "Fatura listesi",
        "ps": "د پتو لست",
        "ckb": "لیستی پسوولەکان",
    },
    "FIELD_REQUIRED": {
        "ar": "الحقل مطلوب",
        "tr": "Alan zorunlu",
        "ps": "دا ډګر اړین دی",
        "ckb": "ئەم خانەیە پێویستە",
    },
    "INVALID_EMAIL": {
        "ar": "عنوان البريد غير صالح",
        "tr": "Geçersiz e-posta",
        "ps": "ناسم برېښنالیک",
        "ckb": "ئیمەیڵی نادروست",
    },
    "INVALID_CREDENTIALS": {
        "ar": "بيانات الدخول غير صحيحة.",
        "tr": "Kimlik bilgileri geçersiz.",
        "ps": "پیژندنه ناسمه ده.",
        "ckb": "زانیاری چوونەژوورەوە هەڵەیە.",
    },
    "INVALID_CAPTCHA": {
        "ar": "رمز التحقق غير صالح.",
        "tr": "Geçersiz doğrulama kodu.",
        "ps": "د کیپچا کوډ ناسم دی.",
        "ckb": "کۆدی پشتڕاستکردنەوە هەڵەیە.",
    },
    "ACCOUNT_DISABLED": {
        "ar": "حسابك معطّل.",
        "tr": "Hesabınız devre dışı.",
        "ps": "ستاسو حساب غیر فعال دی.",
        "ckb": "هەژمارەکەت ناچالاکە.",
    },
    "EMAIL_IN_USE": {
        "ar": "البريد مستخدم مسبقًا.",
        "tr": "E-posta zaten kullanılıyor.",
        "ps": "برېښنالیک دمخه کارول شوی.",
        "ckb": "ئیمەیڵ پێشتر بەکارهاتووە.",
    },
    "MOBILE_IN_USE": {
        "ar": "رقم الجوال مستخدم مسبقًا.",
        "tr": "Cep numarası zaten kullanılıyor.",
        "ps": "د موبایل شمېره دمخه کارول شوې.",
        "ckb": "ژمارەی مۆبایل پێشتر بەکارهاتووە.",
    },
    "INVALID_MOBILE": {
        "ar": "رقم الجوال غير صالح.",
        "tr": "Geçersiz cep numarası.",
        "ps": "د موبایل شمېره ناسمه ده.",
        "ckb": "ژمارەی مۆبایل هەڵەیە.",
    },
    "PASSWORDS_DO_NOT_MATCH": {
        "ar": "كلمتا المرور غير متطابقتين",
        "tr": "Parolalar eşleşmiyor",
        "ps": "پټنومونه سره برابر نه دي",
        "ckb": "وشەنهێنەکان یەکناگرنەوە",
    },
    "PASSWORD_MIN_LENGTH": {
        "ar": "يجب أن تتكون كلمة المرور من 8 أحرف على الأقل",
        "tr": "Parola en az 8 karakter olmalı",
        "ps": "پټنوم باید لږ تر لږه ۸ توري وي",
        "ckb": "وشەنهێن دەبێت لانیکەم ٨ پیت بێت",
    },
    "GREGORIAN": {"ar": "ميلادي", "tr": "Miladi", "ps": "زیږدیز", "ckb": "زایینی"},
    "JALALI": {"ar": "شمسي", "tr": "Şemsi", "ps": "لمريز", "ckb": "کۆچی هەتاوی"},
    "CALENDAR_TYPE": {
        "ar": "نوع التقويم",
        "tr": "Takvim türü",
        "ps": "د جنتري ډول",
        "ckb": "جۆری ڕۆژمێر",
    },
    "search": {"ar": "بحث", "tr": "Ara", "ps": "لټون", "ckb": "گەڕان"},
    "status": {"ar": "الحالة", "tr": "Durum", "ps": "حالت", "ckb": "دۆخ"},
    "active": {"ar": "نشط", "tr": "Etkin", "ps": "فعال", "ckb": "چالاک"},
    "inactive": {"ar": "غير نشط", "tr": "Pasif", "ps": "غیر فعال", "ckb": "ناچالاک"},
    "today": {"ar": "اليوم", "tr": "Bugün", "ps": "نن", "ckb": "ئەمڕۆ"},
    "thisMonth": {"ar": "هذا الشهر", "tr": "Bu ay", "ps": "دا میاشت", "ckb": "ئەم مانگە"},
    "total": {"ar": "الإجمالي", "tr": "Toplam", "ps": "ټول", "ckb": "کۆ"},
    "email": {"ar": "البريد", "tr": "E-posta", "ps": "برېښنالیک", "ckb": "ئیمەیڵ"},
    "page": {"ar": "صفحة", "tr": "Sayfa", "ps": "پاڼه", "ckb": "پەڕە"},
    "noDataFound": {
        "ar": "لا توجد بيانات",
        "tr": "Veri bulunamadı",
        "ps": "اومتوک و نه موندل شو",
        "ckb": "هیچ داتایەک نەدۆزرایەوە",
    },
    "RECEIPT_PAYMENT_CREATED": {
        "ar": "تم إنشاء القبض/الدفع بنجاح",
        "tr": "Tahsilat/ödeme oluşturuldu",
        "ps": "اخیستل/ورکړه ثبت شوه",
        "ckb": "وەرگرتن/پارەدان دروست کرا",
    },
    "RECEIPT_PAYMENT_UPDATED": {
        "ar": "تم تحديث القبض/الدفع بنجاح",
        "tr": "Tahsilat/ödeme güncellendi",
        "ps": "اخیستل/ورکړه تازه شوه",
        "ckb": "وەرگرتن/پارەدان نوێکرایەوە",
    },
    "RECEIPT_PAYMENT_DELETED": {
        "ar": "تم حذف القبض/الدفع بنجاح",
        "tr": "Tahsilat/ödeme silindi",
        "ps": "اخیستل/ورکړه ړنګه شوه",
        "ckb": "وەرگرتن/پارەدان سڕایەوە",
    },
    "PLUGIN_NOT_ACTIVE": {
        "ar": "الإضافة المطلوبة غير مفعّلة لهذا النشاط",
        "tr": "Gerekli eklenti bu işletme için aktif değil",
        "ps": "اړین پلگ‌این د دې سوداګرۍ لپاره فعال نه دی",
        "ckb": "پێوەکراوی پێویست بۆ ئەم کاروبارە چالاک نییە",
    },
    "INTERNAL_SERVER_ERROR": {
        "ar": "خطأ داخلي في الخادم",
        "tr": "Sunucu hatası",
        "ps": "د سرور کورنۍ تېروتنه",
        "ckb": "هەڵەی ناوەوەی ڕاژەکار",
    },
}


def _write_catalog(src: Catalog, locale: str, dest_dir: str) -> None:
    catalog = Catalog(
        locale=locale.replace("-", "_"),
        domain=src.domain,
        header_comment=src.header_comment,
        project=src.project,
        version=src.version,
        copyright_holder=src.copyright_holder,
        msgid_bugs_address=src.msgid_bugs_address,
        creation_date=src.creation_date,
        revision_date=src.revision_date,
        last_translator=src.last_translator,
        language_team=locale,
        charset="utf-8",
        fuzzy=False,
    )
    overlay = {}
    for msgid, by_lang in TRANSLATIONS.items():
        if locale in by_lang:
            overlay[msgid] = by_lang[locale]

    for message in src:
        if not message.id:
            continue
        msgstr = overlay.get(message.id)
        if msgstr is None:
            msgstr = message.string if isinstance(message.string, str) else ""
        catalog[message.id] = Message(
            id=message.id,
            string=msgstr,
            flags=set(),
            user_comments=list(message.user_comments or ()),
            auto_comments=list(message.auto_comments or ()),
            locations=list(message.locations or ()),
        )

    os.makedirs(dest_dir, exist_ok=True)
    po_path = os.path.join(dest_dir, "messages.po")
    with open(po_path, "wb") as f:
        write_po(f, catalog, ignore_obsolete=True)
    print("wrote", po_path)


def _write_fa_af_from_fa() -> None:
    with open(_FA_PO, "rb") as f:
        src = read_po(f)
    dest_dir = os.path.join(_ROOT, "locales", "fa_AF", "LC_MESSAGES")
    catalog = Catalog(
        locale="fa_AF",
        domain=src.domain,
        header_comment=src.header_comment,
        project=src.project,
        version=src.version,
        copyright_holder=src.copyright_holder,
        msgid_bugs_address=src.msgid_bugs_address,
        creation_date=src.creation_date,
        revision_date=src.revision_date,
        last_translator=src.last_translator,
        language_team="fa-AF",
        charset="utf-8",
        fuzzy=False,
    )

    def dari(text: str) -> str:
        if not text:
            return text
        text = text.replace("تومان", "افغانی").replace("ریال", "افغانی")
        return text

    for message in src:
        if not message.id:
            continue
        raw = message.string if isinstance(message.string, str) else ""
        catalog[message.id] = Message(
            id=message.id,
            string=dari(raw),
            flags=set(),
            user_comments=list(message.user_comments or ()),
            auto_comments=list(message.auto_comments or ()),
            locations=list(message.locations or ()),
        )
    os.makedirs(dest_dir, exist_ok=True)
    po_path = os.path.join(dest_dir, "messages.po")
    with open(po_path, "wb") as f:
        write_po(f, catalog, ignore_obsolete=True)
    print("wrote", po_path)


def main() -> None:
    with open(_EN_PO, "rb") as f:
        en = read_po(f)
    for locale in ("ar", "tr", "ps", "ckb"):
        dest = os.path.join(_ROOT, "locales", locale, "LC_MESSAGES")
        _write_catalog(en, locale, dest)
    _write_fa_af_from_fa()


if __name__ == "__main__":
    main()
