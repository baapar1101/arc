import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/widgets/zohal/zohal_inquiry_form_widget.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart' show toEnglishDigits, EnglishDigitsFormatter;

/// ویجت فرم ورودی برای استعلام خلافی خودرو
class VehicleInquiryWidget extends ZohalInquiryFormWidget {
  const VehicleInquiryWidget({
    super.key,
    required super.service,
    required super.controllers,
    required super.formKey,
    required super.onSubmit,
    required super.isSubmitting,
    super.onClose,
  });

  @override
  List<Widget> buildFormFields(BuildContext context) {
    final theme = Theme.of(context);
    final mobileController = controllers['mobile'] ?? TextEditingController();
    final nationalCodeController = controllers['national_code'] ?? TextEditingController();
    final plateNumberController = controllers['plate_number'] ?? TextEditingController();
    final regionCodeController = controllers['region_code'] ?? TextEditingController();

    return [
      Text(
        appL10n().inqVehPleaseEnterTheVehicleInformation,
        style: theme.textTheme.bodyMedium?.copyWith(
          color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
        ),
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: mobileController,
        decoration: InputDecoration(
          labelText: appL10n().inqVehOwnerMobileNumber,
          hintText: '092XXXXXXXX',
          prefixIcon: const Icon(Icons.phone),
          border: const OutlineInputBorder(),
          helperText: appL10n().inqVeh11DigitMobileNumber,
        ),
        keyboardType: TextInputType.phone,
        maxLength: 11,
        inputFormatters: [
          const EnglishDigitsFormatter(),
          FilteringTextInputFormatter.digitsOnly,
        ],
        validator: (value) {
          if (value == null || value.trim().isEmpty) {
            return appL10n().verifyPgMobileNumberIsRequired;
          }
          final cleaned = toEnglishDigits(value.trim());
          if (cleaned.length != 11) {
            return appL10n().inqVehMobileNumberMustBe11Digits;
          }
          if (!RegExp(r'^09\d{9}$').hasMatch(cleaned)) {
            return appL10n().inqVehMobileNumberMustStartWith09;
          }
          return null;
        },
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: nationalCodeController,
        decoration: InputDecoration(
          labelText: appL10n().nationalId,
          hintText: '002XXXXXX1',
          prefixIcon: const Icon(Icons.badge),
          border: const OutlineInputBorder(),
          helperText: appL10n().nationalIdHint,
        ),
        keyboardType: TextInputType.number,
        maxLength: 10,
        inputFormatters: [
          const EnglishDigitsFormatter(),
          FilteringTextInputFormatter.digitsOnly,
        ],
        validator: (value) {
          if (value == null || value.trim().isEmpty) {
            return appL10n().nationalIdRequired;
          }
          final cleaned = toEnglishDigits(value.trim());
          if (cleaned.length != 10) {
            return appL10n().nationalIdInvalidLength;
          }
          return null;
        },
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: plateNumberController,
        decoration: InputDecoration(
          labelText: appL10n().inqVehPlateNumber,
          hintText: appL10n().inqVeh11B111,
          prefixIcon: const Icon(Icons.directions_car),
          border: const OutlineInputBorder(),
          helperText: appL10n().zohalFldVehiclePlateNumber,
        ),
        validator: (value) {
          if (value == null || value.trim().isEmpty) {
            return appL10n().zohalValPlateNumberIsRequired;
          }
          return null;
        },
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: regionCodeController,
        decoration: InputDecoration(
          labelText: appL10n().zohalFldRegionCode,
          hintText: '11',
          prefixIcon: const Icon(Icons.location_on),
          border: const OutlineInputBorder(),
          helperText: appL10n().zohalFldPlateRegionCode,
        ),
        keyboardType: TextInputType.number,
        maxLength: 2,
        inputFormatters: [
          const EnglishDigitsFormatter(),
          FilteringTextInputFormatter.digitsOnly,
        ],
        validator: (value) {
          if (value == null || value.trim().isEmpty) {
            return appL10n().zohalValRegionCodeIsRequired;
          }
          return null;
        },
      ),
    ];
  }

  @override
  Map<String, dynamic> collectFormData() {
    return {
      'mobile': toEnglishDigits((controllers['mobile'] ?? TextEditingController()).text.trim()),
      'national_code': toEnglishDigits((controllers['national_code'] ?? TextEditingController()).text.trim()),
      'plate_number': (controllers['plate_number'] ?? TextEditingController()).text.trim(),
      'region_code': (controllers['region_code'] ?? TextEditingController()).text.trim(),
    };
  }
}

