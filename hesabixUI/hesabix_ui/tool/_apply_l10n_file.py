"""Apply Persian->ARB replacements for a Dart file using a JSON map of fa->en."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from _extract_persian_ui import ARABIC, looks_ui, parse_value, scan_dart_string, camel
from _strip_const_l10n import stringify_int_args, strip_const

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "lib"


def append_arb(path: Path, keys: dict[str, object]) -> None:
    import time

    text = path.read_text(encoding="utf-8")
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    items = list(keys.items())
    lines = []
    for idx, (k, v) in enumerate(items):
        comma = "," if idx < len(items) - 1 else ""
        lines.append(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}{comma}")
    payload = head + "\n" + "\n".join(lines) + "\n}\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    last_err: OSError | None = None
    for _ in range(8):
        try:
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(path)
            return
        except OSError as exc:
            last_err = exc
            time.sleep(0.25)
    if last_err:
        raise last_err


def apply(rel: str, prefix: str, en_map: dict[str, str], require_ui_hint: bool = True) -> None:
    path = LIB / rel
    src = path.read_text(encoding="utf-8")
    en_path = LIB / "l10n" / "app_en.arb"
    fa_path = LIB / "l10n" / "app_fa.arb"
    en_existing = json.loads(en_path.read_text(encoding="utf-8"))
    used = {k for k in en_existing if not k.startswith("@")}
    new_en: dict[str, object] = {}
    new_fa: dict[str, object] = {}
    replacements: list[tuple[int, int, str]] = []
    fa_to_key: dict[str, str] = {}
    i = 0
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                i += 1
                continue
            parsed = parse_value(src[i:end])
            if parsed and ARABIC.search(parsed[0]) and (not require_ui_hint or looks_ui(src, i)) and len(parsed[0].strip()) > 1:
                text, ph = parsed
                if text not in en_map:
                    i = end
                    continue
                key = fa_to_key.get(text)
                if key is None:
                    key = camel(prefix, en_map[text], used)
                    fa_to_key[text] = key
                    new_en[key] = en_map[text]
                    new_fa[key] = text
                    if ph:
                        meta = {"placeholders": {name: {"type": "String"} for name, _ in ph}}
                        new_en[f"@{key}"] = meta
                        new_fa[f"@{key}"] = meta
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
    for start, end, call in reversed(replacements):
        src = src[:start] + call + src[end:]
    src, n1 = strip_const(src)
    src, n2 = stringify_int_args(src)
    if replacements and "app_localizations.dart" not in src:
        needle = "import 'package:flutter/material.dart';"
        if needle in src:
            src = src.replace(
                needle,
                needle + "\nimport 'package:hesabix_ui/l10n/app_localizations.dart';",
                1,
            )
        else:
            src = "import 'package:hesabix_ui/l10n/app_localizations.dart';\n" + src
    path.write_text(src, encoding="utf-8")
    if new_en:
        append_arb(en_path, new_en)
        append_arb(fa_path, new_fa)
    print(rel, "replacements", len(replacements), "keys", len(fa_to_key), "const", n1, "args", n2)


def main() -> None:
    rel, prefix, map_path = sys.argv[1], sys.argv[2], sys.argv[3]
    require_ui_hint = not (len(sys.argv) > 4 and sys.argv[4] in {"all", "--all"})
    loaded = json.loads(Path(map_path).read_text(encoding="utf-8"))
    if isinstance(loaded, list):
        en_map = {row["fa"]: row["en"] for row in loaded if row.get("fa") and row.get("en")}
    else:
        en_map = loaded
    apply(rel, prefix, en_map, require_ui_hint=require_ui_hint)


if __name__ == "__main__":
    main()
