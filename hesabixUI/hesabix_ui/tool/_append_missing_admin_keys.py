from pathlib import Path
from _convert_admin_tx import append_arb, icu

EN = {
    "aAnnouncementsAdminPageAtLeast10Characters": "At least 10 characters",
    "aAnnouncementsAdminPageCritical": "Critical",
    "aAnnouncementsAdminPageEditAnnouncement": "Edit announcement",
    "aAnnouncementsAdminPageInfo": "Info",
    "aAnnouncementsAdminPageLevel": "Level",
    "aAnnouncementsAdminPagePin": "Pin",
    "aAnnouncementsAdminPageTheEndCannotBeBeforeThe": "The end cannot be before the start",
    "aSupportPlansAdminPageDeleteOrDisable": "Delete or disable",
    "aSupportPlansAdminPageDeleteOrDisableP0": "Delete or disable “{p0}”?",
    "aSupportPlansAdminPagePrioritySupport": "Priority support",
    "aAdminOperationsPagesBusiness": "Business",
    "aUserManagementPageThisUser": "This user",
    "aSupportBillingStatusDraft": "Draft",
    "aSupportBillingStatusAwaitingPayment": "Awaiting payment",
    "aSupportBillingStatusPaid": "Paid",
    "aSupportBillingStatusFailed": "Failed",
    "aSupportBillingStatusExpired": "Expired",
    "aSupportBillingStatusVoid": "Voided",
    "aSupportBillingStatusRefunded": "Refunded",
    "aSupportBillingTypePurchase": "Purchase",
    "aSupportBillingTypeRenewal": "Renewal",
    "aSupportBillingTypeUpgrade": "Upgrade",
    "aSupportBillingTypeTrial": "Trial",
}
FA = {
    "aAnnouncementsAdminPageAtLeast10Characters": "حداقل ۱۰ کاراکتر",
    "aAnnouncementsAdminPageCritical": "حیاتی",
    "aAnnouncementsAdminPageEditAnnouncement": "ویرایش اطلاعیه",
    "aAnnouncementsAdminPageInfo": "اطلاع‌رسانی",
    "aAnnouncementsAdminPageLevel": "سطح",
    "aAnnouncementsAdminPagePin": "پین شود",
    "aAnnouncementsAdminPageTheEndCannotBeBeforeThe": "پایان نباید قبل از شروع باشد",
    "aSupportPlansAdminPageDeleteOrDisable": "حذف یا غیرفعال",
    "aSupportPlansAdminPageDeleteOrDisableP0": "پلن «{p0}» حذف یا غیرفعال شود؟",
    "aSupportPlansAdminPagePrioritySupport": "پشتیبانی اولویت‌دار",
    "aAdminOperationsPagesBusiness": "کسب‌وکار",
    "aUserManagementPageThisUser": "این کاربر",
    "aSupportBillingStatusDraft": "پیش‌نویس",
    "aSupportBillingStatusAwaitingPayment": "در انتظار پرداخت",
    "aSupportBillingStatusPaid": "پرداخت‌شده",
    "aSupportBillingStatusFailed": "ناموفق",
    "aSupportBillingStatusExpired": "منقضی",
    "aSupportBillingStatusVoid": "ابطال‌شده",
    "aSupportBillingStatusRefunded": "بازگشت وجه",
    "aSupportBillingTypePurchase": "خرید",
    "aSupportBillingTypeRenewal": "تمدید",
    "aSupportBillingTypeUpgrade": "ارتقاء",
    "aSupportBillingTypeTrial": "آزمایشی",
}
en_out = {k: icu(v) for k, v in EN.items()}
fa_out = {k: icu(v) for k, v in FA.items()}
meta = {"placeholders": {"p0": {"type": "String"}}}
en_out["@aSupportPlansAdminPageDeleteOrDisableP0"] = meta
fa_out["@aSupportPlansAdminPageDeleteOrDisableP0"] = meta
root = Path(__file__).resolve().parents[1] / "lib" / "l10n"
append_arb(root / "app_en.arb", en_out)
append_arb(root / "app_fa.arb", fa_out)
print("appended", len(EN))
