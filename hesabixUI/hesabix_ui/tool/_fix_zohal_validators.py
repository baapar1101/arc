import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / "lib" / "widgets" / "zohal" / "common" / "zohal_validators.dart"
src = path.read_text(encoding="utf-8")
src = re.sub(
    r"static String\? validate(\w+)\(String\? value\)",
    r"static String? validate\1(String? value, AppLocalizations l10n)",
    src,
)
src = src.replace("AppLocalizations.of(context)", "l10n")
path.write_text(src, encoding="utf-8")
print("validators rewritten")

inq = root / "lib" / "widgets" / "zohal" / "inquiry_widgets"
for dart in inq.rglob("*.dart"):
    text = dart.read_text(encoding="utf-8")
    orig = text
    text = re.sub(
        r"validator:\s*ZohalValidators\.(\w+),",
        r"validator: (v) => ZohalValidators.\1(v, AppLocalizations.of(context)),",
        text,
    )
    if "AppLocalizations.of(context)" in text and "app_localizations.dart" not in text:
        if "import 'package:flutter/material.dart';" in text:
            text = text.replace(
                "import 'package:flutter/material.dart';",
                "import 'package:flutter/material.dart';\nimport 'package:hesabix_ui/l10n/app_localizations.dart';",
                1,
            )
        else:
            text = "import 'package:hesabix_ui/l10n/app_localizations.dart';\n" + text
    if text != orig:
        dart.write_text(text, encoding="utf-8")
        print("updated", dart.relative_to(root).as_posix())
