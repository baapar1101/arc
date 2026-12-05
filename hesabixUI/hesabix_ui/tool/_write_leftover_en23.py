import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"
mapping = {
    "حساب بانکی با موفقیت ایجاد شد": "Bank account created",
    "حساب بانکی با موفقیت به‌روزرسانی شد": "Bank account updated",
    "نام حساب الزامی است": "Account name is required",
}
src = json.loads((OUT / "bank_account_form_dialog_left.json").read_text(encoding="utf-8"))
out = {row["fa"]: mapping[row["fa"]] for row in src}
(OUT / "bank_account_form_dialog_en.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
)
print("wrote", len(out))
