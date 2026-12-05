"""Replace fa/en account-type maps in documents.py with gettext helper."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "adapters/api/v1/documents.py"
src = path.read_text(encoding="utf-8")

if "from app.core.account_type_i18n import" not in src:
    src = src.replace(
        "from app.core.i18n import apply_format, get_translator",
        "from app.core.i18n import apply_format, get_translator\nfrom app.core.account_type_i18n import account_type_label, trial_balance_headers",
        1,
    )
    if "from app.core.account_type_i18n import" not in src:
        src = "from app.core.account_type_i18n import account_type_label, trial_balance_headers\n" + src

src = re.sub(
    r"def map_account_type_label\(raw_value: object\) -> str:\n"
    r"(?:.*\n)*?"
    r"        return \(mapping_fa if is_fa else mapping_en\)\.get\(key, key\)\n",
    "def map_account_type_label(raw_value: object) -> str:\n"
    "        return account_type_label(tr, raw_value)\n",
    src,
)

src = re.sub(
    r"    def map_account_type\(v\):\n"
    r"(?:.*\n)*?"
    r"        return \(mapping_fa if is_fa else mapping_en\)\.get\(key, key\)\n",
    "    def map_account_type(v):\n"
    "        return account_type_label(tr, v)\n",
    src,
)

src = re.sub(
    r"    headers_fa = \[[^\]]+\]\n    headers_en = \[[^\]]+\]\n",
    "    headers_fa = []\n    headers_en = []\n",
    src,
    flags=re.S,
)
src = src.replace(
    "    headers = headers_fa if is_fa else headers_en",
    "    headers = trial_balance_headers(tr)",
)

# drop leftover empty header lists if still present
src = src.replace("    headers_fa = []\n    headers_en = []\n", "")

path.write_text(src, encoding="utf-8")
print("patched", src.count("account_type_label"), "account_type_label", src.count("trial_balance_headers"), "headers")
print("mapping_fa left", src.count("mapping_fa"))
