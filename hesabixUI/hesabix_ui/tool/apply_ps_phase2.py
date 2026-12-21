"""Merge phase-2 Pashto UI strings into app_ps.arb (account + business panel)."""
from __future__ import annotations

import json
import re
from pathlib import Path

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"

PHASE2_PS: dict[str, str] = {
    "accountSettingsTitle": "د حساب تنظیمات",
    "accountSettingsSubtitle": "خپل حساب ټولې برخې اداره او تنظیم کړئ",
    "accountSettingsMarketingDescription": "د معرفي لینکونو او بازارموندنې راپورونو مدیریت",
    "accountSettingsNotificationsTitle": "خبرتیاوې",
    "accountSettingsNotificationsDescription": "د خبرتیا کانالونو تنظیمات",
    "accountSettingsSignatureTitle": "لاسلیک او انځور",
    "accountSettingsSignatureDescription": "شخصي لاسلیک او د پروفایل انځور پورته او اداره کړئ",
    "accountSettingsApiKeysTitle": "API کلیدونه",
    "accountSettingsApiKeysDescription": "د سیسټم لاسرسي لپاره API کلیدونه اداره کړئ",
    "accountSettingsLoginSessionsTitle": "د ننوتلو غونډې",
    "accountSettingsLoginSessionsDescription": "خپل حساب ته تړلې وسیلې وګورئ او اداره کړئ",
    "accountSettingsBiometricLockTitle": "د ګوتو نښه سره ننوتل",
    "accountSettingsBiometricLockDescription": "اپ ته بیرته راتګ کې د ګوتو نښې سره قلف",
    "accountSettingsAndroidUpdateTitle": "د اپ تازه‌کول",
    "accountSettingsAndroidUpdateDescription": "د Android نوې خپرونې وګورئ، ډاونلوډ او نصب کړئ",
    "accountSettingsWindowsUpdateTitle": "د اپ تازه‌کول (Windows)",
    "accountSettingsWindowsUpdateDescription": "د Windows نوې خپرونې وګورئ، ډاونلوډ او نصب کړئ",
    "accountSettingsChangePasswordDescription": "د حساب پټنوم بدل کړئ",
    "accountSettingsVerificationTitle": "موبایل او برېښنالیک تایید",
    "accountSettingsVerificationDescription": "د لا ښه امنیت لپاره موبایل او برېښنالیک تایید کړئ",
    "accountSettingsNotificationHistoryTitle": "د خبرتیاوو تاریخچه",
    "accountSettingsNotificationHistoryDescription": "ټولې لېږل شوې خبرتیاوې وګورئ (OTP، پټنوم، ټیکټ…)",
    "accountSettingsAppearanceTitle": "بڼه",
    "accountSettingsAppearanceDescription": "په ډسکټاپ کې د سوداګرۍ پینل لېوت (یوه پاڼه یا ټبونه)",
    "address": "پته",
    "basicTools": "بنسټیز توکي",
    "businessBasicInfo": "د سوداګرۍ بنسټیز معلومات",
    "businessConfirmation": "تایید",
    "businessContactInfo": "د اړیکې معلومات",
    "businessField": "د فعالیت برخه",
    "businessGeographicInfo": "جغرافیایي معلومات",
    "businessLegalInfo": "قانوني معلومات",
    "businessManagementPlatform": "د سوداګرۍ مدیریت پلتفرم",
    "businessName": "د سوداګرۍ نوم",
    "businessSettings": "د سوداګرۍ تنظیمات",
    "businessSettingsAppearanceProfileDescription": "ژبه، بڼه او تقویم — په کارن پروفایل کې",
    "businessSettingsCategoryAdministration": "مدیریت او امنیت",
    "businessSettingsCategoryAdministrationDescription": "کاروونکي، پروژې، خبرتیاوې او فعالیت راپور",
    "businessSettingsCategoryAdvanced": "پرمختللي او بیک اپ",
    "businessSettingsCategoryAdvancedDescription": "بیک اپ، بیا راګرځول او FTP منزل",
    "businessSettingsCategoryBusinessFinance": "سوداګرۍ او مالیه",
    "businessSettingsCategoryBusinessFinanceDescription": "بنسټیز معلومات، اسعار، مالیه کال او اعتبار",
    "businessSettingsCategoryDangerZone": "خطرناک سیمه",
    "businessSettingsCategoryDangerZoneDescription": "بېرته نشوني عملیات — په احتیاط دوام ورکئ",
    "businessSettingsCategoryIntegrations": "یوځای‌شونې",
    "businessSettingsCategoryIntegrationsDescription": "بهرني خدمات او پلتفرم اتصالونه",
    "businessSettingsCategoryMembership": "غړیتوب",
    "businessSettingsCategoryMembershipDescription": "په دې سوداګرۍ کې ستاسو غړیتوب",
    "businessSettingsCategoryModules": "افزونه او ماډلونه",
    "businessSettingsCategoryModulesDescription": "د فعالو سوداګرۍ افزونو تنظیمات",
    "businessSettingsCategoryPersonalization": "شخصي کول",
    "businessSettingsCategoryPersonalizationDescription": "د خپل حساب د بڼې غوره‌توبونه",
    "businessSettingsCategorySalesDocuments": "پلور او لاسوندونه",
    "businessSettingsCategorySalesDocumentsDescription": "چټک پلور، چاپ، شمېرې او قالبونه",
    "businessSettingsCrm": "CRM تنظیمات",
    "businessSettingsCrmDescription": "ویب چټ او د لیدونکي فایل پورته‌کول",
    "businessSettingsDeleteBusiness": "سوداګرۍ حذف",
    "businessSettingsDeleteBusinessDescription": "دایمي حذف (۳۰ ورځې بیا راګرځېدای شي)",
    "businessSettingsDescription": "د سوداګرۍ معلومات او اصلي تنظیمات اداره کړئ",
    "businessSettingsDialogContent": "په دې برخه کې د سوداګرۍ معلومات، پته، اړیکې او نور جزئیات اداره کړئ.",
    "businessSettingsDocumentNumbering": "د لاسوندونو شمېرې",
    "businessSettingsDocumentNumberingDescription": "د لاسوند ډولونو شمېرې تنظیم کړئ",
    "businessSettingsFiscalYearEdit": "اوسنی مالیه کال سمول",
    "businessSettingsFiscalYearEditDescription": "د اوسني مالیه کال عنوان او نېټې سمول",
    "businessSettingsFiscalYearRollback": "اوسني مالیه کال بیرته ګرځول",
    "businessSettingsFiscalYearRollbackDescription": "اوسنی کال حذف او مخکینی فعال کړئ (لږترلږه دوه مالیه کاله)",
    "businessSettingsFixedAssets": "ثابت دارایی",
    "businessSettingsFixedAssetsDescription": "قانوني قواعد، حساب نقشه، مالیه عامل او استهلاک",
    "businessSettingsHubDescriptionGeneric": "د دې سوداګرۍ تنظیمات له دې پاڼې اداره کړئ.",
    "businessSettingsHubDescriptionMember": "تاسو غړی یاست؛ یوازې هغه تنظیمات ښکاري چې لاسرسی لرئ.",
    "businessSettingsHubDescriptionOwner": "تاسو مالک یاست او مجاز ټول تنظیمات اداره کولی شئ.",
    "businessSettingsInvoiceGlobalDiscountBasisGrossBeforeLines": "ناخالص مخکې له کرښې تخفیف",
    "businessSettingsInvoiceGlobalDiscountBasisLabel": "د سلوکي تخفیف اساس",
    "businessSettingsInvoiceGlobalDiscountBasisSubtotalAfterLines": "خالص وروسته له کرښې تخفیف (مخکې له مالیې)",
    "businessSettingsInvoiceGlobalDiscountBasisTotalWithTax": "د کرښو مجموعه له مالیې سره",
    "businessSettingsInvoiceGlobalDiscountMaxAmount": "اعظمي مبلغ (اختیاري)",
    "businessSettingsInvoiceGlobalDiscountMaxPercent": "اعظمي سلنه (اختیاري)",
    "businessSettingsInvoiceGlobalDiscountTaxModeKeep": "د کرښې مالیې ثابت وساتئ",
    "businessSettingsInvoiceGlobalDiscountTaxModeLabel": "اثر په مالیه",
    "businessSettingsInvoiceGlobalDiscountTaxModeRecalculate": "مالیه په تناسب بیا محاسبه",
    "businessSettingsInvoiceGlobalDiscountTitle": "د فاکتور ټولیز تخفیف (محاسبه)",
    "businessSettingsInvoiceSharePayment": "د فاکتور لینک آنلاین تادیه",
    "businessSettingsInvoiceSharePaymentDescription": "تلواله دروازه او عامه شریک لینک تادیه",
    "businessSettingsLeaveBusiness": "سوداګرۍ پرېښودل",
    "businessSettingsLeaveBusinessAction": "پرېښودل",
    "businessSettingsLeaveBusinessConfirm": "ایا واقعاً دا سوداګرۍ پرېږدئ؟\n\nوروسته به لاسرسی لرې شي.",
    "businessSettingsLeaveBusinessDescription": "دا سوداګرۍ پرېږدئ او لاسرسی لرې کړئ",
    "businessSettingsLeaveBusinessFailed": "سوداګرۍ پرېښودل ناکام شول",
    "businessSettingsMemberRole": "د سوداګرۍ غړی",
    "businessSettingsNotificationTemplates": "د خبرتیا قالبونه",
    "businessSettingsNotificationTemplatesDescription": "د پیښو SMS او برېښنالیک قالبونه اداره کړئ",
    "businessSettingsOfficeAutomation": "دفتري اتوماسیون",
    "businessSettingsOfficeAutomationDescription": "شمېرې، سربرگ، قالبونه او لاسوند بڼې",
    "businessSettingsOwnerRole": "د سوداګرۍ مالک",
    "businessSettingsPayPage": "د سوداګرۍ تادیه لینک",
    "businessSettingsPayPageDescription": "ځانګړی کارن نوم، عامه تادیه پاڼه او راتلونکي لیږد",
    "businessSettingsPayroll": "معاش",
    "businessSettingsPayrollDescription": "د معاش توکي، حساب نقشه او محاسبه قواعد",
    "businessSettingsPluginsLoadingHint": "افزونه بارېږي…",
    "businessSettingsPluginsLoadFailed": "افزونه ونه بارېدل. یوځای‌شونې نیمګړېې کېدای شي.",
    "businessSettingsProjects": "د پروژې مدیریت",
    "businessSettingsProjectsDescription": "د لګښت او عاید تعقیب لپاره پروژې",
    "businessSettingsQuickSales": "چټک پلور تنظیمات",
    "businessSettingsQuickSalesDescription": "د چټک پلور تلواله تنظیمات",
    "businessSettingsRepairShop": "د ترمیماتو تنظیمات",
    "businessSettingsRepairShopDescription": "شمېرې، خبرتیاوې او ترمیماتو تلوالې",
    "businessSettingsSetupTitle": "چټک پیل",
    "businessSettingsSetupDescription": "د پیل لپاره دا کارونه بشپړ کړئ:",
    "businessSettingsTemplatesDescription": "PDF راپور او چاپ قالبونه طراحي او اداره کړئ",
    "businessSettingsWarrantyDescription": "د تضمین کوډ بڼه، سریال او امنیت تنظیمات",
    "businessStatistics": "د سوداګرۍ احصائیه",
    "businessType": "د سوداګرۍ ډول",
    "city": "ښار",
    "createBusiness": "سوداګرۍ جوړول",
    "description": "تشریح",
    "members": "غړي",
    "mobileLauncherAppearancePageTitle": "د لانچر بڼه",
    "mobileLauncherAppearanceTile": "د لانچر بڼه",
    "mobileLauncherBackToAccount": "حساب",
    "mobileLauncherBackgroundColorSection": "شاليد رنګ",
    "mobileLauncherBrandName": "حسابیکس",
    "mobileLauncherBusinessFallback": "سوداګرۍ",
    "mobileLauncherBusinessNoAccess": "نور د دې سوداګرۍ لاسرسی نلرئ.",
    "mobileLauncherBusinessesLoadError": "سوداګرۍ ونه بارېدل.",
    "mobileLauncherChooseModeHint": "دا ټاکل خوندي کېږي. وروسته له اوږد فشار بدل کړئ.",
    "mobileLauncherChooseModeTitle": "دا سوداګرۍ څنګه پرانیزئ؟",
    "mobileLauncherColorsSaved": "خوندي شو",
    "mobileLauncherDensityComfortable": "آرام",
    "mobileLauncherDensityCompact": "فشرده",
    "mobileLauncherDisableHomeLauncherDone": "اپ به پروفایل ته پرانیزي تر څو بیا لانچر وټاکئ.",
    "mobileLauncherDisableHomeLauncherMenu": "اپ له پروفایل څخه پرانیزئ",
    "mobileLauncherExitAppHint": "د وتلو لپاره بیا بیرته ووهئ",
    "mobileLauncherGridColumns": "ستونونه",
    "mobileLauncherGridLayoutSection": "جال لېوت",
    "mobileLauncherGridPreview": "مخکتنه",
    "mobileLauncherGridRows": "کرښې",
    "mobileLauncherInvalidBusiness": "ناسم د سوداګرۍ پېژندنه",
    "mobileLauncherLivePreview": "ژوندی مخکتنه",
    "mobileLauncherModeLauncher": "موبایل لانچر",
    "mobileLauncherModeStandard": "معیاري پینل",
    "mobileLauncherNewInvoiceTile": "نوی فاکتور",
    "mobileLauncherNoBusinesses": "سوداګرۍ ونه موندل شوه.",
    "mobileLauncherNoTiles": "ستاسو رول لپاره لنډلارې نشته. بشپړ پینل پرانیزئ.",
    "mobileLauncherOpenFullPanel": "بشپړ پینل",
    "mobileLauncherQuickSalesTile": "چټک پلور",
    "mobileLauncherSaveColors": "ساتل",
    "mobileLauncherSummaryRecent": "وروستي معاملات",
    "mobileLauncherSummarySales": "ټول پلور",
    "mobileLauncherSwitchBusiness": "سوداګرۍ بدلول",
    "mobileLauncherTapToSwitchBusiness": "د بدلولو لپاره ووهئ",
    "mobileLauncherTileDensityHint": "په هر کرښه کې څو لنډلارې ښکارېږي وټاکئ.",
    "mobileLauncherTileDensitySection": "کاشیې کثافت",
    "mobileLauncherTitle": "موبایل لانچر",
    "nationalId": "ملي پېژندنه",
    "newBusiness": "نوې سوداګرۍ",
    "newBusinessAllOptions": "ټول پیل اختیارونه",
    "newBusinessBackToOptions": "بیرته اختیارونو ته",
    "newBusinessCompleteLaterHint": "اړیکه او قانوني معلومات هر وخت له تنظیماتو بشپړ کړئ.",
    "newBusinessCreateManuallySubtitle": "نوم، ډول، اسعار او مالیه کال — نور وروسته.",
    "newBusinessCreateManuallyTitle": "نوې سوداګرۍ جوړول",
    "newBusinessCurrencyAndFiscal": "اسعار او مالیه کال",
    "newBusinessEditSection": "سمول",
    "newBusinessFinancialStepSubtitle": "تلواله اسعار او لومړی مالیه کال وټاکئ.",
    "newBusinessFinancialStepTitle": "اسعار او مالیه کال",
    "newBusinessIdentityStepSubtitle": "نوم او د سوداګرۍ ډول وټاکئ.",
    "newBusinessIdentityStepTitle": "د سوداګرۍ هویت",
    "newBusinessImportBackupSubtitle": ".hbx فایل پورته کړئ ترڅو له بیک اپ جوړه شي.",
    "newBusinessImportBackupTitle": "له بیک اپ بیا راګرځول",
    "newBusinessImportLegacySubtitle": "پخواني نسخې ته وصل شئ او ژوندی لیږد.",
    "newBusinessImportLegacyTitle": "له پخواني حسابیکس لیږد",
    "newBusinessIntentSubtitle": "په څو مرحلو نوې سوداګرۍ جوړه کړئ، یا له بیک اپ/پخواني حسابیکس معلومات راوړئ.",
    "newBusinessIntentTitle": "څنګه پیل غواړئ؟",
    "newBusinessLivePreview": "مخکتنه",
    "newBusinessNameHint": "لکه د آریا سوداګرۍ شرکت",
    "newBusinessOptionalDetails": "اختیاري جزئیات",
    "newBusinessOptionalDetailsHint": "اړیکه، ځای او قانوني پېژندنې — اوس پرېږدئ.",
    "newBusinessReadyToCreate": "ټول چمتو دی. چمتو یاست نوې سوداګرۍ جوړه کړئ.",
    "newBusinessReviewStepSubtitle": "جزئیات تایید کړئ. اړیکه او قانوني معلومات وروسته بشپړېدای شي.",
    "newBusinessReviewStepTitle": "بیا کتنه او جوړول",
    "newBusinessSampleDataShort": "نمونه معلومات شامل کړئ",
    "people": "اشخاص",
    "peopleList": "د اشخاصو لیست",
    "peoplePayments": "اشخاصو ته تادیات",
    "peopleReceipts": "له اشخاصو ترلاسه",
    "phone": "تلیفون",
    "postalCode": "پوستي کوډ",
    "printDocuments": "لاسوندونه چاپ",
    "printDocumentsDescription": "د چاپ قالبونه او بڼه تنظیم کړئ",
    "printDocumentsDialogContent": "د چاپ قالبونه، سربرگ او چاپګر تنظیمات دلته تنظیم کړئ.",
    "profileDashboardTitle": "د پروفایل ډشبورډ",
    "profileDashboardLoadError": "د پروفایل ډشبورډ بارېدو تېروتنه:\n{error}",
    "profileDashboardEditLayout": "لېوت سمول",
    "profileDashboardExitEdit": "له سمون څخه وتل",
    "profileDashboardYourBusinesses": "ستاسو سوداګرۍ",
    "profileDashboardAnnouncements": "اعلانونه",
    "profileDashboardNoBusinesses": "سوداګرۍ ونه موندل شوه",
    "profileDashboardCreateBusiness": "سوداګرۍ جوړول",
    "profileDashboardNoAnnouncements": "اعلان نشته",
    "profileDashboardViewAllAnnouncements": "ټول وګورئ",
    "profileDashboardAnnouncementsRefreshed": "اعلانونه تازه شول",
    "profileDashboardOnlyUnread": "یوازې نالوستل شوي",
    "profileDashboardNoTickets": "ټیکټ ونه موندل شو",
    "profileDashboardViewAllTickets": "ټول وګورئ",
    "profileDashboardHiddenWidgets": "پټ ویجټونه",
    "profileDashboardUnknownWidget": "نامعلوم ویجټ: {key}",
    "profileDashboardWidgetNotRegistered": "دا ویجټ ثبت نه دی",
    "profileDashboardIncreaseWidth": "عرض زیات کړئ",
    "profileDashboardDecreaseWidth": "عرض کم کړئ",
    "profileDashboardMoveUp": "پورته",
    "profileDashboardMoveDown": "ښکته",
    "profileDashboardHide": "پټول",
    "profileDashboardMarkAsRead": "لوستل شوی نښه",
    "profileDashboardMarkedAsRead": "لوستل شوی نښه شو",
    "profileDashboardLayoutSaveFailed": "لېوت خوندي ناکام: {error}",
    "profileDashboardEnterBusiness": "پرانیزئ",
    "profileDashboardMemberRole": "غړی",
    "profileDashboardCreateTicket": "ټیکټ جوړول",
    "province": "ولایت",
    "registrationNumber": "د ثبت شمېره",
}

META_FROM_EN = (
    "@profileDashboardLoadError",
    "@profileDashboardUnknownWidget",
    "@profileDashboardLayoutSaveFailed",
)


def merge() -> None:
    ps_path = L10N / "app_ps.arb"
    en_path = L10N / "app_en.arb"
    with open(en_path, encoding="utf-8") as f:
        en = json.load(f)
    with open(ps_path, encoding="utf-8") as f:
        ps = json.load(f)

    locale = ps.get("@@locale", "ps")

    for k, v in PHASE2_PS.items():
        ps[k] = v
    for mk in META_FROM_EN:
        if mk in en:
            ps[mk] = en[mk]

    text = ps_path.read_text(encoding="utf-8")
    key_order = re.findall(r'^  "([^@][^"]*)":', text, re.M)
    ordered: dict[str, object] = {"@@locale": locale}
    seen: set[str] = set()
    for k in key_order:
        if k in ps and k not in seen:
            ordered[k] = ps[k]
            seen.add(k)
            ak = f"@{k}"
            if ak in ps and ak not in seen:
                ordered[ak] = ps[ak]
                seen.add(ak)
    for k, v in ps.items():
        if k not in seen:
            ordered[k] = v

    ps_path.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Merged {len(PHASE2_PS)} strings; total keys ~{len(ordered)}")


if __name__ == "__main__":
    merge()