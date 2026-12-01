"""Replace Persian literals with existing ARB keys when the FA text already exists."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from _dump_persian_all import strip_comments
from _extract_persian_ui import ARABIC, parse_value, scan_dart_string, camel
from _strip_const_l10n import stringify_int_args, strip_const

LIB = Path(__file__).resolve().parents[1] / "lib"
MATERIAL = "import 'package:flutter/material.dart';"
L10N_IMPORT = "import 'package:hesabix_ui/l10n/app_localizations.dart';"


def icu_norm(s: str) -> str:
    return s.replace("''", "'")


def apply_file(path: Path, fa_lookup: dict[str, str], leftover_dir: Path) -> tuple[int, list[dict]]:
    raw = path.read_text(encoding="utf-8")
    src = raw
    replacements: list[tuple[int, int, str]] = []
    leftover: dict[str, int] = {}
    i = 0
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                i += 1
                continue
            line_start = src.rfind("\n", 0, i) + 1
            prefix = src[line_start:i]
            if "//" in prefix:
                i = end
                continue
            parsed = parse_value(src[i:end])
            if parsed and ARABIC.search(parsed[0]) and len(parsed[0].strip()) > 1:
                text, ph = parsed
                if "://" in text or text.startswith("package:"):
                    i = end
                    continue
                key = fa_lookup.get(text) or fa_lookup.get(icu_norm(text))
                if key is None:
                    leftover[text] = leftover.get(text, 0) + 1
                    i = end
                    continue
                args = []
                for _, expr in ph:
                    expr = expr.strip()
                    if expr.startswith("'") or expr.startswith('"') or expr.startswith("`"):
                        args.append(expr)
                    else:
                        args.append(f"'${{{expr}}}'")
                if args:
                    call = f"AppLocalizations.of(context).{key}({', '.join(args)})"
                else:
                    call = f"AppLocalizations.of(context).{key}"
                replacements.append((i, end, call))
            i = end
            continue
        i += 1
    if replacements:
        for start, end, call in reversed(replacements):
            src = src[:start] + call + src[end:]
        src, _ = strip_const(src)
        src, _ = stringify_int_args(src)
        if L10N_IMPORT not in src:
            if MATERIAL in src:
                src = src.replace(MATERIAL, MATERIAL + "\n" + L10N_IMPORT, 1)
            else:
                src = L10N_IMPORT + "\n" + src
        path.write_text(src, encoding="utf-8")
    items = [{"fa": k, "n": n} for k, n in sorted(leftover.items(), key=lambda x: -x[1])]
    if items:
        leftover_dir.mkdir(parents=True, exist_ok=True)
        (leftover_dir / (path.stem + "_left.json")).write_text(
            json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return len(replacements), items


def main() -> None:
    fa = json.loads((LIB / "l10n" / "app_fa.arb").read_text(encoding="utf-8"))
    lookup: dict[str, str] = {}
    for k, v in fa.items():
        if k.startswith("@") or not isinstance(v, str):
            continue
        lookup.setdefault(v, k)
        lookup.setdefault(icu_norm(v), k)
    files = [Path(p) for p in sys.argv[1:]]
    leftover_dir = Path(__file__).resolve().parent / "_extract_out"
    total_r = total_left = 0
    for path in files:
        if not path.is_absolute():
            path = LIB / path
        r, left = apply_file(path, lookup, leftover_dir)
        total_r += r
        total_left += sum(x["n"] for x in left)
        print(path.relative_to(LIB).as_posix(), "reuse", r, "left", len(left), sum(x["n"] for x in left))
    print("TOTAL reuse", total_r, "left_occurrences", total_left)


if __name__ == "__main__":
    main()
