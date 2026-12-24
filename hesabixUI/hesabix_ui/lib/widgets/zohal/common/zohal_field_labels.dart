import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

/// Localized labels and hints for Zohal inquiry fields.
class ZohalFieldLabels {
  ZohalFieldLabels(this.t);

  final AppLocalizations t;

  factory ZohalFieldLabels.of(BuildContext context) =>
      ZohalFieldLabels(appL10n());

  String get cardNumber => t.zohalFldBankCardNumber;
  String get iban => t.shebaNumber;
  String get bankAccount => t.zohalFldBankAccountNumber;
  String get bankCode => t.zohalFldBankCode;
  String get name => t.firstName;
  String get nationalCode => t.nationalId;
  String get mobile => t.workflowFieldDescMobile;
  String get phone => t.workflowFieldDescPhone;
  String get postalCode => t.postalCode;
  String get website => t.zohalFldWebsiteUrl;
  String get sayadId => t.zohalFldSayadId;
  String get nationalityType => t.zohalFldNationalityType;
  String get companyNationalId => t.zohalFldCompanyNationalId;
  String get plateNumber => t.zohalFldVehiclePlateNumber;
  String get regionCode => t.zohalFldRegionCode;
  String get otp => t.zohalFldVerificationCode;
  String get referenceId => t.warehousePostalLabelShowTracking;
  String get persianText => t.zohalFldPersianText;

  String get cardNumberHint => '6362141234567890';
  String get ibanHint => 'IR120620000000001234567890';
  String get bankAccountHint => '1234567890123';
  String get nameHint => t.zohalFldMohammadSadeghi;
  String get nationalCodeHint => '0012345678';
  String get mobileHint => '09123456789';
  String get phoneHint => '02112345678';
  String get postalCodeHint => '1234567890';
  String get websiteHint => t.zohalFldExampleComOrWwwExampleCom;
  String get sayadIdHint => '1234567890123456';
  String get companyNationalIdHint => '14001234567';
  String get plateNumberHint => t.zohalFld12B345;
  String get regionCodeHint => '11';
  String get otpHint => '123456';

  String get cardNumberHelper => t.zohalFld16DigitBankCardNumber;
  String get ibanHelper => t.zohalFldIbanIr24Digits;
  String get bankAccountHelper => t.zohalFldBankAccountNumber5To19;
  String get bankCodeHelper => t.zohalFld2Or3DigitBankCode;
  String get nameHelper => t.zohalFldFirstAndLastNameInPersian;
  String get nationalCodeHelper => t.nationalIdHint;
  String get mobileHelper => t.zohalFld11DigitMobileNumberEG;
  String get phoneHelper => t.zohalFldLandlineNumber;
  String get postalCodeHelper => t.zohalFld10DigitPostalCode;
  String get websiteHelper => t.zohalFldWebsiteUrlWithOrWithoutWww;
  String get sayadIdHelper => t.zohalFldChequeSayadId16Digits;
  String get nationalityTypeHelper => t.zohalFld1ForIranian2ForNon;
  String get companyNationalIdHelper => t.zohalFldCompanyNationalId11Digits;
  String get plateNumberHelper => t.zohalFldVehiclePlateNumber;
  String get regionCodeHelper => t.zohalFldPlateRegionCode;
  String get otpHelper => t.zohalFldVerificationCodeSentToTheMobile;
  String get referenceIdHelper => t.zohalFldReceivedTrackingNumber;
  String get persianTextHelper => t.zohalFldPersianTextToConvertToFinglish;

  String getLabel(String fieldName) {
    final lowerName = fieldName.toLowerCase();

    if (lowerName.contains('card') && lowerName.contains('number')) {
      return cardNumber;
    } else if (lowerName.contains('iban')) {
      return iban;
    } else if (lowerName.contains('account') && lowerName.contains('bank')) {
      return bankAccount;
    } else if (lowerName.contains('bank') && lowerName.contains('code')) {
      return bankCode;
    } else if (lowerName.contains('name')) {
      return name;
    } else if (lowerName.contains('national_code')) {
      return nationalCode;
    } else if (lowerName.contains('mobile')) {
      return mobile;
    } else if (lowerName.contains('phone')) {
      return phone;
    } else if (lowerName.contains('postal_code')) {
      return postalCode;
    } else if (lowerName.contains('website')) {
      return website;
    } else if (lowerName.contains('sayad_id')) {
      return sayadId;
    } else if (lowerName.contains('nationality_type')) {
      return nationalityType;
    } else if (lowerName.contains('national_id')) {
      return companyNationalId;
    } else if (lowerName.contains('plate_number') || lowerName.contains('plate')) {
      return plateNumber;
    } else if (lowerName.contains('region_code')) {
      return regionCode;
    } else if (lowerName.contains('otp')) {
      return otp;
    } else if (lowerName.contains('reference_id')) {
      return referenceId;
    }

    return fieldName.replaceAll('_', ' ');
  }

  String? getHelper(String fieldName) {
    final lowerName = fieldName.toLowerCase();

    if (lowerName.contains('card') && lowerName.contains('number')) {
      return cardNumberHelper;
    } else if (lowerName.contains('iban')) {
      return ibanHelper;
    } else if (lowerName.contains('account') && lowerName.contains('bank')) {
      return bankAccountHelper;
    } else if (lowerName.contains('bank') && lowerName.contains('code')) {
      return bankCodeHelper;
    } else if (lowerName.contains('name')) {
      return nameHelper;
    } else if (lowerName.contains('national_code')) {
      return nationalCodeHelper;
    } else if (lowerName.contains('mobile')) {
      return mobileHelper;
    } else if (lowerName.contains('phone')) {
      return phoneHelper;
    } else if (lowerName.contains('postal_code')) {
      return postalCodeHelper;
    } else if (lowerName.contains('website')) {
      return websiteHelper;
    } else if (lowerName.contains('sayad_id')) {
      return sayadIdHelper;
    } else if (lowerName.contains('nationality_type')) {
      return nationalityTypeHelper;
    } else if (lowerName.contains('national_id')) {
      return companyNationalIdHelper;
    } else if (lowerName.contains('plate_number') || lowerName.contains('plate')) {
      return plateNumberHelper;
    } else if (lowerName.contains('region_code')) {
      return regionCodeHelper;
    } else if (lowerName.contains('otp')) {
      return otpHelper;
    } else if (lowerName.contains('reference_id')) {
      return referenceIdHelper;
    }

    return null;
  }

  String? getHint(String fieldName) {
    final lowerName = fieldName.toLowerCase();

    if (lowerName.contains('card') && lowerName.contains('number')) {
      return cardNumberHint;
    } else if (lowerName.contains('iban')) {
      return ibanHint;
    } else if (lowerName.contains('account') && lowerName.contains('bank')) {
      return bankAccountHint;
    } else if (lowerName.contains('name')) {
      return nameHint;
    } else if (lowerName.contains('national_code')) {
      return nationalCodeHint;
    } else if (lowerName.contains('mobile')) {
      return mobileHint;
    } else if (lowerName.contains('phone')) {
      return phoneHint;
    } else if (lowerName.contains('postal_code')) {
      return postalCodeHint;
    } else if (lowerName.contains('website')) {
      return websiteHint;
    } else if (lowerName.contains('sayad_id')) {
      return sayadIdHint;
    } else if (lowerName.contains('national_id')) {
      return companyNationalIdHint;
    } else if (lowerName.contains('plate_number') || lowerName.contains('plate')) {
      return plateNumberHint;
    } else if (lowerName.contains('region_code')) {
      return regionCodeHint;
    } else if (lowerName.contains('otp')) {
      return otpHint;
    }

    return null;
  }
}
