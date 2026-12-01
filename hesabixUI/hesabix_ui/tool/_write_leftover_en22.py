import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "price_list_combobox_widget_left.json": {
        "انتخاب لیست قیمت": "Select price list",
    },
    "code_field_widget_left.json": {
        "تولید خودکار کد فعال است": "Automatic code generation is on",
        "تولید دستی کد فعال است": "Manual code entry is on",
        "کد محل الزامی است": "Location code is required",
        "فقط حروف انگلیسی، اعداد، خط تیره و زیرخط مجاز است": "Only English letters, digits, hyphen, and underscore are allowed",
    },
    "commission_type_selector_left.json": {
        "انتخاب نوع کارمزد": "Select commission type",
        "لطفا نوع کارمزد را انتخاب کنید": "Please select a commission type",
    },
    "invoice_type_combobox_left.json": {
        "حالت پیش‌نویس فعال است": "Draft mode is on",
        "فعال کردن حالت پیش‌نویس": "Enable draft mode",
    },
    "invoice_fx_dual_totals_banner_left.json": {
        "جمع و معادل پایه": "Total and base equivalent",
        "نرخ: {p0}": "Rate: {p0}",
    },
    "product_label_print_dialog_left.json": {
        "خطا در ساخت فایل PDF.\n{p0}": "Error building the PDF.\n{p0}",
    },
    "crm_next_action_banner_left.json": {
        "اسناد مرتبط": "Related documents",
    },
    "crm_saved_view_bar_left.json": {
        "نما مشترک": "Shared view",
        "نمای شخصی": "Personal view",
    },
    "crm_sequence_enroll_button_left.json": {
        "ثبت در توالی": "Enroll in sequence",
        "توالی فعالی تعریف نشده است. از صفحه توالی‌ها یکی بسازید.": "No active sequence is defined. Create one on the sequences page.",
        "در توالی ثبت شد": "Enrolled in the sequence",
        "توالی": "Sequence",
    },
    "crm_ai_assistant_widget_left.json": {
        "حداقل leadId یا dealId الزامی است": "At least leadId or dealId is required",
    },
    "crm_kanban_draggable_left.json": {
        "رها کنید روی مرحله مقصد": "Drop on the destination stage",
    },
    "catalog_gallery_editor_left.json": {
        "حداکثر {p0} تصویر مجاز است": "At most {p0} images are allowed",
        "گالری تصاویر": "Image gallery",
        "تصاویر تکمیلی برای صفحهٔ جزئیات کاتالوگ. تصویر اصلی کالا از تب «اطلاعات عمومی» است.": "Extra images for the catalog details page. The main product image is on the General info tab.",
    },
    "ai_visualization_spec_left.json": {
        "نمودار": "Chart",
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
