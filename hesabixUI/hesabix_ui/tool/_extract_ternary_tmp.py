"""Extract Dart bilingual ternaries isFa ? 'fa' : 'en' into ARB keys."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

COMMON = {
    "close": "close",
    "search": "search",
    "refresh": "refresh",
    "next": "next",
    "previous": "previous",
    "all": "all",
    "retry": "retry",
}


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
            expr = inner[i:j]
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
            expr = inner[i:j]
            name = f"p{n}"
            n += 1
            ph.append((name, expr))
            out += "{" + name + "}"
            i = j
            continue
        out += inner[i]
        i += 1
    return out, ph


def camel(en: str, used: set[str], prefix: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", en)
    if not words:
        words = ["Item"]
    base = words[0].lower() + "".join(w[:1].upper() + w[1:] for w in words[1:])
    base = re.sub(r"[^A-Za-z0-9]", "", base) or "item"
    if base[0].isdigit():
        base = "n" + base
    key = prefix + base[:1].upper() + base[1:]
    key = key[:80]
    orig = key
    n = 2
    while key in used:
        key = f"{orig}{n}"
        n += 1
    used.add(key)
    return key


def dart_call(key: str, ph: list[tuple[str, str]]) -> str:
    if not ph:
        return f"t.{key}"
    args = []
    for _, expr in ph:
        if expr.startswith("${") and expr.endswith("}"):
            inner = expr[2:-1]
        elif expr.startswith("$"):
            inner = expr[1:]
        else:
            inner = expr
        args.append(f"'${{{inner}}}'")
    return f"t.{key}({', '.join(args)})"


TRIGGERS = [
    "localeName.startsWith('fa')",
    "languageCode == 'fa'",
    "isFa",
]


def find_ternaries(text: str) -> list[tuple[int, int, str, str]]:
    """Return (start, end, fa_raw, en_raw) for bilingual string ternaries."""
    out = []
    i = 0
    while i < len(text):
        hit = None
        for trig in TRIGGERS:
            p = text.find(trig, i)
            if p >= 0 and (hit is None or p < hit[0]):
                hit = (p, trig)
        if hit is None:
            break
        p, trig = hit
        # avoid matching inside identifiers like isFamily
        if trig == "isFa" and p + 4 < len(text) and (text[p + 4].isalnum() or text[p + 4] == "_"):
            i = p + 4
            continue
        j = p + len(trig)
        while j < len(text) and text[j] in " \t\r\n":
            j += 1
        if j >= len(text) or text[j] != "?":
            i = p + 1
            continue
        j += 1
        while j < len(text) and text[j] in " \t\r\n":
            j += 1
        if j >= len(text) or text[j] not in "'\"":
            i = p + 1
            continue
        end_fa = scan_dart_string(text, j)
        if end_fa is None:
            i = p + 1
            continue
        fa_raw = text[j:end_fa]
        k = end_fa
        while k < len(text) and text[k] in " \t\r\n":
            k += 1
        if k >= len(text) or text[k] != ":":
            i = p + 1
            continue
        k += 1
        while k < len(text) and text[k] in " \t\r\n":
            k += 1
        if k >= len(text) or text[k] not in "'\"":
            i = p + 1
            continue
        end_en = scan_dart_string(text, k)
        if end_en is None:
            i = p + 1
            continue
        en_raw = text[k:end_en]
        out.append((p, end_en, fa_raw, en_raw))
        i = end_en
    return out


def extract_file(path: Path, prefix: str) -> tuple[str, list[dict], int]:
    text = path.read_text(encoding="utf-8")
    ternaries = find_ternaries(text)
    used = set(COMMON.values())
    by_en: dict[str, str] = {}
    entries: list[dict] = []
    skipped = 0
    new_text = text
    for start, end, fa_raw, en_raw in reversed(ternaries):
        fa_p = parse_value(fa_raw)
        en_p = parse_value(en_raw)
        if fa_p is None or en_p is None:
            skipped += 1
            continue
        fa_t, fa_ph = fa_p
        en_t, en_ph = en_p
        ph = en_ph or fa_ph
        lookup = en_t.strip().lower()
        reuse = None if ph else COMMON.get(lookup)
        if reuse:
            key = reuse
        elif en_t in by_en:
            key = by_en[en_t]
        else:
            key = camel(en_t.replace("{", " ").replace("}", " "), used, prefix)
            by_en[en_t] = key
            entries.append({"key": key, "en": en_t, "fa": fa_t, "placeholders": [p[0] for p in ph]})
        new_text = new_text[:start] + dart_call(key, ph) + new_text[end:]
    entries.reverse()
    return new_text, entries, skipped


def arb_fragment(entries: list[dict], lang: str) -> str:
    lines = []
    seen = set()
    for e in entries:
        if e["key"] in seen:
            continue
        seen.add(e["key"])
        text = e["en"] if lang == "en" else e["fa"]
        lines.append(f'  "{e["key"]}": {json.dumps(text, ensure_ascii=False)},')
        if lang == "en" and e["placeholders"]:
            ph = {p: {"type": "String"} for p in e["placeholders"]}
            lines.append(f'  "@{e["key"]}": {json.dumps({"placeholders": ph}, ensure_ascii=False)},')
    return "\n".join(lines)


def main() -> None:
    path = Path(sys.argv[1])
    prefix = sys.argv[2]
    out_dir = Path(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)
    new_text, entries, skipped = extract_file(path, prefix)
    print(f"{path.name}: {len(entries)} keys, skipped {skipped}", file=sys.stderr)
    (out_dir / f"{path.stem}.extracted.dart").write_text(new_text, encoding="utf-8")
    (out_dir / f"{path.stem}.en.arbfrag").write_text(arb_fragment(entries, "en"), encoding="utf-8")
    (out_dir / f"{path.stem}.fa.arbfrag").write_text(arb_fragment(entries, "fa"), encoding="utf-8")
    print(len(entries), skipped)


if __name__ == "__main__":
    main()
