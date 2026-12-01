import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/fiscal_year_controller.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/permission_guard.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/services/year_end_closing_service.dart';
import 'package:hesabix_ui/services/business_dashboard_service.dart';
import 'package:hesabix_ui/utils/number_formatters.dart';
import 'package:hesabix_ui/widgets/invoice/account_combobox_widget.dart';
import 'package:hesabix_ui/models/account_model.dart';
import 'package:hesabix_ui/services/person_service.dart';
import 'package:hesabix_ui/models/person_model.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/widgets/business_subpage_back_leading.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class YearEndClosingPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const YearEndClosingPage({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  State<YearEndClosingPage> createState() => _YearEndClosingPageState();
}

class _YearEndClosingPageState extends State<YearEndClosingPage> {
  late final YearEndClosingService _service;
  late final BusinessDashboardService _dashboardService;
  CalendarController? _calendarController;
  
  bool _loading = false;
  bool _closing = false;
  Map<String, dynamic>? _previewData;
  String? _error;
  
  int? _currentFiscalYearId;
  final TextEditingController _newFiscalYearTitleController = TextEditingController();
  bool _autoCreateOpeningBalance = true;
  
  // مالیات
  bool _taxModePercentage = true;
  final TextEditingController _taxPercentageController = TextEditingController();
  final TextEditingController _taxAmountController = TextEditingController();
  
  // تقسیم سود
  bool _profitDistributionModePercentage = true;
  final TextEditingController _profitDistributionPercentageController = TextEditingController();
  final TextEditingController _profitDistributionAmountController = TextEditingController();
  Account? _selectedShareholderProfitAccount;
  
  // سود انباشته سنواتی
  final TextEditingController _retainedEarningsFromPreviousYearsController = TextEditingController();
  
  // تنظیمات
  bool _autoIssuePersonBalanceDocument = false;
  
  // تنظیمات سال مالی جدید
  DateTime? _newFiscalYearStartDate;
  DateTime? _newFiscalYearEndDate;
  String _inventoryValuationMethod = 'FIFO';

  /// تقطیع سال: پایان دورهٔ بستن زودتر از پایان تقویمی سال
  bool _useCustomClosingEndDate = false;
  DateTime? _closingPeriodEndDate;
  String _documentRelocationBasis = 'document_date';
  bool _movePostCutoffDocuments = true;

  // سهامداران
  List<Person> _shareholders = [];
  Map<int, double> _shareholderDistributions = {}; // person_id -> profit_amount

  @override
  void initState() {
    super.initState();
    _service = YearEndClosingService(ApiClient());
    _dashboardService = BusinessDashboardService(ApiClient());
    _loadCalendarController();
    _loadCurrentFiscalYear();
  }

  Future<void> _loadCalendarController() async {
    final controller = await CalendarController.load();
    if (mounted) {
      setState(() {
        _calendarController = controller;
      });
    }
  }

  @override
  void dispose() {
    _newFiscalYearTitleController.dispose();
    _taxPercentageController.dispose();
    _taxAmountController.dispose();
    _profitDistributionPercentageController.dispose();
    _profitDistributionAmountController.dispose();
    _retainedEarningsFromPreviousYearsController.dispose();
    super.dispose();
  }

  Future<void> _loadCurrentFiscalYear() async {
    try {
      final fiscalYears = await _dashboardService.listFiscalYears(widget.businessId);
      final current = fiscalYears.firstWhere(
        (fy) => fy['is_current'] == true,
        orElse: () => <String, dynamic>{},
      );
      
      if (mounted) {
        final newFiscalYearId = current['id'] as int?;
        setState(() {
          _currentFiscalYearId = newFiscalYearId;
          if (_currentFiscalYearId != null) {
            _loadPreview();
            // پیشنهاد عنوان سال جدید
            final currentTitle = current['title'] as String? ?? '';
            if (currentTitle.isNotEmpty) {
              // استخراج عدد سال از عنوان (مثلاً "سال مالی 1403" -> "1404")
              final match = RegExp(r'(\d+)').firstMatch(currentTitle);
              if (match != null) {
                final year = int.tryParse(match.group(1) ?? '');
                if (year != null) {
                  _newFiscalYearTitleController.text = AppLocalizations.of(context).yeCloseFiscalYearP0('${year + 1}');
                } else {
                  _newFiscalYearTitleController.text = AppLocalizations.of(context).yeCloseNewFiscalYear;
                }
              } else {
                _newFiscalYearTitleController.text = AppLocalizations.of(context).yeCloseNewFiscalYear;
              }
            }
          } else {
            // اگر سال مالی جاری یافت نشد، پیش‌نمایش را پاک کن
            _previewData = null;
          }
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error =
              AppLocalizations.of(context).yeCloseErrorLoadingTheCurrentFiscalYear('${ErrorExtractor.forContext(e, context)}');
        });
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).yeCloseErrorLoadingDataP0('${ErrorExtractor.forContext(e, context)}'),
          isError: true,
          action: SnackBarAction(
            label: AppLocalizations.of(context).loanFacilityRetry,
            onPressed: _loadCurrentFiscalYear,
          ),
        );
      }
    }
  }

  Future<void> _loadShareholders() async {
    try {
      final personService = PersonService();
      final response = await personService.getPersons(
        businessId: widget.businessId,
        filters: {
          'person_types': [AppLocalizations.of(context).personTypeShareholder],
        },
        limit: 1000,
      );
      
      final shareholders = personService.parsePersonsList(response);
      
      // بررسی و لاگ کردن share_count برای دیباگ
      for (final shareholder in shareholders) {
        if (shareholder.shareCount == null || shareholder.shareCount == 0) {
          print('Warning: Shareholder ${shareholder.id} (${shareholder.aliasName}) has shareCount: ${shareholder.shareCount}');
        }
      }
      
      if (mounted) {
        setState(() {
          _shareholders = shareholders;
        });
        
        // محاسبه خودکار توزیع سود بر اساس درصد سهام
        _calculateAutoDistribution();
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _shareholders = [];
        });
      }
    }
  }
  
  void _calculateAutoDistribution() {
    if (_shareholders.isEmpty) return;
    
    final totalShares = _shareholders.fold<int>(
      0,
      (sum, shareholder) => sum + (shareholder.shareCount ?? 0),
    );
    
    if (totalShares == 0) return;
    
    final netProfit = _previewData?['summary']?['net_profit_loss'] as double? ?? 0.0;
    if (netProfit <= 0) return;
    
    final distributionAmount = _profitDistributionModePercentage
        ? (double.tryParse(_profitDistributionPercentageController.text) ?? 0) / 100 * netProfit
        : (double.tryParse(_profitDistributionAmountController.text) ?? 0);
    
    final distributions = <int, double>{};
    for (final shareholder in _shareholders) {
      if (shareholder.shareCount != null && shareholder.shareCount! > 0) {
        final shareRatio = shareholder.shareCount! / totalShares;
        distributions[shareholder.id!] = distributionAmount * shareRatio;
      }
    }
    
    setState(() {
      _shareholderDistributions = distributions;
    });
  }

  Future<void> _loadPreview() async {
    if (_currentFiscalYearId == null) return;
    
    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      final preview = await _service.preview(
        businessId: widget.businessId,
        fiscalYearId: _currentFiscalYearId!,
        closingFiscalEndDate:
            _useCustomClosingEndDate ? _closingPeriodEndDate : null,
        documentRelocationBasis: _documentRelocationBasis,
      );
      
      if (mounted) {
        setState(() {
          _previewData = preview;
          _loading = false;
        });
        
        // بارگذاری سهامداران
        await _loadShareholders();
        
        // تنظیم تاریخ‌های پیش‌فرض سال مالی جدید
        final fiscalYear = preview['fiscal_year'] as Map<String, dynamic>?;
        if (fiscalYear != null && _calendarController != null) {
          final endDateStr = fiscalYear['end_date'];
          if (endDateStr != null) {
            final endDate = DateTime.tryParse(endDateStr.toString());
            if (endDate != null) {
              // تاریخ شروع: یک روز بعد از پایان سال مالی فعلی
              final newStartDate = endDate.add(const Duration(days: 1));
              // تاریخ پایان: سالگرد یک سال بعد از شروع، منهای یک روز (بازهٔ شامل)
              final newEndDate = HesabixDateUtils.fiscalYearInclusiveEndFromStart(
                newStartDate,
                _calendarController!.isJalali,
              );
              
              setState(() {
                _newFiscalYearStartDate = newStartDate;
                _newFiscalYearEndDate = newEndDate;
              });
            }
          }
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error =
              AppLocalizations.of(context).yeCloseErrorLoadingPreviewP0('${ErrorExtractor.forContext(e, context)}');
          _loading = false;
        });
        SnackBarHelper.show(
          context,
          message:
              AppLocalizations.of(context).yeCloseErrorLoadingPreviewP0('${ErrorExtractor.forContext(e, context)}'),
          isError: true,
          action: SnackBarAction(
            label: AppLocalizations.of(context).loanFacilityRetry,
            onPressed: _loadPreview,
          ),
        );
      }
    }
  }

  Future<void> _closeFiscalYear() async {
    if (_currentFiscalYearId == null) return;
    if (_newFiscalYearTitleController.text.trim().isEmpty) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).yeClosePleaseEnterATitleForThe);
      return;
    }

    // نمایش اطلاعات پیش از بستن
    final currentFiscalYearTitle = _previewData?['fiscal_year']?['title']?.toString() ?? '';
    final netProfitLoss = _previewData?['summary']?['net_profit_loss'] as double? ?? 0.0;
    final isProfit = netProfitLoss >= 0;
    final profitLossText = isProfit 
        ? AppLocalizations.of(context).yeCloseNetProfitP0('${formatWithThousands(netProfitLoss.abs())}')
        : AppLocalizations.of(context).yeCloseNetLossP0('${formatWithThousands(netProfitLoss.abs())}');

    // تأیید از کاربر
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Row(
          children: [
            Icon(Icons.warning_amber_rounded, color: Theme.of(context).colorScheme.error),
            SizedBox(width: 8),
            Expanded(child: Text(AppLocalizations.of(context).yeCloseConfirmYearEndClosing)),
          ],
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (currentFiscalYearTitle.isNotEmpty) ...[
                Text(
                  AppLocalizations.of(context).yeCloseCurrentFiscalYearP0('${currentFiscalYearTitle}'),
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                ),
                const SizedBox(height: 12),
              ],
              Text(profitLossText, style: TextStyle(
                color: isProfit ? SemanticColorResolver.positive(context) : SemanticColorResolver.negative(context),
                fontWeight: FontWeight.bold,
              )),
              const SizedBox(height: 16),
              Text(
                AppLocalizations.of(context).yeCloseAreYouSureYouWantTo,
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              Text(
                '${AppLocalizations.of(context).yeCloseThisWill}${AppLocalizations.of(context).yeCloseCloseIncomeAndExpenseAccounts}${AppLocalizations.of(context).yeCloseTransferProfitLossToRetainedEarnings}${AppLocalizations.of(context).yeCloseCreateTheNewFiscalYear}\n${AppLocalizations.of(context).yeCloseWarningThisCannotBeUndone}',
                style: TextStyle(fontSize: 14),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(AppLocalizations.of(context).aiVoiceAdminCancel),
          ),
          FilledButton.icon(
            onPressed: () => Navigator.of(context).pop(true),
            icon: const Icon(Icons.check_circle),
            label: Text(AppLocalizations.of(context).yeCloseConfirmAndClose),
            style: FilledButton.styleFrom(
              backgroundColor: Theme.of(context).colorScheme.error,
            ),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    setState(() {
      _closing = true;
      _error = null;
    });

    try {
      // آماده‌سازی تقسیم سود سهامداران
      List<Map<String, dynamic>>? shareholderDistributions;
      if (_shareholderDistributions.isNotEmpty) {
        shareholderDistributions = _shareholderDistributions.entries
            .map((entry) => {
                  'person_id': entry.key,
                  'profit_amount': entry.value,
                })
            .toList();
      }
      
      final result = await _service.close(
        businessId: widget.businessId,
        fiscalYearId: _currentFiscalYearId!,
        newFiscalYearTitle: _newFiscalYearTitleController.text.trim(),
        autoCreateOpeningBalance: _autoCreateOpeningBalance,
        // مالیات
        taxPercentage: _taxModePercentage
            ? (double.tryParse(_taxPercentageController.text))
            : null,
        taxAmount: !_taxModePercentage
            ? (double.tryParse(_taxAmountController.text))
            : null,
        // تقسیم سود
        profitDistributionPercentage: _profitDistributionModePercentage
            ? (double.tryParse(_profitDistributionPercentageController.text))
            : null,
        profitDistributionAmount: !_profitDistributionModePercentage
            ? (double.tryParse(_profitDistributionAmountController.text))
            : null,
        shareholderProfitAccountId: _selectedShareholderProfitAccount?.id,
        // سود انباشته سنواتی
        retainedEarningsFromPreviousYears:
            double.tryParse(_retainedEarningsFromPreviousYearsController.text),
        // تنظیمات
        autoIssuePersonBalanceDocument: _autoIssuePersonBalanceDocument,
        // تنظیمات سال مالی جدید
        newFiscalYearStartDate: _newFiscalYearStartDate,
        newFiscalYearEndDate: _newFiscalYearEndDate,
        inventoryValuationMethod: _inventoryValuationMethod,
        // تقسیم سود بین سهامداران
        shareholderDistributions: shareholderDistributions,
        closingFiscalEndDate:
            _useCustomClosingEndDate ? _closingPeriodEndDate : null,
        documentRelocationBasis: _documentRelocationBasis,
        movePostCutoffDocumentsToNewFiscalYear: _movePostCutoffDocuments,
      );

      if (mounted) {
        // دریافت سال مالی جدید از نتیجه
        final newFiscalYear = result['new_fiscal_year'] as Map<String, dynamic>?;
        final closingDocument = result['closing_document'] as Map<String, dynamic>?;
        
        // نمایش پیام موفقیت با جزئیات
        final documentCode = closingDocument?['code']?.toString() ?? '';
        final newFiscalYearTitle = newFiscalYear?['title']?.toString() ?? '';
        
        // پاک کردن وضعیت
        setState(() {
          _closing = false;
          _error = null;
          _previewData = null; // پاک کردن پیش‌نمایش قبلی
        });

        final newFyRaw = newFiscalYear?['id'];
        final int? newFyId = newFyRaw is int ? newFyRaw : int.tryParse('$newFyRaw');
        if (newFyId != null) {
          final fyCtrl = await FiscalYearController.load(widget.businessId);
          await fyCtrl.applyAfterYearClosed(newFyId);
        }
        
        // بارگذاری مجدد اطلاعات سال مالی جاری (که حالا سال مالی جدید است)
        await _loadCurrentFiscalYear();
        
        // نمایش Dialog موفقیت
        if (mounted) {
          final openingBalanceNote = result['opening_balance_note']?.toString() ?? '';
          final openingBalanceCreated = result['opening_balance_created'] as bool? ?? false;
          final reloc = result['document_relocation'] as Map<String, dynamic>?;
          final relocPerformed = reloc?['performed'] == true;
          final relocDoc = (reloc?['moved_documents_count'] as num?)?.toInt() ?? 0;
          final relocWh =
              (reloc?['moved_warehouse_documents_count'] as num?)?.toInt() ?? 0;

          final leave = await showDialog<bool>(
            context: context,
            barrierDismissible: false,
            builder: (dialogContext) => AlertDialog(
              title: Row(
                children: [
                  Icon(Icons.check_circle, color: SemanticColorResolver.positive(context), size: 28),
                  SizedBox(width: 8),
                  Expanded(child: Text(AppLocalizations.of(context).yeCloseYearEndClosingCompleted)),
                ],
              ),
              content: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: SemanticColorResolver.positive(context).withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: SemanticColorResolver.positive(context).withValues(alpha: 0.35)),
                      ),
                      child: Row(
                        children: [
                          Icon(Icons.check_circle, color: SemanticColorResolver.positive(context), size: 24),
                          SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              AppLocalizations.of(context).yeCloseTheFiscalYearWasClosedAnd,
                              style: TextStyle(fontSize: 14),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 16),
                    if (documentCode.isNotEmpty) ...[
                      _buildInfoRow(AppLocalizations.of(context).yeCloseClosingDocumentCode, documentCode, Icons.receipt_long),
                      const SizedBox(height: 12),
                    ],
                    if (newFiscalYearTitle.isNotEmpty) ...[
                      _buildInfoRow(AppLocalizations.of(context).yeCloseNewFiscalYear, newFiscalYearTitle, Icons.calendar_today),
                      const SizedBox(height: 12),
                    ],
                    if (openingBalanceCreated) ...[
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: SemanticColorResolver.info(context).withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: SemanticColorResolver.info(context).withValues(alpha: 0.35)),
                        ),
                        child: Row(
                          children: [
                            Icon(Icons.info_outline, color: SemanticColorResolver.info(context), size: 20),
                            SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                AppLocalizations.of(context).yeCloseTheOpeningBalanceOfTheNew,
                                style: TextStyle(fontSize: 13),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ] else if (openingBalanceNote.isNotEmpty) ...[
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: SemanticColorResolver.warning(context).withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: SemanticColorResolver.warning(context).withValues(alpha: 0.35)),
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(Icons.warning_amber_rounded, color: SemanticColorResolver.warning(context), size: 20),
                            SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                openingBalanceNote,
                                style: TextStyle(fontSize: 13, color: SemanticColorResolver.warning(context)),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                    if (relocPerformed && (relocDoc > 0 || relocWh > 0)) ...[
                      const SizedBox(height: 12),
                      Text(
                        AppLocalizations.of(dialogContext)
                            .yearEndClosingDoneRelocationLine(relocDoc, relocWh),
                        style: TextStyle(
                          fontSize: 13,
                          fontWeight: FontWeight.w600,
                          color: Theme.of(dialogContext).colorScheme.primary,
                        ),
                      ),
                    ],
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: Theme.of(dialogContext).colorScheme.surfaceContainerHighest,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Icon(Icons.lightbulb_outline, 
                            color: Theme.of(dialogContext).colorScheme.primary, 
                            size: 20,
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              AppLocalizations.of(context).yeCloseYouCanOpenTheNewFiscal,
                              style: TextStyle(fontSize: 12),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              actions: [
                FilledButton.icon(
                  onPressed: () => Navigator.of(dialogContext).pop(true),
                  icon: const Icon(Icons.arrow_back),
                  label: Text(AppLocalizations.of(context).undo),
                ),
              ],
            ),
          );
          if (leave == true && mounted) {
            context.pop(true);
          }
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error =
              AppLocalizations.of(context).yeCloseErrorClosingTheFiscalYearP0('${ErrorExtractor.forContext(e, context)}');
          _closing = false;
        });
        
        // نمایش Dialog خطا با جزئیات بیشتر
        showDialog(
          context: context,
          builder: (context) => AlertDialog(
            title: Row(
              children: [
                Icon(Icons.error_outline, color: Theme.of(context).colorScheme.error, size: 28),
                const SizedBox(width: 8),
                Expanded(child: Text(AppLocalizations.of(context).yeCloseErrorClosingTheFiscalYear)),
              ],
            ),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    AppLocalizations.of(context).yeCloseClosingTheFiscalYearFailed,
                    style: TextStyle(fontSize: 16),
                  ),
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Theme.of(context).colorScheme.errorContainer,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      ErrorExtractor.forContext(e, context),
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.onErrorContainer,
                        fontSize: 13,
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Theme.of(context).colorScheme.surfaceContainerHighest,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(Icons.help_outline, size: 20),
                        SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            '${AppLocalizations.of(context).yeClosePleaseCheck}${AppLocalizations.of(context).yeCloseInternetConnection}${AppLocalizations.of(context).yeCloseRequiredPermissions}${AppLocalizations.of(context).yeCloseThatACurrentFiscalYearExists}${AppLocalizations.of(context).yeCloseThatTheRequiredAccountsExist}',
                            style: TextStyle(fontSize: 12),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.of(context).pop(),
                child: Text(AppLocalizations.of(context).close),
              ),
              FilledButton(
                onPressed: () {
                  Navigator.of(context).pop();
                  // تلاش مجدد
                  _closeFiscalYear();
                },
                child: Text(AppLocalizations.of(context).loanFacilityRetry),
              ),
            ],
          ),
        );
      }
    }
  }

  Widget _buildInfoRow(String label, String value, IconData icon) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 20, color: Theme.of(context).colorScheme.primary),
        const SizedBox(width: 8),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                label,
                style: TextStyle(
                  fontSize: 12,
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                value,
                style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;

    // بررسی دسترسی
    if (!widget.authStore.hasBusinessPermission('fiscal_years', 'close')) {
      return PermissionGuard.buildAccessDeniedPage();
    }
    
    return Scaffold(
        appBar: AppBar(
          title: Text(AppLocalizations.of(context).yearEndClosing),
          leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null && _previewData == null
                ? Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(Icons.error_outline, size: 64, color: colorScheme.error),
                        SizedBox(height: 16),
                        Text(_error ?? AppLocalizations.of(context).error),
                        const SizedBox(height: 16),
                        ElevatedButton(
                          onPressed: _loadPreview,
                          child: Text(AppLocalizations.of(context).loanFacilityRetry),
                        ),
                      ],
                    ),
                  )
                : _currentFiscalYearId == null
                    ? Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(Icons.info_outline, size: 64, color: colorScheme.primary),
                            const SizedBox(height: 16),
                            Text(AppLocalizations.of(context).documentCurrentFiscalYearMissing),
                          ],
                        ),
                      )
                    : SingleChildScrollView(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            // اطلاعات سال مالی جاری
                            if (_previewData != null) ...[
                              _buildFiscalYearInfo(_previewData!['fiscal_year']),
                              const SizedBox(height: 16),
                              _buildSplitYearOptionsCard(),
                              const SizedBox(height: 16),
                              
                              // خلاصه سود و زیان
                              _buildSummaryCard(_previewData!['summary']),
                              const SizedBox(height: 24),
                              
                              // حساب سود یا زیان انباشته
                              _buildRetainedEarningsCard(_previewData!['retained_earnings']),
                              const SizedBox(height: 24),
                              
                              // لیست حساب‌های درآمد
                              if ((_previewData!['revenue_accounts'] as List?)?.isNotEmpty == true)
                                _buildAccountsList(
                                  AppLocalizations.of(context).yeCloseIncomeAccounts,
                                  _previewData!['revenue_accounts'],
                                  SemanticColorResolver.positive(context),
                                ),
                              
                              if ((_previewData!['revenue_accounts'] as List?)?.isNotEmpty == true)
                                SizedBox(height: 16),
                              
                              // لیست حساب‌های هزینه
                              if ((_previewData!['expense_accounts'] as List?)?.isNotEmpty == true)
                                _buildAccountsList(
                                  AppLocalizations.of(context).yeCloseExpenseAccounts,
                                  _previewData!['expense_accounts'],
                                  SemanticColorResolver.negative(context),
                                ),
                              
                              SizedBox(height: 24),
                              
                              // هشدار پشتیبان‌گیری
                              Card(
                                color: SemanticColorResolver.warning(context).withValues(alpha: 0.12),
                                child: Padding(
                                  padding: const EdgeInsets.all(16),
                                  child: Row(
                                    children: [
                                      Icon(
                                        Icons.backup,
                                        color: SemanticColorResolver.warning(context),
                                      ),
                                      SizedBox(width: 12),
                                      Expanded(
                                        child: Text(
                                          AppLocalizations.of(context).yeCloseBeforeClosingTheSystemAutomaticallyBacks,
                                          style: TextStyle(
                                            color: SemanticColorResolver.warning(context),
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                              const SizedBox(height: 24),
                            ],
                            
                            // فرم بستن سال مالی
                            _buildClosingForm(),
                            const SizedBox(height: 24),
                            
                            // دکمه بستن
                            FilledButton.icon(
                              onPressed: _closing ? null : _closeFiscalYear,
                              icon: _closing
                                  ? const SizedBox(
                                      width: 20,
                                      height: 20,
                                      child: CircularProgressIndicator(strokeWidth: 2),
                                    )
                                  : const Icon(Icons.check_circle),
                              label: Text(_closing ? AppLocalizations.of(context).yeCloseClosing : AppLocalizations.of(context).yearEndClosing),
                              style: FilledButton.styleFrom(
                                padding: const EdgeInsets.symmetric(vertical: 16),
                              ),
                            ),
                            
                            if (_error != null) ...[
                              const SizedBox(height: 16),
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: colorScheme.errorContainer,
                                  borderRadius: BorderRadius.circular(8),
                                ),
                                child: Row(
                                  children: [
                                    Icon(Icons.error_outline, color: colorScheme.onErrorContainer),
                                    const SizedBox(width: 8),
                                    Expanded(child: Text(_error!, style: TextStyle(color: colorScheme.onErrorContainer))),
                                  ],
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
    );
  }

  DateTime? _parseApiDateOnly(dynamic raw) {
    if (raw == null) return null;
    if (raw is String) {
      return DateTime.tryParse(raw);
    }
    return DateTime.tryParse(raw.toString());
  }

  Widget _buildSplitYearOptionsCard() {
    final cal = _calendarController;
    final t = AppLocalizations.of(context);
    if (cal == null || _previewData == null) {
      return const SizedBox.shrink();
    }
    final fiscal = _previewData!['fiscal_year'] as Map<String, dynamic>?;
    final closingOpts = _previewData!['closing_options'] as Map<String, dynamic>?;
    final start = _parseApiDateOnly(fiscal?['start_date']);
    final calendarEnd = _parseApiDateOnly(
          closingOpts?['calendar_period_end_date']) ??
        _parseApiDateOnly(fiscal?['calendar_period_end_date']) ??
        _parseApiDateOnly(fiscal?['end_date']);
    final docToMove = (closingOpts?['post_cutoff_documents_to_relocate'] as num?)?.toInt() ?? 0;
    final whToMove =
        (closingOpts?['post_cutoff_warehouse_documents_to_relocate'] as num?)?.toInt() ?? 0;
    final calendarEndLabel = calendarEnd != null
        ? HesabixDateUtils.formatForDisplay(calendarEnd, cal.isJalali)
        : '—';

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.call_split, color: Theme.of(context).colorScheme.primary),
                const SizedBox(width: 8),
                Text(
                  t.yearEndSplitSectionTitle,
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              t.yearEndSplitSectionDescription,
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(t.yearEndSplitDifferentEndToggle),
              value: _useCustomClosingEndDate,
              onChanged: (v) async {
                setState(() {
                  _useCustomClosingEndDate = v;
                  if (v) {
                    _closingPeriodEndDate ??= calendarEnd;
                  }
                });
                await _loadPreview();
              },
            ),
            if (_useCustomClosingEndDate) ...[
              DateInputField(
                labelText: t.yearEndSplitClosingEndDateLabel,
                value: _closingPeriodEndDate,
                calendarController: cal,
                firstDate: start,
                lastDate: calendarEnd,
                onChanged: (d) async {
                  setState(() => _closingPeriodEndDate = d);
                  await _loadPreview();
                },
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                decoration: InputDecoration(
                  labelText: t.yearEndSplitRelocationBasisLabel,
                  border: const OutlineInputBorder(),
                ),
                value: _documentRelocationBasis,
                items: [
                  DropdownMenuItem(
                    value: 'document_date',
                    child: Text(t.yearEndSplitBasisDocumentDate),
                  ),
                  DropdownMenuItem(
                    value: 'registered_at',
                    child: Text(t.yearEndSplitBasisRegisteredAt),
                  ),
                ],
                onChanged: (v) async {
                  if (v == null) return;
                  setState(() => _documentRelocationBasis = v);
                  await _loadPreview();
                },
              ),
              const SizedBox(height: 8),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(t.yearEndSplitMoveDocumentsToggle),
                subtitle: Text(t.yearEndSplitMoveDocumentsSubtitle),
                value: _movePostCutoffDocuments,
                onChanged: (v) => setState(() => _movePostCutoffDocuments = v),
              ),
            ],
            const SizedBox(height: 8),
            Text(
              t.yearEndSplitCalendarEndNote(calendarEndLabel),
              style: Theme.of(context).textTheme.bodySmall,
            ),
            if (_useCustomClosingEndDate) ...[
              const SizedBox(height: 4),
              Text(
                t.yearEndSplitRelocatePreviewLine(docToMove, whToMove),
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      fontWeight: FontWeight.w600,
                    ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildFiscalYearInfo(Map<String, dynamic> fiscalYear) {
    final isJalali = _calendarController?.isJalali ?? true;
    
    // تاریخ‌ها ممکن است به صورت فرمت شده از API بیایند یا به صورت ISO string
    // ابتدا بررسی می‌کنیم که آیا به صورت فرمت شده آمده‌اند یا نه
    String startDateFormatted = '';
    String endDateFormatted = '';
    
    // بررسی وجود فیلدهای فرمت شده از API
    if (fiscalYear['start_date_formatted'] != null) {
      final startDateFormattedObj = fiscalYear['start_date_formatted'];
      // اگر آبجکت است، از فیلد date_only استفاده می‌کنیم
      if (startDateFormattedObj is Map<String, dynamic>) {
        startDateFormatted = startDateFormattedObj['date_only']?.toString() ?? 
                            startDateFormattedObj['formatted']?.toString() ?? 
                            startDateFormattedObj.toString();
      } else {
        startDateFormatted = startDateFormattedObj.toString();
      }
    } else if (fiscalYear['start_date'] != null) {
      // اگر فرمت شده نبود، خودمان فرمت می‌کنیم
      final startDateStr = fiscalYear['start_date'].toString();
      final startDate = DateTime.tryParse(startDateStr);
      if (startDate != null) {
        startDateFormatted = HesabixDateUtils.formatForDisplay(startDate, isJalali);
      } else {
        startDateFormatted = startDateStr;
      }
    }
    
    if (fiscalYear['end_date_formatted'] != null) {
      final endDateFormattedObj = fiscalYear['end_date_formatted'];
      // اگر آبجکت است، از فیلد date_only استفاده می‌کنیم
      if (endDateFormattedObj is Map<String, dynamic>) {
        endDateFormatted = endDateFormattedObj['date_only']?.toString() ?? 
                          endDateFormattedObj['formatted']?.toString() ?? 
                          endDateFormattedObj.toString();
      } else {
        endDateFormatted = endDateFormattedObj.toString();
      }
    } else if (fiscalYear['end_date'] != null) {
      // اگر فرمت شده نبود، خودمان فرمت می‌کنیم
      final endDateStr = fiscalYear['end_date'].toString();
      final endDate = DateTime.tryParse(endDateStr);
      if (endDate != null) {
        endDateFormatted = HesabixDateUtils.formatForDisplay(endDate, isJalali);
      } else {
        endDateFormatted = endDateStr;
      }
    }
    
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.calendar_today, color: Theme.of(context).colorScheme.primary),
                const SizedBox(width: 8),
                Text(
                  fiscalYear['title'] ?? '',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(AppLocalizations.of(context).yeCloseFromP0ToP1('${startDateFormatted}', '${endDateFormatted}')),
          ],
        ),
      ),
    );
  }

  Widget _buildSummaryCard(Map<String, dynamic> summary) {
    final netProfitLoss = summary['net_profit_loss'] as double? ?? 0.0;
    final isProfit = netProfitLoss >= 0;
    
    return Card(
      color: isProfit ? SemanticColorResolver.positive(context).withValues(alpha: 0.12) : SemanticColorResolver.negative(context).withValues(alpha: 0.12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).yeCloseProfitAndLossSummary,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            SizedBox(height: 16),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(AppLocalizations.of(context).yeCloseTotalIncome),
                Text(
                  formatWithThousands(summary['total_revenue'] as double? ?? 0.0),
                  style: TextStyle(fontWeight: FontWeight.bold, color: SemanticColorResolver.positive(context)),
                ),
              ],
            ),
            SizedBox(height: 8),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(AppLocalizations.of(context).yeCloseTotalExpenses),
                Text(
                  formatWithThousands(summary['total_expense'] as double? ?? 0.0),
                  style: TextStyle(fontWeight: FontWeight.bold, color: SemanticColorResolver.negative(context)),
                ),
              ],
            ),
            const Divider(height: 24),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  isProfit ? AppLocalizations.of(context).yeCloseNetProfit : AppLocalizations.of(context).yeCloseNetLoss,
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
                ),
                Text(
                  formatWithThousands(netProfitLoss.abs()),
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 18,
                    color: isProfit ? SemanticColorResolver.positive(context) : SemanticColorResolver.negative(context),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildRetainedEarningsCard(Map<String, dynamic> retainedEarnings) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${retainedEarnings['account_name']} (${retainedEarnings['account_code']})',
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            SizedBox(height: 16),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(AppLocalizations.of(context).yeCloseOpeningBalance),
                Text(formatWithThousands(
                  retainedEarnings['opening_balance'] as double? ?? 0.0,
                )),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(AppLocalizations.of(context).yeCloseCurrentYearProfitLoss),
                Text(
                  formatWithThousands(
                    retainedEarnings['current_year_profit_loss'] as double? ?? 0.0,
                  ),
                  style: TextStyle(
                    color: (retainedEarnings['current_year_profit_loss'] as double? ?? 0.0) >= 0
                        ? SemanticColorResolver.positive(context)
                        : SemanticColorResolver.negative(context),
                  ),
                ),
              ],
            ),
            const Divider(height: 24),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  AppLocalizations.of(context).yeCloseClosingBalance,
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
                ),
                Text(
                  formatWithThousands(
                    retainedEarnings['closing_balance'] as double? ?? 0.0,
                  ),
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildAccountsList(String title, List<dynamic> accounts, Color color) {
    return Card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: Text(
              title,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
          ),
          const Divider(height: 1),
          ListView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            itemCount: accounts.length,
            itemBuilder: (context, index) {
              final account = accounts[index] as Map<String, dynamic>;
              return ListTile(
                title: Text(account['account_name'] ?? ''),
                subtitle: Text(AppLocalizations.of(context).rpCodeP0('${account['account_code'] ?? ''}')),
                trailing: Text(
                  formatWithThousands(
                    account['closing_balance'] as double? ?? 0.0,
                  ),
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    color: color,
                  ),
                ),
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _buildClosingForm() {
    final netProfit = _previewData?['summary']?['net_profit_loss'] as double? ?? 0.0;
    final taxAmount = _taxModePercentage
        ? (double.tryParse(_taxPercentageController.text) ?? 0) / 100 * netProfit
        : (double.tryParse(_taxAmountController.text) ?? 0);
    final netProfitAfterTax = netProfit - taxAmount;
    
    return Column(
      children: [
        // فرم مالیات
        _buildTaxSection(netProfit, netProfitAfterTax),
        const SizedBox(height: 16),
        
        // فرم تقسیم سود
        _buildProfitDistributionSection(netProfitAfterTax),
        const SizedBox(height: 16),
        
        // لیست سهامداران
        if (_shareholders.isNotEmpty) ...[
          _buildShareholdersSection(),
          const SizedBox(height: 16),
        ],
        
        // تنظیمات ثبت
        _buildAccountingSettingsSection(),
        const SizedBox(height: 16),
        
        // تنظیمات سال مالی جدید
        _buildNewFiscalYearSettingsSection(),
        const SizedBox(height: 16),
        
        // تنظیمات پایه
        _buildBasicSettingsSection(),
      ],
    );
  }
  
  Widget _buildTaxSection(double netProfit, double netProfitAfterTax) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).tax,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              AppLocalizations.of(context).yeCloseNetProfitBeforeTaxP0Irr('${formatWithThousands(netProfit)}'),
              style: const TextStyle(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Radio<bool>(
                  value: true,
                  groupValue: _taxModePercentage,
                  onChanged: (value) {
                    setState(() {
                      _taxModePercentage = value ?? true;
                      if (value == false) {
                        _taxPercentageController.clear();
                      } else {
                        _taxAmountController.clear();
                      }
                    });
                  },
                ),
                Text(AppLocalizations.of(context).percent),
                const SizedBox(width: 24),
                Radio<bool>(
                  value: false,
                  groupValue: _taxModePercentage,
                  onChanged: (value) {
                    setState(() {
                      _taxModePercentage = value ?? false;
                      if (value == true) {
                        _taxAmountController.clear();
                      } else {
                        _taxPercentageController.clear();
                      }
                    });
                  },
                ),
                Text(AppLocalizations.of(context).loanFacilityAmount),
              ],
            ),
            const SizedBox(height: 12),
            if (_taxModePercentage)
              TextField(
                controller: _taxPercentageController,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).yeCloseTaxPercent,
                  hintText: '0',
                  border: OutlineInputBorder(),
                  suffixText: '%',
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => setState(() {}),
              )
            else
              TextField(
                controller: _taxAmountController,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).workflowFieldTaxAmount,
                  hintText: '0',
                  border: OutlineInputBorder(),
                  suffixText: AppLocalizations.of(context).taxCurrencyRial,
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => setState(() {}),
              ),
            const SizedBox(height: 12),
            Text(
              AppLocalizations.of(context).yeCloseNetProfitAfterTaxP0Irr('${formatWithThousands(netProfitAfterTax)}'),
              style: TextStyle(
                fontWeight: FontWeight.bold,
                color: Theme.of(context).colorScheme.primary,
              ),
            ),
          ],
        ),
      ),
    );
  }
  
  Widget _buildProfitDistributionSection(double netProfitAfterTax) {
    final distributionAmount = _profitDistributionModePercentage
        ? (double.tryParse(_profitDistributionPercentageController.text) ?? 0) / 100 * netProfitAfterTax
        : (double.tryParse(_profitDistributionAmountController.text) ?? 0);
    final retainedAmount = netProfitAfterTax - distributionAmount;
    
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).yeCloseProfitDistribution,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              AppLocalizations.of(context).yeCloseNetProfitAfterTaxP0Irr2('${formatWithThousands(netProfitAfterTax)}'),
              style: const TextStyle(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Radio<bool>(
                  value: true,
                  groupValue: _profitDistributionModePercentage,
                  onChanged: (value) {
                    setState(() {
                      _profitDistributionModePercentage = value ?? true;
                      if (value == false) {
                        _profitDistributionPercentageController.clear();
                      } else {
                        _profitDistributionAmountController.clear();
                      }
                      _calculateAutoDistribution();
                    });
                  },
                ),
                Text(AppLocalizations.of(context).percent),
                const SizedBox(width: 24),
                Radio<bool>(
                  value: false,
                  groupValue: _profitDistributionModePercentage,
                  onChanged: (value) {
                    setState(() {
                      _profitDistributionModePercentage = value ?? false;
                      if (value == true) {
                        _profitDistributionAmountController.clear();
                      } else {
                        _profitDistributionPercentageController.clear();
                      }
                      _calculateAutoDistribution();
                    });
                  },
                ),
                Text(AppLocalizations.of(context).loanFacilityAmount),
              ],
            ),
            const SizedBox(height: 12),
            if (_profitDistributionModePercentage)
              TextField(
                controller: _profitDistributionPercentageController,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).yeCloseDistributionPercent,
                  hintText: '0',
                  border: OutlineInputBorder(),
                  suffixText: '%',
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) {
                  setState(() {});
                  _calculateAutoDistribution();
                },
              )
            else
              TextField(
                controller: _profitDistributionAmountController,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).yeCloseDistributionAmount,
                  hintText: '0',
                  border: OutlineInputBorder(),
                  suffixText: AppLocalizations.of(context).taxCurrencyRial,
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) {
                  setState(() {});
                  _calculateAutoDistribution();
                },
              ),
            const SizedBox(height: 12),
            Text(
              AppLocalizations.of(context).yeCloseRetainedEarningsP0Irr('${formatWithThousands(retainedAmount)}'),
              style: TextStyle(
                fontWeight: FontWeight.bold,
                color: Theme.of(context).colorScheme.primary,
              ),
            ),
          ],
        ),
      ),
    );
  }
  
  Widget _buildShareholdersSection() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).yeCloseShareholders,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 16),
            ...(_shareholders.map((shareholder) {
              final profit = _shareholderDistributions[shareholder.id] ?? 0.0;
              final totalShares = _shareholders.fold<int>(
                0,
                (sum, sh) => sum + (sh.shareCount ?? 0),
              );
              final sharePercentage = totalShares > 0
                  ? ((shareholder.shareCount ?? 0) / totalShares * 100)
                  : 0.0;
              
              return Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Text(
                            '${shareholder.code ?? ''} - ${shareholder.aliasName}',
                            style: const TextStyle(fontWeight: FontWeight.w500),
                          ),
                        ),
                        Text(
                          AppLocalizations.of(context).yeCloseP0Shares('${shareholder.shareCount ?? 0}'),
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            color: (shareholder.shareCount ?? 0) == 0 
                                ? Theme.of(context).colorScheme.error 
                                : Theme.of(context).colorScheme.primary,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          AppLocalizations.of(context).yeCloseOwnershipP0('${sharePercentage.toStringAsFixed(1)}'),
                          style: TextStyle(
                            fontSize: 12,
                            color: Theme.of(context).colorScheme.onSurface.withOpacity(0.7),
                          ),
                        ),
                        Text(
                          AppLocalizations.of(context).yeCloseProfitP0('${formatWithThousands(profit)}'),
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            color: Theme.of(context).colorScheme.primary,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              );
            }).toList()),
          ],
        ),
      ),
    );
  }
  
  Widget _buildAccountingSettingsSection() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).yeClosePostingSettings,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 16),
            AccountComboboxWidget(
              businessId: widget.businessId,
              selectedAccount: _selectedShareholderProfitAccount,
              onChanged: (account) {
                setState(() {
                  _selectedShareholderProfitAccount = account;
                });
              },
              label: AppLocalizations.of(context).yeCloseShareholderProfitLossAccount,
              hintText: AppLocalizations.of(context).workflowConfigSelectAccount,
            ),
            const SizedBox(height: 16),
            CheckboxListTile(
              title: Text(AppLocalizations.of(context).yeCloseAutoIssuePersonBalancingDocument),
              value: _autoIssuePersonBalanceDocument,
              onChanged: (value) {
                setState(() {
                  _autoIssuePersonBalanceDocument = value ?? false;
                });
              },
            ),
          ],
        ),
      ),
    );
  }
  
  Widget _buildNewFiscalYearSettingsSection() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).yeCloseNewFiscalYearDetails,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 16),
            if (_calendarController != null) ...[
              Row(
                children: [
                  Expanded(
                    child: DateInputField(
                      value: _newFiscalYearStartDate,
                      labelText: AppLocalizations.of(context).fiscalStartDate,
                      firstDate: _previewData?['fiscal_year']?['end_date'] != null
                          ? DateTime.tryParse(_previewData!['fiscal_year']['end_date'].toString())
                          : null,
                      calendarController: _calendarController!,
                      onChanged: (date) {
                        setState(() {
                          _newFiscalYearStartDate = date;
                          // تنظیم خودکار تاریخ پایان (سالگرد یک سال بعد منهای یک روز)
                          if (date != null) {
                            _newFiscalYearEndDate = HesabixDateUtils.fiscalYearInclusiveEndFromStart(
                              date,
                              _calendarController!.isJalali,
                            );
                          }
                        });
                      },
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: DateInputField(
                      value: _newFiscalYearEndDate,
                      labelText: AppLocalizations.of(context).fiscalEndDate,
                      firstDate: _newFiscalYearStartDate,
                      calendarController: _calendarController!,
                      onChanged: (date) {
                        setState(() {
                          _newFiscalYearEndDate = date;
                        });
                      },
                    ),
                  ),
                ],
              ),
            ],
            const SizedBox(height: 16),
            TextField(
              controller: _newFiscalYearTitleController,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).fiscalYearTitleLabel,
                hintText: AppLocalizations.of(context).yeCloseFiscalYearEnding140611,
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 16),
            DropdownButtonFormField<String>(
              value: _inventoryValuationMethod,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).yeCloseInventoryValuationMethod,
                border: OutlineInputBorder(),
              ),
              items: [
                DropdownMenuItem(value: 'FIFO', child: Text('FIFO')),
                DropdownMenuItem(value: 'LIFO', child: Text('LIFO')),
                DropdownMenuItem(value: 'WeightedAverage', child: Text(AppLocalizations.of(context).advancedProductionCostingAverage)),
              ],
              onChanged: (value) {
                setState(() {
                  _inventoryValuationMethod = value ?? 'FIFO';
                });
              },
            ),
            const SizedBox(height: 8),
            Text(
              AppLocalizations.of(context).yeCloseIfYouAreNotFamiliarWith,
              style: TextStyle(
                fontSize: 12,
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }
  
  Widget _buildBasicSettingsSection() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).yeCloseBasicSettings,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _retainedEarningsFromPreviousYearsController,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).yeCloseRetainedEarningsPriorYears,
                hintText: '0',
                border: OutlineInputBorder(),
                suffixText: AppLocalizations.of(context).taxCurrencyRial,
              ),
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
            ),
            const SizedBox(height: 16),
            CheckboxListTile(
              title: Text(AppLocalizations.of(context).yeCloseAutomaticallyCreateTheNewYearOpening),
              value: _autoCreateOpeningBalance,
              onChanged: (value) {
                setState(() {
                  _autoCreateOpeningBalance = value ?? true;
                });
              },
            ),
          ],
        ),
      ),
    );
  }
}

