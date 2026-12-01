import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../core/api_client.dart';
import '../../core/auth_store.dart';
import '../../services/zohal_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/number_formatters.dart' show formatWithThousands;
import '../../widgets/zohal/identity_inquiry_dialog.dart';
import '../../widgets/zohal/zohal_service_widget_factory.dart';
import '../../widgets/business_subpage_back_leading.dart';

class ZohalInquiriesPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const ZohalInquiriesPage({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  State<ZohalInquiriesPage> createState() => _ZohalInquiriesPageState();
}

class _ZohalInquiriesPageState extends State<ZohalInquiriesPage> {
  late final ZohalService _zohalService;

  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _services = const <Map<String, dynamic>>[];
  double? _walletBalance;
  String? _walletCurrency;
  bool _lowBalanceWarning = false;
  double? _lowBalanceThreshold;

  String? _selectedCategory;
  Map<String, dynamic>? _selectedService;
  Map<String, dynamic>? _lastResult;
  bool _submitting = false;

  final Map<String, TextEditingController> _fieldControllers = {};

  @override
  void initState() {
    super.initState();
    _zohalService = ZohalService(ApiClient());
    _load();
  }

  @override
  void dispose() {
    for (var controller in _fieldControllers.values) {
      controller.dispose();
    }
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await _zohalService.listServicesForBusiness(
        businessId: widget.businessId,
        category: _selectedCategory,
      );
      setState(() {
        _services = (data['services'] as List?)?.cast<Map<String, dynamic>>() ?? [];
        _walletBalance = (data['wallet_balance'] as num?)?.toDouble();
        _walletCurrency = data['wallet_currency']?.toString();
        _lowBalanceWarning = data['low_balance_warning'] as bool? ?? false;
        _lowBalanceThreshold = (data['low_balance_threshold'] as num?)?.toDouble();
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  void _selectService(Map<String, dynamic> service) async {
    final serviceCode = service['service_code']?.toString() ?? '';
    
    // برای استعلام اطلاعات هویتی، دیالوگ شخصی‌سازی شده را نمایش می‌دهیم
    if (_isIdentityInquiry(serviceCode)) {
      await _showIdentityInquiryDialog();
      return;
    }

    setState(() {
      _selectedService = service;
      _lastResult = null;
    });

    // ایجاد کنترلرهای فیلدها بر اساس request_schema
    final requestSchema = service['request_schema'] as Map<String, dynamic>?;
    final properties = requestSchema?['properties'] as Map<String, dynamic>? ?? {};

    for (var key in properties.keys) {
      if (!_fieldControllers.containsKey(key)) {
        _fieldControllers[key] = TextEditingController();
      }
    }
  }

  /// بررسی اینکه آیا سرویس، استعلام اطلاعات هویتی است یا نه
  bool _isIdentityInquiry(String serviceCode) {
    final normalized = serviceCode.toLowerCase().replaceAll('/', '_').replaceAll('-', '_');
    return normalized.contains('identity') || 
           normalized.contains('national_identity') ||
           normalized.contains('national_code') ||
           serviceCode.contains('national_identity_inquiry');
  }

  /// نمایش دیالوگ استعلام اطلاعات هویتی
  Future<void> _showIdentityInquiryDialog() async {
    final result = await IdentityInquiryDialog.show(
      context,
      businessId: widget.businessId,
    );

    if (result != null) {
      // به‌روزرسانی موجودی کیف پول
      await _load();
      
      // نمایش نتیجه در صفحه (اختیاری)
      setState(() {
        _lastResult = result;
      });
    }
  }

  Future<void> _submitInquiry(Map<String, dynamic> requestData) async {
    if (_selectedService == null) return;

    final serviceCode = _selectedService!['service_code'] as String?;
    if (serviceCode == null) return;

    setState(() => _submitting = true);
    try {
      final result = await _zohalService.executeInquiry(
        businessId: widget.businessId,
        serviceCode: serviceCode,
        requestData: requestData,
      );

      setState(() {
        _lastResult = result;
        _submitting = false;
      });

      // به‌روزرسانی موجودی
      _load();

      if (mounted) {
        if (result['success'] == true) {
          SnackBarHelper.show(context, message: AppLocalizations.of(context).zohInqInquirySucceeded);
        } else {
          SnackBarHelper.showError(context, message: AppLocalizations.of(context).zohInqInquiryFailed);
        }
      }
    } catch (e) {
      setState(() => _submitting = false);
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).zohInqInquiryErrorP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }

  Widget _buildServiceCard(Map<String, dynamic> service) {
    final theme = Theme.of(context);
    final isActive = service['is_active'] as bool? ?? false;
    final basePrice = (service['base_price'] as num?)?.toDouble() ?? 0.0;
    final currencyCode = service['currency_code']?.toString() ?? '';

    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: InkWell(
        onTap: isActive ? () => _selectService(service) : null,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: theme.colorScheme.primaryContainer,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(
                  Icons.search,
                  color: theme.colorScheme.onPrimaryContainer,
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      service['service_name'] ?? '',
                      style: theme.textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      service['service_category'] ?? '',
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                      ),
                    ),
                    const SizedBox(height: 4),
                    Row(
                      children: [
                        Icon(Icons.attach_money, size: 16, color: theme.colorScheme.primary),
                        const SizedBox(width: 4),
                        Text(
                          '${formatWithThousands(basePrice)} $currencyCode',
                          style: theme.textTheme.bodyMedium?.copyWith(
                            fontWeight: FontWeight.bold,
                            color: theme.colorScheme.primary,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              if (!isActive)
                Chip(
                  label: Text(AppLocalizations.of(context).authChannelUnavailable),
                  backgroundColor: theme.colorScheme.errorContainer,
                  labelStyle: TextStyle(color: theme.colorScheme.onErrorContainer),
                )
              else
                const Icon(Icons.arrow_forward_ios, size: 16),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildInquiryForm() {
    if (_selectedService == null) return const SizedBox.shrink();

    final formKey = GlobalKey<FormState>();

    // استفاده از factory برای ساخت ویجت فرم
    return ZohalServiceWidgetFactory.buildInquiryForm(
      service: _selectedService!,
      controllers: _fieldControllers,
      formKey: formKey,
      onSubmit: (data) => _submitInquiry(data),
      isSubmitting: _submitting,
      onClose: () => setState(() {
        _selectedService = null;
        _lastResult = null;
      }),
    );
  }

  Widget _buildResult() {
    if (_lastResult == null) return const SizedBox.shrink();

    final serviceCode = _selectedService?['service_code']?.toString();
    final amountCharged = (_lastResult!['amount_charged'] as num?)?.toDouble();
    final remainingBalance = (_lastResult!['remaining_balance'] as num?)?.toDouble();

    // استفاده از factory برای ساخت ویجت نتیجه
    return ZohalServiceWidgetFactory.buildResultWidget(
      result: _lastResult!,
      serviceCode: serviceCode,
      amountCharged: amountCharged,
      remainingBalance: remainingBalance,
      walletCurrency: _walletCurrency,
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final t = AppLocalizations.of(context);

    return Scaffold(
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).inquiries),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: _load,
            tooltip: AppLocalizations.of(context).reload,
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(Icons.error_outline, size: 64, color: theme.colorScheme.error),
                      const SizedBox(height: 16),
                      Text(_error!, style: TextStyle(color: theme.colorScheme.error)),
                      const SizedBox(height: 16),
                      ElevatedButton.icon(
                        onPressed: _load,
                        icon: const Icon(Icons.refresh),
                        label: Text(AppLocalizations.of(context).loanFacilityRetry),
                      ),
                    ],
                  ),
                )
              : Column(
                  children: [
                    // نمایش موجودی کیف پول
                    Container(
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.surfaceContainerHighest,
                        border: Border(
                          bottom: BorderSide(color: theme.dividerColor),
                        ),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            Icons.account_balance_wallet,
                            color: theme.colorScheme.primary,
                          ),
                          const SizedBox(width: 8),
                          Text(
                            AppLocalizations.of(context).zohInqWalletBalance,
                            style: theme.textTheme.titleMedium,
                          ),
                          Text(
                            '${formatWithThousands(_walletBalance ?? 0)} ${_walletCurrency ?? ''}',
                            style: theme.textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.bold,
                              color: theme.colorScheme.primary,
                            ),
                          ),
                          if (_lowBalanceWarning) ...[
                            const SizedBox(width: 16),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                              decoration: BoxDecoration(
                                color: theme.colorScheme.errorContainer,
                                borderRadius: BorderRadius.circular(16),
                              ),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Icon(
                                    Icons.warning_amber,
                                    size: 16,
                                    color: theme.colorScheme.onErrorContainer,
                                  ),
                                  const SizedBox(width: 4),
                                  Text(
                                    AppLocalizations.of(context).zohInqLowBalance,
                                    style: theme.textTheme.bodySmall?.copyWith(
                                      color: theme.colorScheme.onErrorContainer,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                    // فیلتر دسته‌بندی
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                      child: DropdownButtonFormField<String>(
                        value: _selectedCategory,
                        decoration: InputDecoration(
                          labelText: AppLocalizations.of(context).category,
                          border: OutlineInputBorder(),
                          contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                        ),
                        items: [
                          const DropdownMenuItem<String>(value: null, child: Text(AppLocalizations.of(context).expiryReportAllStatuses)),
                          const DropdownMenuItem<String>(value: AppLocalizations.of(context).aZohalServicesAdminPageBanking, child: Text(AppLocalizations.of(context).aZohalServicesAdminPageBanking)),
                          const DropdownMenuItem<String>(value: AppLocalizations.of(context).aZohalServicesAdminPageIdentity, child: Text(AppLocalizations.of(context).aZohalServicesAdminPageIdentity)),
                          const DropdownMenuItem<String>(value: AppLocalizations.of(context).service, child: Text(AppLocalizations.of(context).service)),
                          const DropdownMenuItem<String>(value: AppLocalizations.of(context).company, child: Text(AppLocalizations.of(context).company)),
                        ],
                        onChanged: (v) {
                          setState(() => _selectedCategory = v);
                          _load();
                        },
                      ),
                    ),
                    // محتوای اصلی
                    Expanded(
                      child: SingleChildScrollView(
                        child: Column(
                          children: [
                            // فرم استعلام
                            if (_selectedService != null) _buildInquiryForm(),
                            // نتیجه
                            if (_lastResult != null) _buildResult(),
                            // لیست سرویس‌ها
                            if (_selectedService == null)
                              ..._services.map((service) => _buildServiceCard(service)),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
    );
  }
}

