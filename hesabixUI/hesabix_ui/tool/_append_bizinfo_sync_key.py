import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "lib" / "l10n"
keys_en = {"bizInfoSyncIsNotPerformedForThatInvoice": "Sync is not performed for that invoice."}
keys_fa = {"bizInfoSyncIsNotPerformedForThatInvoice": "همگام‌سازی برای آن فاکتور انجام نمی‌شود."}


def append(path: Path, keys: dict[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    items = list(keys.items())
    lines = []
    for idx, (k, v) in enumerate(items):
        comma = "," if idx < len(items) - 1 else ""
        lines.append(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}{comma}")
    path.write_text(head + "\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")


append(ROOT / "app_en.arb", keys_en)
append(ROOT / "app_fa.arb", keys_fa)
print("ok")
