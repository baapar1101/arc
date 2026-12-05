import 'package:hesabix_ui/core/api_client.dart';
import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../core/api_client.dart';
import '../models/document_numbering_models.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class DocumentNumberingApiService {
  static final ApiClient _api = ApiClient();

  static String _basePath(int businessId) =>
      '/api/v1/businesses/$businessId/document-numbering-settings';

  /// دریافت تمام تنظیمات شماره‌گذاری اسناد یک کسب و کار
  static Future<List<DocumentNumberingSetting>> getSettings(int businessId) async {
    final resp = await _api.get(_basePath(businessId));
    if (resp.data['success'] == true) {
      final List items = resp.data['data'] ?? [];
      return items.map((e) => DocumentNumberingSetting.fromJson(
        Map<String, dynamic>.from(e),
      )).toList();
    }
    throw Exception(resp.data['message'] ?? _svcL10n().docNumErrorLoadingNumberingSettings);
  }

  /// دریافت تنظیمات شماره‌گذاری برای یک نوع سند خاص
  static Future<DocumentNumberingSetting> getSetting(
    int businessId,
    String documentType,
  ) async {
    final resp = await _api.get('${_basePath(businessId)}/$documentType');
    if (resp.data['success'] == true) {
      // اگر تنظیمات وجود نداشت، از پیش‌فرض استفاده می‌کنیم
      final data = resp.data['data'];
      if (data is Map && data.containsKey('id')) {
        return DocumentNumberingSetting.fromJson(
          Map<String, dynamic>.from(data),
        );
      } else {
        // داده پیش‌فرض است، باید به DocumentNumberingSetting تبدیل کنیم
        final defaultData = Map<String, dynamic>.from(data ?? {});
        return DocumentNumberingSetting(
          businessId: businessId,
          documentType: documentType,
          prefix: defaultData['prefix'],
          includeDate: defaultData['include_date'] ?? true,
          calendarType: defaultData['calendar_type'] ?? 'gregorian',
          dateFormat: defaultData['date_format'],
          separator: defaultData['separator'] ?? '-',
          startNumber: defaultData['start_number'] ?? 1,
          numberPadding: defaultData['number_padding'] ?? 4,
          resetPeriod: defaultData['reset_period'],
          createdAt: DateTime.now(),
          updatedAt: DateTime.now(),
        );
      }
    }
    throw Exception(resp.data['message'] ?? _svcL10n().docNumErrorLoadingNumberingSettings);
  }

  /// ذخیره تنظیمات شماره‌گذاری (ایجاد یا به‌روزرسانی)
  static Future<DocumentNumberingSetting> saveSetting(
    int businessId,
    DocumentNumberingSetting setting,
  ) async {
    final resp = await _api.post(_basePath(businessId), data: setting.toJson());
    if (resp.data['success'] == true) {
      return DocumentNumberingSetting.fromJson(
        Map<String, dynamic>.from(resp.data['data']),
      );
    }
    throw Exception(resp.data['message'] ?? _svcL10n().docNumErrorSavingNumberingSettings);
  }

  /// حذف تنظیمات شماره‌گذاری (بازگشت به پیش‌فرض)
  static Future<void> deleteSetting(int businessId, String documentType) async {
    final resp = await _api.delete('${_basePath(businessId)}/$documentType');
    if (resp.data['success'] != true) {
      throw Exception(resp.data['message'] ?? _svcL10n().docNumErrorDeletingNumberingSettings);
    }
  }

  static String _reservationsPath(int businessId) =>
      '/api/v1/businesses/$businessId/document-code-reservations';

  /// رزرو شماره قطعی سند (فاکتور) برای نمایش در فرم ایجاد.
  static Future<Map<String, dynamic>> reserveDocumentCode({
    required int businessId,
    required String documentType,
    required String documentDate,
  }) async {
    final resp = await _api.post(
      _reservationsPath(businessId),
      data: {
        'document_type': documentType,
        'document_date': documentDate,
      },
    );
    if (resp.data['success'] == true) {
      return Map<String, dynamic>.from(resp.data['data'] ?? {});
    }
    throw Exception(resp.data['message'] ?? _svcL10n().docNumErrorReservingTheInvoiceNumber);
  }

  /// لغو رزرو شماره سند.
  static Future<void> cancelReservation({
    required int businessId,
    required String reservationId,
  }) async {
    final resp = await _api.delete('${_reservationsPath(businessId)}/$reservationId');
    if (resp.data['success'] != true) {
      throw Exception(resp.data['message'] ?? _svcL10n().docNumErrorCancellingTheNumberReservation);
    }
  }
}

