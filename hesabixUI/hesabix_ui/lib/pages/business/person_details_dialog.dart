import 'dart:async';
import 'dart:ui';

import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/fiscal_year_controller.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/models/person_model.dart';
import 'package:hesabix_ui/models/person_social_platforms.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:hesabix_ui/models/person_share_link.dart';
import 'package:hesabix_ui/services/business_dashboard_service.dart';
import 'package:hesabix_ui/services/business_storage_service.dart';
import 'package:hesabix_ui/services/crm_service.dart';
import 'package:hesabix_ui/services/person_service.dart';
import 'package:hesabix_ui/services/warranty_service.dart';
import 'package:hesabix_ui/models/warranty_models.dart';
import 'package:hesabix_ui/widgets/attached_files/attached_files_widget.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_widget.dart';
import 'package:hesabix_ui/widgets/document/document_details_dialog.dart';
import 'package:hesabix_ui/widgets/warranty/warranty_code_details_dialog.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/widgets/jalali_date_picker.dart';
import 'package:intl/intl.dart';
import 'package:share_plus/share_plus.dart';
import 'package:hesabix_ui/widgets/person/person_balances_by_currency_card.dart';
import 'package:hesabix_ui/services/telephony/telephony_api.dart';
import 'package:hesabix_ui/widgets/telephony/telephony_party.dart';
import 'package:hesabix_ui/widgets/telephony/telephony_phone_link.dart';
import 'package:hesabix_ui/utils/currency_display_utils.dart';
import 'package:hesabix_ui/utils/number_formatters.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

String? _firstNonEmptyPersonMobile(Person? p) {
  if (p == null) return null;
  for (final s in <String?>[p.mobile, p.mobile2, p.mobile3]) {
    final t = s?.trim();
    if (t != null && t.isNotEmpty) return t;
  }
  return null;
}

class PersonDetailsDialog extends StatefulWidget {
  final int businessId;
  final Person person;
  final AuthStore authStore;
  final bool isWarrantyPluginActive;
  final bool isTelephonyPluginActive;

  const PersonDetailsDialog({
    super.key,
    required this.businessId,
    required this.person,
    required this.authStore,
    required this.isWarrantyPluginActive,
    this.isTelephonyPluginActive = false,
  });

  @override
  State<PersonDetailsDialog> createState() => _PersonDetailsDialogState();
}

class _PersonDetailsDialogState extends State<PersonDetailsDialog> with SingleTickerProviderStateMixin {
  late TabController _tabController;
  late final PersonService _personService;
  late final BusinessStorageService _storageService;
  late final WarrantyService _warrantyService;
  final AttachedFilesWidgetKey _attachedFilesKey = AttachedFilesWidgetKey();
  final GlobalKey _kardexTableKey = GlobalKey();
  Person? _person;
  bool _loadingDetails = false;
  String? _detailsError;
  bool _uploadingFile = false;
  CalendarController? _calendarController;
  bool _loadingCalendar = false;
  Future<void>? _calendarLoadInFlight;
  Map<String, dynamic>? _balancesByCurrency;
  bool _loadingBalancesByCurrency = false;
  String? _balancesByCurrencyError;
  int? _currentFiscalYearId;
  String? _currentFiscalYearName;
  bool _loadingFiscalYear = false;
  PersonShareLink? _shareLink;
  bool _loadingShareLink = false;
  String? _shareLinkError;
  bool _creatingShareLink = false;
  bool _revokingShareLink = false;
  bool _sendingLinkSms = false;
  int? _selectedExpiryHours = 168;
  bool _includeLedger = true;
  bool _includeInvoices = true;
  bool _includeInvoiceLines = true;
  int _documentsLimit = 50;
  int _activitiesRefreshKey = 0;
  final TelephonyApi _telephonyApi = TelephonyApi();
  List<Map<String, dynamic>> _personCalls = [];
  bool _loadingCalls = false;
  String? _callsError;
  final TextEditingController _maxViewsController = TextEditingController();
  final TextEditingController _smsRecipientController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _person = widget.person;
    _personService = PersonService();
    _storageService = BusinessStorageService(ApiClient());
    _warrantyService = WarrantyService();
    final crmTab = widget.authStore.canReadSection('crm');
    _tabController = TabController(
      length: 4 +
          (widget.isWarrantyPluginActive ? 1 : 0) +
          (crmTab ? 2 : 0) +
          (widget.isTelephonyPluginActive ? 1 : 0),
      vsync: this,
    );
    _loadPersonDetails();
    if (widget.isTelephonyPluginActive) {
      unawaited(_loadPersonCalls());
    }
    _ensureCalendarController();
    _loadFiscalYearInfo();
    _loadShareLinkStatus();
  }

  Future<void> _ensureCalendarController() async {
    if (_calendarController != null) return;
    _calendarLoadInFlight ??= () async {
      _loadingCalendar = true;
      try {
        final controller = await CalendarController.load();
        if (!mounted) return;
        setState(() {
          _calendarController = controller;
        });
      } finally {
        _loadingCalendar = false;
        _calendarLoadInFlight = null;
      }
    }();
    await _calendarLoadInFlight;
  }

  Future<DateTime?> _pickActivityDate(BuildContext pickerContext, DateTime initial) async {
    await _ensureCalendarController();
    if (!mounted) return null;
    final firstDate = DateTime(2000);
    final lastDate = DateTime(2100);
    return showAdaptiveDatePicker(
      context: pickerContext,
      calendarController: _calendarController,
      initialDate: initial,
      firstDate: firstDate,
      lastDate: lastDate,
    );
  }

  String _activityDateDisplayLabel(DateTime date) {
    final isJalali = _calendarController?.isJalali ?? true;
    return HesabixDateUtils.formatForDisplay(date.toLocal(), isJalali);
  }

  Future<void> _loadFiscalYearInfo() async {
    setState(() {
      _loadingFiscalYear = true;
    });
    try {
      final service = BusinessDashboardService(ApiClient());
      final items = await service.listFiscalYears(widget.businessId);
      final defaultFyId = await FiscalYearController.resolveDefaultId(widget.businessId, items);
      Map<String, dynamic>? current;
      if (defaultFyId != null && items.isNotEmpty) {
        try {
          current = items.firstWhere((fy) => (fy['id'] as num?)?.toInt() == defaultFyId);
        } catch (_) {
          current = items.isNotEmpty ? items.first : null;
        }
      }
      if (!mounted) return;
      setState(() {
        _currentFiscalYearId = (current?['id'] as num?)?.toInt() ?? defaultFyId;
        _currentFiscalYearName = current?['title']?.toString() ?? current?['name']?.toString();
      });
      _refreshKardexTable();
    } finally {
      if (mounted) {
        setState(() {
          _loadingFiscalYear = false;
        });
      }
    }
  }

  void _refreshKardexTable() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      try {
        ( _kardexTableKey.currentState as dynamic)?.refresh();
      } catch (_) {}
    });
  }

  String get _baseCurrencyUnit {
    final c = widget.authStore.currentBusiness?.defaultCurrency;
    if (c == null) return AppLocalizations.of(context).taxCurrencyRial;
    final symbol = c.symbol.trim();
    if (symbol.isNotEmpty) return symbol;
    final code = c.code.trim();
    if (code.isNotEmpty) return code;
    final title = c.title.trim();
    return title.isNotEmpty ? title : AppLocalizations.of(context).taxCurrencyRial;
  }

  String? _documentCurrencyUnit(Map<String, dynamic> item) {
    final id = (item['document_currency_id'] as num?)?.toInt();
    final list = widget.authStore.currentBusiness?.currencies ?? const [];
    if (id != null) {
      for (final c in list) {
        if (c.id == id) {
          final symbol = c.symbol.trim();
          if (symbol.isNotEmpty) return symbol;
          final code = c.code.trim();
          if (code.isNotEmpty) return code;
          if (c.title.trim().isNotEmpty) return c.title.trim();
        }
      }
    }
    final sym = item['currency_symbol']?.toString().trim();
    if (sym != null && sym.isNotEmpty) return sym;
    final code = item['currency_code']?.toString().trim();
    if (code != null && code.isNotEmpty) return code;
    return null;
  }

  int _nativeDecimalPlaces(Map<String, dynamic> item) {
    return (item['currency_decimal_places'] as num?)?.toInt() ?? 2;
  }

  void _applyShareLinkOptions(PersonShareLink link) {
    _includeLedger = link.options.includeLedger;
    _includeInvoices = link.options.includeInvoices;
    _includeInvoiceLines = link.options.includeInvoiceLines;
    _documentsLimit = link.options.documentsLimit;
    _maxViewsController.text = link.maxViewCount?.toString() ?? '';
    final remaining = link.remainingHours;
    if (remaining == null || remaining <= 0) {
      _selectedExpiryHours = null;
    } else {
      final rounded = remaining.round();
      _selectedExpiryHours = rounded < 1
          ? 1
          : rounded > 720
              ? 720
              : rounded;
    }
  }

  Future<void> _loadShareLinkStatus() async {
    final personId = widget.person.id;
    if (personId == null) return;
    setState(() {
      _loadingShareLink = true;
      _shareLinkError = null;
    });
    try {
      final link = await _personService.getPersonShareLink(personId);
      if (!mounted) return;
      setState(() {
        _shareLink = link;
        _loadingShareLink = false;
      });
      if (link != null) {
        setState(() {
          _applyShareLinkOptions(link);
        });
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _shareLinkError = _friendlyShareLinkError(context, e);
        _loadingShareLink = false;
      });
    }
  }

  Future<void> _createShareLink() async {
    final personId = widget.person.id;
    if (personId == null || _creatingShareLink) return;
    setState(() {
      _creatingShareLink = true;
      _shareLinkError = null;
    });
    try {
      final maxViewsText = _maxViewsController.text.trim();
      final maxViews = maxViewsText.isEmpty ? null : int.tryParse(maxViewsText);
      final options = PersonShareLinkOptionsModel(
        includeLedger: _includeLedger,
        includeInvoices: _includeInvoices,
        includeInvoiceLines: _includeInvoiceLines,
        documentsLimit: _documentsLimit,
      );
      final link = await _personService.createPersonShareLink(
        personId: personId,
        expiresInHours: _selectedExpiryHours,
        maxViewCount: maxViews,
        options: options,
      );
      if (!mounted) return;
      setState(() {
        _shareLink = link;
      });
      SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).personShareLinkCreated);
    } catch (e) {
      if (!mounted) return;
      final friendly = _friendlyShareLinkError(context, e);
      setState(() {
        _shareLinkError = friendly;
      });
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).personShareLinkCreateError);
    } finally {
      if (mounted) {
        setState(() => _creatingShareLink = false);
      }
    }
  }

  Future<void> _revokeShareLink() async {
    final personId = widget.person.id;
    if (personId == null || _revokingShareLink) return;
    setState(() => _revokingShareLink = true);
    try {
      await _personService.revokePersonShareLink(personId);
      if (!mounted) return;
      setState(() {
        _shareLink = null;
        _shareLinkError = null;
        _maxViewsController.clear();
        _selectedExpiryHours = 168;
        _includeLedger = true;
        _includeInvoices = true;
        _includeInvoiceLines = true;
        _documentsLimit = 50;
      });
      SnackBarHelper.show(context, message: AppLocalizations.of(context).personShareLinkRevoked);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _shareLinkError = _friendlyShareLinkError(context, e);
      });
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).personShareLinkRevokeError);
    } finally {
      if (mounted) {
        setState(() => _revokingShareLink = false);
      }
    }
  }

  /// پیام خطای قابل‌نمایش برای کاربر (بدون جزئیات فنی)
  static String _friendlyShareLinkError(BuildContext context, Object? e) {
    if (e is DioException) {
      final code = e.response?.statusCode;
      if (code == 403) return AppLocalizations.of(context).perDetUnauthorizedAccess;
      if (code == 404) return AppLocalizations.of(context).perDetResourceNotFound;
      if (code != null && code >= 500) return AppLocalizations.of(context).perDetServerErrorPleaseTryAgainLater;
      if (e.type == DioExceptionType.connectionTimeout ||
          e.type == DioExceptionType.receiveTimeout ||
          e.type == DioExceptionType.connectionError) {
        return AppLocalizations.of(context).perDetServerConnectionError;
      }
    }
    return AppLocalizations.of(context).perDetTheOperationFailed;
  }

  Future<void> _loadPersonCalls() async {
    final pid = widget.person.id;
    if (!widget.isTelephonyPluginActive || pid == null) return;
    setState(() {
      _loadingCalls = true;
      _callsError = null;
    });
    try {
      final res = await _telephonyApi.listCalls(widget.businessId, personId: pid, limit: 50);
      final items = res['items'];
      final rows = <Map<String, dynamic>>[];
      if (items is List) {
        for (final e in items) {
          if (e is Map) rows.add(Map<String, dynamic>.from(e));
        }
      }
      if (!mounted) return;
      setState(() {
        _personCalls = rows;
        _loadingCalls = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _callsError = ErrorExtractor.forContext(e, context);
        _loadingCalls = false;
      });
    }
  }

  Future<void> _copyShareLink() async {
    final link = _shareLink?.shortUrl;
    if (link == null || link.isEmpty) return;
    await Clipboard.setData(ClipboardData(text: link));
    if (!mounted) return;
    SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).personShareLinkCopied);
  }

  Future<void> _copyAndShareLink() async {
    final link = _shareLink?.shortUrl;
    if (link == null || link.isEmpty) return;
    await Clipboard.setData(ClipboardData(text: link));
    await Share.share(link);
    if (!mounted) return;
    SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).personShareLinkCopiedAndShare);
  }

  /// ارسال لینک کارت حساب با پیامک از طریق قالب تایید‌شده نوتیفیکیشن
  Future<void> _sendShareLinkBySms() async {
    final t = AppLocalizations.of(context);
    final personId = _person?.id;
    final link = _shareLink?.shortUrl;
    final mobileFromPerson = _firstNonEmptyPersonMobile(_person);
    final mobileOverride = _smsRecipientController.text.trim();
    final effectiveMobile = mobileOverride.isNotEmpty ? mobileOverride : mobileFromPerson;

    if (link == null || link.isEmpty) {
      SnackBarHelper.show(context, message: t.personShareCreateLinkFirst);
      return;
    }
    if (personId == null) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).personDlgThePersonIdIsNotValid);
      return;
    }
    if ((effectiveMobile ?? '').isEmpty) {
      SnackBarHelper.show(context, message: t.personShareNoMobileHint);
      return;
    }
    if (!widget.authStore.hasBusinessPermission('notifications', 'send')) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).personDlgYouDoNotHavePermissionTo);
      return;
    }

    setState(() => _sendingLinkSms = true);
    try {
      final api = ApiClient();
      final response = await api.post<Map<String, dynamic>>(
        '/api/v1/business-notifications/businesses/${widget.businessId}/send',
        data: {
          'person_id': personId,
          'event_type': 'person_share_link.sms',
          'context': {
            'share_link': link,
            'customer_name': _person?.displayName ?? '',
            'customer_mobile': effectiveMobile,
          },
          'channel': 'sms',
          if (mobileOverride.isNotEmpty) 'recipient_mobile': mobileOverride,
        },
      );
      if (!mounted) return;
      final result = (response.data as Map<String, dynamic>?)?['data'] as Map<String, dynamic>?;
      final results = result?['results'] as Map<String, dynamic>?;
      final smsResult = results?['sms'] as Map<String, dynamic>?;
      final success = smsResult?['success'] == true;
      if (success) {
        SnackBarHelper.showSuccess(context, message: t.personShareSmsSent);
      } else {
        final error = smsResult?['error']?.toString() ?? AppLocalizations.of(context).personDlgSendFailed;
        if (error.contains(AppLocalizations.of(context).personDlgTemplate) || error.contains(AppLocalizations.of(context).personDlgActive)) {
          SnackBarHelper.showError(context, message: t.personShareNoTemplateHint);
        } else {
          SnackBarHelper.showError(context, message: error);
        }
      }
    } catch (e) {
      if (!mounted) return;
      final raw = e.toString();
      if (raw.contains('403') || raw.contains('FORBIDDEN')) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).personDlgYouDoNotHavePermissionTo);
      } else if (raw.contains(AppLocalizations.of(context).personDlgTemplate) || raw.contains(AppLocalizations.of(context).personDlgActive)) {
        SnackBarHelper.showError(context, message: t.personShareNoTemplateHint);
      } else {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).personDlgErrorSendingSmsP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    } finally {
      if (mounted) setState(() => _sendingLinkSms = false);
    }
  }

  Future<void> _loadPersonDetails() async {
    final personId = widget.person.id;
    if (personId == null) return;
    setState(() {
      _loadingDetails = true;
      _detailsError = null;
    });
    try {
      final data = await _personService.getPerson(personId);
      if (!mounted) return;
      setState(() {
        _person = data;
        _loadingDetails = false;
      });
      // مانده per currency فقط برای چندارزی
      if (widget.authStore.isMultiCurrency) {
        _loadBalancesByCurrency(personId);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _detailsError =
            AppLocalizations.of(context).perDetErrorLoadingPersonDetailsP0('${ErrorExtractor.forContext(e, context)}');
        _loadingDetails = false;
      });
    }
  }

  Future<void> _loadBalancesByCurrency(int personId) async {
    if (!widget.authStore.isMultiCurrency) return;
    setState(() {
      _loadingBalancesByCurrency = true;
      _balancesByCurrencyError = null;
    });
    try {
      final data = await _personService.getPersonBalancesByCurrency(personId);
      if (!mounted) return;
      setState(() {
        _balancesByCurrency = data;
        _loadingBalancesByCurrency = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _balancesByCurrencyError = ErrorExtractor.forContext(e, context);
        _loadingBalancesByCurrency = false;
      });
    }
  }

  @override
  void dispose() {
    _tabController.dispose();
    _maxViewsController.dispose();
    _smsRecipientController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final t = AppLocalizations.of(context);

    return Dialog(
      insetPadding: const EdgeInsets.all(24),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 1100, maxHeight: 820),
        child: Column(
          children: [
            _buildHeader(theme),
            Material(
              color: theme.colorScheme.surface,
              child: TabBar(
                controller: _tabController,
                isScrollable: true,
                tabs: [
                  Tab(icon: Icon(Icons.info_outline), text: AppLocalizations.of(context).personDlgPersonInfo),
                  Tab(icon: Icon(Icons.assignment), text: AppLocalizations.of(context).personDlgAccountCard),
                  if (widget.isWarrantyPluginActive)
                    Tab(icon: const Icon(Icons.verified_user), text: t.warranty ?? AppLocalizations.of(context).personDlgWarranty),
                  Tab(icon: Icon(Icons.attach_file), text: AppLocalizations.of(context).personDlgFiles),
                  if (widget.authStore.canReadSection('crm'))
                    Tab(icon: Icon(Icons.history), text: AppLocalizations.of(context).personDlgInteractionHistory),
                  if (widget.authStore.canReadSection('crm'))
                    Tab(icon: Icon(Icons.trending_up), text: AppLocalizations.of(context).personDlgSalesOpportunities),
                  if (widget.isTelephonyPluginActive)
                    Tab(icon: const Icon(Icons.call), text: t.telephonyCallsTab),
                  Tab(icon: Icon(Icons.share), text: AppLocalizations.of(context).personDlgShare),
                ],
              ),
            ),
            Expanded(
              child: TabBarView(
                controller: _tabController,
                children: [
                  _buildInfoTab(theme),
                  _buildAccountCardTab(t, theme),
                  if (widget.isWarrantyPluginActive) _buildWarrantyTab(t, theme),
                  _buildAttachmentsTab(theme),
                  if (widget.authStore.canReadSection('crm')) _buildActivitiesTab(t, theme),
                  if (widget.authStore.canReadSection('crm')) _buildDealsTab(t, theme),
                  if (widget.isTelephonyPluginActive) _buildCallsTab(t, theme),
                  _buildShareTab(t, theme),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(ThemeData theme) {
    final balance = _person?.balance ?? 0;
    final rawStatus = _person?.status;
    final l10n = AppLocalizations.of(context);
    final statusText = personBalanceStatusLabel(rawStatus, l10n);
    final balanceColor = _statusColor(rawStatus?.toString().isNotEmpty == true ? rawStatus : personBalanceStatusFromSignedAmount(balance));
    final balanceLabel = formatPersonNetBalanceDisplay(
      balance: balance,
      l10n: l10n,
      status: rawStatus,
      unit: _baseCurrencyUnit,
      decimalPlaces: 0,
    );

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest,
        border: Border(
          bottom: BorderSide(color: theme.dividerColor),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 24,
                backgroundColor: theme.colorScheme.primary.withValues(alpha: 0.1),
                child: Text(
                  (_person?.aliasName ?? '?').isNotEmpty ? (_person?.aliasName ?? '?')[0] : '?',
                  style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.primary),
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      _person?.displayName ?? AppLocalizations.of(context).personDlgUnnamed,
                      style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 4),
                    Wrap(
                      spacing: 12,
                      runSpacing: 4,
                      children: [
                        if (_person?.code != null)
                          _buildHeaderChip(AppLocalizations.of(context).rpCodeP0('${_person!.code}'), theme),
                        _buildHeaderChip(
                          balanceLabel,
                          theme,
                          icon: Icons.account_balance,
                          iconColor: balanceColor,
                        ),
                        if (_currentFiscalYearName != null)
                          _buildHeaderChip(_currentFiscalYearName!, theme),
                        if (_loadingDetails)
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              SizedBox(
                                width: 14,
                                height: 14,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              ),
                              SizedBox(width: 6),
                              Text(AppLocalizations.of(context).personDlgUpdating),
                            ],
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              IconButton(
                onPressed: () => Navigator.of(context).pop(),
                icon: const Icon(Icons.close),
              ),
            ],
          ),
          if (widget.authStore.isMultiCurrency)
            PersonBalancesByCurrencyCard(
              isMultiCurrency: true,
              payload: _balancesByCurrency,
              loading: _loadingBalancesByCurrency,
              error: _balancesByCurrencyError,
            ),
        ],
      ),
    );
  }

  Widget _buildInfoTab(ThemeData theme) {
    if (_detailsError != null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.error_outline, color: SemanticColorResolver.negative(context), size: 48),
            const SizedBox(height: 12),
            Text(_detailsError!),
            const SizedBox(height: 12),
            FilledButton(onPressed: _loadPersonDetails, child: Text(AppLocalizations.of(context).personDlgRetry)),
          ],
        ),
      );
    }

    final person = _person;
    if (person == null) {
      return Center(child: Text(AppLocalizations.of(context).personDlgNothingToDisplay));
    }

    final t = AppLocalizations.of(context)!;
    return SingleChildScrollView(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildFinancialSummaryCard(theme),
          const SizedBox(height: 24),
          _buildSectionHeader(AppLocalizations.of(context).docDetailsBasics),
          _buildInfoGrid([
            _InfoRow(AppLocalizations.of(context).personAliasName, person.aliasName),
            _InfoRow(t.personNamePrefix, (person.namePrefix != null && person.namePrefix!.trim().isNotEmpty) ? person.namePrefix! : '—'),
            _InfoRow(t.personLegalEntityType, person.legalEntityType == 'legal' ? t.personLegalEntityLegal : t.personLegalEntityNatural),
            _InfoRow(AppLocalizations.of(context).firstName, person.firstName),
            _InfoRow(AppLocalizations.of(context).lastName, person.lastName),
            _InfoRow(AppLocalizations.of(context).workflowFieldPersonTypesList, person.personTypes.map((e) => e.localizedName(t)).join('، ')),
            _InfoRow(t.personGroup, person.personGroupName ?? '—'),
            _InfoRow(AppLocalizations.of(context).crmEntLeftOrganizationName, person.companyName),
            _InfoRow(AppLocalizations.of(context).personPaymentId, person.paymentId),
          ]),
          const SizedBox(height: 24),
          _buildSectionHeader(AppLocalizations.of(context).businessContactInfo),
          if (widget.isTelephonyPluginActive) ...[
            _buildPersonCallButtons(person, t),
            const SizedBox(height: 12),
          ],
          _buildInfoGrid([
            _InfoRow(t.personMobile, person.mobile),
            _InfoRow(t.personMobile2, person.mobile2),
            _InfoRow(t.personMobile3, person.mobile3),
            _InfoRow(AppLocalizations.of(context).phone, person.phone),
            _InfoRow(AppLocalizations.of(context).email, person.email),
            _InfoRow(AppLocalizations.of(context).personWebsite, person.website),
            _InfoRow(AppLocalizations.of(context).postalCode, person.postalCode),
            _InfoRow(AppLocalizations.of(context).address, person.address),
          ]),
          if (person.socialContacts.isNotEmpty) ...[
            const SizedBox(height: 16),
            _buildSectionHeader(t.personSocialNetworks),
            ...person.socialContacts.map(
              (s) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(
                      width: 140,
                      child: Text(
                        personSocialPlatformLabel(AppLocalizations.of(context), s.platformKey, customLabel: s.customLabel),
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    Expanded(child: _personSocialValueWidget(context, s.value)),
                  ],
                ),
              ),
            ),
          ],
          const SizedBox(height: 24),
          _buildSectionHeader(AppLocalizations.of(context).perDetRegisteredDetails),
          _buildInfoGrid([
            _InfoRow(AppLocalizations.of(context).nationalId, person.nationalId),
            _InfoRow(AppLocalizations.of(context).economicId, person.economicId),
            _InfoRow(AppLocalizations.of(context).registrationNumber, person.registrationNumber),
            _InfoRow(AppLocalizations.of(context).country, person.country),
            _InfoRow(AppLocalizations.of(context).province, person.province),
            _InfoRow(AppLocalizations.of(context).city, person.city),
          ]),
        ],
      ),
    );
  }

  Widget _buildPersonCallButtons(Person person, AppLocalizations t) {
    final numbers = <(String, String)>[
      if ((person.mobile ?? '').trim().isNotEmpty) (t.personMobile, person.mobile!.trim()),
      if ((person.mobile2 ?? '').trim().isNotEmpty) (t.personMobile2, person.mobile2!.trim()),
      if ((person.mobile3 ?? '').trim().isNotEmpty) (t.personMobile3, person.mobile3!.trim()),
      if ((person.phone ?? '').trim().isNotEmpty) (AppLocalizations.of(context).phone, person.phone!.trim()),
    ];
    if (numbers.isEmpty) return const SizedBox.shrink();
    return Wrap(
      spacing: 12,
      runSpacing: 8,
      children: [
        for (final n in numbers)
          TelephonyPhoneLink(
            businessId: widget.businessId,
            number: n.$2,
            personId: person.id,
            enabled: true,
          ),
      ],
    );
  }

  Widget _buildCallsTab(AppLocalizations t, ThemeData theme) {
    if (_loadingCalls) return const Center(child: CircularProgressIndicator());
    if (_callsError != null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(_callsError!),
            const SizedBox(height: 12),
            FilledButton(onPressed: _loadPersonCalls, child: Text(AppLocalizations.of(context).personDlgRetry)),
          ],
        ),
      );
    }
    if (_personCalls.isEmpty) {
      return Center(child: Text(t.telephonyNoCalls));
    }
    return RefreshIndicator(
      onRefresh: _loadPersonCalls,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _personCalls.length,
        separatorBuilder: (_, __) => const Divider(height: 1),
        itemBuilder: (context, i) {
          final c = _personCalls[i];
          final title = telephonyPartyTitle(
            c,
            unknownLabel: t.telephonyUnknownNumber,
            ambiguousLabel: t.telephonyAmbiguousCaller,
          );
          final sub = [
            telephonyPartySubtitle(c),
            '${c['direction'] ?? ''} · ${c['status'] ?? ''}',
            if (c['started_at'] != null) '${c['started_at']}'.split('T').first,
          ].where((e) => e != null && e.toString().trim().isNotEmpty).join(' · ');
          return ListTile(
            leading: Icon(
              '${c['direction']}' == 'inbound' ? Icons.call_received_rounded : Icons.call_made_rounded,
            ),
            title: Text(title),
            subtitle: Text(sub),
          );
        },
      ),
    );
  }

  Widget _buildAccountCardTab(AppLocalizations t, ThemeData theme) {
    if (widget.person.id == null) {
      return Center(child: Text(AppLocalizations.of(context).personDlgThisPersonDoesNotHaveA));
    }

    final statusText = personBalanceStatusLabel(_person?.status, t);
    final balanceLabel = formatPersonNetBalanceDisplay(
      balance: _person?.balance ?? 0,
      l10n: t,
      status: _person?.status,
      unit: _baseCurrencyUnit,
    );
    final isMc = widget.authStore.isMultiCurrency;

    return Column(
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
          decoration: BoxDecoration(
            color: theme.colorScheme.surfaceContainerHighest,
            border: Border(
              bottom: BorderSide(color: theme.dividerColor),
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      AppLocalizations.of(context).personDlgFullCounterpartyLedgerSalesPurchaseLines,
                      style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
                    ),
                  ),
                  if (_currentFiscalYearName != null)
                    Chip(
                      label: Text(
                        _currentFiscalYearName!,
                        style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w600),
                      ),
                      side: BorderSide(color: theme.colorScheme.outlineVariant),
                      backgroundColor: theme.colorScheme.surface,
                    )
                  else
                    Text(
                      AppLocalizations.of(context).personDlgSelectedFiscalYear,
                      style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                    ),
                  if (_loadingFiscalYear) ...[
                    const SizedBox(width: 8),
                    const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    ),
                  ],
                  IconButton(
                    tooltip: AppLocalizations.of(context).personDlgRefreshAccountCard,
                    onPressed: () {
                      _loadPersonDetails();
                      _refreshKardexTable();
                    },
                    icon: const Icon(Icons.refresh),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              Wrap(
                spacing: 12,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(
                    AppLocalizations.of(context).personDlgBalanceThisYearP0('${balanceLabel}'),
                    style: theme.textTheme.bodyMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                      color: _statusColor(statusText),
                    ),
                  ),
                  Text(
                    AppLocalizations.of(context).personDlgTheRunningBalanceStartsAtThe,
                    style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                  ),
                ],
              ),
              if (isMc) ...[
                const SizedBox(height: 4),
                Text(
                  AppLocalizations.of(context).personDlgDebitCreditColumnsAndRunningBalance('${_baseCurrencyUnit}'),
                  style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                ),
              ],
            ],
          ),
        ),
        Expanded(
          child: DataTableWidget<Map<String, dynamic>>(
            key: _kardexTableKey,
            config: _buildKardexConfig(t),
            fromJson: (json) => json,
            calendarController: _calendarController,
          ),
        ),
      ],
    );
  }

  bool get _isJalaliCalendar =>
      _calendarController?.isJalali ??
      ApiClient.getCalendarController()?.isJalali ??
      true;

  String _formatKardexDocumentDate(Map<String, dynamic> item) {
    return HesabixDateUtils.formatApiDateForDisplay(
      item['document_date'] ?? item['document_date_formatted'],
      _isJalaliCalendar,
      rawValue: item['document_date_raw'],
      fallback: '',
    );
  }

  DataTableConfig<Map<String, dynamic>> _buildKardexConfig(AppLocalizations t) {
    Future<void> openDocument(Map<String, dynamic> item) async {
      final docId = (item['document_id'] as num?)?.toInt();
      if (docId == null) return;
      if (_calendarController == null) {
        await _ensureCalendarController();
        if (!mounted || _calendarController == null) return;
      }
      if (!mounted) return;
      showDialog(
        context: context,
        builder: (_) => DocumentDetailsDialog(
          documentId: docId,
          calendarController: _calendarController!,
        ),
      );
    }

    String formatQty(dynamic value) {
      if (value == null) return '';
      final n = tryParseAmount(value);
      if (n == null || n == 0) return '';
      return formatWithThousands(n, decimalPlaces: n == n.roundToDouble() ? 0 : 2);
    }

    String formatSide(Map<String, dynamic> item, String field) {
      final amount = tryParseAmount(item[field]);
      if (amount == null || amount == 0) return '';
      if (!widget.authStore.isMultiCurrency) {
        return formatWithThousands(amount, decimalPlaces: 0);
      }
      return formatReportLedgerAmount(
        amount: amount,
        amountsInBase: true,
        nativeAmount: item['${field}_native'],
        documentCurrencyUnit: _documentCurrencyUnit(item),
        baseUnit: _baseCurrencyUnit,
        baseDecimalPlaces: 0,
        nativeDecimalPlaces: _nativeDecimalPlaces(item),
      );
    }

    String formatUnitPrice(Map<String, dynamic> item) {
      final price = tryParseAmount(item['unit_price']);
      if (price == null || price == 0) return '';
      if (!widget.authStore.isMultiCurrency) {
        return formatWithThousands(price, decimalPlaces: price == price.roundToDouble() ? 0 : 2);
      }
      return formatAmountWithCurrencyUnit(
        price,
        unit: _documentCurrencyUnit(item) ?? '',
        decimalPlaces: _nativeDecimalPlaces(item),
      );
    }

    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/persons/businesses/${widget.businessId}/reports/people-transactions',
      title: t.reportsPeopleTransactionsTitle,
      showActiveFilters: false,
      showClearFiltersButton: false,
      showColumnSearch: false,
      showRowNumbers: true,
      showExportButtons: false,
      showBackButton: false,
      additionalParams: {
        'person_ids': [widget.person.id],
        'detail_level': 'comprehensive',
        if (_currentFiscalYearId != null) 'fiscal_year_id': _currentFiscalYearId,
      },
      columns: [
        DateColumn(
          'document_date',
          t.documentDate,
          filterType: ColumnFilterType.dateRange,
          formatter: (item) => _formatKardexDocumentDate(item as Map<String, dynamic>),
        ),
        TextColumn(
          'document_code',
          t.documentCode,
          formatter: (item) => (item as Map<String, dynamic>)['document_code']?.toString(),
        ),
        TextColumn(
          'document_type_name',
          t.documentType,
          formatter: (item) {
            final map = item as Map<String, dynamic>;
            return map['document_type_name']?.toString() ?? map['document_type']?.toString() ?? '-';
          },
        ),
        TextColumn(
          'product_name',
          AppLocalizations.of(context).productsAndServices,
          width: ColumnWidth.large,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            final name = m['product_name']?.toString();
            final code = m['product_code']?.toString();
            if (name == null || name.isEmpty) return '';
            if (code != null && code.isNotEmpty) return '$code — $name';
            return name;
          },
        ),
        NumberColumn(
          'quantity',
          t.quantity,
          formatter: (item) => formatQty((item as Map<String, dynamic>)['quantity']),
        ),
        NumberColumn(
          'unit_price',
          AppLocalizations.of(context).docDetailsUnitPrice,
          formatter: (item) => formatUnitPrice(item as Map<String, dynamic>),
        ),
        TextColumn(
          'description',
          t.description,
          width: ColumnWidth.large,
          formatter: (item) => (item as Map<String, dynamic>)['description']?.toString(),
        ),
        NumberColumn(
          'debit',
          t.debit,
          formatter: (item) => formatSide(item as Map<String, dynamic>, 'debit'),
        ),
        NumberColumn(
          'credit',
          t.credit,
          formatter: (item) => formatSide(item as Map<String, dynamic>, 'credit'),
        ),
        CustomColumn(
          'running_balance',
          t.runningAmount,
          builder: (item, _) {
            final map = item as Map<String, dynamic>;
            final amount = tryParseAmount(map['running_balance']) ?? 0;
            final status = personBalanceStatusFromSignedAmount(amount);
            final color = _statusColor(status);
            return Text(
              formatPersonRunningBalanceDisplay(
                runningBalance: amount,
                l10n: t,
                unit: widget.authStore.isMultiCurrency ? _baseCurrencyUnit : '',
              ),
              style: TextStyle(
                color: color,
                fontWeight: FontWeight.w600,
                fontFeatures: const [FontFeature.tabularFigures()],
              ),
            );
          },
        ),
        ActionColumn(
          'actions',
          t.actions,
          actions: [
            DataTableAction(
              icon: Icons.open_in_new,
              label: t.viewDocument,
              onTap: (item) => openDocument(item as Map<String, dynamic>),
            ),
          ],
        ),
      ],
      searchFields: const ['document_code', 'document_type_name', 'description', 'product_name'],
      defaultPageSize: 25,
    );
  }

  Widget _buildWarrantyTab(AppLocalizations t, ThemeData theme) {
    return FutureBuilder<List<WarrantyCode>>(
      future: _loadPersonWarranties(),
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.error_outline, size: 56, color: theme.colorScheme.error),
                const SizedBox(height: 12),
                Text(
                  AppLocalizations.of(context).personDlgErrorLoadingWarrantiesP0('${snapshot.error}'),
                  textAlign: TextAlign.center,
                  style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error),
                ),
              ],
            ),
          );
        }
        final warranties = snapshot.data ?? [];
        if (warranties.isEmpty) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.verified_user_outlined, size: 64, color: theme.colorScheme.onSurfaceVariant),
                const SizedBox(height: 16),
                Text(
                  AppLocalizations.of(context).personDlgNoWarrantyIsRecordedForThis,
                  style: theme.textTheme.bodyLarge?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          );
        }
        return SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                t.warrantyCodes ?? AppLocalizations.of(context).personDlgWarrantyCodes,
                style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 16),
              ...warranties.map((warranty) => _buildWarrantyCard(theme, warranty, t)),
            ],
          ),
        );
      },
    );
  }

  Future<List<WarrantyCode>> _loadPersonWarranties() async {
    if (!widget.isWarrantyPluginActive) {
      return [];
    }
    if (widget.person.id == null) {
      return [];
    }
    try {
      final response = await _warrantyService.listCodesByPerson(
        widget.businessId,
        widget.person.id!,
        limit: 100,
        skip: 0,
      );
      return response.items;
    } catch (e) {
      return [];
    }
  }

  Widget _buildWarrantyCard(ThemeData theme, WarrantyCode warranty, AppLocalizations t) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: ListTile(
        leading: Icon(
          Icons.verified_user,
          color: _getStatusColor(warranty.status, theme),
        ),
        title: Text(warranty.code),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(AppLocalizations.of(context).personDlgSerialP0('${warranty.warrantySerial}')),
            Text(AppLocalizations.of(context).personDlgStatusP0('${_getStatusLabel(warranty.status, t)}')),
            if (warranty.activatedAt != null)
              Text(AppLocalizations.of(context).personDlgActivatedP0('${HesabixDateUtils.formatDateTime(warranty.activatedAt!, _calendarController?.isJalali ?? true)}')),
          ],
        ),
        trailing: IconButton(
          icon: const Icon(Icons.open_in_new),
          onPressed: () {
            final calendarController = _calendarController ?? ApiClient.getCalendarController();
            if (calendarController == null) {
              CalendarController.load().then((c) {
                if (mounted) {
                  showDialog(
                    context: context,
                    builder: (context) => WarrantyCodeDetailsDialog(
                      warrantyCode: warranty,
                      calendarController: c,
                    ),
                  );
                }
              });
            } else {
              showDialog(
                context: context,
                builder: (context) => WarrantyCodeDetailsDialog(
                  warrantyCode: warranty,
                  calendarController: calendarController,
                ),
              );
            }
          },
        ),
      ),
    );
  }

  Color _getStatusColor(WarrantyStatus status, ThemeData theme) {
    switch (status) {
      case WarrantyStatus.activated:
        return SemanticColorResolver.positive(context);
      case WarrantyStatus.expired:
        return SemanticColorResolver.warning(context);
      case WarrantyStatus.revoked:
        return SemanticColorResolver.negative(context);
      default:
        return theme.colorScheme.primary;
    }
  }

  String _getStatusLabel(WarrantyStatus status, AppLocalizations t) {
    switch (status) {
      case WarrantyStatus.generated:
        return t.warrantyGenerated;
      case WarrantyStatus.activated:
        return t.warrantyActivated;
      case WarrantyStatus.expired:
        return t.warrantyExpired;
      case WarrantyStatus.used:
        return t.warrantyUsed;
      case WarrantyStatus.revoked:
        return t.warrantyRevoked;
    }
  }

  Widget _buildAttachmentsTab(ThemeData theme) {
    final personId = widget.person.id;
    if (personId == null) {
      return Center(child: Text(AppLocalizations.of(context).personDlgAValidPersonIdIsRequired));
    }

    final canAttach = widget.authStore.canWriteSection('people');

    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: AttachedFilesWidget(
              refreshKey: _attachedFilesKey,
              businessId: widget.businessId,
              moduleContext: 'persons',
              contextId: personId.toString(),
              title: AppLocalizations.of(context).personDlgAttachedFiles,
              allowDelete: canAttach,
            ),
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: canAttach && !_uploadingFile ? _attachFile : null,
            icon: _uploadingFile
                ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.attach_file),
            label: Text(_uploadingFile ? AppLocalizations.of(context).personDlgUploading : AppLocalizations.of(context).personDlgAddFile),
          ),
        ],
      ),
    );
  }

  Widget _buildActivitiesTab(AppLocalizations t, ThemeData theme) {
    final personId = widget.person.id;
    if (personId == null) {
      return Center(child: Text(AppLocalizations.of(context).personDlgAValidPersonIdIsRequired2));
    }
    final crmService = CrmService(apiClient: ApiClient());
    final canAdd = widget.authStore.hasBusinessPermission('crm', 'write');
    return KeyedSubtree(
      key: ValueKey('activities_$_activitiesRefreshKey'),
      child: FutureBuilder<Map<String, dynamic>>(
        future: crmService.listActivities(businessId: widget.businessId, personId: personId, limit: 100),
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.error_outline, size: 48, color: theme.colorScheme.error),
                const SizedBox(height: 12),
                Text(AppLocalizations.of(context).personDlgErrorLoadingP0('${snapshot.error}'), textAlign: TextAlign.center),
              ],
            ),
          );
        }
        final data = snapshot.data ?? <String, dynamic>{};
        final items = data['items'] is List ? (data['items'] as List).cast<Map<String, dynamic>>() : <Map<String, dynamic>>[];
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (canAdd)
              Padding(
                padding: const EdgeInsets.all(16),
                child: FilledButton.icon(
                  onPressed: () => _showAddActivityDialog(personId, crmService, () {
                    setState(() => _activitiesRefreshKey++);
                  }),
                  icon: const Icon(Icons.add),
                  label: Text(AppLocalizations.of(context).personDlgLogActivity),
                ),
              ),
            Expanded(
              child: items.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.history, size: 48, color: theme.colorScheme.outline),
                          const SizedBox(height: 12),
                          Text(AppLocalizations.of(context).personDlgNoActivityHasBeenRecordedYet, style: theme.textTheme.bodyMedium),
                        ],
                      ),
                    )
                  : ListView.builder(
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                      itemCount: items.length,
                      itemBuilder: (context, index) {
                        final a = items[index];
                        final type = a['activity_type']?.toString() ?? '';
                        final subject = a['subject']?.toString() ?? '';
                        final desc = a['description']?.toString() ?? '';
                        final date = a['activity_date_formatted'] ?? a['activity_date']?.toString() ?? '';
                        final typeLabel = _activityTypeLabel(type);
                        final activityId = a['id'] as int?;
                        return Card(
                          margin: const EdgeInsets.only(bottom: 8),
                          child: ListTile(
                            leading: CircleAvatar(
                              backgroundColor: theme.colorScheme.primaryContainer,
                              child: Icon(_activityTypeIcon(type), color: theme.colorScheme.onPrimaryContainer),
                            ),
                            title: Text(subject.isNotEmpty ? subject : typeLabel),
                            subtitle: Text(desc.isNotEmpty ? desc : typeLabel),
                            trailing: canAdd
                                ? Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Text(date, style: theme.textTheme.bodySmall),
                                      PopupMenuButton<String>(
                                        onSelected: (v) {
                                          if (v == 'edit') _showEditActivityDialog(personId, crmService, a, () => setState(() => _activitiesRefreshKey++));
                                          if (v == 'delete' && activityId != null) _deleteActivity(crmService, activityId, () => setState(() => _activitiesRefreshKey++));
                                        },
                                        itemBuilder: (_) => [
                                          PopupMenuItem(value: 'edit', child: Text(AppLocalizations.of(context).personDlgEdit)),
                                          PopupMenuItem(value: 'delete', child: Text(AppLocalizations.of(context).personDlgDelete)),
                                        ],
                                      ),
                                    ],
                                  )
                                : Text(date, style: theme.textTheme.bodySmall),
                            onTap: canAdd ? () => _showEditActivityDialog(personId, crmService, a, () => setState(() => _activitiesRefreshKey++)) : null,
                          ),
                        );
                      },
                    ),
            ),
          ],
        );
      },
      ),
    );
  }

  Widget _buildDealsTab(AppLocalizations t, ThemeData theme) {
    final personId = widget.person.id;
    if (personId == null) {
      return Center(child: Text(AppLocalizations.of(context).personDlgAValidPersonIdIsRequired3));
    }
    final crmService = CrmService(apiClient: ApiClient());
    return FutureBuilder<Map<String, dynamic>>(
      future: crmService.listDeals(
        businessId: widget.businessId,
        personId: personId,
        limit: 100,
      ),
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.error_outline, size: 48, color: theme.colorScheme.error),
                const SizedBox(height: 12),
                Text(AppLocalizations.of(context).personDlgErrorLoadingP0('${snapshot.error}'), textAlign: TextAlign.center),
              ],
            ),
          );
        }
        final data = snapshot.data ?? <String, dynamic>{};
        final items = data['items'] is List
            ? (data['items'] as List).cast<Map<String, dynamic>>()
            : <Map<String, dynamic>>[];
        if (items.isEmpty) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.trending_up_outlined, size: 48, color: theme.colorScheme.outline),
                const SizedBox(height: 12),
                Text(AppLocalizations.of(context).personDlgNoSalesOpportunityIsRecordedFor, style: theme.textTheme.bodyMedium),
              ],
            ),
          );
        }
        return ListView.builder(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          itemCount: items.length,
          itemBuilder: (context, index) {
            final d = items[index];
            final title = d['title']?.toString() ?? '';
            final stageName = d['stage_name']?.toString() ?? '';
            final amount = (d['amount'] is num) ? (d['amount'] as num).toDouble() : 0.0;
            final formatter = NumberFormat('#,##0');
            return Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                leading: CircleAvatar(
                  backgroundColor: theme.colorScheme.primaryContainer,
                  child: Icon(Icons.trending_up, color: theme.colorScheme.onPrimaryContainer),
                ),
                title: Text(title),
                subtitle: Text(AppLocalizations.of(context).personDlgP0P1Rial('${stageName}', '${formatter.format(amount)}')),
              ),
            );
          },
        );
      },
    );
  }

  IconData _activityTypeIcon(String type) {
    switch (type) {
      case 'call':
        return Icons.phone;
      case 'email':
        return Icons.email;
      case 'meeting':
        return Icons.event;
      case 'note':
        return Icons.note;
      default:
        return Icons.history;
    }
  }

  String _activityTypeLabel(String type) {
    switch (type) {
      case 'call':
        return AppLocalizations.of(context).authStepContact;
      case 'email':
        return AppLocalizations.of(context).email;
      case 'meeting':
        return AppLocalizations.of(context).crmActivityTypeMeeting;
      case 'note':
        return AppLocalizations.of(context).loanFacilityFieldNotes;
      default:
        return type.isNotEmpty ? type : AppLocalizations.of(context).rptLeftActivity;
    }
  }

  Future<void> _showAddActivityDialog(int personId, CrmService crmService, VoidCallback onSaved) async {
    await _ensureCalendarController();
    if (!mounted) return;
    List<Map<String, dynamic>> activityTypes = [];
    try {
      final result = await crmService.listProcessDefinitions(
        businessId: widget.businessId,
        processType: 'activity_type',
        isActive: true,
      );
      final list = result is List ? result : (result is Map && result['data'] is List ? result['data'] as List : <dynamic>[]);
      for (final p in list) {
        final proc = p as Map<String, dynamic>?;
        if (proc == null) continue;
        final stages = proc['stages'] as List<dynamic>? ?? [];
        for (final s in stages) {
          final stage = s as Map<String, dynamic>?;
          if (stage == null) continue;
          final code = stage['stage_code']?.toString() ?? '';
          final name = stage['name']?.toString() ?? code;
          if (code.isNotEmpty) {
            activityTypes.add({'code': code, 'name': name});
          }
        }
      }
    } catch (_) {}
    if (activityTypes.isEmpty) {
      activityTypes = [
        {'code': 'call', 'name': AppLocalizations.of(context).authStepContact},
        {'code': 'email', 'name': AppLocalizations.of(context).email},
        {'code': 'meeting', 'name': AppLocalizations.of(context).crmActivityTypeMeeting},
        {'code': 'note', 'name': AppLocalizations.of(context).loanFacilityFieldNotes},
      ];
    }
    final subjectController = TextEditingController();
    final descController = TextEditingController();
    var selectedType = 'call';
    if (activityTypes.isNotEmpty) {
      final firstCode = activityTypes.first['code'] as String?;
      if (firstCode != null && firstCode.isNotEmpty) selectedType = firstCode;
    }
    var selectedDate = DateTime.now();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setState) => AlertDialog(
          title: Text(AppLocalizations.of(context).personDlgLogActivity),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                DropdownButtonFormField<String>(
                  value: selectedType,
                  decoration: InputDecoration(labelText: AppLocalizations.of(context).personDlgActivityType),
                  items: activityTypes.map((t) => DropdownMenuItem<String>(
                        value: t['code'] as String?,
                        child: Text(t['name']?.toString() ?? t['code']?.toString() ?? ''),
                      )).toList(),
                  onChanged: (v) => setState(() => selectedType = v ?? selectedType),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: subjectController,
                  decoration: InputDecoration(labelText: AppLocalizations.of(context).personDlgSubject),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: descController,
                  decoration: InputDecoration(labelText: AppLocalizations.of(context).personDlgDescription),
                  maxLines: 3,
                ),
                const SizedBox(height: 12),
                ListTile(
                  title: Text(AppLocalizations.of(context).personDlgDateP0('${_activityDateDisplayLabel(selectedDate)}')),
                  trailing: TextButton(
                    onPressed: () async {
                      final picked = await _pickActivityDate(context, selectedDate);
                      if (picked != null) setState(() => selectedDate = picked);
                    },
                    child: Text(AppLocalizations.of(context).personDlgChange),
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(AppLocalizations.of(context).personDlgCancel)),
            FilledButton(
              onPressed: () async {
                try {
                  await crmService.createActivity(
                    businessId: widget.businessId,
                    personId: personId,
                    activityType: selectedType,
                    subject: subjectController.text.trim().isEmpty ? null : subjectController.text.trim(),
                    description: descController.text.trim().isEmpty ? null : descController.text.trim(),
                    activityDate: selectedDate,
                  );
                  if (!mounted) return;
                  Navigator.of(ctx).pop(true);
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).personDlgActivityRecorded);
                  onSaved();
                } catch (e) {
                  if (mounted) SnackBarHelper.show(context, message: AppLocalizations.of(context).personDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
                }
              },
              child: Text(AppLocalizations.of(context).personDlgSave),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _showEditActivityDialog(int personId, CrmService crmService, Map<String, dynamic> a, VoidCallback onSaved) async {
    await _ensureCalendarController();
    if (!mounted) return;
    final activityId = (a['id'] as num?)?.toInt();
    if (activityId == null) return;
    final subjectController = TextEditingController(text: a['subject']?.toString() ?? '');
    final descController = TextEditingController(text: a['description']?.toString() ?? '');
    var selectedType = a['activity_type']?.toString() ?? 'call';
    var selectedDate = a['activity_date'] != null ? DateTime.tryParse(a['activity_date'].toString()) ?? DateTime.now() : DateTime.now();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setState) => AlertDialog(
          title: Text(AppLocalizations.of(context).personDlgEditActivity),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                DropdownButtonFormField<String>(
                  value: selectedType,
                  decoration: InputDecoration(labelText: AppLocalizations.of(context).personDlgActivityType),
                  items: [
                    DropdownMenuItem(value: 'call', child: Text(AppLocalizations.of(context).personDlgCall)),
                    DropdownMenuItem(value: 'email', child: Text(AppLocalizations.of(context).personDlgEmail)),
                    DropdownMenuItem(value: 'meeting', child: Text(AppLocalizations.of(context).personDlgMeeting)),
                    DropdownMenuItem(value: 'note', child: Text(AppLocalizations.of(context).personDlgNote)),
                  ],
                  onChanged: (v) => setState(() => selectedType = v ?? selectedType),
                ),
                const SizedBox(height: 12),
                TextField(controller: subjectController, decoration: InputDecoration(labelText: AppLocalizations.of(context).personDlgSubject)),
                const SizedBox(height: 12),
                TextField(controller: descController, decoration: InputDecoration(labelText: AppLocalizations.of(context).personDlgDescription), maxLines: 3),
                const SizedBox(height: 12),
                ListTile(
                  title: Text(AppLocalizations.of(context).personDlgDateP0('${_activityDateDisplayLabel(selectedDate)}')),
                  trailing: TextButton(
                    onPressed: () async {
                      final picked = await _pickActivityDate(context, selectedDate);
                      if (picked != null) setState(() => selectedDate = picked);
                    },
                    child: Text(AppLocalizations.of(context).personDlgChange),
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(AppLocalizations.of(context).personDlgCancel)),
            FilledButton(
              onPressed: () async {
                try {
                  await crmService.updateActivity(
                    businessId: widget.businessId,
                    activityId: activityId,
                    activityType: selectedType,
                    subject: subjectController.text.trim().isEmpty ? null : subjectController.text.trim(),
                    description: descController.text.trim().isEmpty ? null : descController.text.trim(),
                    activityDate: selectedDate,
                  );
                  if (!mounted) return;
                  Navigator.of(ctx).pop(true);
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).personDlgActivityUpdated);
                  onSaved();
                } catch (e) {
                  if (mounted) SnackBarHelper.show(context, message: AppLocalizations.of(context).personDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
                }
              },
              child: Text(AppLocalizations.of(context).personDlgSave),
            ),
          ],
        ),
      ),
    );
    if (ok == true) onSaved();
  }

  Future<void> _deleteActivity(CrmService crmService, int activityId, VoidCallback onSaved) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).personDlgDeleteActivity),
        content: Text(AppLocalizations.of(context).personDlgDeleteThisActivity),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(AppLocalizations.of(context).personDlgNo)),
          FilledButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text(AppLocalizations.of(context).personDlgYesDelete)),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await crmService.deleteActivity(businessId: widget.businessId, activityId: activityId);
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).personDlgActivityDeleted);
      onSaved();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).personDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Widget _buildShareTab(AppLocalizations t, ThemeData theme) {
    if (_loadingShareLink) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_shareLinkError != null && _shareLink == null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.error_outline, size: 56, color: theme.colorScheme.error),
            const SizedBox(height: 12),
            Text(
              _shareLinkError!,
              textAlign: TextAlign.center,
              style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error),
            ),
            const SizedBox(height: 12),
            FilledButton.icon(
              onPressed: _loadShareLinkStatus,
              icon: const Icon(Icons.refresh),
              label: Text(t.personShareRetry),
            ),
          ],
        ),
      );
    }

    final canEditPeople = widget.authStore.canWriteSection('people');
    return SingleChildScrollView(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (_shareLink != null) _buildActiveShareLinkCard(t, theme, _shareLink!, canEditPeople),
          _buildShareLinkSettingsCard(t, theme, canEditPeople),
        ],
      ),
    );
  }

  Widget _buildActiveShareLinkCard(AppLocalizations t, ThemeData theme, PersonShareLink link, bool canEditPeople) {
    final formatter = NumberFormat('#,##0');
    final isJalali = _calendarController?.isJalali ?? true;
    final expiryText = link.expiresAt != null ? HesabixDateUtils.formatDateTime(link.expiresAt, isJalali) : t.personShareNoExpiry;
    final lastViewText = link.lastViewAt != null ? HesabixDateUtils.formatDateTime(link.lastViewAt, isJalali) : t.personShareNotSet;
    final viewCount = formatter.format(link.viewCount);

    Color statusColor;
    switch (link.status) {
      case 'active':
        statusColor = SemanticColorResolver.positive(context);
        break;
      case 'expired':
        statusColor = theme.colorScheme.error;
        break;
      default:
        statusColor = theme.colorScheme.secondary;
    }

    return Card(
      margin: const EdgeInsets.only(bottom: 20),
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(t.personShareLinkActive, style: theme.textTheme.titleMedium),
                      const SizedBox(height: 6),
                      SelectableText(
                        link.shortUrl,
                        style: theme.textTheme.bodyLarge?.copyWith(
                          color: theme.colorScheme.primary,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
                IconButton(
                  tooltip: t.copyLink,
                  onPressed: _copyShareLink,
                  icon: const Icon(Icons.copy),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                _shareLinkStatChip(theme, t.personShareStatus, link.status, statusColor),
                _shareLinkStatChip(theme, t.personShareExpiry, expiryText, theme.colorScheme.onSurface),
                _shareLinkStatChip(theme, t.personShareViews, viewCount, theme.colorScheme.primary),
                _shareLinkStatChip(theme, t.personShareLastView, lastViewText, theme.colorScheme.onSurface),
              ],
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _smsRecipientController,
              decoration: InputDecoration(
                labelText: t.personShareSendToNumberLabel,
                hintText: t.personShareSendToNumberHint,
                prefixIcon: const Icon(Icons.phone_outlined),
                border: const OutlineInputBorder(),
                isDense: true,
              ),
              keyboardType: TextInputType.phone,
              onChanged: (_) => setState(() {}),
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                FilledButton.icon(
                  onPressed: _copyAndShareLink,
                  icon: const Icon(Icons.share),
                  label: Text(t.personShareCopyAndSendLink),
                ),
                OutlinedButton.icon(
                  onPressed: (((_firstNonEmptyPersonMobile(_person)?.isNotEmpty == true) ||
                              _smsRecipientController.text.trim().isNotEmpty) &&
                          widget.authStore.hasBusinessPermission('notifications', 'send') &&
                          !_sendingLinkSms)
                      ? _sendShareLinkBySms
                      : null,
                  icon: _sendingLinkSms
                      ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.sms),
                  label: Text(_sendingLinkSms ? t.personShareSendingSms : t.personShareSendLinkBySms),
                ),
                OutlinedButton.icon(
                  onPressed: canEditPeople && !_revokingShareLink ? _revokeShareLink : null,
                  icon: _revokingShareLink
                      ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.link_off),
                  label: Text(_revokingShareLink ? t.personShareRevoking : t.personShareRevokeLink),
                ),
                TextButton.icon(
                  onPressed: _loadingShareLink ? null : _loadShareLinkStatus,
                  icon: const Icon(Icons.refresh),
                  label: Text(t.personShareRefreshStatus),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              t.personShareLinkHint,
              style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
            ),
          ],
        ),
      ),
    );
  }

  Widget _shareLinkStatChip(ThemeData theme, String label, String value, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.2)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(label, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
          Text(
            value,
            style: theme.textTheme.titleSmall?.copyWith(
              color: color,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildShareLinkSettingsCard(AppLocalizations t, ThemeData theme, bool canEditPeople) {
    final expiryOptions = <Map<String, dynamic>>[
      {'label': t.personShareExpiry7Days, 'value': 168},
      {'label': t.personShareExpiry14Days, 'value': 336},
      {'label': t.personShareExpiry30Days, 'value': 720},
      {'label': t.personShareExpiryNone, 'value': null},
    ];

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(t.personShareCreateNew, style: theme.textTheme.titleMedium),
            const SizedBox(height: 12),
            Text(
              t.personShareCreateWarning,
              style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
            ),
            const SizedBox(height: 20),
            DropdownButtonFormField<int?>(
              value: _selectedExpiryHours,
              decoration: InputDecoration(labelText: t.personShareExpiryLabel),
              items: expiryOptions
                  .map(
                    (opt) => DropdownMenuItem<int?>(
                      value: opt['value'] as int?,
                      child: Text(opt['label'] as String),
                    ),
                  )
                  .toList(),
              onChanged: (val) => setState(() => _selectedExpiryHours = val),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _maxViewsController,
              keyboardType: TextInputType.number,
              decoration: InputDecoration(
                labelText: t.personShareMaxViewsLabel,
                hintText: t.personShareMaxViewsHint,
              ),
            ),
            const SizedBox(height: 20),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(t.personShareDocumentsLimit, style: theme.textTheme.bodyMedium),
                Slider(
                  value: _documentsLimit.toDouble(),
                  min: 10,
                  max: 200,
                  divisions: 19,
                  label: AppLocalizations.of(context).personDlgP0Rows('${_documentsLimit}'),
                  onChanged: (value) => setState(() => _documentsLimit = value.round()),
                ),
              ],
            ),
            SwitchListTile.adaptive(
              value: _includeLedger,
              title: Text(t.personShareIncludeLedger),
              subtitle: Text(t.personShareIncludeLedgerSubtitle),
              onChanged: (value) => setState(() => _includeLedger = value),
            ),
            if (_includeLedger)
              SwitchListTile.adaptive(
                value: _includeInvoiceLines,
                title: Text(AppLocalizations.of(context).personDlgSalesPurchaseLineDetailsOnThe),
                subtitle: Text(AppLocalizations.of(context).personDlgShowProductQuantityAndPriceWith),
                onChanged: (value) => setState(() => _includeInvoiceLines = value),
              ),
            SwitchListTile.adaptive(
              value: _includeInvoices,
              title: Text(t.personShareIncludeInvoices),
              subtitle: Text(t.personShareIncludeInvoicesSubtitle),
              onChanged: (value) => setState(() => _includeInvoices = value),
            ),
            if (!_includeLedger && !_includeInvoices) ...[
              const SizedBox(height: 8),
              Text(
                t.personShareValidationAtLeastOne,
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.error),
              ),
            ],
            const SizedBox(height: 12),
            Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                FilledButton.icon(
                  onPressed: canEditPeople && !_creatingShareLink && (_includeLedger || _includeInvoices) ? _createShareLink : null,
                  icon: _creatingShareLink
                      ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.link),
                  label: Text(_creatingShareLink ? t.personShareCreating : _shareLink == null ? t.personShareCreateButton : t.personShareCreateButtonNew),
                ),
                TextButton.icon(
                  onPressed: _loadingShareLink ? null : _loadShareLinkStatus,
                  icon: const Icon(Icons.refresh),
                  label: Text(t.personShareRefresh),
                ),
              ],
            ),
            if (_shareLinkError != null) ...[
              const SizedBox(height: 12),
              Text(
                _shareLinkError!,
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.error),
              ),
            ],
            if (!canEditPeople) ...[
              const SizedBox(height: 12),
              Text(
                t.personSharePermissionHint,
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildSectionHeader(String title) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Text(
        title,
        style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 16),
      ),
    );
  }

  Widget _buildFinancialSummaryCard(ThemeData theme) {
    final statusText = personBalanceStatusLabel(_person?.status, AppLocalizations.of(context));
    final balance = _person?.balance;
    final unit = _baseCurrencyUnit;
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text(
                  AppLocalizations.of(context).personDlgFinancialStatusSummary,
                  style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
                ),
                SizedBox(width: 12),
                if (_currentFiscalYearName != null)
                  Chip(
                    label: Text(_currentFiscalYearName!),
                    side: BorderSide(color: theme.colorScheme.outlineVariant),
                    backgroundColor: theme.colorScheme.surfaceContainerLowest,
                  )
                else
                  Text(
                    AppLocalizations.of(context).personDlgSelectedFiscalYear,
                    style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                  ),
                const Spacer(),
                IconButton(
                  tooltip: AppLocalizations.of(context).personDlgRefreshFinancialSummary,
                  onPressed: _loadingDetails ? null : _loadPersonDetails,
                  icon: _loadingDetails
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : Icon(Icons.refresh),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text(
              AppLocalizations.of(context).personDlgAmountsAreInP0BaseCurrency('${unit}'),
              style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
            ),
            const SizedBox(height: 12),
            if (_detailsError != null)
              Row(
                children: [
                  Expanded(
                    child: Text(
                      _detailsError!,
                      style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error),
                    ),
                  ),
                  TextButton(onPressed: _loadPersonDetails, child: Text(AppLocalizations.of(context).personDlgRetry)),
                ],
              )
            else if (_loadingDetails && _person?.totalDebit == null && _person?.totalCredit == null)
              const LinearProgressIndicator()
            else
              Wrap(
                spacing: 12,
                runSpacing: 12,
                children: [
                  _buildSummaryStat(
                    theme,
                    label: AppLocalizations.of(context).personDlgTotalDebit,
                    display: _person?.totalDebit == null
                        ? '-'
                        : formatAmountWithCurrencyUnit(_person!.totalDebit, unit: unit, decimalPlaces: 0),
                    color: theme.colorScheme.error,
                    icon: Icons.south_west,
                  ),
                  _buildSummaryStat(
                    theme,
                    label: AppLocalizations.of(context).personDlgTotalCredit,
                    display: _person?.totalCredit == null
                        ? '-'
                        : formatAmountWithCurrencyUnit(_person!.totalCredit, unit: unit, decimalPlaces: 0),
                    color: SemanticColorResolver.positive(context),
                    icon: Icons.north_east,
                  ),
                  _buildSummaryStat(
                    theme,
                    label: AppLocalizations.of(context).personDlgBalance,
                    display: formatPersonNetBalanceDisplay(
                      balance: balance ?? 0,
                      l10n: AppLocalizations.of(context),
                      status: _person?.status,
                      unit: unit,
                    ),
                    color: _statusColor(_person?.status),
                    icon: Icons.account_balance_wallet,
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                    decoration: BoxDecoration(
                      color: _statusColor(statusText).withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: _statusColor(statusText).withValues(alpha: 0.4)),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(Icons.verified, size: 18, color: _statusColor(statusText)),
                        const SizedBox(width: 8),
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(AppLocalizations.of(context).personDlgStatus, style: theme.textTheme.bodySmall),
                            Text(
                              statusText.isEmpty ? AppLocalizations.of(context).personDlgUnknown : statusText,
                              style: theme.textTheme.titleSmall?.copyWith(
                                color: _statusColor(statusText),
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildSummaryStat(
    ThemeData theme, {
    required String label,
    required String display,
    required Color? color,
    required IconData icon,
  }) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: theme.colorScheme.outlineVariant),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: color ?? theme.colorScheme.primary),
          const SizedBox(width: 10),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: theme.textTheme.bodySmall),
              Text(
                display,
                style: theme.textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.bold,
                  color: color ?? theme.colorScheme.primary,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Color _statusColor(String? status) {
    switch (personBalanceStatusCode(status)) {
      case 'creditor':
        return SemanticColorResolver.positive(context);
      case 'debtor':
        return SemanticColorResolver.negative(context);
      case 'no_transaction':
        return Colors.blueGrey;
      case 'settled':
        return SemanticColorResolver.warning(context);
      default:
        return Colors.blueGrey;
    }
  }

  Uri? _socialValueToUri(String raw) {
    final s = raw.trim();
    if (s.isEmpty) return null;
    if (s.startsWith('http://') ||
        s.startsWith('https://') ||
        s.startsWith('tel:') ||
        s.startsWith('mailto:') ||
        s.startsWith('tg:') ||
        s.startsWith('intent:')) {
      try {
        return Uri.parse(s);
      } catch (_) {
        return null;
      }
    }
    return null;
  }

  Widget _personSocialValueWidget(BuildContext context, String? raw) {
    final t = (raw ?? '').trim();
    if (t.isEmpty) {
      return Text('—', style: Theme.of(context).textTheme.bodyMedium);
    }
    final uri = _socialValueToUri(t);
    if (uri != null) {
      return InkWell(
        onTap: () => launchUrl(uri, mode: LaunchMode.externalApplication),
        child: Text(
          t,
          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: Theme.of(context).colorScheme.primary,
                decoration: TextDecoration.underline,
              ),
        ),
      );
    }
    return SelectableText(t, style: Theme.of(context).textTheme.bodyMedium);
  }

  Widget _buildInfoGrid(List<_InfoRow> rows) {
    final visibleRows = rows.where((row) => row.value != null && row.value!.trim().isNotEmpty && row.value != '-').toList();
    if (visibleRows.isEmpty) {
      return const SizedBox.shrink();
    }
    return Wrap(
      spacing: 12,
      runSpacing: 12,
      children: visibleRows.map((row) => _InfoTile(row: row)).toList(),
    );
  }

  Widget _buildHeaderChip(String text, ThemeData theme, {IconData? icon, Color? iconColor}) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: theme.dividerColor),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 16, color: iconColor ?? theme.colorScheme.onSurfaceVariant),
            const SizedBox(width: 6),
          ],
          Text(
            text,
            style: theme.textTheme.bodySmall,
          ),
        ],
      ),
    );
  }

  Future<void> _attachFile() async {
    final personId = widget.person.id;
    if (personId == null) return;
    try {
      final result = await FilePicker.platform.pickFiles(
        type: FileType.any,
        withData: true,
      );
      if (result == null || result.files.isEmpty) return;
      final file = result.files.first;
      if (file.bytes == null) return;

      setState(() => _uploadingFile = true);
      try {
        await _storageService.uploadFile(
          businessId: widget.businessId,
          fileBytes: file.bytes!,
          filename: file.name,
          moduleContext: 'persons',
          contextId: personId.toString(),
        );
        if (!mounted) return;
        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).personDlgFileAttachedSuccessfully);
        _attachedFilesKey.refresh();
      } on DioException catch (e) {
        if (!mounted) return;
        await _handleUploadError(e);
      } catch (e) {
        if (!mounted) return;
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).personDlgErrorUploadingFileP0('${ErrorExtractor.forContext(e, context)}'),
        );
      } finally {
        if (mounted) {
          setState(() => _uploadingFile = false);
        }
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _uploadingFile = false);
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).personDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
    }
  }

  Future<void> _handleUploadError(DioException e) async {
    final response = e.response;
    if (response != null && response.data is Map) {
      final map = Map<String, dynamic>.from(response.data as Map);
      final error = map['error'];
      if (error is Map && error['code'] == 'STORAGE_LIMIT_EXCEEDED') {
        await _showStorageLimitDialog(Map<String, dynamic>.from(error));
        return;
      }
      final message = error is Map<String, dynamic> ? error['message']?.toString() : null;
      if (message != null) {
        if (!mounted) return;
        SnackBarHelper.showError(context, message: message);
        return;
      }
    }
    if (!mounted) return;
    SnackBarHelper.showError(context, message: AppLocalizations.of(context).personDlgErrorUploadingFile);
  }

  Future<void> _showStorageLimitDialog(Map<String, dynamic> error) async {
    final totalLimit = (error['total_limit_gb'] as num?)?.toDouble() ?? 0;
    final currentUsage = (error['current_usage_gb'] as num?)?.toDouble() ?? 0;
    final required = (error['required_gb'] as num?)?.toDouble() ?? 0;
    final available = (error['available_gb'] as num?)?.toDouble() ?? 0;
    final overUsage = (error['over_usage_gb'] as num?)?.toDouble() ?? 0;

    if (!mounted) return;
    await showDialog(
      context: context,
      builder: (ctx) {
        final theme = Theme.of(ctx);
        return AlertDialog(
          title: Row(
            children: [
              Icon(Icons.warning_amber_rounded, color: SemanticColorResolver.warning(context)),
              const SizedBox(width: 8),
              Text(AppLocalizations.of(context).personDlgStorageSpaceLimit),
            ],
          ),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(error['message']?.toString() ?? AppLocalizations.of(context).personDlgTheFileExceedsTheStorageSpace),
              const SizedBox(height: 16),
              _buildStorageInfoRow(AppLocalizations.of(context).personDlgTotalSpace, '$totalLimit GB', theme),
              _buildStorageInfoRow(AppLocalizations.of(context).perDetUsed, '$currentUsage GB', theme),
              _buildStorageInfoRow(AppLocalizations.of(context).perDetFreeSpace, '$available GB', theme),
              const Divider(),
              _buildStorageInfoRow(AppLocalizations.of(context).perDetRequiredSize, '$required GB', theme, highlight: true),
              _buildStorageInfoRow(AppLocalizations.of(context).perDetExtraSize, '$overUsage GB', theme, highlight: true, isError: true),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: Text(AppLocalizations.of(context).personDlgOk)),
            FilledButton.icon(
              onPressed: () {
                Navigator.pop(ctx);
                context.go('/business/${widget.businessId}/storage-files');
              },
              icon: const Icon(Icons.storage),
              label: Text(AppLocalizations.of(context).personDlgManageStorage),
            ),
          ],
        );
      },
    );
  }

  Widget _buildStorageInfoRow(String label, String value, ThemeData theme, {bool highlight = false, bool isError = false}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
          Text(
            value,
            style: theme.textTheme.bodyMedium?.copyWith(
              fontWeight: highlight ? FontWeight.w600 : FontWeight.normal,
              color: isError ? SemanticColorResolver.negative(context) : theme.colorScheme.onSurface,
            ),
          ),
        ],
      ),
    );
  }
}

class _InfoRow {
  final String label;
  final String? value;

  const _InfoRow(this.label, this.value);
}

class _InfoTile extends StatelessWidget {
  final _InfoRow row;

  const _InfoTile({required this.row});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final displayValue = (row.value == null || row.value!.trim().isEmpty) ? '-' : row.value!;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: theme.dividerColor),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Text(row.label, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
          const SizedBox(height: 6),
          Text(
            displayValue,
            style: theme.textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
          ),
        ],
      ),
    );
  }
}

