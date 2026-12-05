from pathlib import Path
from _apply_reuse_batch import apply_file, icu_norm
import json
import sys

LIB = Path(__file__).resolve().parents[1] / "lib"
OUT = Path(__file__).resolve().parent / "_extract_out"

fa = json.loads((LIB / "l10n" / "app_fa.arb").read_text(encoding="utf-8"))
lookup: dict[str, str] = {}
for k, v in fa.items():
    if k.startswith("@") or not isinstance(v, str):
        continue
    lookup.setdefault(v, k)
    lookup.setdefault(icu_norm(v), k)

paths: list[Path] = []
if len(sys.argv) > 1:
    paths = [LIB / p if not Path(p).is_absolute() else Path(p) for p in sys.argv[1:]]
else:
    for left in OUT.glob("*_left.json"):
        stem = left.name.replace("_left.json", "")
        matches = list(LIB.rglob(stem + ".dart"))
        if matches:
            paths.append(matches[0])

total_r = total_left = 0
for path in paths:
    r, left = apply_file(path, lookup, OUT)
    total_r += r
    total_left += sum(x["n"] for x in left)
    print(path.relative_to(LIB).as_posix(), "reuse", r, "left", len(left), sum(x["n"] for x in left))
print("TOTAL reuse", total_r, "left_occurrences", total_left)
