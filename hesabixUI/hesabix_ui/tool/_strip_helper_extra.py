from pathlib import Path

p = Path(__file__).resolve().parents[1] / "lib/pages/system_settings/utils/localization_helper.dart"
text = p.read_text(encoding="utf-8")
start = text.find("  static String? _extraRemoved")
end = text.find("  /// Get localized description for a settings item")
if start < 0 or end < 0:
    raise SystemExit(f"markers not found start={start} end={end}")
text = text[:start] + text[end:]
text = text.replace("import 'package:hesabix_ui/core/locale_support.dart';\n", "")
text = text.replace("        return _extra(t, key) ?? key;", "        return key;")
text = text.replace(
    """      default:
        final extra = _extra(t, key);
        return extra ?? key;""",
    "      default:\n        return key;",
)
p.write_text(text, encoding="utf-8")
print("stripped extra, leftover", "_extra" in text)
