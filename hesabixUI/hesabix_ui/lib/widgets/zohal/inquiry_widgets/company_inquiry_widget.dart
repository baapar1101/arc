import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/widgets/zohal/zohal_inquiry_form_widget.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart' show toEnglishDigits, EnglishDigitsFormatter;

/// ویجت فرم ورودی برای استعلام اطلاعات شرکت
class CompanyInquiryWidget extends ZohalInquiryFormWidget {
  const CompanyInquiryWidget({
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
    final nationalIdController = controllers['national_id'] ?? TextEditingController();

    return [
      Text(
        AppLocalizations.of(context).inqCoEnterTheCompanyNationalId,
        style: theme.textTheme.bodyMedium?.copyWith(
          color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
        ),
      ),
      const SizedBox(height: 8),
      TextFormField(
        controller: nationalIdController,
        decoration: InputDecoration(
          labelText: AppLocalizations.of(context).zohalFldCompanyNationalId,
          hintText: '1400XXXXXX40',
          prefixIcon: const Icon(Icons.business),
          border: const OutlineInputBorder(),
          helperText: AppLocalizations.of(context).inqCo11DigitCompanyNationalId,
        ),
        keyboardType: TextInputType.number,
        maxLength: 11,
        inputFormatters: [
          const EnglishDigitsFormatter(),
          FilteringTextInputFormatter.digitsOnly,
        ],
        validator: (value) {
          if (value == null || value.trim().isEmpty) {
            return AppLocalizations.of(context).zohalValCompanyNationalIdIsRequired;
          }
          final cleaned = toEnglishDigits(value.trim());
          if (cleaned.length < 10 || cleaned.length > 11) {
            return AppLocalizations.of(context).inqCoCompanyNationalIdMustBe10;
          }
          return null;
        },
      ),
    ];
  }

  @override
  Map<String, dynamic> collectFormData() {
    return {
      'national_id': toEnglishDigits((controllers['national_id'] ?? TextEditingController()).text.trim()),
    };
  }
}

