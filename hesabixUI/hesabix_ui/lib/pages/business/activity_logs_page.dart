import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_widget.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/widgets/business_subpage_back_leading.dart';
import 'package:hesabix_ui/services/list_filter_preferences_service.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class ActivityLogsPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;

  const ActivityLogsPage({
    super.key,
    required this.businessId,
    required this.calendarController,
  });

  @override
  State<ActivityLogsPage> createState() => _ActivityLogsPageState();
}

class _ActivityLogsPageState extends State<ActivityLogsPage> {
  // Filters
  DateTime? _startDate;
  DateTime? _endDate;
  String? _selectedCategory;
  String? _selectedEntityType;

  // Categories and entity types
  static const List<String> _categories = [
    'accounting',
    'warehouse',
    'product',
    'person',
    'business',
    'user',
    'settings',
    'invoice',
    'document',
    'workflow',
    'marketplace',
    'storage',
    'payment',
    'wallet',
    'warranty',
    'ai',
    'support',
    'other',
  ];

  static const List<String> _entityTypes = [
    'invoice',
    'document',
    'warehouse_document',
    'product',
    'person',
    'account',
    'business',
    'user',
    'fiscal_year',
  ];

  @override
  void initState() {
    super.initState();
    // تنظیم تاریخ پیش‌فرض: 30 روز گذشته
    _endDate = DateTime.now();
    _startDate = DateTime.now().subtract(const Duration(days: 30));
  }

  void _refreshData() {
    // با تغییر key در DataTableWidget، خودکار rebuild می‌شود و config جدید با additionalParams جدید استفاده می‌شود
    if (mounted) {
      setState(() {});
    }
  }

  Map<String, dynamic> _additionalParams() {
    return {
      if (_startDate != null) 'start_date': _startDate!.toIso8601String(),
      if (_endDate != null) 'end_date': _endDate!.toIso8601String(),
      if (_selectedCategory != null && _selectedCategory!.isNotEmpty) 'category': _selectedCategory,
      if (_selectedEntityType != null && _selectedEntityType!.isNotEmpty) 'entity_type': _selectedEntityType,
    };
  }

  String _formatDate(dynamic value) {
    if (value == null) return '';
    
    // استفاده از helper موجود
    return HesabixDateUtils.formatForDisplay(
      value is DateTime ? value : (value is String ? DateTime.tryParse(value) : null),
      widget.calendarController.isJalali,
    );
  }

  String _getCategoryLabel(String? category) {
    if (category == null) return '';
    final labels = {
      'accounting': appL10n().accounting,
      'warehouse': appL10n().advancedProductionColWarehouse,
      'product': appL10n().product,
      'person': appL10n().person,
      'business': appL10n().business,
      'user': appL10n().user,
      'settings': appL10n().settings,
      'invoice': appL10n().invoice,
      'document': appL10n().document,
      'workflow': appL10n().payrollWorkflowSettings,
      'marketplace': appL10n().aBusinessActivityLogsAdminMarketplace,
      'storage': appL10n().aBusinessActivityLogsAdminStorage,
      'payment': appL10n().installmentsTablePaid,
      'wallet': appL10n().wallet,
      'warranty': appL10n().warranty,
      'ai': appL10n().aiMenu,
      'support': appL10n().support,
      'other': appL10n().other,
    };
    return labels[category] ?? category;
  }

  String _getActionLabel(String? action) {
    if (action == null) return '';
    final labels = {
      'create': appL10n().create,
      'update': appL10n().reportTemplateEdit,
      'delete': appL10n().reportTemplateDelete,
      'post': appL10n().submit,
      'cancel': appL10n().aiVoiceAdminCancel,
      'approve': appL10n().reportTemplateSetDefaultTitle,
      'reject': appL10n().firewallActionDeny,
      'export': appL10n().export,
      'import': appL10n().movementIn,
      'login': appL10n().login,
      'logout': appL10n().logout,
      'logout_all': appL10n().aBusinessActivityLogsAdminSignOutEverywhere,
      'login_failed': appL10n().aBusinessActivityLogsAdminFailedSignIn,
      'password_change': appL10n().aBusinessActivityLogsAdminPasswordChange,
      'execute': appL10n().execute,
      'execute_failed': appL10n().aBusinessActivityLogsAdminRunFailed,
      'restart_service': appL10n().serviceLogsRestart,
    };
    return labels[action] ?? action;
  }

  Color _getCategoryColor(String? category) {
    if (category == null) return Colors.grey;
    final colors = {
      'accounting': SemanticColorResolver.info(context),
      'warehouse': SemanticColorResolver.warning(context),
      'product': SemanticColorResolver.positive(context),
      'person': Colors.purple,
      'business': Colors.indigo,
      'user': SemanticColorResolver.negative(context),
      'settings': Colors.teal,
      'invoice': Colors.amber,
      'document': Colors.cyan,
      'workflow': Colors.deepPurple,
      'marketplace': Colors.pink,
      'storage': Colors.brown,
      'payment': Colors.lightGreen,
      'wallet': Colors.lime,
      'warranty': Colors.deepOrange,
      'ai': Colors.blueGrey,
      'support': Colors.lightBlue,
      'other': Colors.grey,
    };
    return colors[category] ?? Colors.grey;
  }

  DataTableConfig<Map<String, dynamic>> _buildTableConfig(AppLocalizations t) {
    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/activity-logs/business/${widget.businessId}/table',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.activityLogsTable,
      reportModuleKey: 'activity_logs',
      reportSubtype: 'list',
      title: appL10n().reportsActivityLogsTitle,
      showRowNumbers: true,
      enableRowSelection: false,
      showColumnSearch: false,
      showActiveFilters: true,
      showClearFiltersButton: false,
      showExportButtons: false, // فعلاً export نداریم
      additionalParams: _additionalParams(),
      // استفاده از pagination با page و per_page
      defaultPageSize: 50,
      pageSizeOptions: const [25, 50, 100, 200],
      columns: [
        DateColumn(
          'created_at',
          appL10n().dateTimeLabel,
          width: ColumnWidth.medium,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return _formatDate(m['created_at']);
          },
        ),
        TextColumn(
          'user_name',
          appL10n().user,
          width: ColumnWidth.medium,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return m['user_name']?.toString() ?? appL10n().taxVatUnknown;
          },
        ),
        TextColumn(
          'category',
          appL10n().aBusinessActivityLogsAdminCategory,
          width: ColumnWidth.medium,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return _getCategoryLabel(m['category']?.toString());
          },
        ),
        TextColumn(
          'action',
          appL10n().aBusinessActivityLogsAdminAction,
          width: ColumnWidth.small,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return _getActionLabel(m['action']?.toString());
          },
        ),
        TextColumn(
          'description',
          appL10n().reportTemplateFieldDescription,
          width: ColumnWidth.large,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return m['description']?.toString() ?? '';
          },
        ),
        TextColumn(
          'entity_info',
          appL10n().actLogRelatedEntity,
          width: ColumnWidth.medium,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            final entityType = m['entity_type']?.toString();
            final entityId = m['entity_id'];
            if (entityType != null && entityId != null) {
              return '$entityType #$entityId';
            }
            return '-';
          },
        ),
      ],
      searchFields: const ['description', 'user_name'],
      dateRangeField: 'created_at',
      enableDateRangeFilter: true,
      expandBodyHeightToFitRows: true,
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final cs = Theme.of(context).colorScheme;
    
    return Scaffold(
      backgroundColor: cs.surface,
      appBar: AppBar(
        leading: businessSubpageBackLeading(context, widget.businessId),
        title: Text(appL10n().reportsActivityLogsTitle),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: t.refresh,
            onPressed: _refreshData,
          ),
        ],
      ),
      body: Column(
        children: [
          // Filters
          Card(
            margin: const EdgeInsets.all(16),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(Icons.filter_list, color: cs.primary),
                      const SizedBox(width: 8),
                      Text(
                        appL10n().filters,
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  Wrap(
                    spacing: 12,
                    runSpacing: 12,
                    children: [
                      SizedBox(
                        width: 160,
                        child: DateInputField(
                          labelText: appL10n().dateFrom,
                          value: _startDate,
                          calendarController: widget.calendarController,
                          onChanged: (date) {
                            setState(() {
                              _startDate = date;
                            });
                            _refreshData();
                          },
                        ),
                      ),
                      SizedBox(
                        width: 160,
                        child: DateInputField(
                          labelText: appL10n().dateTo,
                          value: _endDate,
                          calendarController: widget.calendarController,
                          onChanged: (date) {
                            setState(() {
                              _endDate = date;
                            });
                            _refreshData();
                          },
                        ),
                      ),
                      SizedBox(
                        width: 180,
                        child: DropdownButtonFormField<String>(
                          value: _selectedCategory,
                          decoration: InputDecoration(
                            labelText: appL10n().aBusinessActivityLogsAdminCategory,
                            border: OutlineInputBorder(),
                            contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                          ),
                          items: [
                            DropdownMenuItem<String>(
                              value: null,
                              child: Text(appL10n().expiryReportAllStatuses),
                            ),
                            ..._categories.map((cat) => DropdownMenuItem<String>(
                              value: cat,
                              child: Text(_getCategoryLabel(cat)),
                            )),
                          ],
                          onChanged: (value) {
                            setState(() {
                              _selectedCategory = value;
                            });
                            _refreshData();
                          },
                        ),
                      ),
                      SizedBox(
                        width: 180,
                        child: DropdownButtonFormField<String>(
                          value: _selectedEntityType,
                          decoration: InputDecoration(
                            labelText: appL10n().woocommerceControlColumnEntityType,
                            border: OutlineInputBorder(),
                            contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                          ),
                          items: [
                            DropdownMenuItem<String>(
                              value: null,
                              child: Text(appL10n().expiryReportAllStatuses),
                            ),
                            ..._entityTypes.map((type) => DropdownMenuItem<String>(
                              value: type,
                              child: Text(type),
                            )),
                          ],
                          onChanged: (value) {
                            setState(() {
                              _selectedEntityType = value;
                            });
                            _refreshData();
                          },
                        ),
                      ),
                      OutlinedButton.icon(
                        onPressed: () {
                          setState(() {
                            _startDate = DateTime.now().subtract(const Duration(days: 30));
                            _endDate = DateTime.now();
                            _selectedCategory = null;
                            _selectedEntityType = null;
                          });
                          _refreshData();
                        },
                        icon: const Icon(Icons.clear),
                        label: Text(appL10n().woocommerceClearOrderFilters),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          // Data Table
          Expanded(
            child: DataTableWidget<Map<String, dynamic>>(
              key: ValueKey(_additionalParams().toString()), // برای rebuild با تغییر فیلترها
              config: _buildTableConfig(t),
              fromJson: (json) => Map<String, dynamic>.from(json as Map),
            ),
          ),
        ],
      ),
    );
  }
}

