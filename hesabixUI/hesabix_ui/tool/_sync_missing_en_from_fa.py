"""Add FA-only ARB keys into app_en.arb so gen-l10n emits getters."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "lib" / "l10n"
en_path = ROOT / "app_en.arb"
fa_path = ROOT / "app_fa.arb"
en = json.loads(en_path.read_text(encoding="utf-8"))
fa = json.loads(fa_path.read_text(encoding="utf-8"))

# Known English for the report-template keys that exist only in FA.
KNOWN = {
    "up": "Up",
    "down": "Down",
    "width": "Width",
    "height": "Height (px)",
    "tableColumns": "Table columns",
    "stampSignature": "Stamp/signature",
    "watermark": "Watermark",
    "addTable": "Add table",
    "textWithVariable": "Text (variable)",
    "duplicate": "Duplicate",
    "alignment": "Alignment",
    "left": "Left",
    "center": "Center",
    "right": "Right",
    "showIfCondition": "Show if (condition)",
    "imageSource": "Image source",
    "altText": "Alt text",
    "selectFileAndInsertDataUri": "Select file and insert Data URI",
    "tableItemsVariable": "Items variable",
}

missing = [k for k in fa if not k.startswith("@") and k not in en]
print("missing_count", len(missing))
for k in missing[:80]:
    print(k, "=", fa[k][:80] if isinstance(fa[k], str) else type(fa[k]))

added = 0
for k in missing:
    val = KNOWN.get(k)
    if val is None:
        continue
    en[k] = val
    added += 1
    meta_k = "@" + k
    if meta_k in fa and meta_k not in en:
        en[meta_k] = fa[meta_k]

print("added_known", added)

# rewrite en preserving template locale metadata first
text = json.dumps(en, ensure_ascii=False, indent=2)
en_path.write_text(text + "\n", encoding="utf-8")
print("en_keys", len([k for k in en if not k.startswith("@")]))
