"""Copy missing ARB keys from fa into fa_AF so Dari does not fall back to English."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "lib" / "l10n"
fa = json.loads((ROOT / "app_fa.arb").read_text(encoding="utf-8"))
path = ROOT / "app_fa_AF.arb"
af = json.loads(path.read_text(encoding="utf-8"))
added = {}
for k, v in fa.items():
    if k == "@@locale":
        continue
    if k not in af:
        added[k] = v
if not added:
    print("fa_AF already complete")
else:
    text = path.read_text(encoding="utf-8")
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    items = list(added.items())
    lines = []
    for idx, (k, v) in enumerate(items):
        comma = "," if idx < len(items) - 1 else ""
        lines.append(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}{comma}")
    path.write_text(head + "\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")
    print("added", len(added))
