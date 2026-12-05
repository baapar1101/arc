from pathlib import Path

from _dump_persian_all import strip_comments
from _extract_persian_ui import ARABIC, parse_value, scan_dart_string

LIB = Path(__file__).resolve().parents[1] / "lib"
buckets = {"profile": 0, "business": 0, "admin": 0, "other": 0}
files: dict[str, list[tuple[int, str]]] = {k: [] for k in buckets}
total = 0
for path in LIB.rglob("*.dart"):
    if "l10n" in path.parts:
        continue
    rel = path.relative_to(LIB).as_posix()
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
    if not n:
        continue
    total += n
    parts = set(path.parts)
    if "admin" in parts or rel.startswith("pages/admin"):
        key = "admin"
    elif rel.startswith("pages/profile") or rel.startswith("pages/auth") or "profile" in parts:
        key = "profile"
    elif (
        rel.startswith("pages/business")
        or rel.startswith("pages/warehouse")
        or rel.startswith("pages/public")
        or rel.startswith("widgets/")
        or rel.startswith("controllers/")
        or rel.startswith("services/")
        or rel.startswith("models/")
        or rel.startswith("utils/")
    ):
        key = "business"
    else:
        key = "other"
    buckets[key] += n
    files[key].append((n, rel))
print("total", total)
for k in buckets:
    print(k, buckets[k], "files", len(files[k]))
print("--- profile ---")
for n, p in sorted(files["profile"], reverse=True)[:25]:
    print(f"{n:5} {p}")
print("--- business pages ---")
biz_pages = [x for x in files["business"] if x[1].startswith("pages/")]
for n, p in sorted(biz_pages, reverse=True)[:30]:
    print(f"{n:5} {p}")
print("--- business widgets ---")
biz_w = [x for x in files["business"] if x[1].startswith("widgets/")]
for n, p in sorted(biz_w, reverse=True)[:25]:
    print(f"{n:5} {p}")
