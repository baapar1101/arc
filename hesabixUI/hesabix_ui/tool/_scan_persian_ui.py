"""Count Persian string literals in Dart UI (not comments, not generated l10n)."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "lib"
ARABIC = re.compile(r"[\u0600-\u06FF]")
SKIP = {"l10n"}


def scan_dart_string(s: str, start: int) -> int | None:
    if start >= len(s) or s[start] not in "'\"":
        return None
    quote = s[start]
    raw = start >= 1 and s[start - 1] == "r"
    i = start + 1
    while i < len(s):
        ch = s[i]
        if not raw and ch == "\\":
            i += 2
            continue
        if ch == quote:
            return i + 1
        i += 1
    return None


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
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(src[i])
        i += 1
    return "".join(out)


def literals(src: str) -> list[str]:
    src = strip_comments(src)
    found = []
    i = 0
    while i < len(src):
        if src[i] in "'\"":
            end = scan_dart_string(src, i)
            if end is None:
                i += 1
                continue
            found.append(src[i:end])
            i = end
            continue
        i += 1
    return found


def main() -> None:
    per_file: Counter[str] = Counter()
    samples: dict[str, list[str]] = {}
    for path in ROOT.rglob("*.dart"):
        if any(p in SKIP for p in path.parts):
            continue
        text = path.read_text(encoding="utf-8")
        hits = []
        for lit in literals(text):
            inner = lit[1:-1]
            if ARABIC.search(inner):
                hits.append(inner[:80])
        if hits:
            rel = str(path.relative_to(ROOT)).replace("\\", "/")
            per_file[rel] = len(hits)
            samples[rel] = hits[:8]
    print(f"files={len(per_file)} literals={sum(per_file.values())}")
    for rel, n in per_file.most_common(40):
        print(f"{n:5} {rel}")
        for s in samples[rel][:3]:
            print(f"      {s}")


if __name__ == "__main__":
    main()
