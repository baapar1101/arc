import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../models/product_form_data.dart';

class ProductFormValidator {
  static String? validateName(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.repairShopProductNameRequired;
    }
    if (value.trim().length < 2) {
      return l10n.prodValProductNameMustBeAtLeast;
    }
    return null;
  }

  static String? validateCode(String? value, AppLocalizations l10n) {
    if (value != null && value.trim().isNotEmpty) {
      if (value.trim().length < 2) {
        return l10n.prodValProductCodeMustBeAtLeast;
      }
    }
    return null;
  }

  static String? validatePrice(String? value, AppLocalizations l10n, {String? fieldName}) {
    final name = fieldName ?? l10n.price;
    if (value != null && value.trim().isNotEmpty) {
      final price = num.tryParse(value.replaceAll(',', ''));
      if (price == null) {
        return l10n.prodValP0MustBeAValidNumber(name);
      }
      if (price < 0) {
        return l10n.prodValP0CannotBeNegative(name);
      }
    }
    return null;
  }

  static String? validateQuantity(String? value, AppLocalizations l10n, {String? fieldName}) {
    final name = fieldName ?? l10n.productCommercialInsightsQuantity;
    if (value != null && value.trim().isNotEmpty) {
      final quantity = int.tryParse(value);
      if (quantity == null) {
        return l10n.prodValP0MustBeAnInteger(name);
      }
      if (quantity < 0) {
        return l10n.prodValP0CannotBeNegative(name);
      }
    }
    return null;
  }

  static String? validateConversionFactor(String? value, AppLocalizations l10n) {
    if (value != null && value.trim().isNotEmpty) {
      final factor = num.tryParse(value);
      if (factor == null) {
        return l10n.prodValConversionFactorMustBeAValid;
      }
      if (factor <= 0) {
        return l10n.prodValConversionFactorMustBeGreaterThan;
      }
    }
    return null;
  }

  static String? validateTaxRate(String? value, AppLocalizations l10n, {String? fieldName}) {
    final name = fieldName ?? l10n.qsTaxRate;
    if (value != null && value.trim().isNotEmpty) {
      final rate = num.tryParse(value);
      if (rate == null) {
        return l10n.prodValP0MustBeAValidNumber(name);
      }
      if (rate < 0) {
        return l10n.prodValP0CannotBeNegative(name);
      }
      if (rate > 100) {
        return l10n.prodValP0CannotBeMoreThan100(name);
      }
    }
    return null;
  }

  static String? validateLeadTime(String? value, AppLocalizations l10n) {
    if (value != null && value.trim().isNotEmpty) {
      final days = int.tryParse(value);
      if (days == null) {
        return l10n.prodValLeadTimeMustBeAnInteger;
      }
      if (days < 0) {
        return l10n.prodValLeadTimeCannotBeNegative;
      }
      if (days > 365) {
        return l10n.prodValLeadTimeCannotBeMoreThan;
      }
    }
    return null;
  }

  static Map<String, String> validateFormData(ProductFormData formData, AppLocalizations l10n) {
    final errors = <String, String>{};

    if (formData.name.trim().isEmpty) {
      errors['name'] = l10n.repairShopProductNameRequired;
    }

    if (formData.baseSalesPrice != null && formData.baseSalesPrice! < 0) {
      errors['baseSalesPrice'] = l10n.prodValSalesPriceCannotBeNegative;
    }

    if (formData.basePurchasePrice != null && formData.basePurchasePrice! < 0) {
      errors['basePurchasePrice'] = l10n.prodValPurchasePriceCannotBeNegative;
    }

    if (formData.unitConversionFactor <= 0) {
      errors['unitConversionFactor'] = l10n.prodValConversionFactorMustBeGreaterThan;
    }

    if (formData.salesTaxRate != null) {
      if (formData.salesTaxRate! < 0) {
        errors['salesTaxRate'] = l10n.prodValSalesTaxRateCannotBeNegative;
      } else if (formData.salesTaxRate! > 100) {
        errors['salesTaxRate'] = l10n.prodValSalesTaxRateCannotBeMore;
      }
    }

    if (formData.purchaseTaxRate != null) {
      if (formData.purchaseTaxRate! < 0) {
        errors['purchaseTaxRate'] = l10n.prodValPurchaseTaxRateCannotBeNegative;
      } else if (formData.purchaseTaxRate! > 100) {
        errors['purchaseTaxRate'] = l10n.prodValPurchaseTaxRateCannotBeMore;
      }
    }

    if (formData.reorderPoint != null && formData.reorderPoint! < 0) {
      errors['reorderPoint'] = l10n.prodValReorderPointCannotBeNegative;
    }

    if (formData.minOrderQty != null && formData.minOrderQty! < 0) {
      errors['minOrderQty'] = l10n.prodValMinimumOrderQuantityCannotBeNegative;
    }

    if (formData.leadTimeDays != null) {
      if (formData.leadTimeDays! < 0) {
        errors['leadTimeDays'] = l10n.prodValLeadTimeCannotBeNegative;
      } else if (formData.leadTimeDays! > 365) {
        errors['leadTimeDays'] = l10n.prodValLeadTimeCannotBeMoreThan;
      }
    }

    return errors;
  }

  static bool isFormValid(ProductFormData formData, AppLocalizations l10n) {
    return validateFormData(formData, l10n).isEmpty;
  }
}
