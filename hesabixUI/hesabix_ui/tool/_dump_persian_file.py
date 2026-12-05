"""Dump unique Persian UI literals from one Dart file."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from _extract_persian_ui import ARABIC, looks_ui, parse_value, scan_dart_string

ROOT = Path(__file__).resolve().parents[1] / "lib"


def main() -> None:
    rel = sys.argv[1]
    use_all = len(sys.argv) > 2 and sys.argv[2] == "all"
    src = (ROOT / rel).read_text(encoding="utf-8")
    seen: dict[str, int] = {}
    i = 0
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                i += 1
                continue
            parsed = parse_value(src[i:end])
            ok_ctx = use_all or looks_ui(src, i)
            if parsed and ARABIC.search(parsed[0]) and ok_ctx and len(parsed[0].strip()) > 1:
                seen[parsed[0]] = seen.get(parsed[0], 0) + 1
            i = end
            continue
        i += 1
    items = [{"fa": k, "n": n} for k, n in sorted(seen.items(), key=lambda x: -x[1])]
    out = Path(__file__).resolve().parent / "_extract_out" / (Path(rel).stem + "_fa.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(rel, "unique", len(items), "total", sum(x["n"] for x in items), "->", out)


if __name__ == "__main__":
    main()
