"""Count remaining non-comment Persian string literals per Dart file."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from _dump_persian_all import strip_comments
from _extract_persian_ui import ARABIC, parse_value, scan_dart_string

LIB = Path(__file__).resolve().parents[1] / "lib"
counts: list[tuple[int, str]] = []
total = 0
files = 0
for path in LIB.rglob("*.dart"):
    if "l10n" in path.parts:
        continue
    src = strip_comments(path.read_text(encoding="utf-8"))
    n = 0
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
                    n += 1
            i = end
            continue
        i += 1
    if n:
        files += 1
        total += n
        counts.append((n, path.relative_to(LIB).as_posix()))
counts.sort(reverse=True)
print("files", files, "literals", total)
for n, p in counts[:40]:
    print(f"{n:5} {p}")
