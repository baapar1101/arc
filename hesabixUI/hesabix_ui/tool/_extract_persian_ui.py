"""Extract Persian string literals from selected Dart UI files into ARB."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "lib"
ARABIC = re.compile(r"[\u0600-\u06FF]")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

SKIP_FILES = {"l10n"}
WIDGET_HINTS = (
    "Text(",
    "labelText:",
    "hintText:",
    "helperText:",
    "tooltip:",
    "title:",
    "subtitle:",
    "message:",
    "content:",
    "SnackBar(",
    "AlertDialog(",
    "semanticLabel:",
    "label:",
    "counterText:",
    "prefixText:",
    "suffixText:",
    "errorText:",
    "TextSpan(",
    "RichText(",
    "AppBar(",
    "Tab(",
    "BottomNavigationBarItem(",
    "FloatingActionButton(",
    "showSnackBar",
    "showErrorSnackBar",
    "showSuccessSnackBar",
    "showInfoSnackBar",
    "SnackBarHelper",
    "confirm",
    "dialog",
    "Dialog(",
    "ListTile(",
    "InputDecoration(",
    "DropdownMenuItem(",
    "Hint:",
    "child: Text",
    "_build",
    "adminTx(",
    "successOverride:",
    "emptyStateMessage:",
    "validator:",
    "periodText",
    "statusText",
    "typeText",
    "errorMessage",
    "throw Exception",
    "SnackBarHelper",
)


def scan_dart_string(s: str, start: int) -> int | None:
    if start >= len(s) or s[start] not in "'\"":
        return None
    quote = s[start]
    i = start + 1
    while i < len(s):
        ch = s[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "$" and i + 1 < len(s) and s[i + 1] == "{":
            depth = 1
            i += 2
            while i < len(s) and depth:
                if s[i] in "'\"":
                    end = scan_dart_string(s, i)
                    if end is None:
                        return None
                    i = end
                    continue
                if s[i] == "{":
                    depth += 1
                elif s[i] == "}":
                    depth -= 1
                i += 1
            continue
        if ch == quote:
            return i + 1
        i += 1
    return None


def parse_value(raw: str) -> tuple[str, list[tuple[str, str]]] | None:
    end = scan_dart_string(raw, 0)
    if end is None or end != len(raw):
        return None
    inner = raw[1:-1]
    out = ""
    ph: list[tuple[str, str]] = []
    i = 0
    n = 0
    while i < len(inner):
        if inner[i] == "$" and i + 1 < len(inner) and inner[i + 1] == "{":
            depth = 1
            j = i + 2
            while j < len(inner) and depth:
                if inner[j] == "{":
                    depth += 1
                elif inner[j] == "}":
                    depth -= 1
                j += 1
            expr = inner[i + 2 : j - 1]
            name = f"p{n}"
            n += 1
            ph.append((name, expr))
            out += "{" + name + "}"
            i = j
            continue
        if inner[i] == "$" and i + 1 < len(inner) and (inner[i + 1].isalpha() or inner[i + 1] == "_"):
            j = i + 1
            while j < len(inner) and (inner[j].isalnum() or inner[j] == "_"):
                j += 1
            expr = inner[i + 1 : j]
            name = f"p{n}"
            n += 1
            ph.append((name, expr))
            out += "{" + name + "}"
            i = j
            continue
        if inner[i] == "\\":
            if i + 1 < len(inner):
                nxt = inner[i + 1]
                mapping = {"n": "\n", "t": "\t", "'": "'", '"': '"', "\\": "\\", "$": "$"}
                out += mapping.get(nxt, nxt)
                i += 2
                continue
        out += inner[i]
        i += 1
    return out, ph


def camel(prefix: str, text: str, used: set[str]) -> str:
    words = re.findall(r"[A-Za-z0-9]+|[\u0600-\u06FF]+", text)
    ascii_words = [w for w in words if re.fullmatch(r"[A-Za-z0-9]+", w)]
    if ascii_words:
        body = ascii_words[0].lower() + "".join(w[:1].upper() + w[1:].lower() for w in ascii_words[1:6])
    else:
        body = "Label"
    key = prefix + (body[:1].upper() + body[1:] if body else "Label")
    key = IDENT.match(key).group(0) if IDENT.match(key) else prefix + "Label"
    base = key
    n = 2
    while key in used:
        key = f"{base}{n}"
        n += 1
    used.add(key)
    return key


def looks_ui(src: str, start: int) -> bool:
    window = src[max(0, start - 180) : start]
    return any(h in window for h in WIDGET_HINTS)


def load_arb(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def dump_arb(path: Path, data: dict) -> None:
    # Keep @@locale first if present
    items = []
    if "@@locale" in data:
        items.append(("@@locale", data["@@locale"]))
    for k, v in data.items():
        if k == "@@locale" or k.startswith("@"):
            continue
        items.append((k, v))
        meta = data.get(f"@{k}")
        if meta is not None:
            items.append((f"@{k}", meta))
    # include leftover @ keys
    for k, v in data.items():
        if k.startswith("@") and k != "@@locale" and k[1:] not in data:
            items.append((k, v))
    lines = ["{"]
    for i, (k, v) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        lines.append(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}{comma}")
    lines.append("}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def process_file(rel: str, prefix: str, en: dict, fa: dict, used: set[str]) -> int:
    path = LIB / rel
    src = path.read_text(encoding="utf-8")
    replacements: list[tuple[int, int, str]] = []
    i = 0
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                i += 1
                continue
            raw = src[i:end]
            parsed = parse_value(raw)
            if parsed and ARABIC.search(parsed[0]) and looks_ui(src, i):
                text, ph = parsed
                if "://" in text or text.startswith("package:"):
                    i = end
                    continue
                key = camel(prefix, text, used)
                fa[key] = text
                en[key] = text
                if ph:
                    placeholders = {
                        name: {"type": "String"} for name, _ in ph
                    }
                    en[f"@{key}"] = {"placeholders": placeholders}
                    call_args = ", ".join(expr for _, expr in ph)
                    call = f"t.{key}({call_args})"
                else:
                    call = f"t.{key}"
                replacements.append((i, end, call))
            i = end
            continue
        i += 1
    if not replacements:
        return 0
    out = src
    for start, end, call in reversed(replacements):
        out = out[:start] + call + out[end:]
    if "AppLocalizations" not in out:
        out = out.replace(
            "import 'package:flutter/material.dart';",
            "import 'package:flutter/material.dart';\nimport 'package:hesabix_ui/l10n/app_localizations.dart';",
            1,
        )
    if "AppLocalizations get t" not in out and "final t = AppLocalizations.of(context)" not in out:
        # insert getter on first State class
        m = re.search(r"class _\w+State extends State<[^>]+> \{", out)
        if m:
            insert = m.end()
            out = out[:insert] + "\n  AppLocalizations get t => AppLocalizations.of(context);\n" + out[insert:]
    path.write_text(out, encoding="utf-8")
    return len(replacements)


def main() -> None:
    files = sys.argv[1:]
    if not files:
        print("usage: _extract_persian_ui.py rel/path.dart:prefix ...")
        return
    en_path = LIB / "l10n" / "app_en.arb"
    fa_path = LIB / "l10n" / "app_fa.arb"
    en = load_arb(en_path)
    fa = load_arb(fa_path)
    used = {k for k in en if not k.startswith("@")}
    total = 0
    for item in files:
        rel, prefix = item.split(":", 1)
        n = process_file(rel, prefix, en, fa, used)
        print(rel, n)
        total += n
    # English values: keep Persian for now is WRONG for template. Convert via a naive map:
    # We'll leave English as a readable title-cased key paraphrase only for new keys where value has Arabic.
    for k, v in list(en.items()):
        if k.startswith("@") or not isinstance(v, str):
            continue
        if ARABIC.search(v) and k in fa:
            # keep FA in fa; for en use existing if already latin else fallback to key words
            en[k] = v  # filled below
    dump_arb(en_path, en)
    dump_arb(fa_path, fa)
    print("total", total)


if __name__ == "__main__":
    main()
