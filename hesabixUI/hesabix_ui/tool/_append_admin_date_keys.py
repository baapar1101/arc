"""Append admin-audit, report-label, weekday, and operator keys to ARB files."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EN = ROOT / "lib" / "l10n" / "app_en.arb"
FA = ROOT / "lib" / "l10n" / "app_fa.arb"

KEYS = {
    "adminAuditSystemConfigurationUpdate": ("Configuration update", "به‌روزرسانی پیکربندی"),
    "adminAuditDatabaseBackup": ("Database backup", "بکاپ دیتابیس"),
    "adminAuditDatabaseRestore": ("Database restore", "ریستور دیتابیس"),
    "adminAuditWalletGift": ("Gift balance", "شارژ هدیه"),
    "adminAuditWalletRefund": ("Wallet refund", "استرداد کیف‌پول"),
    "adminAuditAdminScriptRun": ("Script run", "اجرای اسکریپت"),
    "adminAuditLegacyImportRun": ("Legacy import", "ایمپورت دیتابیس قدیمی"),
    "adminAuditNotificationsOutboxAbandon": ("Notification queue abandon", "رها کردن صف اعلان"),
    "adminAuditNotificationsChannelsUpdate": ("Notification channel update", "به‌روزرسانی کانال اعلان"),
    "adminAuditAiCredentialUpdate": ("AI credential update", "به‌روزرسانی اعتبارنامه هوش مصنوعی"),
    "adminRptRevenue": ("Revenue", "درآمد"),
    "adminRptPaidCount": ("Paid", "پرداخت‌شده"),
    "adminRptFailedCount": ("Failed", "ناموفق"),
    "adminRptAwaitingPaymentCount": ("Awaiting payment", "در انتظار پرداخت"),
    "adminRptSuccessRatePct": ("Success rate", "نرخ موفقیت"),
    "adminRptActiveSubscriptions": ("Active subscriptions", "اشتراک فعال"),
    "adminRptActiveOnly": ("Active only", "فقط فعال"),
    "adminRptGraceSubscriptions": ("Grace", "مهلت"),
    "adminRptExpiringIn7Days": ("Expiring in 7 days", "انقضا تا ۷ روز"),
    "adminRptApproximateMrr": ("Approximate MRR", "درآمد ماهانه تقریبی"),
    "adminRptTotalBytes": ("Total size", "حجم کل"),
    "adminRptPeriodHours": ("Window (hours)", "بازه (ساعت)"),
    "adminRptDays": ("Days", "روز"),
    "adminRptDateFrom": ("From", "از تاریخ"),
    "adminRptDateTo": ("To", "تا تاریخ"),
    "adminRptItems": ("Rows", "ردیف‌ها"),
    "adminRptRecent": ("Recent events", "رویدادهای اخیر"),
    "adminRptRevenueByPlan": ("Revenue by plan", "درآمد به تفکیک پلن"),
    "adminRptRevenueByGateway": ("Revenue by gateway", "درآمد به تفکیک درگاه"),
    "adminRptSubscriptionsByPlan": ("Subscriptions by plan", "اشتراک به تفکیک پلن"),
    "adminRptTimeseries": ("Daily trend", "روند روزانه"),
    "adminRptByType": ("By type", "به تفکیک نوع"),
    "calWeekdaySaturday": ("Saturday", "شنبه"),
    "calWeekdaySunday": ("Sunday", "یکشنبه"),
    "calWeekdayMonday": ("Monday", "دوشنبه"),
    "calWeekdayTuesday": ("Tuesday", "سه‌شنبه"),
    "calWeekdayWednesday": ("Wednesday", "چهارشنبه"),
    "calWeekdayThursday": ("Thursday", "پنج‌شنبه"),
    "calWeekdayFriday": ("Friday", "جمعه"),
    "operatorQuickCommandsCtrlK": ("Quick commands (Ctrl+K)", "دستورات سریع (Ctrl+K)"),
    "dateUtilsGregorianLabelP0": ("(Gregorian: {p0})", "(میلادی: {p0})"),
}

EXTRA = {
    "ar": {
        "calWeekdaySaturday": "السبت",
        "calWeekdaySunday": "الأحد",
        "calWeekdayMonday": "الاثنين",
        "calWeekdayTuesday": "الثلاثاء",
        "calWeekdayWednesday": "الأربعاء",
        "calWeekdayThursday": "الخميس",
        "calWeekdayFriday": "الجمعة",
    },
    "tr": {
        "calWeekdaySaturday": "Cumartesi",
        "calWeekdaySunday": "Pazar",
        "calWeekdayMonday": "Pazartesi",
        "calWeekdayTuesday": "Salı",
        "calWeekdayWednesday": "Çarşamba",
        "calWeekdayThursday": "Perşembe",
        "calWeekdayFriday": "Cuma",
    },
    "ps": {
        "calWeekdaySaturday": "شنبه",
        "calWeekdaySunday": "یکشنبه",
        "calWeekdayMonday": "دوشنبه",
        "calWeekdayTuesday": "سه‌شنبه",
        "calWeekdayWednesday": "چهارشنبه",
        "calWeekdayThursday": "پنجشنبه",
        "calWeekdayFriday": "جمعه",
    },
    "ckb": {
        "calWeekdaySaturday": "شەممە",
        "calWeekdaySunday": "یەکشەممە",
        "calWeekdayMonday": "دووشەممە",
        "calWeekdayTuesday": "سێشەممە",
        "calWeekdayWednesday": "چوارشەممە",
        "calWeekdayThursday": "پێنجشەممە",
        "calWeekdayFriday": "هەینی",
    },
}


def append(path: Path, items: dict[str, object]) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    added = {k: v for k, v in items.items() if k not in data}
    if not added:
        return 0
    text = path.read_text(encoding="utf-8").rstrip()
    if not text.endswith("}"):
        raise SystemExit(path)
    body = text[:-1].rstrip()
    if not body.endswith(","):
        body += ","
    lines = []
    pairs = list(added.items())
    for i, (k, v) in enumerate(pairs):
        comma = "," if i < len(pairs) - 1 else ""
        if k.startswith("@"):
            lines.append(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}{comma}")
        else:
            lines.append(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}{comma}")
    path.write_text(body + "\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")
    return len(added)


def main() -> None:
    en_items: dict[str, object] = {}
    fa_items: dict[str, object] = {}
    for k, (en, fa) in KEYS.items():
        en_items[k] = en
        fa_items[k] = fa
        if "{p0}" in en:
            meta = {"placeholders": {"p0": {"type": "String"}}}
            en_items[f"@{k}"] = meta
            fa_items[f"@{k}"] = meta
    print("en", append(EN, en_items), "fa", append(FA, fa_items))
    for loc, mapping in EXTRA.items():
        path = ROOT / "lib" / "l10n" / f"app_{loc}.arb"
        print(loc, append(path, mapping))


if __name__ == "__main__":
    main()
