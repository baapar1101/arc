"""Move unused workflow fa/en extension getters into ARB, then strip ternaries."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "lib" / "extensions" / "workflow_localizations_extension.dart").read_text(encoding="utf-8")
pat = re.compile(
    r"String get (\w+) =>\s*localeName == 'fa'\s*\??\s*'((?:\\'|[^'])*)'\s*:\s*'((?:\\'|[^'])*)';",
    re.S,
)
uniq: dict[str, tuple[str, str]] = {}
for key, fa, en in pat.findall(src):
    uniq[key] = (fa, en.replace("\\'", "'"))
print("keys", len(uniq), list(uniq)[:5])

def append_arb(path: Path, locale_is_fa: bool) -> int:
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    added = 0
    parts: list[str] = []
    for key, (fa, en) in uniq.items():
        if key in data:
            continue
        val = fa if locale_is_fa else en.replace("'", "''")
        val_json = json.dumps(val, ensure_ascii=False)
        parts.append(f'  {json.dumps(key)}: {val_json}')
        added += 1
    if not parts:
        return 0
    stripped = text.rstrip()
    if not stripped.endswith("}"):
        raise SystemExit(f"unexpected arb ending {path}")
    body = stripped[:-1].rstrip()
    if not body.endswith(","):
        body += ","
    body += "\n" + ",\n".join(parts) + "\n}\n"
    path.write_text(body, encoding="utf-8")
    return added

en_n = append_arb(ROOT / "lib" / "l10n" / "app_en.arb", False)
fa_n = append_arb(ROOT / "lib" / "l10n" / "app_fa.arb", True)
print("en", en_n, "fa", fa_n)

(ROOT / "lib" / "extensions" / "workflow_localizations_extension.dart").write_text(
    """import '../l10n/app_localizations.dart';

/// Field-name helper for workflow node config (labels live in ARB).
extension WorkflowLocalizations on AppLocalizations {
  String formatFieldName(String fieldKey) {
    return fieldKey
        .replaceAll('_', ' ')
        .split(' ')
        .map((word) => word.isEmpty ? '' : word[0].toUpperCase() + word.substring(1))
        .join(' ');
  }
}
""",
    encoding="utf-8",
)
print("rewrote extension")
