#!/usr/bin/env python3
"""Hand Pashto for leftover long FA-identical UI strings."""
from __future__ import annotations

import json
from pathlib import Path

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"

PS: dict[str, str] = {
    "aAiProviderCredentialsAdminProviderCredentials": "اعتبارنامې وړاندې کوونکو",
    "aPaymentGatewaysPageExampleHttpsAppComFailed": "مثال: https://app.com/failed",
    "aServiceLogsPageLiveOutputOfSystemServices": "ژوندی خروجی د سیسټم خدمتونو",
    "aSupportOperatorsPageOperatorsWhoAnswerSupport": "هغه چلونکي چې ملاتړ ځوابوي",
    "aSystemConfigurationPageCaptchaRateWindowSeconds": "د کیپچا نرخ کړکۍ (ثانیې)",
    "aSystemConfigurationPageEitherEmailOrMobile": "هر یو (برېښنالیک یا موبایل)",
    "aSystemConfigurationPageForgotPasswordWindowSeconds": "هیر شوی پټنوم: کړکۍ (ثانیې)",
    "aSystemConfigurationPageFreeMonthlyTicketQuota": "میاشتنی وړیا ونډه (ټیکټ)",
    "aSystemConfigurationPageOtherLimitsPerIp": "نور محدودیتونه (په هر IP)",
    "aSystemConfigurationPageStrongerCaptchaImage": "پیاوړی کیپچا انځور (زیات شور)",
    "aSystemMonitoringPageRestartTheNotificationModerationWorker": "د خبرتیا څارنې کارګر بیا پیل شي؟",
    "aiMemoryLearnedCount": "{count} یاد شوي توکي",
    "aiProvApiKeyEmptyKeepPreviousKey": "API Key (تش = پخوانی کلید وساتئ)",
    "aiProvLocalBaseUrlExample": "بنسټیز URL (لکه http://localhost:11434)",
    "aiSkPubYourShareP0P1P2": "ستاسو برخه: {p0} {p1} ({p2}٪)",
    "aiStreamAvailabilityCheckFailed": "اوس پیغام نشو لېږلی: {error}",
    "aiSubConfigureCustomProvider": "ځانګړی وړاندې کوونکی تنظیم کړئ",
    "aiToolListWorkflowActionCatalog": "د اتوماسیون عملونو کتلاګ",
    "aiToolListWorkflowTriggerCatalog": "د اتوماسیون محرکونو کتلاګ",
    "aiVoiceAdminAudioAuto": "اتومات (لومړی transcriptions، بیا translations)",
    "aiVoiceAdminAudioTranscriptions": "transcriptions (اصلي ژبه وساتئ)",
    "aiVoiceAdminAudioTranslations": "translations (نمونه پارس‌پک / OpenAI)",
    "apiKeyNoActiveKeys": "هیڅ فعال کلید نشته",
    "appearSetHiddenItemsP0": "پټ توکي: {p0}",
    "barcodeLabelExcelReady": "{rows} سمې کرښې · {labels} لیبل",
    "basalamInboundChatPayloadJSON": "د راتلونکي چټ پیغام نمونه (JSON)",
    "bioAuthPlaceYourFingerOnTheSensor": "خپله ګوته پر سینسر کېږدئ",
    "cashFlDirectIndirectMethodIas7": "مستقیم + غیرمستقیم میتود (IAS 7)",
    "cashFlDirectMethodCashFlowByCounterparty": "مستقیم میتود — نقد جریان د مقابل لوري له مخې",
    "cashFlFinancingActivitiesIas7": "د تمویل فعالیتونه (IAS 7)",
    "cashFlInP0OutP1": "ننوت: {p0}  •  وتل: {p1}",
    "cashFlOperatingCashFlowIndirect": "عملیاتي نقد جریان (غیرمستقیم)",
    "clubVariablesNamePointsVoucherCode": "متغیرونه: {name}، {points}، {voucher_code}",
    "customerClubAnalyticsWindow": "کړکۍ: {start} تر {end} ({months} میاشتې)",
    "customerClubClvEnabled": "د پیرودونکي د ژوند ارزښت (CLV) اټکل فعال کړئ",
    "customerClubLedgerFilterPerson": "معاملات د شخص له مخې فلټر کړئ",
    "customerClubPointsExpireAfterDaysHint": "تش پرېږدئ چې امتیازونه پای ته ونه رسېږي.",
    "customerClubRfmEnabled": "RFM تحلیل فعال کړئ (تازګي، تکرار، مبلغ)",
    "customerClubRfmWindowMonths": "د تحلیل د وخت اوږدوالی (میاشتې)",
    "dashLeftP0P1ItemsP2": "{p0} • {p1} • توکي: {p2}",
    "distributionMapTileSourceOsm": "OpenStreetMap (وړیا، نړیوال)",
    "distributionPermissionOperate": "میداني کار (پیل/پای لیدنه، راګرځېدنه)",
    "distributionShareLiveLocation": "د لیدونکي ژوندی موقعیت شریک کړئ",
    "docMonPeriodP0EveryP1P2": "دوره: {p0} | هر {p1}: {p2}",
    "dryRunValidateOnly": "ازموینه (یوازې اعتبار)",
    "exportFinancialPackagePdf": "یوځای PDF (مالي بسته)",
    "firewallPriority": "لومړیتوب (کم = ژر ارزول کېږي)",
    "firewallRatePolicyPathRequired": "د لارې مخکینی (لکه /api/v1/public/crm-chat)",
    "ftpTestResultSampleCount": "د لیست نمونه: شاوخوا {count} توکي",
    "fxAutoSyncEnableLabel": "اتومات همغږي فعال کړئ",
    "fxAutoSyncTimezoneHint": "وختونه د سیمې له مخې: {tz}",
    "fxChip1ExtraCurrencyUnitRateP0": "۱ واحد فرعي اسعار = نرخ × {p0}",
    "hsAiRuleFence": "- وروستی سکریپټ په hscript بلاک کې کېږدئ",
    "hsLeftStepsP0GatewayP1P2Ms": "ګامونه: {p0} · Gateway: {p1} · {p2}ms",
    "hscriptSchedP0AtP1OutputP2P3": "{p0} ساعت {p1} · خروجی {p2} · {p3}",
    "invImpUnitUnitMainSecondary": "• unit: واحد (main/secondary)",
    "invoiceFxRateRow": "نرخ {rate} — {effective}{idPart}",
    "legacyImpEstimatedTime5To15Minutes": "اټکلي وخت: ۵ تر ۱۵ دقیقې",
    "loanFacilityRegenerateSchedule": "جدول جوړول / بیا جوړول",
    "mapAttributionOsmMimaps": "© OpenStreetMap · © Mimaps",
    "maxFileSizeMB": "اعظمي د فایل حجم (MB)",
    "notificationsInappRetentionTitle": "د دننه اپ اعلانونو ساتنه",
    "ntfAdmCode31524UserNameAli": "code=31524, user_name=Ali",
    "ntfAndroidChannelDescription": "د حسابیکس دننه اپ خبرتیاوې",
    "ntfLeftEGInvoiceCreatedSms": "لکه invoice_created_sms",
    "openingBalEquityP0P1": "  د ونډه والو حقوق: {p0} - {p1}",
    "pettyCashExportPdf": "تنخواه PDF ته صادرول",
    "pluginMarketplaceNoPermissionView": "د افزونو بازار لیدو اجازه نلرئ.",
    "pluginMarketplaceWalletBalance": "د کیف‌پول د ایستلو موجودي",
    "pnlShPreviousPeriodP0ChangeP1": "مخکینۍ دوره: {p0} · بدلون: {p1}",
    "printGeneralBarcodeLabels": "د عامو بارکوډ لیبلونو چاپ (PDF)",
    "psnYoutubeAparatOrOtherVideoUrl": "YouTube، Aparat یا بل ویډیو URL",
    "qLinkYouHaveNotAddedAShortcut": "تر اوسه لنډلار نه ده زیاته کړې",
    "qsDiscThereIsNoOpenDiscrepancyCase": "خلاص د مغایرت پرونده نشته",
    "qsRefundP0CreditP1": "راګرځېدنه {p0} • بستانکاري {p1}",
    "qsResCreditAmountP0P1": "د بستانکارۍ مبلغ: {p0} {p1}",
    "repairShopNumberingFormatHelper": "ترتیبي: REC-2025-0001 | تصادفي: REC-A7B3C9",
    "reportTemplateHintHtmlBody": "HTML محتوا (Jinja2 متغیرونه مجاز)",
    "reportsArAgingKeywords": "د پور عمر|مطالبات|سررسید|aging|ar",
    "reportsCashFlowKeywords": "نقد جریان|نقد وجوه|cash flow",
    "sessionsNoActive": "هیڅ فعال session نشته",
    "smsBankEGTejaratOrBankMellat": "لکه Tejarat یا بانک ملت",
    "smsBankSimulationReturnedNothingPatternMinimumAmount": "شبیه‌سازي پایله ونه لرله (الګو/لږترلږه مبلغ)",
    "smsBankVibrateSoundWithTheNotification": "لرېدل / غږ له خبرتیا سره",
    "stV3DragTheHorizontalHandleAtThe": "افقي لاستی د کرښې لاندې راکښئ؛ دوه ځله کلیک لوړوالی اتومات کوي.",
    "stV3FullPageGridP0MmP1": "د ټولې پاڼې جال · {p0}mm{p1}",
    "stV3KeepTheBlockTogetherAcrossPage": "بلاک د پاڼې په ماتېدو یوځای پاتې شي",
    "stV3PlaceOnTheFullPageGrid": "پر د ټولې پاڼې جال کېښودل",
    "supBillMixedFreeQuotaSubscription": "ګډ (وړیا ونډه + ګډون)",
    "telephonyForcePostCallFormHint": "چلونکی باید د زنګ پایله ثبت کړي",
    "telephonyMappingLine": "{role} · حالت {mode}{team}{fallback}",
    "telephonyMediaFrames": "د میډیا چوکاټونه: ننوت {incoming} / وتل {outgoing}",
    "telephonyPermLive": "ژوندی څارنه (ځان/ټیم)",
    "telephonyQueueWaitTalk": "انتظار: {waiting} · خبرې: {talking}",
    "wfNodeConditionLeftValueOrAReference": "د شرط کیڼ ارزښت (یا reference لکه $node_id.field)",
    "wfNodeExampleAmount": "مثال: 100000 یا $node_id.total_amount",
    "wfNodeExampleEmail": "مثال: user@example.com یا $node_id.email",
    "wfNodeExampleGenericField": "مثال: $node_id.field_name",
    "wfNodeExampleUrl": "مثال: https://example.com/api",
    "wfNodeSeveralConditionsAndOrOrA": "څو شرطونه (AND/OR) یا یوه بولین عبارت",
    "wfPalWhenTheWebChatConversationOwner": "کله چې د ویب چټ خبرو مسؤل بدل شي",
    "windowsExitConfirmMessage": "ایا ډاډه یاست چې اپ وتړئ؟",
    "wooBridgeFieldPluginVersion": "د Hesabix ArcWOC افزونې نسخه",
    "woocommerceControlStatsTitle": "د نقشې احصائیه (جدول hesabix_v2)",
    "woocommerceHubBulkSyncTitle": "ټولیزه همغږي (مرکز)",
    "woocommerceSettingsArcwocPluginTitle": "ArcWOC افزونه (عمومي)",
    "xfer1NonBaseUnitRateBase": "۱ واحد غیرپایه اسعار = نرخ × بنسټیز اسعار",
    "yeCloseRetainedEarningsPriorYears": "جمع شوی ګټه یا تاوان (پخواني کلونه)",
    "yeCloseShareholderProfitLossAccount": "د ونډه والو د ګټې/تاوان حساب",
    "zohalFldExampleComOrWwwExampleCom": "example.com یا www.example.com",
}


def main() -> None:
    ps_path = L10N / "app_ps.arb"
    en_path = L10N / "app_en.arb"
    with open(en_path, encoding="utf-8") as f:
        en = json.load(f)
    with open(ps_path, encoding="utf-8") as f:
        ps = json.load(f)
    n = 0
    for k, v in PS.items():
        ps[k] = v
        n += 1
        meta = f"@{k}"
        if meta in en:
            ps[meta] = en[meta]
    ps_path.write_text(json.dumps(ps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"updated {n}")


if __name__ == "__main__":
    main()