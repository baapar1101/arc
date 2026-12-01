import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "_extract_out"

MAPS = {
    "wallet_payment_result_page_left.json": {
        "تراکنش یافت نشد. ممکن است تراکنش در لیست اخیر نباشد.": "Transaction not found. It may not be in the recent list.",
        "خطا در بررسی وضعیت: {p0}": "Error checking status: {p0}",
    },
    "kardex_page_left.json": {
        "ارز نمایش": "Display currency",
        "همهٔ تراکنش‌ها (ارز پایه)": "All transactions (base currency)",
    },
    "invoice_page_left.json": {
        "صفحه فاکتور در حال توسعه است": "The invoice page is under development",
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
