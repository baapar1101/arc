import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"
mapping = {
    "دسترسی غیرمجاز به این کسب و کار": "Unauthorized access to this business",
    "کسب و کار یافت نشد": "Business not found",
    "خطا در بارگذاری کسب و کارها: {p0}": "Error loading businesses: {p0}",
    "خطا در بارگذاری داشبورد: {p0}": "Error loading dashboard: {p0}",
    "خطا در بارگذاری اعضا: {p0}": "Error loading members: {p0}",
    "خطا در بارگذاری آمار: {p0}": "Error loading statistics: {p0}",
    "خطا در به‌روزرسانی سال مالی جاری: {p0}": "Error updating the current fiscal year: {p0}",
    "لطفاً ابتدا وارد شوید": "Please sign in first",
    "خطا در بارگذاری اطلاعات کسب و کار: {p0}": "Error loading business information: {p0}",
    "دسترسی غیرمجاز به این عملیات": "Unauthorized access to this operation",
    "سال مالی جاری یافت نشد": "Current fiscal year not found",
    "خطا در به‌روزرسانی سال مالی جاری": "Error updating the current fiscal year",
    "عضو": "Member",
}
src = json.loads((OUT / "business_dashboard_service_fa.json").read_text(encoding="utf-8"))
out = {row["fa"]: mapping[row["fa"]] for row in src}
(OUT / "business_dashboard_service_en.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
)
print("wrote", len(out))
