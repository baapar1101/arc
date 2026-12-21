import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../services/quick_sales_service.dart';
import '../../services/customer_service.dart';
import '../../services/payment_gateway_service.dart';
import '../../services/person_group_service.dart';
import '../../core/api_client.dart';
import '../../core/auth_store.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/invoice/customer_combobox_widget.dart';
import '../../widgets/invoice/warehouse_combobox_widget.dart';
import '../../widgets/project/project_selector_widget.dart';
import '../../widgets/invoice/cash_register_combobox_widget.dart';
import '../../widgets/invoice/price_list_combobox_widget.dart';
import '../../widgets/banking/currency_picker_widget.dart';
import '../../models/customer_model.dart';
import '../../models/person_group_model.dart';
import '../../widgets/business_subpage_back_leading.dart';
import '../../widgets/quick_sales/quick_sales_default_shortcuts_dialog.dart';
import '../../constants/invoice_print_paper.dart';
import '../../services/report_template_service.dart';
import '../../utils/responsive_helper.dart';

class QuickSalesSettingsPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const QuickSalesSettingsPage({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  State<QuickSalesSettingsPage> createState() => _QuickSalesSettingsPageState();
}

class _QuickSalesSettingsPageState extends State<QuickSalesSettingsPage> {
  final QuickSalesService _service = QuickSalesService();
  bool _loading = true;
  bool _saving = false;
  String? _error;
  Map<String, dynamic>? _settings;

  // Controllers
  final _anonymousCustomerNameController = TextEditingController();
  Customer? _selectedAnonymousCustomer;
  int? _selectedWarehouseId;
  int? _selectedProjectId;
  String? _selectedCashRegisterId;
  int? _selectedCurrencyId;
  int? _selectedPriceListId;
  int? _selectedQuickCustomerGroupId;
  List<PersonGroup> _quickCustomerGroups = const [];
  bool _loadingQuickCustomerGroups = false;
  bool _quickCustomerGroupsLoadFailed = false;
  String? _quickCustomerGroupsError;

  // Boolean settings
  bool _autoCreateAnonymousCustomer = true;
  bool _autoPrint = false;
  String? _printPaperSize = '80mm';
  int? _printTemplateId;
  List<Map<String, dynamic>> _detailPrintTemplates = const [];
  List<Map<String, dynamic>> _receiptPrintTemplates = const [];
  bool _loadingPrintTemplates = false;
  bool _enableWarehouseDocument = true;
  String _warehouseDocumentType = 'posted'; // 'draft' or 'posted'
  bool _autoPostWarehouse = true; // برای سازگاری با گذشته
  bool _showInventory = true;
  bool _enableStockShortageOverride = false;
  bool _autoCreatePaymentDocument = true;
  bool _showPurchasePrice = false;

  // پیش‌فرض اشتراک‌گذاری
  bool _defaultShareOnlinePayment = true;
  int? _defaultShareGatewayId;
  int _defaultShareExpiryHours = 168;
  bool _defaultShareChannelSms = true;
  bool _defaultShareChannelEmail = false;
  bool _defaultShareChannelNative = true;
  List<Map<String, dynamic>> _shareGateways = const [];
  bool _loadingShareGateways = false;

  final _gatewayService = PaymentGatewayService(ApiClient());
  final _personGroupService = PersonGroupService();

  bool get _canManageGeneralSettings =>
      widget.authStore.hasBusinessPermission('settings', 'business');
  bool get _canManageDefaultShortcuts => widget.authStore
      .hasBusinessPermission('quick_sales', 'manage_default_payment_shortcuts');

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _anonymousCustomerNameController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    if (!_canManageGeneralSettings) {
      setState(() => _loading = false);
      return;
    }
    try {
      final settings = await _service.getSettings(businessId: widget.businessId);
      final anonymousId = (settings['default_anonymous_customer_id'] as num?)?.toInt();
      final anonymousCustomer = anonymousId == null ? null
          : await CustomerService(ApiClient()).getCustomerById(
              businessId: widget.businessId, customerId: anonymousId);
      if (!mounted) return;
      setState(() {
        _settings = settings;
        _selectedAnonymousCustomer = anonymousCustomer ?? (anonymousId == null ? null
            : Customer(id: anonymousId, name: appL10n().qsSetCustomerP0('${anonymousId}')));
        _anonymousCustomerNameController.text = settings['anonymous_customer_name'] ?? appL10n().quickSalesParkedAnonymousCustomer;
        _autoCreateAnonymousCustomer = settings['auto_create_anonymous_customer'] ?? true;
        _selectedWarehouseId = settings['default_warehouse_id'];
        _selectedProjectId = (settings['default_project_id'] as num?)?.toInt();
        _selectedCashRegisterId = settings['default_cash_register_id']?.toString();
        _selectedCurrencyId = settings['default_currency_id'];
        _selectedPriceListId = settings['default_price_list_id'];
        _selectedQuickCustomerGroupId = (settings['quick_customer_group_id'] as num?)?.toInt();
        _autoPrint = settings['auto_print'] ?? false;
        _printPaperSize = (settings['print_paper_size'] ?? '80mm')?.toString();
        _printTemplateId = (settings['print_template_id'] as num?)?.toInt();
        _enableWarehouseDocument = settings['enable_warehouse_document'] ?? true;
        _warehouseDocumentType = settings['warehouse_document_type'] ?? 'posted';
        _autoPostWarehouse = settings['auto_post_warehouse'] ?? true;
        _showInventory = settings['show_inventory'] ?? true;
        _enableStockShortageOverride = settings['enable_stock_shortage_override'] ?? false;
        _autoCreatePaymentDocument = settings['auto_create_payment_document'] ?? true;
        _showPurchasePrice = settings['show_purchase_price'] ?? false;
        _defaultShareOnlinePayment = settings['default_share_online_payment'] ?? true;
        _defaultShareGatewayId = (settings['default_share_gateway_id'] as num?)?.toInt();
        _defaultShareExpiryHours = (settings['default_share_expiry_hours'] as num?)?.toInt() ?? 168;
        final channels = settings['default_share_channels'];
        if (channels is List) {
          final set = channels.map((e) => e.toString()).toSet();
          _defaultShareChannelSms = set.contains('sms');
          _defaultShareChannelEmail = set.contains('email');
          _defaultShareChannelNative = set.contains('native');
        }
      });

      await _loadQuickCustomerGroups();
      if (!mounted) return;
      await _loadShareGateways();
      if (!mounted) return;
      await _loadPrintTemplates();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
      });
    } finally {
      if (mounted) setState(() {
        _loading = false;
      });
    }
  }

  Future<void> _openDefaultShortcuts() async {
    await showGlassDialog<bool>(
      context: context,
      builder: (context) => QuickSalesDefaultShortcutsDialog(
        businessId: widget.businessId,
        service: _service,
      ),
    );
  }

  Future<void> _loadQuickCustomerGroups() async {
    setState(() {
      _loadingQuickCustomerGroups = true;
      _quickCustomerGroupsLoadFailed = false;
      _quickCustomerGroupsError = null;
    });
    try {
      final groups = await _personGroupService.listGroups(
        businessId: widget.businessId,
        activeOnly: true,
        rootOnly: true,
      );
      if (!mounted) return;
      final availableIds = groups.map((group) => group.id).toSet();
      setState(() {
        _quickCustomerGroups = groups;
        _loadingQuickCustomerGroups = false;
        _quickCustomerGroupsLoadFailed = false;
        if (_selectedQuickCustomerGroupId != null &&
            !availableIds.contains(_selectedQuickCustomerGroupId)) {
          _selectedQuickCustomerGroupId = null;
          _quickCustomerGroupsError = appL10n().qsSetTheSavedGroupIsInactiveOr;
        }
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _quickCustomerGroups = const [];
        _loadingQuickCustomerGroups = false;
        _quickCustomerGroupsLoadFailed = true;
        _quickCustomerGroupsError = appL10n().qsSetPersonGroupsCouldNotBeLoaded;
      });
    }
  }

  Future<void> _loadPrintTemplates() async {
    setState(() => _loadingPrintTemplates = true);
    try {
      final service = ReportTemplateService(ApiClient());
      final results = await Future.wait([
        service.listTemplates(
          businessId: widget.businessId,
          moduleKey: 'invoices',
          subtype: 'detail',
          status: 'published',
        ),
        service.listTemplates(
          businessId: widget.businessId,
          moduleKey: 'invoices',
          subtype: 'receipt',
          status: 'published',
        ),
      ]);
      if (!mounted) return;
      setState(() {
        _detailPrintTemplates = results[0];
        _receiptPrintTemplates = results[1];
        _loadingPrintTemplates = false;
        _syncPrintTemplateWithPaper();
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _detailPrintTemplates = const [];
        _receiptPrintTemplates = const [];
        _loadingPrintTemplates = false;
      });
    }
  }

  List<Map<String, dynamic>> get _printTemplatesForPaper =>
      isInvoiceReceiptPaper(_printPaperSize) ? _receiptPrintTemplates : _detailPrintTemplates;

  void _syncPrintTemplateWithPaper() {
    final ids = _printTemplatesForPaper.map((t) => (t['id'] as num?)?.toInt()).whereType<int>().toSet();
    if (_printTemplateId != null && !ids.contains(_printTemplateId)) {
      _printTemplateId = null;
    }
  }

  Future<void> _loadShareGateways() async {
    setState(() => _loadingShareGateways = true);
    try {
      final list = await _gatewayService.listBusinessGateways(widget.businessId);
      if (!mounted) return;
      final gatewayIds = list.map((g) => (g['id'] as num?)?.toInt()).whereType<int>().toSet();
      setState(() {
        _shareGateways = list;
        _loadingShareGateways = false;
        if (_defaultShareGatewayId != null && !gatewayIds.contains(_defaultShareGatewayId)) {
          _defaultShareGatewayId = null;
        }
        if (_defaultShareOnlinePayment &&
            _defaultShareGatewayId == null &&
            list.length == 1) {
          _defaultShareGatewayId = (list.first['id'] as num?)?.toInt();
        }
        if (list.isEmpty) _defaultShareOnlinePayment = false;
      });
    } catch (_) {
      if (mounted) {
        setState(() {
          _shareGateways = const [];
          _loadingShareGateways = false;
        });
      }
    }
  }

  List<String> _buildShareChannelsPayload() {
    final channels = <String>[];
    if (_defaultShareChannelSms) channels.add('sms');
    if (_defaultShareChannelEmail) channels.add('email');
    if (_defaultShareChannelNative) channels.add('native');
    return channels.isEmpty ? ['native'] : channels;
  }

  Future<void> _save() async {
    if (_settings == null) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final payload = <String, dynamic>{
        'anonymous_customer_name':
            _anonymousCustomerNameController.text.trim().isEmpty
            ? null
            : _anonymousCustomerNameController.text.trim(),
        'auto_create_anonymous_customer': _autoCreateAnonymousCustomer,
        'quick_customer_group_id': _selectedQuickCustomerGroupId,
        'default_anonymous_customer_id': _selectedAnonymousCustomer?.id,
        'default_warehouse_id': _selectedWarehouseId,
        'default_project_id': _selectedProjectId,
        'default_cash_register_id': int.tryParse(_selectedCashRegisterId ?? ''),
        'default_currency_id': _selectedCurrencyId,
        'default_price_list_id': _selectedPriceListId,
        'auto_print': _autoPrint,
        'print_paper_size': _printPaperSize,
        'print_template_id': _printTemplateId,
        'enable_warehouse_document': _enableWarehouseDocument,
        'warehouse_document_type': _warehouseDocumentType,
        'auto_post_warehouse': _autoPostWarehouse,
        'show_inventory': _showInventory,
        'enable_stock_shortage_override': _enableStockShortageOverride,
        'auto_create_payment_document': _autoCreatePaymentDocument,
        'show_purchase_price': _showPurchasePrice,
        'default_share_online_payment': _defaultShareOnlinePayment,
        'default_share_gateway_id': _defaultShareGatewayId,
        'default_share_channels': _buildShareChannelsPayload(),
        'default_share_expiry_hours': _defaultShareExpiryHours,
      };

      final saved = await _service.updateSettings(
        businessId: widget.businessId,
        payload: payload,
      );
      if (!mounted) return;
      setState(() {
        _settings = saved;
      });
      final t = appL10n();
      SnackBarHelper.show(context, message: t.savedSuccessfully);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) {
        setState(() {
          _saving = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final cs = Theme.of(context).colorScheme;
    final compact = ResponsiveHelper.isShellCompactWidth(context);

    return Scaffold(
      appBar: AppBar(
        title: Text(appL10n().aiToolGetQuickSalesSettings),
        leading: businessSubpageBackLeading(context, widget.businessId),
        backgroundColor: cs.surface,
        foregroundColor: cs.onSurface,
      ),
      bottomNavigationBar:
          compact && _canManageGeneralSettings && !_loading && _settings != null
          ? Material(
              elevation: 3,
              child: SafeArea(
                top: false,
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Row(
                    children: [
                      Expanded(
                        child: FilledButton.icon(
                          onPressed: _saving ? null : _save,
                          icon: _saving
                              ? const SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                )
                              : const Icon(Icons.save),
                          label: Text(t.save),
                        ),
                      ),
                      TextButton(
                        onPressed: _saving ? null : _load,
                        child: Text(t.reload),
                      ),
                    ],
                  ),
                ),
              ),
            )
          : null,
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : !_canManageGeneralSettings
              ? SingleChildScrollView(
                  padding: const EdgeInsets.all(16),
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 900),
                      child: _buildDefaultShortcutsSection(),
                    ),
                  ),
                )
              : SingleChildScrollView(
                  padding: const EdgeInsets.all(16),
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 900),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (_canManageDefaultShortcuts && !compact) ...[
                            _buildDefaultShortcutsSection(),
                            const SizedBox(height: 24),
                          ],
                          // بخش مشتری ناشناس
                          _buildSection(
                            title: appL10n().quickSalesParkedAnonymousCustomer,
                            icon: Icons.person_outline,
                            children: [
                              CustomerComboboxWidget(
                                selectedCustomer: _selectedAnonymousCustomer,
                                onCustomerChanged: (customer) {
                                  setState(() {
                                    _selectedAnonymousCustomer = customer;
                                  });
                                },
                                businessId: widget.businessId,
                                authStore: widget.authStore,
                                isRequired: false,
                                label: appL10n().qsSetDefaultCustomer,
                                hintText: appL10n().qsSetSelectTheCustomerForAnonymousSales,
                              ),
                              const SizedBox(height: 16),
                              TextFormField(
                                controller: _anonymousCustomerNameController,
                                decoration: InputDecoration(
                                  labelText: appL10n().qsSetAnonymousCustomerName,
                                  border: OutlineInputBorder(),
                                  helperText: appL10n().qsSetTheNameUsedForTheAnonymous,
                                ),
                              ),
                              const SizedBox(height: 8),
                              SwitchListTile(
                                title: Text(appL10n().qsSetCreateTheAnonymousCustomerAutomatically),
                                subtitle: Text(appL10n().qsSetIfTheAnonymousCustomerIsMissing),
                                value: _autoCreateAnonymousCustomer,
                                onChanged: (v) {
                                  setState(() {
                                    _autoCreateAnonymousCustomer = v;
                                  });
                                },
                              ),
                            ],
                          ),
                          const SizedBox(height: 24),

                          _buildSection(
                            title: appL10n().qsSetQuickCustomerSave,
                            icon: Icons.person_add_alt_1_outlined,
                            children: [
                              if (_loadingQuickCustomerGroups)
                                const LinearProgressIndicator()
                              else if (_quickCustomerGroupsLoadFailed)
                                OutlinedButton.icon(
                                  onPressed: _loadQuickCustomerGroups,
                                  icon: const Icon(Icons.refresh),
                                  label: Text(appL10n().qsSetRetryLoadingGroups),
                                )
                              else
                                DropdownButtonFormField<int?>(
                                  initialValue: _selectedQuickCustomerGroupId,
                                  decoration: InputDecoration(
                                    labelText: appL10n().qsSetQuickSavedCustomersGroup,
                                    helperText: appL10n().qsSetOnlyNewCustomersSavedFromThe,
                                    border: OutlineInputBorder(),
                                  ),
                                  items: [
                                    DropdownMenuItem<int?>(
                                      value: null,
                                      child: Text(appL10n().personGroupNone),
                                    ),
                                    ..._quickCustomerGroups.map(
                                      (group) => DropdownMenuItem<int?>(
                                        value: group.id,
                                        child: Text(group.name, overflow: TextOverflow.ellipsis),
                                      ),
                                    ),
                                  ],
                                  onChanged: (value) {
                                    setState(() {
                                      _selectedQuickCustomerGroupId = value;
                                      _quickCustomerGroupsError = null;
                                    });
                                  },
                                ),
                              if (_quickCustomerGroupsError != null) ...[
                                const SizedBox(height: 8),
                                Text(
                                  _quickCustomerGroupsError!,
                                  style: Theme.of(context).textTheme.bodySmall?.copyWith(color: cs.error),
                                ),
                              ],
                              const SizedBox(height: 8),
                              Text(
                                appL10n().qsSetExistingCustomersAndTheAnonymousCustomer,
                                style: Theme.of(context).textTheme.bodySmall?.copyWith(color: cs.onSurfaceVariant),
                              ),
                            ],
                          ),
                          const SizedBox(height: 24),
                          
                          // بخش انبار و صندوق
                          _buildSection(
                            title: appL10n().qsSetWarehouseAndCashBox,
                            icon: Icons.inventory_2_outlined,
                            children: [
                              WarehouseComboboxWidget(
                                businessId: widget.businessId,
                                selectedWarehouseId: _selectedWarehouseId,
                                onChanged: (id) {
                                  setState(() {
                                    _selectedWarehouseId = id;
                                  });
                                },
                                label: appL10n().prInvDefaultWarehouse,
                                hintText: appL10n().qsSetSelectTheWarehouseForQuickSales,
                                selectDefaultWhenUnset: true,
                              ),
                              const SizedBox(height: 16),
                              ProjectSelectorWidget(
                                businessId: widget.businessId,
                                apiClient: ApiClient(),
                                selectedProjectId: _selectedProjectId,
                                onChanged: (id) {
                                  setState(() {
                                    _selectedProjectId = id;
                                  });
                                },
                                allowNull: true,
                                labelText: appL10n().documentProject,
                                authStore: widget.authStore,
                              ),
                              const SizedBox(height: 8),
                              Text(
                                appL10n().qsSetSelectTheProjectForQuickSales,
                                style: Theme.of(context).textTheme.bodySmall?.copyWith(color: cs.onSurfaceVariant),
                              ),
                              const SizedBox(height: 16),
                              CashRegisterComboboxWidget(
                                businessId: widget.businessId,
                                selectedRegisterId: _selectedCashRegisterId,
                                onChanged: (option) {
                                  setState(() {
                                    _selectedCashRegisterId = option?.id;
                                  });
                                },
                                label: appL10n().qsSetDefaultCashBox,
                                hintText: appL10n().qsSetSelectTheCashBoxForCash,
                              ),
                              const SizedBox(height: 16),
                              CurrencyPickerWidget(
                                businessId: widget.businessId,
                                selectedCurrencyId: _selectedCurrencyId,
                                onChanged: (currencyId) {
                                  setState(() {
                                    _selectedCurrencyId = currencyId;
                                  });
                                },
                                label: appL10n().defaultCurrency,
                                hintText: appL10n().qsSetSelectTheCurrencyForQuickSales,
                              ),
                              const SizedBox(height: 16),
                              PriceListComboboxWidget(
                                businessId: widget.businessId,
                                selectedPriceListId: _selectedPriceListId,
                                onChanged: (priceList) {
                                  setState(() {
                                    _selectedPriceListId = priceList?['id'] as int?;
                                  });
                                },
                                label: appL10n().qsSetDefaultPriceList,
                                hintText: appL10n().qsSetSelectThePriceListForQuick,
                              ),
                            ],
                          ),
                          const SizedBox(height: 24),
                          
                          // بخش تنظیمات چاپ
                          _buildSection(
                            title: appL10n().barcodeLabelPrintSettings,
                            icon: Icons.print_outlined,
                            children: [
                              SwitchListTile(
                                title: Text(appL10n().qsSetPrintAutomaticallyAfterSave),
                                subtitle: Text(appL10n().qsSetPrintTheInvoiceAutomatically),
                                value: _autoPrint,
                                onChanged: (v) {
                                  setState(() {
                                    _autoPrint = v;
                                  });
                                },
                              ),
                              const SizedBox(height: 8),
                              DropdownButtonFormField<String>(
                                value: kInvoicePrintPaperOptions.any((o) => o.value == _printPaperSize)
                                    ? _printPaperSize
                                    : '80mm',
                                decoration: InputDecoration(
                                  labelText: appL10n().labelPdfPaperSize,
                                  border: OutlineInputBorder(),
                                  helperText: appL10n().qsSetForAReceiptPrinterChoose6,
                                ),
                                items: [
                                  ...kInvoicePrintPaperOptions.map(
                                    (o) => DropdownMenuItem(value: o.value, child: Text(o.localizedLabel(appL10n()))),
                                  ),
                                ],
                                onChanged: (v) {
                                  setState(() {
                                    _printPaperSize = v ?? '80mm';
                                    _syncPrintTemplateWithPaper();
                                  });
                                },
                              ),
                              const SizedBox(height: 12),
                              if (_loadingPrintTemplates)
                                const Center(child: CircularProgressIndicator())
                              else
                                DropdownButtonFormField<int?>(
                                  value: _printTemplateId,
                                  isExpanded: true,
                                  decoration: InputDecoration(
                                    labelText: appL10n().printTemplate,
                                    border: OutlineInputBorder(),
                                  ),
                                  items: [
                                    DropdownMenuItem<int?>(
                                      value: null,
                                      child: Text(appL10n().noCustomTemplate),
                                    ),
                                    ..._printTemplatesForPaper.map((tpl) {
                                      final id = (tpl['id'] as num?)?.toInt();
                                      return DropdownMenuItem<int?>(
                                        value: id,
                                        child: Text((tpl['name'] ?? 'Template').toString()),
                                      );
                                    }),
                                  ],
                                  onChanged: (v) => setState(() => _printTemplateId = v),
                                ),
                            ],
                          ),
                          const SizedBox(height: 24),
                          
                          // بخش تنظیمات موجودی
                          _buildSection(
                            title: appL10n().qsSetStockSettings,
                            icon: Icons.warehouse_outlined,
                            children: [
                              SwitchListTile(
                                title: Text(appL10n().qsSetIssueWarehouseTransfer),
                                subtitle: Text(appL10n().qsSetIssueAWarehouseTransferWhenSelling),
                                value: _enableWarehouseDocument,
                                onChanged: (v) {
                                  setState(() {
                                    _enableWarehouseDocument = v;
                                  });
                                },
                              ),
                              if (_enableWarehouseDocument) ...[
                                const SizedBox(height: 8),
                                Padding(
                                  padding: const EdgeInsets.symmetric(horizontal: 16),
                                  child: Container(
                                    decoration: BoxDecoration(
                                      color: cs.surfaceContainerHighest.withOpacity(0.3),
                                      borderRadius: BorderRadius.circular(12),
                                      border: Border.all(
                                        color: cs.outline.withOpacity(0.2),
                                        width: 1,
                                      ),
                                    ),
                                    padding: const EdgeInsets.all(12),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          appL10n().qsSetWarehouseTransferDocumentType,
                                          style: TextStyle(
                                            fontSize: 14,
                                            fontWeight: FontWeight.w500,
                                            color: cs.onSurface,
                                          ),
                                        ),
                                        const SizedBox(height: 8),
                                        RadioListTile<String>(
                                          title: Text(appL10n().reportTemplateStatusDraft),
                                          subtitle: Text(appL10n().qsSetTheTransferIsCreatedButDoes),
                                          value: 'draft',
                                          groupValue: _warehouseDocumentType,
                                          onChanged: (value) {
                                            setState(() {
                                              _warehouseDocumentType = value!;
                                            });
                                          },
                                          dense: true,
                                          contentPadding: EdgeInsets.zero,
                                        ),
                                        RadioListTile<String>(
                                          title: Text(appL10n().finalized),
                                          subtitle: Text(appL10n().qsSetTheTransferIsCreatedAndPosted),
                                          value: 'posted',
                                          groupValue: _warehouseDocumentType,
                                          onChanged: (value) {
                                            setState(() {
                                              _warehouseDocumentType = value!;
                                            });
                                          },
                                          dense: true,
                                          contentPadding: EdgeInsets.zero,
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                              ],
                              const SizedBox(height: 8),
                              SwitchListTile(
                                title: Text(appL10n().qsSetShowStock),
                                subtitle: Text(appL10n().qsSetShowItemStockOnTheQuick),
                                value: _showInventory,
                                onChanged: (v) {
                                  setState(() {
                                    _showInventory = v;
                                  });
                                },
                              ),
                              const SizedBox(height: 8),
                              SwitchListTile(
                                title: Text(appL10n().qsSetNegativeStockWorkflowInQuickSales),
                                subtitle: Text(appL10n().qsSetOnShortageAuthorizedUsersCanAdjust),
                                value: _enableStockShortageOverride,
                                onChanged: _enableWarehouseDocument && _warehouseDocumentType == 'posted'
                                    ? (v) => setState(() => _enableStockShortageOverride = v)
                                    : null,
                              ),
                            ],
                          ),
                          const SizedBox(height: 24),
                          
                          // بخش تنظیمات حسابداری
                          _buildSection(
                            title: appL10n().qsSetAccountingSettings,
                            icon: Icons.account_balance_outlined,
                            children: [
                              SwitchListTile(
                                title: Text(appL10n().qsSetCreateThePaymentDocumentAutomatically),
                                subtitle: Text(appL10n().qsSetCreateASeparateReceiptDocumentAutomatically),
                                value: _autoCreatePaymentDocument,
                                onChanged: (v) {
                                  setState(() {
                                    _autoCreatePaymentDocument = v;
                                  });
                                },
                              ),
                              if (!_autoCreatePaymentDocument) ...[
                                const SizedBox(height: 8),
                                _buildShareDefaultsSection(t, cs),
                              ],
                            ],
                          ),
                          const SizedBox(height: 24),
                          
                          // بخش تنظیمات نمایش
                          _buildSection(
                            title: appL10n().qsSetDisplaySettings,
                            icon: Icons.visibility_outlined,
                            children: [
                              SwitchListTile(
                                title: Text(appL10n().qsSetShowPurchasePrice),
                                subtitle: Text(appL10n().qsSetShowItemPurchasePrices),
                                value: _showPurchasePrice,
                                onChanged: (v) {
                                  setState(() {
                                    _showPurchasePrice = v;
                                  });
                                },
                              ),
                            ],
                          ),
                          const SizedBox(height: 24),
                          
                          // دکمه‌های ذخیره
                          if (_canManageDefaultShortcuts && compact) ...[
                            _buildDefaultShortcutsSection(),
                            const SizedBox(height: 24),
                          ],
                          if (!compact) Align(
                            alignment: AlignmentDirectional.centerEnd,
                            child: Wrap(
                              spacing: 8,
                              runSpacing: 8,
                              children: [
                                ElevatedButton.icon(
                                  onPressed: _saving ? null : _save,
                                  icon: _saving 
                                      ? const SizedBox(
                                          width: 16,
                                          height: 16,
                                          child: CircularProgressIndicator(strokeWidth: 2),
                                        )
                                      : const Icon(Icons.save),
                                  label: Text(t.save),
                                ),
                                TextButton.icon(
                                  onPressed: _loading ? null : _load,
                                  icon: const Icon(Icons.refresh),
                                  label: Text(t.reload),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
    );
  }

  Widget _buildDefaultShortcutsSection() {
    return _buildSection(
      title: appL10n().qsSetDefaultPaymentShortcuts,
      icon: Icons.keyboard_outlined,
      children: [
        Text(
          appL10n().qsSetSetSharedPaymentButtonShortcutsFor,
        ),
        const SizedBox(height: 12),
        Align(
          alignment: AlignmentDirectional.centerStart,
          child: FilledButton.tonalIcon(
            onPressed: _canManageDefaultShortcuts
                ? _openDefaultShortcuts
                : null,
            icon: const Icon(Icons.tune_outlined),
            label: Text(appL10n().qsSetManageDefaultShortcuts),
          ),
        ),
      ],
    );
  }

  Widget _buildShareDefaultsSection(AppLocalizations t, ColorScheme cs) {
    final gatewayIds = _shareGateways
        .map((g) => (g['id'] as num?)?.toInt())
        .whereType<int>()
        .toSet();
    final dropdownValue =
        _defaultShareGatewayId != null && gatewayIds.contains(_defaultShareGatewayId)
            ? _defaultShareGatewayId
            : null;

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: cs.surface.withValues(alpha: 0.5),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: cs.outline.withValues(alpha: 0.2)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            t.quickSalesSettingsShareDefaultsTitle,
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 4),
          Text(
            t.quickSalesSettingsShareDefaultsHint,
            style: Theme.of(context).textTheme.bodySmall?.copyWith(color: cs.onSurfaceVariant),
          ),
          const SizedBox(height: 12),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(t.quickSalesShareOnlinePayment),
            subtitle: Text(t.quickSalesShareOnlinePaymentHint),
            value: _defaultShareOnlinePayment,
            onChanged: _loadingShareGateways
                ? null
                : (v) => setState(() {
                      _defaultShareOnlinePayment = v;
                      if (!v) _defaultShareGatewayId = null;
                    }),
          ),
          if (_loadingShareGateways)
            const LinearProgressIndicator()
          else if (_defaultShareOnlinePayment && _shareGateways.isEmpty)
            Text(
              t.quickSalesShareNoGateway,
              style: Theme.of(context).textTheme.bodySmall?.copyWith(color: cs.error),
            )
          else if (_defaultShareOnlinePayment) ...[
            DropdownButtonFormField<int?>(
              value: dropdownValue,
              decoration: InputDecoration(
                labelText: t.quickSalesShareGatewayLabel,
                border: const OutlineInputBorder(),
                isDense: true,
              ),
              items: [
                for (final g in _shareGateways)
                  DropdownMenuItem<int?>(
                    value: (g['id'] as num?)?.toInt(),
                    child: Text(
                      '${g['display_name'] ?? g['id']}${g['provider'] != null ? ' (${g['provider']})' : ''}',
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: !_defaultShareOnlinePayment || _loadingShareGateways
                  ? null
                  : (v) => setState(() => _defaultShareGatewayId = v),
            ),
          ],
          const SizedBox(height: 8),
          DropdownButtonFormField<int>(
            value: _defaultShareExpiryHours,
            decoration: InputDecoration(
              labelText: t.quickSalesSettingsShareExpiryLabel,
              border: const OutlineInputBorder(),
              isDense: true,
            ),
            items: [
              DropdownMenuItem(value: 168, child: Text(t.quickSalesSettingsShareExpiry7Days)),
              DropdownMenuItem(value: 336, child: Text(t.quickSalesSettingsShareExpiry14Days)),
              DropdownMenuItem(value: 720, child: Text(t.quickSalesSettingsShareExpiry30Days)),
            ],
            onChanged: (v) {
              if (v != null) setState(() => _defaultShareExpiryHours = v);
            },
          ),
          const SizedBox(height: 8),
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(t.quickSalesShareChannelSms),
            value: _defaultShareChannelSms,
            onChanged: (v) => setState(() => _defaultShareChannelSms = v ?? false),
          ),
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(t.quickSalesShareChannelEmail),
            value: _defaultShareChannelEmail,
            onChanged: (v) => setState(() => _defaultShareChannelEmail = v ?? false),
          ),
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(t.quickSalesShareChannelNative),
            value: _defaultShareChannelNative,
            onChanged: (v) => setState(() => _defaultShareChannelNative = v ?? false),
          ),
        ],
      ),
    );
  }

  Widget _buildSection({
    required String title,
    required IconData icon,
    required List<Widget> children,
  }) {
    final cs = Theme.of(context).colorScheme;
    if (ResponsiveHelper.isShellCompactWidth(context)) {
      return Card(
        margin: EdgeInsets.zero,
        child: ExpansionTile(
          key: PageStorageKey('quick-sales-settings-$title'),
          leading: Icon(icon),
          title: Text(title),
          childrenPadding: const EdgeInsets.all(12),
          expandedCrossAxisAlignment: CrossAxisAlignment.stretch,
          children: children,
        ),
      );
    }

    return Card(
      margin: EdgeInsets.zero,
      elevation: 1,
      color: cs.surfaceContainerHighest,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, color: cs.primary, size: 24),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    title,
                    style: TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w600,
                      color: cs.onSurface,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Divider(
              height: 1,
              thickness: 1,
              color: cs.outline.withOpacity(0.15),
            ),
            const SizedBox(height: 16),
            ...children,
          ],
        ),
      ),
    );
  }
}
