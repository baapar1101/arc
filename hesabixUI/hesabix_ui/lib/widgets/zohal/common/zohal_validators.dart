import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../../utils/number_normalizer.dart';

/// اعتبارسنج‌های مشترک برای فرم‌های استعلام زحل
class ZohalValidators {
  /// اعتبارسنجی شماره کارت بانکی (16 رقم)
  static String? validateCardNumber(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValCardNumberIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.length != 16) {
      return l10n.zohalValCardNumberMustBe16Digits;
    }
    
    if (!RegExp(r'^\d{16}$').hasMatch(cleaned)) {
      return l10n.zohalValInvalidCardNumber;
    }
    
    // اعتبارسنجی الگوریتم Luhn (اختیاری - برای بررسی دقیق‌تر)
    if (!_isValidLuhn(cleaned)) {
      return l10n.zohalValInvalidCardNumber;
    }
    
    return null;
  }

  /// اعتبارسنجی شماره شبا (IR + 24 رقم)
  static String? validateIban(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValIbanIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim().replaceAll(RegExp(r'[\s\-]'), ''));
    
    // فرمت IRXXXXXXXXXXXX (24 رقم بعد از IR)
    if (!RegExp(r'^IR\d{24}$', caseSensitive: false).hasMatch(cleaned)) {
      return l10n.zohalValIbanMustStartWithIrAnd;
    }
    
    return null;
  }

  /// اعتبارسنجی کد ملی ایرانی (10 رقم)
  static String? validateNationalCode(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.nationalIdRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.length != 10) {
      return l10n.nationalIdInvalidLength;
    }
    
    if (!RegExp(r'^\d{10}$').hasMatch(cleaned)) {
      return l10n.nationalIdInvalid;
    }
    
    // اعتبارسنجی الگوریتم کد ملی ایرانی
    if (!_isValidNationalCode(cleaned)) {
      return l10n.nationalIdInvalid;
    }
    
    return null;
  }

  /// اعتبارسنجی شماره موبایل ایرانی
  static String? validateMobile(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.verifyPgMobileNumberIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    // فرمت: 09123456789 یا 9123456789
    if (!RegExp(r'^(09|9)\d{9}$').hasMatch(cleaned)) {
      return l10n.zohalValInvalidMobileNumberEG09123456789;
    }
    
    return null;
  }

  /// اعتبارسنجی کد پستی (10 رقم)
  static String? validatePostalCode(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValPostalCodeIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.length != 10) {
      return l10n.zohalValPostalCodeMustBe10Digits;
    }
    
    if (!RegExp(r'^\d{10}$').hasMatch(cleaned)) {
      return l10n.zohalValInvalidPostalCode;
    }
    
    return null;
  }

  /// اعتبارسنجی شماره حساب بانکی
  static String? validateBankAccount(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValAccountNumberIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.length < 5 || cleaned.length > 19) {
      return l10n.zohalValAccountNumberMustBe5To;
    }
    
    return null;
  }

  /// اعتبارسنجی کد بانک (2 تا 3 رقم)
  static String? validateBankCode(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValBankCodeIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.length < 2 || cleaned.length > 3) {
      return l10n.zohalValBankCodeMustBe2Or;
    }
    
    return null;
  }

  /// اعتبارسنجی نام فارسی
  static String? validatePersianName(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.monNameIsRequired;
    }
    
    final trimmed = value.trim();
    
    if (trimmed.length < 2) {
      return l10n.zohalValNameMustBeAtLeast2;
    }
    
    // بررسی اینکه فقط حروف فارسی و فاصله داشته باشد
    if (!RegExp(r'^[\u0600-\u06FF\s]+$').hasMatch(trimmed)) {
      return l10n.zohalValPleaseEnterTheNameInPersian;
    }
    
    return null;
  }

  /// اعتبارسنجی URL
  static String? validateUrl(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValWebsiteUrlIsRequired;
    }
    
    final trimmed = value.trim();
    
    // بررسی فرمت URL
    final uri = Uri.tryParse(trimmed);
    if (uri == null || !uri.hasScheme) {
      // اگر scheme ندارد، http:// اضافه می‌کنیم و دوباره بررسی می‌کنیم
      final uriWithScheme = Uri.tryParse('http://$trimmed');
      if (uriWithScheme == null || !uriWithScheme.hasAuthority) {
        return l10n.zohalValInvalidWebsiteUrlEGExample;
      }
    }
    
    return null;
  }

  /// اعتبارسنجی شناسه صیادی (16 رقم)
  static String? validateSayadId(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValSayadIdIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.length != 16) {
      return l10n.zohalValSayadIdMustBe16Digits;
    }
    
    return null;
  }

  /// اعتبارسنجی شماره پلاک خودرو
  static String? validatePlateNumber(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValPlateNumberIsRequired;
    }
    
    final trimmed = value.trim();
    
    if (trimmed.length < 5) {
      return l10n.zohalValInvalidPlateNumber;
    }
    
    return null;
  }

  /// اعتبارسنجی کد منطقه
  static String? validateRegionCode(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValRegionCodeIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.isEmpty || cleaned.length > 3) {
      return l10n.zohalValInvalidRegionCode;
    }
    
    return null;
  }

  /// اعتبارسنجی شناسه ملی شرکت
  static String? validateCompanyNationalId(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValCompanyNationalIdIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.length != 11) {
      return l10n.zohalValCompanyNationalIdMustBe11;
    }
    
    return null;
  }

  /// اعتبارسنجی OTP (4 تا 6 رقم)
  static String? validateOtp(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValVerificationCodeIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim()).replaceAll(RegExp(r'[^\d]'), '');
    
    if (cleaned.length < 4 || cleaned.length > 6) {
      return l10n.zohalValVerificationCodeMustBe4To;
    }
    
    return null;
  }

  /// اعتبارسنجی نوع ملیت
  static String? validateNationalityType(String? value, AppLocalizations l10n) {
    if (value == null || value.trim().isEmpty) {
      return l10n.zohalValNationalityTypeIsRequired;
    }
    
    final cleaned = toEnglishDigits(value.trim());
    final type = int.tryParse(cleaned);
    
    if (type == null || (type != 1 && type != 2)) {
      return l10n.zohalValNationalityTypeMustBe1Iranian;
    }
    
    return null;
  }

  // ==================== Helper Methods ====================

  /// بررسی الگوریتم Luhn برای شماره کارت
  static bool _isValidLuhn(String cardNumber) {
    int sum = 0;
    bool alternate = false;
    
    for (int i = cardNumber.length - 1; i >= 0; i--) {
      int n = int.parse(cardNumber[i]);
      
      if (alternate) {
        n *= 2;
        if (n > 9) {
          n = (n % 10) + 1;
        }
      }
      
      sum += n;
      alternate = !alternate;
    }
    
    return (sum % 10) == 0;
  }

  /// بررسی الگوریتم کد ملی ایرانی
  static bool _isValidNationalCode(String code) {
    // کدهای یکسان معتبر نیستند
    if (RegExp(r'^(\d)\1{9}$').hasMatch(code)) {
      return false;
    }
    
    if (code.isEmpty) {
      return false;
    }
    
    int sum = 0;
    for (int i = 0; i < 9; i++) {
      sum += int.parse(code[i]) * (10 - i);
    }
    
    int remainder = sum % 11;
    int checkDigit = int.parse(code[9]);
    
    if (remainder < 2) {
      return checkDigit == remainder;
    } else {
      return checkDigit == (11 - remainder);
    }
  }
}
