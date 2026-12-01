import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/widgets/zohal/zohal_inquiry_form_widget.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart' show toEnglishDigits, EnglishDigitsFormatter;

/// ویجت فرم ورودی برای سرویس شاهکار (تطابق کد ملی و موبایل)
class ShahkarInquiryWidget extends ZohalInquiryFormWidget {
  const ShahkarInquiryWidget({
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

    return [
      Text(
        AppLocalizations.of(context).inqShahPleaseEnterTheMobileNumberAnd,
        style: theme.textTheme.bodyMedium?.copyWith(
          color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
        ),
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: mobileController,
        decoration: InputDecoration(
          labelText: AppLocalizations.of(context).workflowFieldDescMobile,
          hintText: '09123456789',
          prefixIcon: const Icon(Icons.phone),
          border: const OutlineInputBorder(),
          helperText: AppLocalizations.of(context).inqShah11DigitMobileNumber,
        ),
        keyboardType: TextInputType.phone,
        maxLength: 11,
        inputFormatters: [
          const EnglishDigitsFormatter(),
          FilteringTextInputFormatter.digitsOnly,
        ],
        validator: (value) {
          if (value == null || value.trim().isEmpty) {
            return AppLocalizations.of(context).verifyPgMobileNumberIsRequired;
          }
          final cleaned = toEnglishDigits(value.trim());
          if (cleaned.length != 11) {
            return AppLocalizations.of(context).inqShahMobileNumberMustBe11Digits;
          }
          if (!RegExp(r'^09\d{9}$').hasMatch(cleaned)) {
            return AppLocalizations.of(context).inqShahMobileNumberMustStartWith09;
          }
          return null;
        },
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: nationalCodeController,
        decoration: InputDecoration(
          labelText: AppLocalizations.of(context).nationalId,
          hintText: '1234567890',
          prefixIcon: const Icon(Icons.badge),
          border: const OutlineInputBorder(),
          helperText: AppLocalizations.of(context).nationalIdHint,
        ),
        keyboardType: TextInputType.number,
        maxLength: 10,
        inputFormatters: [
          const EnglishDigitsFormatter(),
          FilteringTextInputFormatter.digitsOnly,
        ],
        validator: (value) {
          if (value == null || value.trim().isEmpty) {
            return AppLocalizations.of(context).nationalIdRequired;
          }
          final cleaned = toEnglishDigits(value.trim());
          if (cleaned.length != 10) {
            return AppLocalizations.of(context).nationalIdInvalidLength;
          }
          return null;
        },
      ),
    ];
  }

  @override
  Map<String, dynamic> collectFormData() {
    final mobileController = controllers['mobile'] ?? TextEditingController();
    final nationalCodeController = controllers['national_code'] ?? TextEditingController();
    
    return {
      'mobile': toEnglishDigits(mobileController.text.trim()),
      'national_code': toEnglishDigits(nationalCodeController.text.trim()),
    };
  }
}

