"""Replace illegal AppLocalizations.of(context) in services with a locale lookup helper."""
from __future__ import annotations

from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"

HELPER = """
AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}
"""

IMPORTS = [
    "import 'package:hesabix_ui/l10n/app_localizations.dart';\n",
    "import 'package:flutter/widgets.dart';\n",
    "import 'package:hesabix_ui/core/api_client.dart';\n",
]

FILES = [
    "services/person_group_service.dart",
    "services/public_invoice_share_service.dart",
    "services/business_pay_page_service.dart",
    "services/ping_pong_service.dart",
    "services/voice/voice_chat_controller_web.dart",
    "services/customer_service.dart",
    "services/year_end_closing_service.dart",
    "services/public_pay_page_service.dart",
    "services/public_person_share_service.dart",
]


def patch(rel: str) -> None:
    path = LIB / rel
    src = path.read_text(encoding="utf-8")
    for imp in IMPORTS:
        if imp not in src:
            src = imp + src
    if "_svcL10n()" not in src:
        # insert helper after imports
        lines = src.splitlines(keepends=True)
        insert_at = 0
        for i, line in enumerate(lines):
            if line.startswith("import "):
                insert_at = i + 1
        lines.insert(insert_at, "\n" + HELPER)
        src = "".join(lines)
    src = src.replace("AppLocalizations.of(context)", "_svcL10n()")
    path.write_text(src, encoding="utf-8")
    print(rel, "patched")


def main() -> None:
    for rel in FILES:
        patch(rel)


if __name__ == "__main__":
    main()
