#!/usr/bin/env python3
"""Finish Pashto UI+API from FA sources, then regenerate app_localizations_ps.dart."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parent
L10N = TOOL.parent / "lib" / "l10n"
API_LOCALES = TOOL.parents[2] / "hesabixAPI" / "locales"
sys.path.insert(0, str(TOOL))

from apply_fa_to_ps import is_admin  # noqa: E402
from gen_ps_pro_strings import apply_glossary, protect_placeholders, restore_placeholders  # noqa: E402

PH = re.compile(r"\{[^}]+\}")
AR_LETTER = r"\u0600-\u06FF"
MI_RE = re.compile(r"می‌|نمی‌")
GARBLED_RE = re.compile(r"ااو")
BROKEN_RE = re.compile(
    r"موږلی|اعموږل|زموږن|می‌کړئ|توکی name|لاسوند details|نمی‌وي|"
    r"\b(the|The|You can|Save the|Select the|Please |were not|must be|"
    r"closed with|plugin is not|units were not)\b"
)
PERSIAN_RE = re.compile(
    r"می‌|نمی‌|کنید|نمایید|هستند|هستید|خواهید|بسازید| را |های |مشاهده |دانلود |"
    r"الزامی|وجود ندارد|نسخه‌های|فاکتورهای|حساب‌های|ردیف‌های|سفارش‌های|ساخته شود"
)
EN_UI_RE = re.compile(
    r"(?<![A-Za-z_])("
    r"name|code|type|number|date|Edit|Add|Delete|details|Create|status|View|"
    r"Access|profile|required|ending|created|deleted|saved|filter|method|"
    r"payment|settings|Settings|account|Account|user|customer|template|report|"
    r"Select|Unknown|delete|list|info|data|file|New|Total|lines|count|"
    r"Source|documents|Bank|gateway|ticket|files|title|key|Type|currency|"
    r"Advanced|Appearance|Available|Back|General|Email|Security|Notification|"
    r"Print|Page|Main|Close|Management|Number|Accounting|Debit|Credit|"
    r"session|Session|wallet|Wallet|Warning|warning|selection|Resend|"
    r"Verification|Captcha|Chart|File|Payroll|Display|Column|System|"
    r"Maintenance|Target|first|plugins|dashboard|club|credit|"
    r"holder|threshold|Base|assigned|device|balance|card|Selected|"
    r"node|workflow|invoice|person|document|amount|description|price|"
    r"unit|return|movement|invoices|workspace|reports|sections|"
    r"Enter|details|required"
    r")(?![A-Za-z_])"
)
MIMAPS_TOKEN = "⟦MIMAPS⟧"

HAND_PO: dict[str, str] = {
    "FISCAL_YEAR_LOCKED": "لاسوند د روان مالیه کال نه دی او نشي ړنګېدلی",
    "DOCUMENT_LOCKED": "دا لاسوند قفل دی او نشي ړنګېدلی",
    "ROLLBACK_NO_PREVIOUS_YEAR": "د راګرځولو لپاره «پخوانی» مالیه کال ونه موندل شو. باید لږترلږه یو زوړتر مالیه کال له روان کال شتون ولري.",
    "LOAN_DOCUMENT_FISCAL_YEAR_LOCKED": "د اسانتیاوو لاسوند د روان مالیه کال نه دی او نشي ړنګېدلی یا سمول کېدای",
    "UI_FISCAL_YEAR": "مالیه کال",
    "BUSINESS_USERS_OWNER_CANNOT_LEAVE": "د سوداګرۍ مالک دلته نشي پرېښودلی. که اړتیا وي له تنظیماتو سوداګرۍ ړنګه کړئ.",
    "AI_VE_9d39c1ed7b36": "د فاکتور سمول لپاره invoice_id اړین دی؛ که توکي نه اړوئ همدا id بس دی.",
}

HAND_ARB: dict[str, str] = {
    "aiSideOlder": "زوړتر",
    "biometricSettingsDescription": "کله چې دا اختیار فعال وي، هر ځل چې اپ پرانیسئ یا له شالید بیرته راشئ، د حساب لپاره باید د ګوتې نښه تایید کړئ.",
    "yearEndSplitSectionDescription": "تاسو کولی شئ د تړلو مالیه کال پای د تقویم له پای څخه وړاندې وټاکئ؛ لاسوندونه وروسته له هغې نېټې (د لاندې قاعدې له مخې) وروسته له جوړېدو نوي مالیه کال ته لېږدول کېږي.",
    "yearEndClosing": "د مالیه کال تړل",
    "deleteBusiness": "سوداګرۍ ړنګول",
    "businessSettingsDeleteBusiness": "سوداګرۍ ړنګول",
    "productName": "د توکي نوم",
    "barcodeBindingProductName": "د توکي نوم",
    "quickSalesCheckoutDetails": "د لاسوند جزئیات",
    "customerClubAdjustmentLargeDeltaBody": "د ډېلتا مقدار «{delta}» امتیاز دی. ثبت یې کړئ؟",
    "hsRptRunModeYouOnlyRunPublished": "د اجرا حالت: تاسو یوازې خپاره شوي راپورونه د پارامتر سره چلوئ.",
    "quickSalesPaySameTypeHint": "تاسو کولی شئ څو ترلاسه د یوه ډول ثبت کړئ؛ لکه نغدي او کارت/بانک. هره کرښه جلا د ترلاسه لاسوند جوړوي.",
    "fiscalYearEndingTitle": "مالیه کال منتهی په {date}",
    "quickSalesCheckoutWarehouseRequired": "د ګدام ټاکل د صادرولو لپاره اړین دی",
    "quickSalesParkedDiscardTitle": "دا پلور ړنګ شي؟",
    "quickSalesParkedDiscardTooltip": "دا پلور ړنګ کړئ",
    "quickSalesPayBankHint": "بانکي حساب وټاکئ",
    "quickSalesPayCashRegisterHint": "صندوق وټاکئ",
    "fiscalYearRollbackDocCountLabel": "لاسوندونه د روان کال: {count}",
    "settingsSavedSuccessfully": "تنظیمات په بریالیتوب سره وساتل شول",
    "loginPgCaptchaCodeIsRequired": "د کیپچا کوډ اړین دی",
    "accountManagement": "د کارن حساب مدیریت",
    "accountNumber": "د حساب شمېره",
    "accountingDocuments": "د حسابدارۍ لاسوندونه",
    "appearanceSettings": "ظاهري تنظیمات",
    "appearanceSettingsPageTitle": "ظاهري تنظیمات",
    "advancedSettings": "پرمختللي تنظیمات",
    "availableSettings": "شته تنظیمات",
    "backToSettings": "بیرته تنظیماتو ته",
    "generalSettings": "عمومي تنظیمات",
    "securitySettings": "امنیتي تنظیمات",
    "emailSettings": "د برېښنالیک تنظیمات",
    "notificationsSettingsTitle": "د خبرتیاوو تنظیمات",
    "bankAccounts": "بانکي حسابونه",
    "chartOfAccounts": "د حسابونو جدول",
    "addAccount": "حساب زیاتول",
    "permissionSettings": "د تنظیماتو لاسرسی",
    "permissionFiscalYearClose": "د مالیه کال تړل",
    "captchaRequired": "د امنیت کوډ اړین دی.",
    "columnSettings": "د ستنو تنظیمات",
    "fileStorageSettings": "د فایلونو تنظیمات",
    "maintenanceSettings": "د ساتنې تنظیمات",
    "viewSettings": "تنظیمات وګورئ",
    "errorLoadingSettings": "د تنظیماتو په بارولو کې تېروتنه",
    "noSettingsFound": "تنظیمات ونه موندل شول",
    "systemSettings": "د سیسټم تنظیمات",
    "systemSettingsWelcome": "د سیسټم تنظیمات",
    "debitAccount": "دېبټ حساب",
    "creditAccount": "کرېډټ حساب",
    "deleteBankAccount": "بانکي حساب ړنګول",
    "deleteBankAccounts": "بانکي حسابونه ړنګول",
    "deleteAccountingDocuments": "د حسابدارۍ لاسوندونه ړنګول",
    "sessionsNoActive": "هیڅ فعال ناسته نشته",
    "sessionsCannotDeleteCurrent": "تاسو نشئ کولی اوسنۍ ناسته ړنګه کړئ",
    "loginPgErrorChangingPasswordP0": "د پټنوم بدلولو تېروتنه: {p0}",
    "verifyPgEmailIsRequired": "برېښنالیک اړین دی",
    "verifyPgResendErrorP0": "د بیا لېږلو تېروتنه: {p0}",
    "verifyPgVerificationErrorP0": "د تایید تېروتنه: {p0}",
    "accountSettingsNotificationHistoryDescription": "ټولې لېږل شوې خبرتیاوې وګورئ (OTP، هیر شوی پټنوم، ټیکټ…)",
    "accountSettingsAndroidUpdateDescription": "د اندروید نوې نسخې وڅېړئ، ښکته یې کړئ او نصب یې کړئ",
    "accountSettingsWindowsUpdateDescription": "د وینډوز نوې نسخې وڅېړئ، ښکته یې کړئ او نصب یې کړئ",
    "newBusinessImportBackupSubtitle": "د .hbx فایل پورته کړئ تر څو سوداګرۍ له پشتیبان څخه جوړه شي.",
    "barcodeLabelSerialPrintHint": "د شمېرو فاصله وټاکئ تر څو لړیز بارکوډونه جوړ شي.",
    "fiscalYearRequiredHint": "عنوان، د پیل نېټه او د پای نېټه اړین دي.",
}

# Longest-first. Short conjunctions MUST be space-wrapped so «دو» stays intact.
FA_PS: list[tuple[str, str]] = [
    ("پیش‌نمایش", "مخکتنه"),
    ("پیش نمایش", "مخکتنه"),
    ("به صورت دستی", "په لاس"),
    ("به صورت", "په توګه"),
    ("با موفقیت", "په بریالیتوب سره"),
    ("آیا مطمئن هستید که می‌خواهید", "آیا ډاډه یاست چې غواړئ"),
    ("آیا مطمئن هستید", "آیا ډاډه یاست"),
    ("آیا می‌خواهید", "آیا غواړئ"),
    ("ادامه می‌دهید", "دوام ورکوئ"),
    ("نقطه سفارش مجدد", "د بیا امر ټکی"),
    ("تنظیمات ظاهری", "ظاهري تنظیمات"),
    ("تنظیمات عمومی", "عمومي تنظیمات"),
    ("تنظیمات پیشرفته", "پرمختللي تنظیمات"),
    ("تنظیمات امنیتی", "امنیتي تنظیمات"),
    ("حساب‌های بانکی", "بانکي حسابونه"),
    ("جدول حساب‌ها", "د حسابونو جدول"),
    ("جدول حساب", "د حساب جدول"),
    ("افزودن حساب", "حساب زیاتول"),
    ("دسترسی به تنظیمات", "د تنظیماتو لاسرسی"),
    ("وجود ندارد", "شتون نلري"),
    ("سال مالی", "مالیه کال"),
    ("مشاهده", "کتل"),
    ("دانلود", "ښکته‌کول"),
    ("نمایید", "کړئ"),
    ("فراموشی رمز", "هیر شوی پټنوم"),
    ("ناتیفیکیشن‌های", "خبرتیاوې"),
    ("ناتیفیکیشن", "خبرتیا"),
    ("‌های ", "ونه "),
    ("های ", "ونه "),
    ("نسخه‌های", "نسخې"),
    ("فاکتورهای", "فاکتورونه"),
    ("حساب‌های", "حسابونه"),
    ("ردیف‌های", "کرښې"),
    ("سفارش‌های", "امرونه"),
    ("الزامی", "اړین"),
    ("عمومی", "عمومي"),
    ("ظاهری", "ظاهري"),
    ("پیشرفته", "پرمختللی"),
    ("امنیتی", "امنیتي"),
    ("بانکی", "بانکي"),
    ("هیچ", "هیڅ"),
    ("سپس", "بیا"),
    ("هنگام", "کله چې"),
    ("درباره", "په اړه"),
    ("فقط", "یوازې"),
    ("بررسی", "څېړنه"),
    ("کسب‌وکار", "سوداګرۍ"),
    ("کسب و کار", "سوداګرۍ"),
    ("پیش‌فرض", "تلواله"),
    ("پیش فرض", "تلواله"),
    ("پیش‌نویس", "مسوده"),
    ("پیش‌فاکتور", "مخکینی فاکتور"),
    ("به‌روزرسانی", "نوي کول"),
    ("به روز رسانی", "نوي کول"),
    ("بارگذاری", "بارول"),
    ("باز کردن", "پرانیزل"),
    ("خارج شوید", "ووځئ"),
    ("یافت نشد", "ونه موندل شو"),
    ("اشتراک‌گذاری", "شریکول"),
    ("اعتبارسنجی", "اعتبار چک"),
    ("دسترسی‌های", "لاسرسي‌ګانې"),
    ("دسترسی‌ها", "لاسرسي‌ګانې"),
    ("زیرمجموعه", "څېرمه"),
    ("سررسید", "د پوره کېدو نېټه"),
    ("نگهداری", "ساتنه"),
    ("جای امن", "خوندي ځای"),
    ("پس از", "وروسته له"),
    ("قبل از", "مخکې له"),
    ("بیشتر از", "زیات له"),
    ("کمتر از", "کم له"),
    ("حداقل", "لږترلږه"),
    ("حداکثر", "زیات نه زیات"),
    ("گزینه‌های", "اختیارونه"),
    ("گزینه", "اختیار"),
    ("کلیدها", "کلیدونه"),
    ("تغییرات", "بدلونونه"),
    ("دیگران", "نور"),
    ("صفحهٔ", "پاڼه"),
    ("صفحه", "پاڼه"),
    ("همان", "همدغه"),
    ("دوباره", "بیا"),
    ("قبلی", "پخوانی"),
    ("جدید", "نوی"),
    ("شما ", "تاسو "),
    (" ما ", " موږ "),
    ("آنها", "هغوی"),
    ("ایشان", "هغوی"),
    ("نمایش داده می‌شوند", "ښودل کېږي"),
    ("نمایش", "ښودل"),
    ("ارسال", "لېږل"),
    ("بستن", "تړل"),
    ("گزارش‌ها", "راپورونه"),
    ("گزارش", "راپور"),
    ("کاربران", "کاروونکي"),
    ("کاربر", "کارن"),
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
    ("اسناد", "لاسوندونه"),
    ("سند", "لاسوند"),
    ("وضعیت", "حالت"),
    ("تأیید", "تایید"),
    ("تایید", "تایید"),
    ("ناموفق", "ناکام"),
    ("موفق", "بریالی"),
    ("شناسه", "پېژندنه"),
    ("شماره", "شمېره"),
    ("تعداد", "شمېر"),
    ("تاریخ", "نېټه"),
    ("قیمت", "بیه"),
    ("هزینه", "لګښت"),
    ("بدون", "پرته له"),
    ("همه", "ټول"),
    ("ایجاد", "جوړول"),
    ("اختیاری", "اختیاري"),
    ("قالب", "بڼه"),
    ("مانده", "پاتې"),
    ("اتصال", "نښلېدنه"),
    ("سفارشی", "دودیز"),
    ("کاراکتر", "توری"),
    ("داخلی", "داخلي"),
    ("پورت", "پورټ"),
    ("انبار", "ګدام"),
    ("برآورد", "اټکل"),
    ("انقضا", "پای"),
    ("استفاده", "کارول"),
    ("استاندارد", "معیار"),
    ("مجوز", "اجازه"),
    ("حسابداری", "حسابداري"),
    ("غیرفعال", "غیرفعال"),
    ("فعال بودن", "فعالوالی"),
    ("بسازید", "جوړ کړئ"),
    ("بخواهید", "وغواړئ"),
    ("باشید", "واسئ"),
    ("هستید", "یاست"),
    ("هستند", "دي"),
    ("نیستند", "نه دي"),
    ("نیست", "نه دی"),
    ("شده‌اند", "شوي دي"),
    ("شده است", "شوی دی"),
    ("خواهد شد", "به شي"),
    ("می‌توانید", "تاسو کولی شئ"),
    ("نمی‌توانید", "تاسو نشئ کولی"),
    ("می‌توانند", "کولی شي"),
    ("نمی‌توانند", "نشي کولی"),
    ("می‌تواند", "کولی شي"),
    ("نمی‌تواند", "نشي کولی"),
    ("می‌توان", "کولی شي"),
    ("نمی‌توان", "نشي کولی"),
    ("نمی‌شوند", "نه کېږي"),
    ("می‌شوند", "کېږي"),
    ("نمی‌شود", "نه کېږي"),
    ("می‌شود", "کېږي"),
    ("نمی‌کنند", "نه کوي"),
    ("می‌کنند", "کوي"),
    ("نمی‌کند", "نه کوي"),
    ("می‌کند", "کوي"),
    ("نمی‌کنید", "نه کوئ"),
    ("می‌کنید", "کوئ"),
    ("می‌کنم", "کوم"),
    ("برمی‌گردید", "بیرته راځئ"),
    ("برمی‌گردد", "بیرته راځي"),
    ("نمی‌باشد", "نه دی"),
    ("قدیمی‌تر", "زوړتر"),
    ("اعمال", "پلي کول"),
    ("زمان‌بندی", "مهال‌ویش"),
    ("زمان بندی", "مهال‌ویش"),
    ("جزئیات", "جزئیات"),
    ("اثر انگشت", "د ګوتې نښه"),
    ("پس‌زمینه", "شالید"),
    ("اپلیکیشن", "اپ"),
    ("می‌دهید", "ورکوئ"),
    ("می‌دهند", "ورکوي"),
    ("نمی‌دهد", "نه ورکوي"),
    ("می‌دهد", "ورکوي"),
    ("می‌دهم", "ورکوم"),
    ("می‌خواهید", "غواړئ"),
    ("می‌نویسید", "لیکئ"),
    ("می‌خواهند", "غواړي"),
    ("نمی‌خواهد", "نه غواړي"),
    ("می‌خواهد", "غواړي"),
    ("نمی‌ماند", "نه پاتې کېږي"),
    ("می‌مانند", "پاتې کېږي"),
    ("می‌ماند", "پاتې کېږي"),
    ("نمی‌سازد", "نه جوړوي"),
    ("می‌سازد", "جوړوي"),
    ("نمی‌گیرد", "نه نیسي"),
    ("می‌گیرد", "نیسي"),
    ("نمی‌بینند", "نه ویني"),
    ("می‌بینند", "ويني"),
    ("نمی‌بیند", "نه ویني"),
    ("می‌بینید", "وینئ"),
    ("می‌بیند", "ويني"),
    ("نمی‌شوید", "نه کېږئ"),
    ("می‌شوید", "کېږئ"),
    ("می‌گردید", "کېږئ"),
    ("می‌گردد", "کېږي"),
    ("می‌آید", "راځي"),
    ("می‌رود", "ځي"),
    ("می‌خورد", "وهي"),
    ("می‌فرستید", "لېږئ"),
    ("می‌فرستد", "لېږي"),
    ("می‌پردازد", "ورکوي"),
    ("نمی‌گیرند", "نه اخلي"),
    ("می‌گیرند", "اخلي"),
    ("می‌پذیرد", "مني"),
    ("می‌پذیرند", "منلي"),
    ("نمی‌پرسند", "نه پوښتي"),
    ("تصمیم می‌گیرید", "پرېکړه کوئ"),
    ("می‌گیرید", "نیسئ"),
    ("به کار می‌برد", "کاروي"),
    ("قرار می‌گیرند", "کېښودل کېږي"),
    ("می‌پوشاند", "پوښي"),
    ("نمی‌پرسد", "نه پوښتي"),
    ("نظر می‌رسد", "ښکاري"),
    ("چه کمکی می‌تونم بکنم", "څه مرسته درسره وکړم"),
    ("می‌تونم", "کولی شم"),
    ("می‌دارد", "لري"),
    ("می‌گذارد", "ږدي"),
    ("می‌یابد", "مومي"),
    ("می‌شود", "کېږي"),
    ("نمی‌شود", "نکېږي"),
    ("کنید", "کړئ"),
    ("کردن", "کول"),
    ("یافت", "وموندل شو"),
    ("برای", "لپاره"),
    ("اگر", "که"),
    ("باید", "باید"),
    ("باشد", "وي"),
    ("باشه", "وي"),
    ("نشد", "نشو"),
    ("شده", "شوی"),
    ("شد", "شو"),
    ("روز", "ورځ"),
    ("نوع", "ډول"),
    ("واحد", "واحد"),
    ("جمع", "مجموعه"),
    ("نرخ", "نرخ"),
    ("لینک", "لینک"),
    ("فایل", "فایل"),
    ("ثبت", "ثبت"),
    ("فعال", "فعال"),
    ("ثانیه", "ثانیه"),
    ("سافت‌فون", "سافټ‌فون"),
    ("نام ", "نوم "),
    ("کد ", "کوډ "),
    (" و ", " او "),
    (" از ", " له "),
    (" به ", " ته "),
    (" در ", " په "),
    (" با ", " سره "),
    (" این ", " دا "),
    (" آن ", " هغه "),
    (" را ", " "),
]


def _protect_brand(text: str) -> str:
    return text.replace("می‌مپس", MIMAPS_TOKEN).replace("مي‌مپس", MIMAPS_TOKEN)


def _restore_brand(text: str) -> str:
    return text.replace(MIMAPS_TOKEN, "می‌مپس")


def fa_to_ps(fa: str) -> str:
    protected, tokens = protect_placeholders(_protect_brand(fa))
    out = protected
    for src, dst in sorted(FA_PS, key=lambda x: len(x[0]), reverse=True):
        out = out.replace(src, dst)
    out = re.sub(rf"(^|[^{AR_LETTER}])است([^{AR_LETTER}]|$)", r"\1دی\2", out)
    out = restore_placeholders(out, tokens)
    out = _restore_brand(out)
    out = re.sub(r" {2,}", " ", out)
    return apply_glossary(out)


SKIP_LATIN = {
    "CRM", "JSON", "HTML", "SKU", "PDF", "API", "MCP", "CSS", "KPI", "CLV",
    "DPI", "UUID", "HTTP", "SMS", "CSV", "URL", "IAS", "BOM", "PO", "GPT",
    "ChatGPT", "Claude", "Cursor", "OpenStreetMap", "Hesabix", "Telegram",
    "Mimaps", "OpenAI", "AND", "OR", "ID", "OK",
}


def latin_content_words(text: str) -> list[str]:
    stripped = PH.sub("", text)
    stripped = re.sub(r"https?://\S+", "", stripped)
    words = re.findall(r"[A-Za-z]{3,}", stripped)
    return [w for w in words if w not in SKIP_LATIN and w.upper() not in SKIP_LATIN]


PRIORITY_PREFIXES = (
    "yearEnd",
    "yeClose",
    "fiscal",
    "quickSales",
    "biometric",
    "login",
    "logout",
    "newBusiness",
    "businessSettings",
    "settings",
    "account",
)


def needs_rederive(ps: str, fa: str | None, en: str | None, key: str = "") -> bool:
    if not isinstance(ps, str) or not ps.strip():
        return True
    if en is not None and ps == en and (fa is None or fa != en):
        return True
    if GARBLED_RE.search(ps) or BROKEN_RE.search(ps):
        return True
    if MI_RE.search(ps.replace("می‌مپس", "")) or PERSIAN_RE.search(ps.replace("می‌مپس", "")):
        return True
    if EN_UI_RE.search(ps):
        return True
    latin = latin_content_words(ps)
    if fa and fa != en and len(latin) >= 2:
        return True
    if key.startswith(PRIORITY_PREFIXES) and fa and fa != en and latin:
        return True
    return False


def placeholders_ok(src: str, out: str) -> bool:
    return PH.findall(src) == PH.findall(out)


def dart_escape(arb: str, rename: dict[str, str] | None = None) -> str:
    """ARB value → Dart single-quoted string contents (use-escaping: true)."""
    parts: list[str] = []
    i = 0
    n = len(arb)
    while i < n:
        if arb[i] == "{":
            j = arb.find("}", i + 1)
            if j != -1:
                name = arb[i + 1 : j]
                name = (rename or {}).get(name, name)
                nxt = arb[j + 1] if j + 1 < n else ""
                if nxt.isalnum() or nxt == "_":
                    parts.append("${" + name + "}")
                else:
                    parts.append("$" + name)
                i = j + 1
                continue
        ch = arb[i]
        if ch == "\\":
            parts.append("\\\\")
        elif ch == "'":
            parts.append("\\'")
        elif ch == '"':
            parts.append('\\"')
        elif ch == "$":
            parts.append("\\$")
        elif ch == "\n":
            parts.append("\\n")
        elif ch == "\r":
            parts.append("\\r")
        else:
            parts.append(ch)
        i += 1
    return "".join(parts)


DART_STR = re.compile(r"'((?:\\.|[^'\\])*)'")


def generate_ps_dart(ps_arb: dict) -> tuple[int, int]:
    en_path = L10N / "app_localizations_en.dart"
    out_path = L10N / "app_localizations_ps.dart"
    src = en_path.read_text(encoding="utf-8")
    src = src.replace("The translations for English (`en`).", "The translations for Pushto Pashto (`ps`).")
    src = src.replace("class AppLocalizationsEn extends AppLocalizations {", "class AppLocalizationsPs extends AppLocalizations {")
    src = src.replace("AppLocalizationsEn([String locale = 'en'])", "AppLocalizationsPs([String locale = 'ps'])")

    chunks = src.split("\n  @override\n")
    header = chunks[0]
    replaced = 0
    missing_arb = 0
    out_chunks = [header]
    for chunk in chunks[1:]:
        m = re.search(r"String\s+(?:get\s+)?(\w+)", chunk)
        if not m:
            out_chunks.append(chunk)
            continue
        key = m.group(1)
        val = ps_arb.get(key)
        if not isinstance(val, str):
            missing_arb += 1
            out_chunks.append(chunk)
            continue
        rename: dict[str, str] = {}
        for fm in re.finditer(
            r"final String (\w+)String = \w+NumberFormat\.format\((\w+)\)",
            chunk,
        ):
            rename[fm.group(2)] = fm.group(1) + "String"
        inner = dart_escape(val, rename)
        matches = list(DART_STR.finditer(chunk))
        if not matches:
            missing_arb += 1
            out_chunks.append(chunk)
            continue
        last = matches[-1]
        chunk = chunk[: last.start()] + "'" + inner + "'" + chunk[last.end() :]
        replaced += 1
        out_chunks.append(chunk)

    out_path.write_text("\n  @override\n".join(out_chunks), encoding="utf-8")
    return replaced, missing_arb


def update_arb() -> dict:
    with open(L10N / "app_en.arb", encoding="utf-8") as f:
        en = json.load(f)
    with open(L10N / "app_fa.arb", encoding="utf-8") as f:
        fa = json.load(f)
    with open(L10N / "app_ps.arb", encoding="utf-8") as f:
        ps = json.load(f)

    changed = 0
    skipped_ph = 0
    for k, v in list(ps.items()):
        if k.startswith("@") or not isinstance(v, str) or is_admin(k):
            continue
        en_s = en.get(k) if isinstance(en.get(k), str) else None
        fa_s = fa.get(k) if isinstance(fa.get(k), str) else None
        if not needs_rederive(v, fa_s, en_s, k):
            continue
        src = fa_s if fa_s and fa_s != en_s else None
        if not src:
            continue
        new = fa_to_ps(src)
        check = en_s or src
        if PH.findall(check) and not placeholders_ok(check, new):
            # keep FA placeholders if they match FA source
            if not placeholders_ok(src, new):
                skipped_ph += 1
                continue
        if new.strip() and new != v:
            ps[k] = new
            changed += 1

    hand = 0
    for k, v in HAND_ARB.items():
        if ps.get(k) != v:
            ps[k] = v
            hand += 1

    (L10N / "app_ps.arb").write_text(
        json.dumps(ps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {
        "arb_rederived": changed,
        "arb_skipped_placeholders": skipped_ph,
        "arb_hand": hand,
        "ps": ps,
    }


def update_po() -> dict:
    from babel.messages.pofile import read_po, write_po

    ps_path = API_LOCALES / "ps" / "LC_MESSAGES" / "messages.po"
    fa_path = API_LOCALES / "fa" / "LC_MESSAGES" / "messages.po"
    en_path = API_LOCALES / "en" / "LC_MESSAGES" / "messages.po"
    with open(ps_path, "rb") as f:
        ps_cat = read_po(f)
    with open(fa_path, "rb") as f:
        fa_cat = read_po(f)
    with open(en_path, "rb") as f:
        en_cat = read_po(f)
    fa_map = {m.id: m.string or "" for m in fa_cat if m.id}
    en_map = {m.id: m.string or "" for m in en_cat if m.id}

    changed = 0
    skipped_ph = 0
    for msg in ps_cat:
        if not msg.id:
            continue
        cur = msg.string or ""
        fa_s = fa_map.get(msg.id, "")
        en_s = en_map.get(msg.id, "")
        if not needs_rederive(cur, fa_s or None, en_s or None, str(msg.id)):
            continue
        if not fa_s or fa_s == en_s:
            continue
        new = fa_to_ps(fa_s)
        check = en_s or fa_s
        if PH.findall(check) and not placeholders_ok(check, new):
            if not placeholders_ok(fa_s, new):
                skipped_ph += 1
                continue
        if new.strip() and new != cur:
            msg.string = new
            changed += 1

    hand = 0
    for key, val in HAND_PO.items():
        msg = ps_cat.get(key)
        if msg is not None and msg.string != val:
            msg.string = val
            hand += 1

    with open(ps_path, "wb") as f:
        write_po(f, ps_cat)
    return {
        "po_rederived": changed,
        "po_skipped_placeholders": skipped_ph,
        "po_hand": hand,
    }


def compile_ps_mo() -> None:
    from babel.messages.mofile import write_mo
    from babel.messages.pofile import read_po

    po_path = API_LOCALES / "ps" / "LC_MESSAGES" / "messages.po"
    mo_path = API_LOCALES / "ps" / "LC_MESSAGES" / "messages.mo"
    with open(po_path, "rb") as f:
        catalog = read_po(f)
    tmp = mo_path.with_suffix(".mo.tmp")
    with open(tmp, "wb") as f:
        write_mo(f, catalog)
    tmp.replace(mo_path)


def audit(ps_arb: dict) -> dict:
    with open(L10N / "app_en.arb", encoding="utf-8") as f:
        en = json.load(f)
    with open(L10N / "app_fa.arb", encoding="utf-8") as f:
        fa = json.load(f)
    en_keys = [k for k in en if not k.startswith("@") and isinstance(en[k], str)]
    ps_keys = [k for k in ps_arb if not k.startswith("@") and isinstance(ps_arb[k], str)]
    missing = [k for k in en_keys if k not in ps_arb and not is_admin(k)]
    mi = 0
    garbled = 0
    still_en = 0
    for k in ps_keys:
        if is_admin(k):
            continue
        v = ps_arb[k]
        if GARBLED_RE.search(v):
            garbled += 1
        if MI_RE.search(v.replace("می‌مپس", "")):
            mi += 1
        if k in en and v == en[k]:
            still_en += 1
    dart = (L10N / "app_localizations_ps.dart").read_text(encoding="utf-8")
    yec = re.search(r"String get yearEndClosing =>\s*'((?:\\.|[^'\\])*)'", dart)
    login = re.search(r"String get login =>\s*'((?:\\.|[^'\\])*)'", dart)
    return {
        "en_keys": len(en_keys),
        "ps_keys": len(ps_keys),
        "missing_non_admin": len(missing),
        "still_mi_non_admin": mi,
        "still_garbled_aao": garbled,
        "still_identical_en_non_admin": still_en,
        "dart_yearEndClosing": yec.group(1) if yec else None,
        "dart_login": login.group(1) if login else None,
        "fa_sample_yearEnd": fa.get("yearEndClosing"),
    }


def main() -> None:
    arb_stats = update_arb()
    ps = arb_stats.pop("ps")
    po_stats = update_po()
    compile_ps_mo()
    replaced, missing_arb = generate_ps_dart(ps)
    stats = {
        **{k: v for k, v in arb_stats.items()},
        **po_stats,
        "dart_methods_replaced": replaced,
        "dart_methods_without_arb": missing_arb,
        **audit(ps),
    }
    report = L10N.parent.parent / "tool" / "ps_translation_gap_report.json"
    payload = {
        "generated": "2026-12-09-complete-pass",
        "summary": stats,
        "notes": [
            "Non-admin ARB keys re-derived from FA where Persian verbs/garble remained.",
            "API PO English leftovers filled from FA via the same FA→PS map.",
            "app_localizations_ps.dart regenerated from ARB without Flutter SDK.",
            "messages.mo compiled for ps.",
        ],
    }
    report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
