import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/widgets/zohal/zohal_inquiry_form_widget.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart' show toEnglishDigits, EnglishDigitsFormatter;

/// ویجت فرم ورودی برای استعلام اطلاعات هویتی (کد ملی و تاریخ تولد)
class IdentityInquiryWidget extends ZohalInquiryFormWidget {
  const IdentityInquiryWidget({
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
    final nationalCodeController = controllers['national_code'] ?? TextEditingController();
    final birthDateController = controllers['birth_date'] ?? TextEditingController();

    return [
      Text(
        AppLocalizations.of(context).inqIdPleaseEnterTheNationalIdAnd,
        style: theme.textTheme.bodyMedium?.copyWith(
          color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
        ),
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
          // اعتبارسنجی الگوریتم کد ملی
          if (!_isValidNationalId(cleaned)) {
            return AppLocalizations.of(context).nationalIdInvalid;
          }
          return null;
        },
      ),
      const SizedBox(height: 16),
      TextFormField(
        controller: birthDateController,
        decoration: InputDecoration(
          labelText: AppLocalizations.of(context).birthDate,
          hintText: AppLocalizations.of(context).inqId13700101Or137001,
          prefixIcon: const Icon(Icons.calendar_today),
          border: const OutlineInputBorder(),
          helperText: AppLocalizations.of(context).inqIdBirthDateInJalaliFormatYyyy,
          suffixIcon: IconButton(
            icon: const Icon(Icons.date_range),
            onPressed: () => _selectBirthDate(context, birthDateController),
            tooltip: AppLocalizations.of(context).selectDate,
          ),
        ),
        keyboardType: TextInputType.datetime,
        validator: (value) {
          if (value == null || value.trim().isEmpty) {
            return AppLocalizations.of(context).birthDateRequired;
          }
          final cleaned = value.trim();
          // اعتبارسنجی فرمت تاریخ شمسی
          if (!_isValidJalaliDate(cleaned)) {
            return AppLocalizations.of(context).inqIdInvalidDateFormatExample137001;
          }
          return null;
        },
      ),
    ];
  }

  @override
  Map<String, dynamic> collectFormData() {
    final nationalCodeController = controllers['national_code'] ?? TextEditingController();
    final birthDateController = controllers['birth_date'] ?? TextEditingController();
    
    // تبدیل تاریخ به فرمت استاندارد (YYYY-MM-DD)
    String birthDate = birthDateController.text.trim();
    birthDate = birthDate.replaceAll('/', '-');
    
    return {
      'national_code': toEnglishDigits(nationalCodeController.text.trim()),
      'birth_date': birthDate,
    };
  }

  /// اعتبارسنجی کد ملی ایرانی
  bool _isValidNationalId(String nationalId) {
    if (nationalId.length != 10) return false;
    
    // بررسی اینکه همه ارقام یکسان نباشند
    if (RegExp(r'^(\d)\1{9}$').hasMatch(nationalId)) return false;
    
    // اعتبارسنجی الگوریتم کد ملی
    int sum = 0;
    for (int i = 0; i < 9; i++) {
      sum += int.parse(nationalId[i]) * (10 - i);
    }
    int remainder = sum % 11;
    int checkDigit = remainder < 2 ? remainder : 11 - remainder;
    
    return checkDigit == int.parse(nationalId[9]);
  }

  /// اعتبارسنجی فرمت تاریخ شمسی
  bool _isValidJalaliDate(String date) {
    // تبدیل جداکننده‌ها به -
    String normalized = date.replaceAll('/', '-');
    
    // بررسی فرمت YYYY-MM-DD
    final regex = RegExp(r'^\d{4}-\d{1,2}-\d{1,2}$');
    if (!regex.hasMatch(normalized)) return false;
    
    final parts = normalized.split('-');
    if (parts.length != 3) return false;
    
    final year = int.tryParse(parts[0]);
    final month = int.tryParse(parts[1]);
    final day = int.tryParse(parts[2]);
    
    if (year == null || month == null || day == null) return false;
    
    // بررسی محدوده‌های منطقی
    if (year < 1300 || year > 1450) return false;
    if (month < 1 || month > 12) return false;
    if (day < 1 || day > 31) return false;
    
    return true;
  }

  /// انتخاب تاریخ تولد (در صورت نیاز می‌توان DatePicker اضافه کرد)
  Future<void> _selectBirthDate(BuildContext context, TextEditingController controller) async {
    // در حال حاضر فقط یک placeholder
    // می‌توان در آینده DatePicker شمسی اضافه کرد
    final textController = TextEditingController(text: controller.text);
    await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(AppLocalizations.of(context).birthDate),
        content: TextField(
          controller: textController,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).inqIdBirthDateYyyyMmDd,
            hintText: '1370-01-01',
          ),
          keyboardType: TextInputType.datetime,
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            onPressed: () {
              if (textController.text.trim().isNotEmpty) {
                controller.text = textController.text.trim();
              }
              Navigator.pop(context);
            },
            child: Text(AppLocalizations.of(context).businessConfirmation),
          ),
        ],
      ),
    );
  }
}

