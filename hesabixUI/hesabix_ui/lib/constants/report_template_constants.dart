import 'package:hesabix_ui/l10n/app_localizations.dart';

/// هم‌راستا با اعتبارسنجی بک‌اند (`paper_size` حداکثر ۳۲ کاراکتر).
const int kReportTemplatePaperSizeMaxLength = 32;

/// مقادیر رایج برای UI؛ هر رشتهٔ دیگر تا ۳۲ کاراکتر در API پذیرفته می‌شود.
const List<String> kReportTemplatePaperSizeOptions = [
  'A4',
  'Letter',
  'A3',
  'A5',
  'A6',
  'Legal',
];

/// سایزهای فیش پرینتر برای قالب فاکتور (عرض ثابت، ارتفاع تکه‌تکه).
const List<String> kInvoiceReceiptPaperSizeOptions = [
  '58mm',
  '60mm',
  '80mm',
  '100mm',
];

String reportTemplatePaperSizeLabel(String value, [AppLocalizations? l10n]) {
  if (l10n == null) {
    switch (value) {
      case '58mm':
        return '۵۸ میلی‌متر (فیش)';
      case '60mm':
        return '۶ سانتی‌متر (فیش)';
      case '80mm':
        return '۸ سانتی‌متر (فیش)';
      case '100mm':
        return '۱۰ سانتی‌متر (فیش)';
      default:
        return value;
    }
  }
  switch (value) {
    case '58mm':
      return l10n.paper58mmReceipt;
    case '60mm':
      return l10n.paper60cmReceipt;
    case '80mm':
      return l10n.paper80cmReceipt;
    case '100mm':
      return l10n.paper100cmReceipt;
    default:
      return value;
  }
}

/// سایزهای رایج برای برچسب مرسوله پستی (حواله انبار).
const List<String> kWarehousePostalLabelPaperOptions = [
  'A6',
  'A5',
  'A4',
  'Letter',
  '105mm 148mm',
  '100mm 150mm',
];
