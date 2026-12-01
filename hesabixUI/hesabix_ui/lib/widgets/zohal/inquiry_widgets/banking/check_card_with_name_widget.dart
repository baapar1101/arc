import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/widgets/zohal/zohal_inquiry_form_widget.dart';
import 'package:hesabix_ui/widgets/zohal/common/zohal_validators.dart';
import 'package:hesabix_ui/widgets/zohal/common/zohal_input_formatters.dart';
import 'package:hesabix_ui/widgets/zohal/common/zohal_field_labels.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart';

/// ویجت فرم ورودی برای تطابق کارت و نام صاحب کارت
class CheckCardWithNameWidget extends ZohalInquiryFormWidget {
  const CheckCardWithNameWidget({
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
    final cardController = controllers['card_number'] ?? TextEditingController();
    final nameController = controllers['name'] ?? TextEditingController();

    return [
      Text(
        AppLocalizations.of(context).inqCnmEnterTheCardNumberAndCardholder,
        style: theme.textTheme.bodyMedium?.copyWith(
          color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
        ),
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: cardController,
        decoration: InputDecoration(
          labelText: ZohalFieldLabels.of(context).cardNumber,
          hintText: ZohalFieldLabels.of(context).cardNumberHint,
          helperText: ZohalFieldLabels.of(context).cardNumberHelper,
          prefixIcon: const Icon(Icons.credit_card),
          border: const OutlineInputBorder(),
        ),
        keyboardType: TextInputType.number,
        inputFormatters: ZohalInputFormatters.cardNumber(),
        validator: (v) => ZohalValidators.validateCardNumber(v, AppLocalizations.of(context)),
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: nameController,
        decoration: InputDecoration(
          labelText: ZohalFieldLabels.of(context).name,
          hintText: ZohalFieldLabels.of(context).nameHint,
          helperText: ZohalFieldLabels.of(context).nameHelper,
          prefixIcon: const Icon(Icons.person),
          border: const OutlineInputBorder(),
        ),
        keyboardType: TextInputType.text,
        textDirection: TextDirection.rtl,
        validator: (v) => ZohalValidators.validatePersianName(v, AppLocalizations.of(context)),
      ),
    ];
  }

  @override
  Map<String, dynamic> collectFormData() {
    final cardController = controllers['card_number'] ?? TextEditingController();
    final nameController = controllers['name'] ?? TextEditingController();
    
    final cardNumber = toEnglishDigits(cardController.text.trim().replaceAll(RegExp(r'[^\d]'), ''));
    final name = nameController.text.trim();
    
    return {
      'card_number': cardNumber,
      'name': name,
    };
  }
}
