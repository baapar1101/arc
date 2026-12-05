"""Add "tr": tr next to "is_fa": is_fa in PDF adapter dicts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    "adapters/api/v1/documents.py",
    "adapters/api/v1/products.py",
    "adapters/api/v1/kardex.py",
    "adapters/api/v1/transfers.py",
    "adapters/api/v1/expense_income.py",
    "adapters/api/v1/receipts_payments.py",
    "adapters/api/v1/payroll.py",
]

MARKER = '"is_fa": is_fa'


def main() -> None:
    for rel in FILES:
        path = ROOT / rel
        lines = path.read_text(encoding="utf-8").splitlines(True)
        out: list[str] = []
        n = 0
        i = 0
        while i < len(lines):
            out.append(lines[i])
            if MARKER in lines[i]:
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                if '"tr":' not in nxt and "'tr':" not in nxt:
                    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
                    out.append(f'{indent}"tr": tr,\n')
                    n += 1
            i += 1
        if n:
            path.write_text("".join(out), encoding="utf-8")
        print(rel, "added" if n else "ok", n)


if __name__ == "__main__":
    main()
