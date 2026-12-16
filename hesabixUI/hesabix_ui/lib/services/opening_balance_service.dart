import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class OpeningBalanceService {
  final ApiClient _apiClient;

  OpeningBalanceService(this._apiClient);

  Future<Map<String, dynamic>?> fetch({required int businessId, int? fiscalYearId}) async {
    final resp = await _apiClient.get(
      '/businesses/$businessId/opening-balance',
      query: {
        if (fiscalYearId != null) 'fiscal_year_id': fiscalYearId,
      },
    );
    if (resp.statusCode == 200) {
      return (resp.data?['data'] as Map<String, dynamic>?) ?? {};
    }
    throw Exception(_svcL10n().obalSvcErrorLoadingTheOpeningBalanceP0('${resp.statusMessage}'));
  }

  Future<Map<String, dynamic>> save({
    required int businessId,
    required Map<String, dynamic> payload,
  }) async {
    final resp = await _apiClient.put(
      '/businesses/$businessId/opening-balance',
      data: payload,
    );
    if (resp.statusCode == 200) {
      return (resp.data?['data'] as Map<String, dynamic>? ?? {});
    }
    throw Exception(_svcL10n().obalSvcErrorSavingTheOpeningBalanceP0('${resp.statusMessage}'));
  }

  Future<Map<String, dynamic>> post({required int businessId, int? fiscalYearId}) async {
    final resp = await _apiClient.post(
      '/businesses/$businessId/opening-balance/post',
      query: {
        if (fiscalYearId != null) 'fiscal_year_id': fiscalYearId,
      },
    );
    if (resp.statusCode == 200) {
      return (resp.data?['data'] as Map<String, dynamic>? ?? {});
    }
    throw Exception(_svcL10n().obalSvcErrorFinalizingTheOpeningBalanceP0('${resp.statusMessage}'));
  }

  Future<Map<String, dynamic>> unpost({required int businessId, int? fiscalYearId}) async {
    final resp = await _apiClient.post(
      '/businesses/$businessId/opening-balance/unpost',
      query: {
        if (fiscalYearId != null) 'fiscal_year_id': fiscalYearId,
      },
    );
    if (resp.statusCode == 200) {
      return (resp.data?['data'] as Map<String, dynamic>? ?? {});
    }
    throw Exception(_svcL10n().obalSvcErrorUnlockingTheOpeningBalanceP0('${resp.statusMessage}'));
  }

  Future<Map<String, dynamic>> fetchPersonLineEligibility({
    required int businessId,
    int? fiscalYearId,
    int? personId,
  }) async {
    final resp = await _apiClient.get(
      '/businesses/$businessId/opening-balance/person-line-eligibility',
      query: {
        if (fiscalYearId != null) 'fiscal_year_id': fiscalYearId,
        if (personId != null) 'person_id': personId,
      },
    );
    if (resp.statusCode == 200) {
      return Map<String, dynamic>.from((resp.data?['data'] as Map?) ?? {});
    }
    throw Exception(_svcL10n().obalSvcErrorCheckingOpeningBalanceEligibilityP0('${resp.statusMessage}'));
  }

  Future<Map<String, dynamic>> previewMissingWarehouseReceipts({
    required int businessId,
    int? fiscalYearId,
  }) async {
    final resp = await _apiClient.get(
      '/businesses/$businessId/opening-balance/missing-warehouse-receipts',
      query: {
        if (fiscalYearId != null) 'fiscal_year_id': fiscalYearId,
      },
    );
    if (resp.statusCode == 200) {
      return Map<String, dynamic>.from((resp.data?['data'] as Map?) ?? {});
    }
    throw Exception(_svcL10n().openingBalRepairWarehouseFailedP0('${resp.statusMessage}'));
  }

  Future<Map<String, dynamic>> applyMissingWarehouseReceipts({
    required int businessId,
    int? fiscalYearId,
    required List<int> productIds,
  }) async {
    final resp = await _apiClient.post(
      '/businesses/$businessId/opening-balance/missing-warehouse-receipts',
      data: {
        if (fiscalYearId != null) 'fiscal_year_id': fiscalYearId,
        'product_ids': productIds,
      },
    );
    if (resp.statusCode == 200) {
      return Map<String, dynamic>.from((resp.data?['data'] as Map?) ?? {});
    }
    throw Exception(_svcL10n().openingBalRepairWarehouseFailedP0('${resp.statusMessage}'));
  }

  Future<Map<String, dynamic>> fetchProductLineEligibility({
    required int businessId,
    int? fiscalYearId,
    int? productId,
    int? warehouseId,
  }) async {
    final resp = await _apiClient.get(
      '/businesses/$businessId/opening-balance/product-line-eligibility',
      query: {
        if (fiscalYearId != null) 'fiscal_year_id': fiscalYearId,
        if (productId != null) 'product_id': productId,
        if (warehouseId != null) 'warehouse_id': warehouseId,
      },
    );
    if (resp.statusCode == 200) {
      return Map<String, dynamic>.from((resp.data?['data'] as Map?) ?? {});
    }
    throw Exception(_svcL10n().obalSvcErrorCheckingInitialQuantityEligibilityP0('${resp.statusMessage}'));
  }
}


