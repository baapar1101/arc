import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "postal_code_inquiry_widget_left.json": {
        "کد پستی را وارد کنید تا آدرس کامل نمایش داده شود:": "Enter the postal code to show the full address:",
    },
    "bill_inquiry_widget_left.json": {
        "شماره موبایل {p0} خود را وارد کنید:": "Enter your {p0} mobile number:",
        "شماره تلفن ثابت خود را وارد کنید:": "Enter your landline number:",
        "شماره تلفن الزامی است": "Phone number is required",
        "شماره تلفن معتبر نیست": "Phone number is not valid",
    },
    "enamad_inquiry_widget_left.json": {
        "آدرس وب‌سایت را وارد کنید تا اطلاعات نماد اعتماد بررسی شود:": "Enter the website address to check Enamad information:",
    },
    "persian_to_finglish_widget_left.json": {
        "متن فارسی را وارد کنید تا به فینگلیش تبدیل شود:": "Enter Persian text to convert to Finglish:",
        "متن فارسی الزامی است": "Persian text is required",
        "متن باید حداقل 2 کاراکتر باشد": "Text must be at least 2 characters",
    },
    "check_sayad_inquiry_widget_left.json": {
        "شناسه صیادی چک را وارد کنید:": "Enter the Sayad cheque id:",
    },
    "iban_inquiry_widget_left.json": {
        "شماره شبا را وارد کنید تا اطلاعات حساب بررسی شود:": "Enter the IBAN to check account information:",
    },
    "card_to_iban_widget_left.json": {
        "شماره کارت بانکی خود را وارد کنید تا اطلاعات شبا استخراج شود:": "Enter your bank card number to extract the IBAN:",
    },
    "check_card_with_name_widget_left.json": {
        "شماره کارت و نام صاحب کارت را وارد کنید:": "Enter the card number and cardholder name:",
    },
    "check_iban_with_name_widget_left.json": {
        "شماره شبا و نام صاحب حساب را وارد کنید:": "Enter the IBAN and account holder name:",
    },
    "account_to_iban_widget_left.json": {
        "شماره حساب و کد بانک را وارد کنید:": "Enter the account number and bank code:",
    },
    "bounced_cheque_widget_left.json": {
        "کد ملی و نوع ملیت را وارد کنید:": "Enter the national id and nationality type:",
        "ایرانی": "Iranian",
        "غیرایرانی": "Non-Iranian",
    },
    "card_inquiry_widget_left.json": {
        "شماره کارت بانکی خود را وارد کنید:": "Enter your bank card number:",
    },
    "company_inquiry_widget_left.json": {
        "شناسه ملی شرکت را وارد کنید:": "Enter the company national id:",
        "شناسه ملی 11 رقمی شرکت": "11-digit company national id",
        "شناسه ملی شرکت باید 10 یا 11 رقم باشد": "Company national id must be 10 or 11 digits",
    },
    "default_inquiry_widget_left.json": {
        "برای این سرویس فیلدهای ورودی تعریف نشده‌اند.": "No input fields are defined for this service.",
        "شماره موبایل معتبر نیست": "Mobile number is not valid",
    },
    "identity_inquiry_widget_left.json": {
        "لطفاً کد ملی و تاریخ تولد را وارد کنید:": "Please enter the national id and birth date:",
        "1370-01-01 یا 1370/01/01": "1370-01-01 or 1370/01/01",
        "تاریخ تولد به فرمت شمسی (YYYY-MM-DD یا YYYY/MM/DD)": "Birth date in Jalali format (YYYY-MM-DD or YYYY/MM/DD)",
        "فرمت تاریخ نامعتبر است. مثال: 1370-01-01 یا 1370/01/01": "Invalid date format. Example: 1370-01-01 or 1370/01/01",
        "تاریخ تولد (YYYY-MM-DD)": "Birth date (YYYY-MM-DD)",
    },
    "shahkar_inquiry_widget_left.json": {
        "لطفاً شماره موبایل و کد ملی را وارد کنید:": "Please enter the mobile number and national id:",
        "شماره 11 رقمی موبایل": "11-digit mobile number",
        "شماره موبایل باید 11 رقم باشد": "Mobile number must be 11 digits",
        "شماره موبایل باید با 09 شروع شود": "Mobile number must start with 09",
    },
    "vehicle_inquiry_widget_left.json": {
        "لطفاً اطلاعات خودرو را وارد کنید:": "Please enter the vehicle information:",
        "شماره موبایل مالک": "Owner mobile number",
        "شماره 11 رقمی موبایل": "11-digit mobile number",
        "شماره موبایل باید 11 رقم باشد": "Mobile number must be 11 digits",
        "شماره موبایل باید با 09 شروع شود": "Mobile number must start with 09",
        "شماره پلاک": "Plate number",
        "11 ب 111": "11 B 111",
    },
    "zohal_inquiry_form_widget_left.json": {
        "ارسال درخواست": "Submit request",
    },
    "warranty_code_details_dialog_left.json": {
        "جزئیات کد گارانتی": "Warranty code details",
        "لینک فعال‌سازی": "Activation link",
    },
    "generate_warranty_codes_dialog_left.json": {
        "لطفاً کالا را انتخاب کنید": "Please select a product",
        "خطا در تولید کدهای گارانتی: {p0}": "Error generating warranty codes: {p0}",
        "تعداد الزامی است": "Quantity is required",
        "تعداد باید بیشتر از 0 باشد": "Quantity must be greater than 0",
        "مدت گارانتی الزامی است": "Warranty duration is required",
        "مدت گارانتی باید بیشتر از 0 باشد": "Warranty duration must be greater than 0",
        "کدها را با کاما جدا کنید": "Separate codes with commas",
        "سریال‌ها را با کاما جدا کنید": "Separate serials with commas",
    },
    "warranty_settings_page_left.json": {
        "خطا در ذخیره تنظیمات: {p0}": "Error saving settings: {p0}",
        "فرمت کد و سریال": "Code and serial format",
        "تنظیمات مشتری": "Customer settings",
        "الزام ثبت مشتری در سیستم": "Require customer registration in the system",
        "در صورت فعال بودن، مشتری باید در سیستم ثبت شده باشد": "When enabled, the customer must already be registered",
        "اعلان‌رسانی": "Notifications",
        "مثال: WR-": "Example: WR-",
    },
    "operator_dashboard_page_left.json": {
        "داشبورد پشتیبانی": "Support dashboard",
        "صندوق ورودی": "Inbox",
        "فعالیت ۷ روز اخیر": "Activity in the last 7 days",
        "تیکت‌های معوق SLA": "SLA overdue tickets",
        "تیکت معوقی وجود ندارد — عالی است!": "No overdue tickets — great!",
        "من": "Me",
        "خوانده‌نشده": "Unread",
        "معوق SLA": "SLA overdue",
        "حل‌شده امروز": "Resolved today",
    },
}

for name, mapping in MAPS.items():
    src = json.loads((OUT / name).read_text(encoding="utf-8"))
    en_path = OUT / name.replace("_left.json", "_en.json")
    out = {}
    missing = []
    for row in src:
        fa = row["fa"]
        en = mapping.get(fa)
        if not en:
            missing.append(fa)
            continue
        out[fa] = en
    en_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(name, "wrote", len(out), "missing", missing)
