"""Find AppLocalizations.of(context).key usages whose keys are missing from app_en.arb."""
from __future__ import annotations

import json
import re
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
EN = json.loads((LIB / "l10n" / "app_en.arb").read_text(encoding="utf-8"))
KEY_RE = re.compile(r"AppLocalizations\.of\((\w+)\)\.(\w+)")
used = set()
by_file: dict[str, set[str]] = {}
for path in LIB.rglob("*.dart"):
    if "l10n" in path.parts:
        continue
    text = path.read_text(encoding="utf-8")
    found = {m.group(2) for m in KEY_RE.finditer(text)}
    if found:
        by_file[path.relative_to(LIB).as_posix()] = found
        used |= found
missing = sorted(k for k in used if k not in EN)
print("used", len(used), "missing", len(missing))
for k in missing[:80]:
    files = [f for f, s in by_file.items() if k in s]
    print(k, "->", files[:3])
