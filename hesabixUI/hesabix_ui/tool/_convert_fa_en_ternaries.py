"""Replace `localeName == 'fa' ? fa : en` with AppLocalizations getters."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from _extract_persian_ui import camel
from _apply_l10n_file import append_arb

LIB = Path(__file__).resolve().parents[1] / "lib"
L10N_IMPORT = "import 'package:hesabix_ui/l10n/app_localizations.dart';"
MATERIAL = "import 'package:flutter/material.dart';"

PAT = re.compile(
    r"(?:\(t\.localeName == 'fa'\)|t\.localeName == 'fa')\s*\?\s*"
    r"(['\"])((?:\\.|(?!\1).)*)\1\s*:\s*"
    r"(['\"])((?:\\.|(?!\3).)*)\3"
)


def unescape(s: str) -> str:
    return s.replace("\\'", "'").replace('\\"', '"')


def main() -> None:
    files = [Path(p) if Path(p).is_absolute() else LIB / p for p in sys.argv[1:]]
    fa_arb = json.loads((LIB / "l10n" / "app_fa.arb").read_text(encoding="utf-8"))
    en_arb = json.loads((LIB / "l10n" / "app_en.arb").read_text(encoding="utf-8"))
    lookup: dict[str, str] = {}
    for k, v in fa_arb.items():
        if k.startswith("@") or not isinstance(v, str):
            continue
        lookup.setdefault(v, k)
    used = {k for k in en_arb if not k.startswith("@")}
    new_en: dict[str, object] = {}
    new_fa: dict[str, object] = {}
    total = 0
    for path in files:
        src = path.read_text(encoding="utf-8")
        out = []
        last = 0
        n = 0
        prefix = camel(path.stem.replace("_page", "").replace("_dialog", ""), "x", set()).rstrip("X")[:12] or "tx"

        def sub(m: re.Match[str]) -> str:
            nonlocal n
            fa = unescape(m.group(2))
            en = unescape(m.group(4))
            key = lookup.get(fa)
            if key is None:
                key = camel(prefix, en, used)
                lookup[fa] = key
                new_en[key] = en
                new_fa[key] = fa
            n += 1
            return f"AppLocalizations.of(context).{key}"

        src2 = PAT.sub(sub, src)
        if n and L10N_IMPORT not in src2:
            if MATERIAL in src2:
                src2 = src2.replace(MATERIAL, MATERIAL + "\n" + L10N_IMPORT, 1)
            else:
                src2 = L10N_IMPORT + "\n" + src2
        if n:
            path.write_text(src2, encoding="utf-8")
        print(path.relative_to(LIB).as_posix(), n)
        total += n
    if new_en:
        append_arb(LIB / "l10n" / "app_en.arb", new_en)
        append_arb(LIB / "l10n" / "app_fa.arb", {k: v for k, v in new_fa.items() if v is not None})
        print("arb keys", len(new_en))
    print("TOTAL", total)


if __name__ == "__main__":
    main()
