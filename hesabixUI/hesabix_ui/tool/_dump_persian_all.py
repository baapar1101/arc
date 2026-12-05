"""Dump unique non-comment Persian string literals from a Dart file (no widget-hint filter)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from _extract_persian_ui import ARABIC, parse_value, scan_dart_string

ROOT = Path(__file__).resolve().parents[1] / "lib"


def strip_comments(src: str) -> str:
    out = []
    i = 0
    n = len(src)
    while i < n:
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                out.append(src[i])
                i += 1
                continue
            out.append(src[i:end])
            i = end
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            if j < 0:
                out.append("\n")
                break
            out.append("\n")
            i = j + 1
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                break
            out.append(" ")
            i = j + 2
            continue
        out.append(src[i])
        i += 1
    return "".join(out)


def main() -> None:
    rel = sys.argv[1]
    src = strip_comments((ROOT / rel).read_text(encoding="utf-8"))
    seen: dict[str, int] = {}
    i = 0
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                i += 1
                continue
            parsed = parse_value(src[i:end])
            if parsed and ARABIC.search(parsed[0]) and len(parsed[0].strip()) > 1:
                text = parsed[0]
                if "://" not in text and not text.startswith("package:"):
                    seen[text] = seen.get(text, 0) + 1
            i = end
            continue
        i += 1
    items = [{"fa": k, "n": n} for k, n in sorted(seen.items(), key=lambda x: -x[1])]
    out = Path(__file__).resolve().parent / "_extract_out" / (Path(rel).stem + "_all_fa.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(rel, "unique", len(items), "total", sum(x["n"] for x in items), "->", out)


if __name__ == "__main__":
    main()
