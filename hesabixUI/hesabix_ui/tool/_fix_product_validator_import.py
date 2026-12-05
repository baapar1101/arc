from pathlib import Path

ctrl = Path(__file__).resolve().parents[1] / "lib" / "controllers" / "product_form_controller.dart"
src = ctrl.read_text(encoding="utf-8")
if "app_localizations.dart" not in src:
    src = src.replace(
        "import 'package:flutter/material.dart';\n",
        "import 'package:flutter/material.dart';\nimport 'package:hesabix_ui/l10n/app_localizations.dart';\n",
        1,
    )
    ctrl.write_text(src, encoding="utf-8")
    print("controller import added")
else:
    print("controller already imported")

test = Path(__file__).resolve().parents[1] / "test" / "product_form_test.dart"
ts = test.read_text(encoding="utf-8")
if "lookupAppLocalizations" not in ts:
    ts = ts.replace(
        "import 'package:hesabix_ui/utils/product_form_validator.dart';",
        "import 'package:flutter/material.dart';\n"
        "import 'package:hesabix_ui/l10n/app_localizations.dart';\n"
        "import 'package:hesabix_ui/utils/product_form_validator.dart';",
    )
    ts = ts.replace(
        "  group('ProductFormValidator Tests', () {\n    test('should validate name correctly', () {",
        "  group('ProductFormValidator Tests', () {\n"
        "    final l10n = lookupAppLocalizations(const Locale('fa'));\n"
        "    test('should validate name correctly', () {",
    )
    replacements = [
        ("ProductFormValidator.validateName(null)", "ProductFormValidator.validateName(null, l10n)"),
        ("ProductFormValidator.validateName('')", "ProductFormValidator.validateName('', l10n)"),
        ("ProductFormValidator.validateName(' ')", "ProductFormValidator.validateName(' ', l10n)"),
        ("ProductFormValidator.validateName('ک')", "ProductFormValidator.validateName('ک', l10n)"),
        ("ProductFormValidator.validateName('کالا')", "ProductFormValidator.validateName('کالا', l10n)"),
        ("ProductFormValidator.validatePrice('')", "ProductFormValidator.validatePrice('', l10n)"),
        ("ProductFormValidator.validatePrice('100')", "ProductFormValidator.validatePrice('100', l10n)"),
        ("ProductFormValidator.validatePrice('100.50')", "ProductFormValidator.validatePrice('100.50', l10n)"),
        ("ProductFormValidator.validatePrice('abc')", "ProductFormValidator.validatePrice('abc', l10n)"),
        ("ProductFormValidator.validatePrice('-10')", "ProductFormValidator.validatePrice('-10', l10n)"),
        ("ProductFormValidator.validateTaxRate('')", "ProductFormValidator.validateTaxRate('', l10n)"),
        ("ProductFormValidator.validateTaxRate('9')", "ProductFormValidator.validateTaxRate('9', l10n)"),
        ("ProductFormValidator.validateTaxRate('9.5')", "ProductFormValidator.validateTaxRate('9.5', l10n)"),
        ("ProductFormValidator.validateTaxRate('100')", "ProductFormValidator.validateTaxRate('100', l10n)"),
        ("ProductFormValidator.validateTaxRate('abc')", "ProductFormValidator.validateTaxRate('abc', l10n)"),
        ("ProductFormValidator.validateTaxRate('-5')", "ProductFormValidator.validateTaxRate('-5', l10n)"),
        ("ProductFormValidator.validateTaxRate('101')", "ProductFormValidator.validateTaxRate('101', l10n)"),
        ("ProductFormValidator.validateConversionFactor('')", "ProductFormValidator.validateConversionFactor('', l10n)"),
        ("ProductFormValidator.validateConversionFactor('2')", "ProductFormValidator.validateConversionFactor('2', l10n)"),
        ("ProductFormValidator.validateConversionFactor('2.5')", "ProductFormValidator.validateConversionFactor('2.5', l10n)"),
        ("ProductFormValidator.validateConversionFactor('abc')", "ProductFormValidator.validateConversionFactor('abc', l10n)"),
        ("ProductFormValidator.validateConversionFactor('0')", "ProductFormValidator.validateConversionFactor('0', l10n)"),
        ("ProductFormValidator.validateConversionFactor('-1')", "ProductFormValidator.validateConversionFactor('-1', l10n)"),
        ("ProductFormValidator.validateLeadTime('')", "ProductFormValidator.validateLeadTime('', l10n)"),
        ("ProductFormValidator.validateLeadTime('7')", "ProductFormValidator.validateLeadTime('7', l10n)"),
        ("ProductFormValidator.validateLeadTime('365')", "ProductFormValidator.validateLeadTime('365', l10n)"),
        ("ProductFormValidator.validateLeadTime('abc')", "ProductFormValidator.validateLeadTime('abc', l10n)"),
        ("ProductFormValidator.validateLeadTime('-1')", "ProductFormValidator.validateLeadTime('-1', l10n)"),
        ("ProductFormValidator.validateLeadTime('366')", "ProductFormValidator.validateLeadTime('366', l10n)"),
        ("ProductFormValidator.isFormValid(validData)", "ProductFormValidator.isFormValid(validData, l10n)"),
        ("ProductFormValidator.isFormValid(invalidData)", "ProductFormValidator.isFormValid(invalidData, l10n)"),
        ("ProductFormValidator.validateFormData(invalidData)", "ProductFormValidator.validateFormData(invalidData, l10n)"),
    ]
    for a, b in replacements:
        ts = ts.replace(a, b)
    test.write_text(ts, encoding="utf-8")
    print("tests updated")
else:
    print("tests already updated")
