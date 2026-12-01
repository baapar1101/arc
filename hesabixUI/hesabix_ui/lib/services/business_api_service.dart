import 'package:hesabix_ui/core/api_client.dart';
import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:dio/dio.dart' as dio;

import '../core/api_client.dart';
import '../models/business_models.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class BusinessApiService {
  static const String _basePath = '/api/v1/businesses';
  static final ApiClient _apiClient = ApiClient();
  static const String _currencyPath = '/api/v1/currencies';

  // ایجاد کسب و کار جدید
  static Future<BusinessResponse> createBusiness(BusinessData businessData) async {
    final response = await _apiClient.post(
      _basePath,
      data: businessData.toJson(),
    );

    if (response.data['success'] == true) {
      return BusinessResponse.fromJson(response.data['data']);
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorCreatingTheBusiness);
    }
  }

  /// پیش‌نمایش انتقال از نسخه قدیم حسابیکس (API)
  static Future<Map<String, dynamic>> previewLegacyImport({
    required String serverUrl,
    required String apiKey,
  }) async {
    final response = await _apiClient.post<Map<String, dynamic>>(
      '$_basePath/import-from-legacy-api/preview',
      data: {
        'server_url': serverUrl.trim(),
        'api_key': apiKey.trim(),
      },
    );
    final data = response.data;
    if (data != null && data['success'] == true) {
      return (data['data'] as Map).cast<String, dynamic>();
    }
    throw Exception(data?['message'] ?? _svcL10n().bizApiErrorPreviewingTheLegacyMigration);
  }

  /// ایجاد کسب‌وکار از نسخه قدیم با کلید API
  static Future<Map<String, dynamic>> importBusinessFromLegacyApi({
    required String serverUrl,
    required String apiKey,
    String? businessNameOverride,
    bool importPersons = true,
    bool importProducts = true,
    bool importBanks = true,
    bool importWarehouses = true,
    bool importDocuments = true,
    bool importFiles = true,
    bool asyncMode = true,
  }) async {
    final response = await _apiClient.post<Map<String, dynamic>>(
      '$_basePath/import-from-legacy-api',
      data: {
        'server_url': serverUrl.trim(),
        'api_key': apiKey.trim(),
        'options': {
          if (businessNameOverride != null &&
              businessNameOverride.trim().isNotEmpty)
            'business_name_override': businessNameOverride.trim(),
          'import_persons': importPersons,
          'import_products': importProducts,
          'import_banks': importBanks,
          'import_warehouses': importWarehouses,
          'import_documents': importDocuments,
          'import_files': importFiles,
        },
      },
      query: {'async_mode': asyncMode},
    );
    final data = response.data;
    if (data != null && data['success'] == true) {
      return (data['data'] as Map).cast<String, dynamic>();
    }
    throw Exception(data?['message'] ?? _svcL10n().bizApiErrorMigratingFromTheLegacyVersion);
  }

  // ایجاد کسب و کار جدید از فایل پشتیبان (.hbx)
  static Future<Map<String, dynamic>> importBusinessFromBackup({
    required String filename,
    required List<int> fileBytes,
    bool asyncMode = true,
  }) async {
    final formData = dio.FormData.fromMap({
      'file': dio.MultipartFile.fromBytes(fileBytes, filename: filename),
    });
    
    final response = await _apiClient.post<Map<String, dynamic>>(
      '$_basePath/import-from-backup',
      data: formData,
      query: {'async_mode': asyncMode},
      options: dio.Options(contentType: 'multipart/form-data'),
    );
    
    final data = response.data;
    if (data != null && data['success'] == true) {
      return (data['data'] as Map).cast<String, dynamic>();
    } else {
      throw Exception(data?['message'] ?? _svcL10n().bizApiErrorImportingTheBusinessFromA);
    }
  }

  // دریافت فهرست ارزها
  static Future<List<Map<String, dynamic>>> getCurrencies() async {
    final response = await _apiClient.get(_currencyPath);
    if (response.data['success'] == true) {
      final List<dynamic> items = response.data['data'];
      return items.cast<Map<String, dynamic>>();
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorLoadingTheCurrencyList);
    }
  }

  // دریافت لیست کسب و کارها
  static Future<List<BusinessResponse>> getBusinesses({
    int page = 1,
    int perPage = 10,
    String? search,
    String? sortBy,
    bool sortDesc = true,
  }) async {
    final queryParams = <String, dynamic>{
      'take': perPage,
      'skip': (page - 1) * perPage,
    };

    if (search != null && search.isNotEmpty) {
      queryParams['search'] = search;
    }

    if (sortBy != null) {
      queryParams['sort_by'] = sortBy;
      queryParams['sort_desc'] = sortDesc;
    }

    final response = await _apiClient.post(
      '$_basePath/search',
      data: queryParams,
    );

    if (response.data['success'] == true) {
      final List<dynamic> items = response.data['data']['items'];
      return items.map((item) => BusinessResponse.fromJson(item)).toList();
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorLoadingTheBusinessList);
    }
  }

  // دریافت جزئیات یک کسب و کار
  static Future<BusinessResponse> getBusiness(
    int businessId, {
    ApiClient? apiClient,
  }) async {
    final response = await (apiClient ?? _apiClient).get('$_basePath/$businessId');

    if (response.data['success'] == true) {
      return BusinessResponse.fromJson(response.data['data']);
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorLoadingBusinessDetails);
    }
  }

  /// دریافت خام جزئیات کسب‌وکار (برای تنظیمات توسعه‌پذیر/اختیاری)
  static Future<Map<String, dynamic>> getBusinessRaw(int businessId) async {
    final response = await _apiClient.get<Map<String, dynamic>>('$_basePath/$businessId');
    final data = response.data;
    if (data != null && data['success'] == true && data['data'] is Map) {
      return (data['data'] as Map).cast<String, dynamic>();
    }
    throw Exception(data?['message'] ?? _svcL10n().bizApiErrorLoadingRawBusinessDetails);
  }

  // ویرایش کسب و کار
  static Future<BusinessResponse> updateBusiness(
    int businessId,
    BusinessData businessData,
  ) async {
    final response = await _apiClient.put(
      '$_basePath/$businessId',
      data: businessData.toJson(),
    );

    if (response.data['success'] == true) {
      return BusinessResponse.fromJson(response.data['data']);
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorUpdatingTheBusiness);
    }
  }

  // دریافت اطلاعات حذف کسب و کار
  static Future<Map<String, dynamic>> getBusinessDeleteInfo(int businessId) async {
    final response = await _apiClient.get('$_basePath/$businessId/delete-info');

    if (response.data['success'] == true) {
      return response.data['data'] as Map<String, dynamic>;
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorLoadingDeletionInformation);
    }
  }

  // حذف کسب و کار (soft delete)
  static Future<Map<String, dynamic>> deleteBusiness({
    required int businessId,
    String? deletionReason,
    bool skipRestorePeriod = false,
  }) async {
    final data = <String, dynamic>{
      'skip_restore_period': skipRestorePeriod,
    };
    if (deletionReason != null && deletionReason.isNotEmpty) {
      data['deletion_reason'] = deletionReason;
    }
    
    final response = await _apiClient.delete<Map<String, dynamic>>(
      '$_basePath/$businessId',
      data: data.isNotEmpty ? data : null,
    );

    if (response.data != null && response.data!['success'] == true) {
      return response.data!['data'] as Map<String, dynamic>;
    } else {
      throw Exception(response.data?['message'] ?? _svcL10n().bizApiErrorDeletingTheBusiness);
    }
  }

  // بازیابی کسب و کار
  static Future<Map<String, dynamic>> restoreBusiness(int businessId) async {
    final response = await _apiClient.post<Map<String, dynamic>>('$_basePath/$businessId/restore');

    if (response.data != null && response.data!['success'] == true) {
      return response.data!['data'] as Map<String, dynamic>;
    } else {
      throw Exception(response.data?['message'] ?? _svcL10n().bizApiErrorRestoringTheBusiness);
    }
  }

  // دریافت آمار کسب و کارها
  static Future<Map<String, dynamic>> getBusinessStats() async {
    final response = await _apiClient.get('$_basePath/summary/stats');

    if (response.data['success'] == true) {
      return response.data['data'];
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorLoadingBusinessStatistics);
    }
  }

  // آپلود لوگوی کسب‌وکار
  static Future<Map<String, dynamic>> uploadLogo({
    required int businessId,
    required String filename,
    required List<int> bytes,
  }) async {
    final formData = dio.FormData.fromMap({
      'file': dio.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final response = await _apiClient.post<Map<String, dynamic>>(
      '$_basePath/$businessId/logo',
      data: formData,
      options: dio.Options(contentType: 'multipart/form-data'),
    );
    if (response.data != null && response.data!['success'] == true) {
      return (response.data!['data'] as Map).cast<String, dynamic>();
    } else {
      throw Exception(response.data?['message'] ?? _svcL10n().bizApiErrorUploadingTheLogo);
    }
  }

  // آپلود مهر/امضای کسب‌وکار
  static Future<Map<String, dynamic>> uploadStamp({
    required int businessId,
    required String filename,
    required List<int> bytes,
  }) async {
    final formData = dio.FormData.fromMap({
      'file': dio.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final response = await _apiClient.post<Map<String, dynamic>>(
      '$_basePath/$businessId/stamp',
      data: formData,
      options: dio.Options(contentType: 'multipart/form-data'),
    );
    if (response.data != null && response.data!['success'] == true) {
      return (response.data!['data'] as Map).cast<String, dynamic>();
    } else {
      throw Exception(response.data?['message'] ?? _svcL10n().bizApiErrorUploadingTheStampOrSignature);
    }
  }

  /// دریافت تنظیمات چاپ فاکتورهای کسب‌وکار (عمومی و به تفکیک نوع فاکتور)
  static Future<Map<String, dynamic>> getPrintSettings(int businessId) async {
    final response = await _apiClient.get<Map<String, dynamic>>(
      '$_basePath/$businessId/print-settings',
    );
    final data = response.data;
    if (data != null && data['success'] == true) {
      return (data['data'] as Map).cast<String, dynamic>();
    } else {
      throw Exception(data?['message'] ?? _svcL10n().bizApiErrorLoadingPrintSettings);
    }
  }

  /// به‌روزرسانی تنظیمات چاپ فاکتورهای کسب‌وکار
  static Future<Map<String, dynamic>> updatePrintSettings(
    int businessId,
    Map<String, dynamic> payload,
  ) async {
    final response = await _apiClient.put<Map<String, dynamic>>(
      '$_basePath/$businessId/print-settings',
      data: payload,
    );
    final data = response.data;
    if (data != null && data['success'] == true) {
      return (data['data'] as Map).cast<String, dynamic>();
    } else {
      throw Exception(data?['message'] ?? _svcL10n().bizApiErrorSavingPrintSettings);
    }
  }

  /// پیش‌فرض پرداخت آنلاین برای لینک عمومی فاکتور
  static Future<Map<String, dynamic>> getInvoiceShareSettings(int businessId) async {
    final response = await _apiClient.get<Map<String, dynamic>>(
      '$_basePath/$businessId/invoice-share-settings',
    );
    final data = response.data;
    if (data != null && data['success'] == true) {
      return (data['data'] as Map).cast<String, dynamic>();
    } else {
      throw Exception(data?['message'] ?? _svcL10n().bizApiErrorLoadingInvoiceLinkSettings);
    }
  }

  static Future<Map<String, dynamic>> updateInvoiceShareSettings(
    int businessId,
    Map<String, dynamic> payload,
  ) async {
    final response = await _apiClient.put<Map<String, dynamic>>(
      '$_basePath/$businessId/invoice-share-settings',
      data: payload,
    );
    final data = response.data;
    if (data != null && data['success'] == true) {
      return (data['data'] as Map).cast<String, dynamic>();
    } else {
      throw Exception(data?['message'] ?? _svcL10n().bizApiErrorSavingInvoiceLinkSettings);
    }
  }

  /// دریافت لیست تمام کسب و کارها (برای سوپر ادمین)
  static Future<Map<String, dynamic>> getAllBusinessesAdmin({
    int take = 10,
    int skip = 0,
    String? sortBy,
    bool sortDesc = true,
    String? search,
    String? businessType,
    String? businessField,
    String? province,
    String? city,
  }) async {
    final queryParams = <String, dynamic>{
      'take': take,
      'skip': skip,
      'sort_desc': sortDesc,
    };

    if (sortBy != null && sortBy.isNotEmpty) {
      queryParams['sort_by'] = sortBy;
    }

    if (search != null && search.isNotEmpty) {
      queryParams['search'] = search;
    }

    if (businessType != null && businessType.isNotEmpty) {
      queryParams['business_type'] = businessType;
    }

    if (businessField != null && businessField.isNotEmpty) {
      queryParams['business_field'] = businessField;
    }

    if (province != null && province.isNotEmpty) {
      queryParams['province'] = province;
    }

    if (city != null && city.isNotEmpty) {
      queryParams['city'] = city;
    }

    final response = await _apiClient.post<Map<String, dynamic>>(
      '/api/v1/admin/businesses/list',
      data: queryParams,
    );

    final data = response.data;
    if (data != null && data['success'] == true) {
      return (data['data'] as Map).cast<String, dynamic>();
    } else {
      throw Exception(data?['message'] ?? _svcL10n().bizApiErrorLoadingTheBusinessList);
    }
  }

  // دریافت اطلاعات کیف‌پول کسب‌وکار (برای ادمین)
  static Future<Map<String, dynamic>> getBusinessWalletAdmin(int businessId) async {
    final response = await _apiClient.get(
      '/api/v1/admin/businesses/$businessId/wallet',
    );

    if (response.data['success'] == true) {
      return response.data['data'];
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorLoadingWalletInformation);
    }
  }

  // افزودن موجودی هدیه به کیف‌پول کسب‌وکار (برای ادمین)
  static Future<Map<String, dynamic>> addGiftBalanceAdmin({
    required int businessId,
    required double amount,
    String? description,
    String? reason,
    required String confirmation,
  }) async {
    final payload = <String, dynamic>{
      'amount': amount,
      'confirmation': confirmation,
    };
    if (description != null && description.isNotEmpty) {
      payload['description'] = description;
    }
    if (reason != null && reason.isNotEmpty) {
      payload['reason'] = reason;
    }

    final response = await _apiClient.post(
      '/api/v1/admin/businesses/$businessId/wallet/add-gift',
      data: payload,
    );

    if (response.data['success'] == true) {
      return response.data['data'];
    } else {
      throw Exception(response.data['message'] ?? _svcL10n().bizApiErrorAddingGiftBalance);
    }
  }
}
