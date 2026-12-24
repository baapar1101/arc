import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/widgets/zohal/zohal_inquiry_form_widget.dart';
import 'package:hesabix_ui/widgets/zohal/common/zohal_validators.dart';
import 'package:hesabix_ui/widgets/zohal/common/zohal_input_formatters.dart';
import 'package:hesabix_ui/widgets/zohal/common/zohal_field_labels.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart';

/// ویجت فرم ورودی برای استعلام شبا
class IbanInquiryWidget extends ZohalInquiryFormWidget {
  const IbanInquiryWidget({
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
    final ibanController = controllers['iban'] ?? TextEditingController();

    return [
      Text(
        appL10n().inqIbanEnterTheIbanToCheckAccount,
        style: theme.textTheme.bodyMedium?.copyWith(
          color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
        ),
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: ibanController,
        decoration: InputDecoration(
          labelText: ZohalFieldLabels.of(context).iban,
          hintText: ZohalFieldLabels.of(context).ibanHint,
          helperText: ZohalFieldLabels.of(context).ibanHelper,
          prefixIcon: const Icon(Icons.account_balance),
          border: const OutlineInputBorder(),
        ),
        keyboardType: TextInputType.text,
        textCapitalization: TextCapitalization.characters,
        inputFormatters: ZohalInputFormatters.iban(),
        validator: (v) => ZohalValidators.validateIban(v, appL10n()),
      ),
    ];
  }

  @override
  Map<String, dynamic> collectFormData() {
    final ibanController = controllers['iban'] ?? TextEditingController();
    // حذف فاصله‌ها از شبا
    final iban = toEnglishDigits(ibanController.text.trim().replaceAll(RegExp(r'[\s\-]'), ''));
    
    return {
      'iban': iban,
    };
  }
}
