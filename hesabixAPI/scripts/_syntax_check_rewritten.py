import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
files = list((ROOT / "adapters/api/v1").glob("*.py")) + list((ROOT / "app/services").glob("*export*.py"))
for p in files:
    t = p.read_text(encoding="utf-8")
    if "if is_fa else" not in t and "tr.t(" not in t:
        continue
    ast.parse(t)
    print(f"{p.relative_to(ROOT).as_posix():55} lines={len(t.splitlines()):5} ternary={t.count('if is_fa else'):3} tr.t={t.count('tr.t('):3}")
