import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class YearEndClosingService {
  final ApiClient _apiClient;

  YearEndClosingService(this._apiClient);

  /// دریافت پیش‌نمایش بستن سال مالی
  Future<Map<String, dynamic>> preview({
    required int businessId,
    required int fiscalYearId,
    DateTime? closingFiscalEndDate,
    String documentRelocationBasis = 'document_date',
  }) async {
    final query = <String, dynamic>{
      'document_relocation_basis': documentRelocationBasis,
    };
    if (closingFiscalEndDate != null) {
      query['closing_fiscal_end_date'] =
          closingFiscalEndDate.toIso8601String().split('T').first;
    }
    final resp = await _apiClient.get(
      '/api/v1/business/$businessId/fiscal-years/$fiscalYearId/closing/preview',
      query: query,
    );
    if (resp.statusCode == 200) {
      return (resp.data?['data'] as Map<String, dynamic>?) ?? {};
    }
    throw Exception(_svcL10n().yrEndErrorLoadingTheYearEndClosing('${resp.statusMessage}'));
  }

  /// بستن سال مالی
  Future<Map<String, dynamic>> close({
    required int businessId,
    required int fiscalYearId,
    required String newFiscalYearTitle,
    bool autoCreateOpeningBalance = true,
    // مالیات
    double? taxPercentage,
    double? taxAmount,
    // تقسیم سود
    double? profitDistributionPercentage,
    double? profitDistributionAmount,
    int? shareholderProfitAccountId,
    // سود انباشته سنواتی
    double? retainedEarningsFromPreviousYears,
    // تنظیمات
    bool autoIssuePersonBalanceDocument = false,
    // تنظیمات سال مالی جدید
    DateTime? newFiscalYearStartDate,
    DateTime? newFiscalYearEndDate,
    String inventoryValuationMethod = 'FIFO',
    // تقسیم سود بین سهامداران
    List<Map<String, dynamic>>? shareholderDistributions,
    DateTime? closingFiscalEndDate,
    String documentRelocationBasis = 'document_date',
    bool movePostCutoffDocumentsToNewFiscalYear = true,
  }) async {
    final data = <String, dynamic>{
      'new_fiscal_year_title': newFiscalYearTitle,
      'auto_create_opening_balance': autoCreateOpeningBalance,
    };
    
    // مالیات
    if (taxPercentage != null) {
      data['tax_percentage'] = taxPercentage;
    }
    if (taxAmount != null) {
      data['tax_amount'] = taxAmount;
    }
    
    // تقسیم سود
    if (profitDistributionPercentage != null) {
      data['profit_distribution_percentage'] = profitDistributionPercentage;
    }
    if (profitDistributionAmount != null) {
      data['profit_distribution_amount'] = profitDistributionAmount;
    }
    if (shareholderProfitAccountId != null) {
      data['shareholder_profit_account_id'] = shareholderProfitAccountId;
    }
    
    // سود انباشته سنواتی
    if (retainedEarningsFromPreviousYears != null) {
      data['retained_earnings_from_previous_years'] = retainedEarningsFromPreviousYears;
    }
    
    // تنظیمات
    data['auto_issue_person_balance_document'] = autoIssuePersonBalanceDocument;
    
    // تنظیمات سال مالی جدید
    if (newFiscalYearStartDate != null) {
      data['new_fiscal_year_start_date'] = newFiscalYearStartDate.toIso8601String().split('T')[0];
    }
    if (newFiscalYearEndDate != null) {
      data['new_fiscal_year_end_date'] = newFiscalYearEndDate.toIso8601String().split('T')[0];
    }
    data['inventory_valuation_method'] = inventoryValuationMethod;
    
    // تقسیم سود بین سهامداران
    if (shareholderDistributions != null && shareholderDistributions.isNotEmpty) {
      data['shareholder_distributions'] = shareholderDistributions.map((dist) => {
        'person_id': dist['person_id'],
        'profit_amount': dist['profit_amount'],
      }).toList();
    }

    if (closingFiscalEndDate != null) {
      data['closing_fiscal_end_date'] =
          closingFiscalEndDate.toIso8601String().split('T').first;
    }
    data['document_relocation_basis'] = documentRelocationBasis;
    data['move_post_cutoff_documents_to_new_fiscal_year'] =
        movePostCutoffDocumentsToNewFiscalYear;

    final resp = await _apiClient.post(
      '/api/v1/business/$businessId/fiscal-years/$fiscalYearId/close',
      data: data,
    );
    if (resp.statusCode == 200) {
      return (resp.data?['data'] as Map<String, dynamic>?) ?? {};
    }
    throw Exception(_svcL10n().yrEndErrorClosingTheFiscalYearP0('${resp.statusMessage}'));
  }
}

