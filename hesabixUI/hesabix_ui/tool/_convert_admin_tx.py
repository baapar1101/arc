"""Replace adminTx(context, fa, en) with AppLocalizations.of(context).key."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from _extract_persian_ui import ARABIC, IDENT, camel, parse_value, scan_dart_string
from _strip_const_l10n import stringify_int_args, strip_const

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "lib"
EN_PATH = LIB / "l10n" / "app_en.arb"
FA_PATH = LIB / "l10n" / "app_fa.arb"
MATERIAL = "import 'package:flutter/material.dart';"
L10N_IMPORT = "import 'package:hesabix_ui/l10n/app_localizations.dart';"


def icu(s: str) -> str:
    return s.replace("'", "''")


def parse_call_args(src: str, open_paren: int) -> tuple[list[str], int] | None:
    i = open_paren + 1
    args: list[str] = []
    start = i
    depth_paren = 1
    depth_brace = 0
    depth_brack = 0
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                return None
            i = end
            continue
        c = src[i]
        if c == "(":
            depth_paren += 1
        elif c == ")":
            depth_paren -= 1
            if depth_paren == 0:
                args.append(src[start:i].strip())
                return args, i + 1
        elif c == "{":
            depth_brace += 1
        elif c == "}":
            depth_brace -= 1
        elif c == "[":
            depth_brack += 1
        elif c == "]":
            depth_brack -= 1
        elif c == "," and depth_paren == 1 and depth_brace == 0 and depth_brack == 0:
            args.append(src[start:i].strip())
            start = i + 1
        i += 1
    return None


def append_arb(path: Path, keys: dict[str, object]) -> None:
    if not keys:
        return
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
    path.write_text(head + "\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")


def context_of(expr: str) -> str:
    return "AppLocalizations.of(" + expr + ")"


def process_file(
    path: Path,
    prefix: str,
    used: set[str],
    fa_lookup: dict[str, str],
    en_lookup: dict[tuple[str, str], str],
) -> tuple[int, int, dict[str, object], dict[str, object]]:
    src = path.read_text(encoding="utf-8")
    replacements: list[tuple[int, int, str]] = []
    new_en: dict[str, object] = {}
    new_fa: dict[str, object] = {}
    unwrapped = 0
    extracted = 0
    i = 0
    while i < len(src):
        hit = src.find("adminTx(", i)
        if hit < 0:
            break
        before = src[max(0, hit - 20) : hit]
        if re.search(r"String\s+$", before):
            i = hit + 8
            continue
        parsed = parse_call_args(src, hit + 7)
        if parsed is None:
            i = hit + 8
            continue
        args, end = parsed
        if len(args) < 3:
            i = end
            continue
        ctx, fa_expr, en_expr = args[0], args[1], args[2]
        if fa_expr.startswith("AppLocalizations."):
            replacements.append((hit, end, fa_expr))
            unwrapped += 1
            i = end
            continue
        fa_parsed = parse_value(fa_expr) if fa_expr[:1] in "'\"" else None
        en_parsed = parse_value(en_expr) if en_expr[:1] in "'\"" else None
        if not fa_parsed or not en_parsed:
            i = end
            continue
        fa_text, fa_ph = fa_parsed
        en_text, en_ph = en_parsed
        if not ARABIC.search(fa_text) and fa_text == en_text:
            i = end
            continue
        key = en_lookup.get((fa_text, en_text))
        if key is None:
            key = fa_lookup.get(fa_text)
        if key is None:
            key = camel(prefix, en_text or fa_text, used)
            new_en[key] = icu(en_text)
            new_fa[key] = icu(fa_text)
            ph = fa_ph or en_ph
            if ph:
                meta = {"placeholders": {name: {"type": "String"} for name, _ in ph}}
                new_en[f"@{key}"] = meta
                new_fa[f"@{key}"] = meta
            fa_lookup[fa_text] = key
            en_lookup[(fa_text, en_text)] = key
        else:
            used.add(key)
            fa_lookup.setdefault(fa_text, key)
            en_lookup[(fa_text, en_text)] = key
        ph = fa_ph or en_ph
        if ph:
            args_src = []
            for _, expr in ph:
                expr = expr.strip()
                if expr.startswith("'") or expr.startswith('"') or expr.startswith("`"):
                    args_src.append(expr)
                else:
                    args_src.append(f"'${{{expr}}}'")
            call = f"{context_of(ctx)}.{key}({', '.join(args_src)})"
        else:
            call = f"{context_of(ctx)}.{key}"
        replacements.append((hit, end, call))
        extracted += 1
        i = end
    if not replacements:
        return 0, 0, {}, {}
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
    return unwrapped, extracted, new_en, new_fa


def file_prefix(rel: Path) -> str:
    stem = rel.stem
    parts = re.findall(r"[A-Za-z0-9]+", stem)
    body = "".join(p[:1].upper() + p[1:] for p in parts[:4])
    if not body:
        body = "Admin"
    key = "a" + body
    m = IDENT.match(key)
    return m.group(0) if m else "adminTx"


def main() -> None:
    only = sys.argv[1:]
    en = json.loads(EN_PATH.read_text(encoding="utf-8"))
    fa = json.loads(FA_PATH.read_text(encoding="utf-8"))
    used = {k for k in en if not k.startswith("@")}
    fa_lookup: dict[str, str] = {}
    for k, v in fa.items():
        if k.startswith("@") or not isinstance(v, str):
            continue
        fa_lookup.setdefault(v, k)
        fa_lookup.setdefault(v.replace("''", "'"), k)
    en_lookup: dict[tuple[str, str], str] = {}
    files = [Path(p) for p in only] if only else sorted(LIB.rglob("*.dart"))
    total_u = total_e = 0
    for path in files:
        if "l10n" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            print("SKIP read", path, exc)
            continue
        if "adminTx(" not in text:
            continue
        rel = path.relative_to(LIB)
        try:
            u, e, new_en, new_fa = process_file(path, file_prefix(rel), used, fa_lookup, en_lookup)
        except OSError as exc:
            print("SKIP write", rel.as_posix(), exc)
            continue
        total_u += u
        total_e += e
        append_arb(EN_PATH, new_en)
        append_arb(FA_PATH, new_fa)
        if u or e:
            print(rel.as_posix(), "unwrap", u, "extract", e, "keys", len([k for k in new_en if not str(k).startswith("@")]))
    print("TOTAL unwrap", total_u, "extract", total_e)


if __name__ == "__main__":
    main()
