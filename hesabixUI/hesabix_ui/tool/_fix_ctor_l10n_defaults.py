"""Turn invalid constructor defaults AppLocalizations.of(context).x into optional fields."""
from __future__ import annotations

import re
from pathlib import Path

from _extract_persian_ui import scan_dart_string

LIB = Path(__file__).resolve().parents[1] / "lib"
PAT = re.compile(
    r"this\.(\w+)\s*=\s*AppLocalizations\.of\(context\)\.(\w+)",
)
TYPE_PAT = re.compile(
    r"final String(\?)? (\w+);",
)

changed_files = 0
for path in LIB.rglob("*.dart"):
    src = path.read_text(encoding="utf-8")
    matches = list(PAT.finditer(src))
    if not matches:
        continue
    field_keys: dict[str, str] = {}
    for m in matches:
        field_keys[m.group(1)] = m.group(2)
    src = PAT.sub(r"this.\1", src)

    def type_sub(m: re.Match[str]) -> str:
        nullable, name = m.group(1), m.group(2)
        if name in field_keys and not nullable:
            return f"final String? {name};"
        return m.group(0)

    src = TYPE_PAT.sub(type_sub, src)

    for field, key in field_keys.items():
        repl = f"(widget.{field} ?? AppLocalizations.of(context).{key})"
        src = src.replace(f"widget.{field}", repl)
        # undo accidental double wrap
        src = src.replace(
            f"(widget.{field} ?? AppLocalizations.of(context).{key})",
            repl,
        )
        # if the replace hit inside the constructor this.field we already stripped defaults
    path.write_text(src, encoding="utf-8")
    changed_files += 1
    print(path.relative_to(LIB).as_posix(), "fields", ",".join(field_keys))
print("files", changed_files)
