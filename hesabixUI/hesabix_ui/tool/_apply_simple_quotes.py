"""Replace exact quoted Persian literals when the Dart-string scanner fails."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from _apply_l10n_file import append_arb, camel
from _strip_const_l10n import strip_const

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "lib"


def main() -> None:
    rel, prefix, map_path = sys.argv[1], sys.argv[2], sys.argv[3]
    mapping = json.loads(Path(map_path).read_text(encoding="utf-8"))
    path = LIB / rel
    src = path.read_text(encoding="utf-8")
    en_path = LIB / "l10n" / "app_en.arb"
    fa_path = LIB / "l10n" / "app_fa.arb"
    en_existing = json.loads(en_path.read_text(encoding="utf-8"))
    used = {k for k in en_existing if not k.startswith("@")}
    new_en: dict[str, object] = {}
    new_fa: dict[str, object] = {}
    n = 0
    for fa, en in mapping.items():
        key = camel(prefix, en, used)
        new_en[key] = en
        new_fa[key] = fa
        call = f"AppLocalizations.of(context).{key}"
        for quote in ("'", '"'):
            needle = f"{quote}{fa}{quote}"
            if needle in src:
                src = src.replace(needle, call)
                n += 1
    src, _ = strip_const(src)
    if n and "app_localizations.dart" not in src:
        src = src.replace(
            "import 'package:flutter/material.dart';",
            "import 'package:flutter/material.dart';\nimport 'package:hesabix_ui/l10n/app_localizations.dart';",
            1,
        )
    path.write_text(src, encoding="utf-8")
    if new_en:
        append_arb(en_path, new_en)
        append_arb(fa_path, new_fa)
    print(rel, "simple_replacements", n, "keys", len(new_en))


if __name__ == "__main__":
    main()
