from pathlib import Path

from _dump_persian_all import strip_comments
from _extract_persian_ui import ARABIC, parse_value, scan_dart_string

LIB = Path(__file__).resolve().parents[1] / "lib"
SKIP = {
    "widgets/data_table/example_usage.dart",
    "widgets/workflow/workflow_templates.dart",
    "widgets/zohal/identity_inquiry_dialog_example.dart",
    "widgets/support/operator_inbox_list.dart",
    "widgets/invoice/customer_combobox_widget.dart",
    "widgets/data_table/data_table_widget.dart",
}
counts: list[tuple[int, str]] = []
for path in LIB.rglob("*.dart"):
    rel = path.relative_to(LIB).as_posix()
    if not rel.startswith("widgets/"):
        continue
    if rel in SKIP:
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
        counts.append((n, rel))
counts.sort(reverse=True)
print("widgets remaining", sum(n for n, _ in counts), "files", len(counts))
for n, p in counts[:50]:
    print(f"{n:5} {p}")
