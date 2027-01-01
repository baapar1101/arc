import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/config/brand_config.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/business_route_paths.dart';
import 'package:hesabix_ui/services/ai_service.dart';
import 'package:hesabix_ui/models/ai_models.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_widget.dart';
import 'package:intl/intl.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class AIUsagePage extends StatefulWidget {
  final int? businessId;
  final AuthStore authStore;

  const AIUsagePage({
    super.key,
    this.businessId,
    required this.authStore,
  });

  @override
  State<AIUsagePage> createState() => _AIUsagePageState();
}

class _AIUsagePageState extends State<AIUsagePage> {
  late final AIService _aiService;
  final GlobalKey _logsTableKey = GlobalKey();
  final GlobalKey _dailyTableKey = GlobalKey();
  late final NumberFormat _numberFormatter;
  late final DateFormat _logDateFormat;
  late final DateFormat _dailyDateFormat;
  bool _loading = true;
  String? _error;
  AIUsageStats? _stats;
  Map<String, dynamic>? _feedbackAnalytics;
  Map<String, dynamic>? _credits;
  int _selectedTab = 0;
  Timer? _refreshTimer;

  bool get _onFreePlan => _credits?['source']?.toString() == 'free';

  @override
  void initState() {
    super.initState();
    final api = ApiClient();
    _aiService = AIService(api);
    _numberFormatter = NumberFormat.decimalPattern('fa');
    _logDateFormat = DateFormat('yyyy/MM/dd HH:mm', 'fa');
    _dailyDateFormat = DateFormat('yyyy/MM/dd', 'fa');
    _load();
    _refreshTimer = Timer.periodic(const Duration(seconds: 20), (_) => _load(silent: true));
  }

  @override
  void dispose() {
    _refreshTimer?.cancel();
    super.dispose();
  }

  Future<void> _load({bool silent = false}) async {
    debugPrint('[AIUsagePage] شروع بارگذاری داده‌ها...');
    debugPrint('[AIUsagePage] businessId: ${widget.businessId}');
    
    setState(() {
      if (!silent) _loading = true;
      _error = null;
    });
    
    try {
      debugPrint('[AIUsagePage] در حال دریافت آمار...');
      final stats = await _aiService.getUsageStats(
        businessId: widget.businessId,
      );
      try {
        _credits = await _aiService.getAICredits(businessId: widget.businessId);
      } catch (_) {}
      Map<String, dynamic>? feedback;
      if (widget.businessId != null) {
        try {
          feedback = await _aiService.getFeedbackAnalytics(
            businessId: widget.businessId,
          );
        } catch (e) {
          debugPrint('[AIUsagePage] feedback analytics failed: $e');
        }
      }
      debugPrint('[AIUsagePage] آمار دریافت شد');
      debugPrint('[AIUsagePage] total: ${stats.total}');
      debugPrint('[AIUsagePage] daily length: ${stats.daily.length}');
      debugPrint('[AIUsagePage] byModel length: ${stats.byModel.length}');
      
      if (!mounted) return;
      
      setState(() {
        _stats = stats;
        _feedbackAnalytics = feedback;
        _loading = false;
      });
      
      debugPrint('[AIUsagePage] بارگذاری با موفقیت انجام شد');
    } catch (e, stackTrace) {
      debugPrint('[AIUsagePage] خطا در بارگذاری: $e');
      debugPrint('[AIUsagePage] StackTrace: $stackTrace');
      
      if (!mounted) return;
      
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    } finally {
      _refreshLogsTable();
      _refreshDailyTable();
    }
  }

  void _refreshLogsTable() {
    try {
      final current = _logsTableKey.currentState as dynamic;
      current?.refresh();
    } catch (e) {
      debugPrint('[AIUsagePage] refresh logs table failed: $e');
    }
  }

  void _refreshDailyTable() {
    try {
      final current = _dailyTableKey.currentState as dynamic;
      current?.refresh();
    } catch (e) {
      debugPrint('[AIUsagePage] refresh daily table failed: $e');
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (_loading) {
      return Scaffold(
        appBar: AppBar(
          title: Text(appL10n().aiUseAiUsageStats),
          leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        ),
        body: const Center(child: CircularProgressIndicator()),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(appL10n().aiUseAiUsageStats),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: _load,
          ),
        ],
      ),
      body: DefaultTabController(
        length: 3,
        initialIndex: _selectedTab,
        child: Column(
          children: [
            TabBar(
              tabs: [
                Tab(text: appL10n().aWalletPayoutsAdminPageOverview, icon: Icon(Icons.bar_chart)),
                Tab(text: appL10n().aiUseFeedback, icon: Icon(Icons.thumb_up_outlined)),
                Tab(text: appL10n().aiUseUsageLog, icon: Icon(Icons.list)),
              ],
              onTap: (index) => setState(() => _selectedTab = index),
            ),
            Expanded(
              child: _error != null && _stats == null
                  ? Center(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Text(appL10n().docDlgErrorP0('${_error}')),
                          const SizedBox(height: 16),
                          ElevatedButton(
                            onPressed: _load,
                            child: Text(appL10n().loanFacilityRetry),
                          ),
                        ],
                      ),
                    )
                  : _selectedTab == 0
                      ? _buildStatsTab(theme)
                      : _selectedTab == 1
                          ? _buildFeedbackTab(theme)
                          : _buildLogsTab(),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildStatsTab(ThemeData theme) {
    final stats = _stats;
    debugPrint('[AIUsagePage] _buildStatsTab - stats: ${stats != null}');
    
    if (stats == null) {
      debugPrint('[AIUsagePage] _buildStatsTab - stats is null, نمایش پیام خالی');
      return Center(child: Text(appL10n().aSupportBillingStatsAdminNoData));
    }

    try {
      debugPrint('[AIUsagePage] _buildStatsTab - استخراج مقادیر از stats.total');
      debugPrint('[AIUsagePage] stats.total: ${stats.total}');
      
      final totalTokens = (stats.total['total_tokens'] as num?)?.toInt() ?? 0;
      final totalCost = (stats.total['total_cost'] as num?)?.toDouble() ?? 0.0;
      final totalRequests = (stats.total['total_requests'] as num?)?.toInt() ?? 0;
      final inputTokens = (stats.total['input_tokens'] as num?)?.toInt() ?? 0;
      
      debugPrint('[AIUsagePage] totalTokens: $totalTokens, totalCost: $totalCost, totalRequests: $totalRequests, inputTokens: $inputTokens');
      
      debugPrint('[AIUsagePage] ساخت SingleChildScrollView...');
      debugPrint('[AIUsagePage] theme.textTheme.titleLarge: ${theme.textTheme.titleLarge}');
      
      return SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (_credits != null) ...[
            _CreditWindowsCard(credits: _credits!),
            const SizedBox(height: 16),
            if (_onFreePlan) ...[
              _FreePlanUpgradeCard(
                onUpgrade: widget.businessId == null
                    ? null
                    : () {
                        final bid = widget.businessId!;
                        try {
                          final prefix = BusinessRoutePaths.prefixFromRouterState(
                            GoRouter.of(context).state,
                          );
                          context.go('$prefix/ai/subscription');
                        } catch (_) {
                          context.go('/business/$bid/tab0/ai/subscription');
                        }
                      },
              ),
              const SizedBox(height: 16),
            ],
          ],
          // Summary Cards
          Row(
            children: [
              Expanded(
                child: _StatCard(
                  label: appL10n().aiUseTotalTokens,
                  value: _numberFormatter.format(totalTokens),
                  icon: Icons.token_outlined,
                  color: SemanticColorResolver.info(context),
                ),
              ),
              SizedBox(width: 12),
              Expanded(
                child: _StatCard(
                  label: appL10n().aiUseTotalCost,
                  value: appL10n().ntfLeftP0Toman('${_numberFormatter.format(totalCost)}'),
                  icon: Icons.attach_money,
                  color: SemanticColorResolver.positive(context),
                ),
              ),
            ],
          ),
          SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: _StatCard(
                  label: appL10n().aWalletPayoutsAdminPageAllRequests,
                  value: _numberFormatter.format(totalRequests),
                  icon: Icons.request_quote_outlined,
                  color: SemanticColorResolver.warning(context),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _StatCard(
                  label: appL10n().aiUseInputTokens,
                  value: _numberFormatter.format(inputTokens),
                  icon: Icons.input_outlined,
                  color: Colors.purple,
                ),
              ),
            ],
          ),
          const SizedBox(height: 24),
          // Daily Stats Table (DataTableWidget)
          DataTableWidget<Map<String, dynamic>>(
            key: _dailyTableKey,
            config: _buildDailyTableConfig(),
            fromJson: (json) => Map<String, dynamic>.from(json as Map),
          ),
          const SizedBox(height: 24),
          // By Model Table
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    appL10n().aiUseByModel,
                    style: theme.textTheme.titleLarge ?? theme.textTheme.titleMedium ?? const TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 16),
                  if (stats.byModel.isEmpty)
                    Padding(
                      padding: EdgeInsets.all(32.0),
                      child: Center(child: Text(appL10n().aSupportBillingStatsAdminNoData)),
                    )
                  else
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: DataTable(
                        columns: [
                          DataColumn(label: Text(appL10n().aiUseModel)),
                          DataColumn(label: Text(appL10n().aiUseTokens), numeric: true),
                          DataColumn(label: Text(appL10n().documentTypeExpense), numeric: true),
                          DataColumn(label: Text(appL10n().aZohalStatisticsPageRequests), numeric: true),
                        ],
                        rows: stats.byModel.map((model) {
                          try {
                            final modelName = model['model'] as String? ?? appL10n().taxVatUnknown;
                            final tokens = (model['tokens'] as num?)?.toInt() ?? 0;
                            final cost = (model['cost'] as num?)?.toDouble() ?? 0.0;
                            final requests = (model['requests'] as num?)?.toInt() ?? 0;
                            
                            return DataRow(
                              cells: [
                                DataCell(Text(modelName)),
                                DataCell(Text(_numberFormatter.format(tokens))),
                                DataCell(Text(appL10n().ntfLeftP0Toman('${_numberFormatter.format(cost)}'))),
                                DataCell(Text(_numberFormatter.format(requests))),
                              ],
                            );
                          } catch (e) {
                            debugPrint('[AIUsagePage] خطا در پردازش model entry: $e');
                            return DataRow(
                              cells: [
                                DataCell(Text(appL10n().error)),
                                const DataCell(Text('-')),
                                const DataCell(Text('-')),
                                const DataCell(Text('-')),
                              ],
                            );
                          }
                        }).toList(),
                      ),
                    ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
    } catch (e, stackTrace) {
      debugPrint('[AIUsagePage] خطا در _buildStatsTab: $e');
      debugPrint('[AIUsagePage] StackTrace: $stackTrace');
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.error_outline, size: 48, color: SemanticColorResolver.negative(context)),
            const SizedBox(height: 16),
            Text(
              appL10n().aiUseErrorShowingStatsP0('${ErrorExtractor.forContext(e, context)}'),
            ),
            const SizedBox(height: 8),
            ElevatedButton(
              onPressed: _load,
              child: Text(appL10n().loanFacilityRetry),
            ),
          ],
        ),
      );
    }
  }

  Widget _buildFeedbackTab(ThemeData theme) {
    final data = _feedbackAnalytics;
    if (data == null) {
      return Center(child: Text(appL10n().aiUseNoFeedbackHasBeenRecorded));
    }
    final summary = data['summary'] as Map<String, dynamic>? ?? {};
    final daily = (data['daily'] as List?) ?? [];
    final negative = (data['recent_negative'] as List?) ?? [];

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            Expanded(
              child: _StatCard(
                label: appL10n().aiUsePositive,
                value: '${summary['positive'] ?? 0}',
                icon: Icons.thumb_up_outlined,
                color: SemanticColorResolver.positive(context),
              ),
            ),
            SizedBox(width: 12),
            Expanded(
              child: _StatCard(
                label: appL10n().aiUseNegative,
                value: '${summary['negative'] ?? 0}',
                icon: Icons.thumb_down_outlined,
                color: SemanticColorResolver.negative(context),
              ),
            ),
            SizedBox(width: 12),
            Expanded(
              child: _StatCard(
                label: appL10n().aiUseSatisfaction,
                value: summary['satisfaction_rate_percent'] != null
                    ? '${summary['satisfaction_rate_percent']}%'
                    : '—',
                icon: Icons.sentiment_satisfied_alt_outlined,
                color: SemanticColorResolver.info(context),
              ),
            ),
          ],
        ),
        const SizedBox(height: 20),
        if (daily.isNotEmpty)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(appL10n().aiUseDailyTrend, style: theme.textTheme.titleMedium),
                  const SizedBox(height: 12),
                  ...daily.map((d) {
                    final m = Map<String, dynamic>.from(d as Map);
                    return ListTile(
                      dense: true,
                      title: Text(m['date'] as String? ?? ''),
                      trailing: Text(
                        '+${m['positive']} / -${m['negative']}',
                      ),
                    );
                  }),
                ],
              ),
            ),
          ),
        if (negative.isNotEmpty) ...[
          const SizedBox(height: 16),
          Text(appL10n().aiUseRecentNegativeFeedback, style: theme.textTheme.titleMedium),
          const SizedBox(height: 8),
          ...negative.map((item) {
            final m = Map<String, dynamic>.from(item as Map);
            return Card(
              child: ListTile(
                title: Text(
                  (m['content_preview'] as String? ?? '').length > 100
                      ? '${(m['content_preview'] as String).substring(0, 100)}…'
                      : m['content_preview'] as String? ?? '',
                ),
                subtitle: Text(m['created_at'] as String? ?? ''),
                isThreeLine: true,
              ),
            );
          }),
        ],
      ],
    );
  }

  Widget _buildLogsTab() {
    return Padding(
      padding: const EdgeInsets.all(16),
      child: SingleChildScrollView(
        child: DataTableWidget<AIUsageLog>(
          key: _logsTableKey,
          config: _buildLogsTableConfig(),
          fromJson: AIUsageLog.fromJson,
        ),
      ),
    );
  }

  DataTableConfig<AIUsageLog> _buildLogsTableConfig() {
    final params = <String, dynamic>{};
    if (widget.businessId != null) {
      params['business_id'] = widget.businessId;
    }

    return DataTableConfig<AIUsageLog>(
      endpoint: '/api/v1/ai/usage/logs/table',
      title: appL10n().aiUseUsageLog,
      tableId: 'ai_usage_logs',
      showTableIcon: false,
      showSearch: true,
      showFilters: true,
      showColumnSearch: true,
      showPagination: true,
      enableSorting: true,
      defaultSortBy: 'created_at',
      defaultSortDesc: true,
      searchFields: const ['model', 'provider', 'payment_method'],
      additionalParams: params.isEmpty ? null : params,
      emptyStateMessage: appL10n().aiUseNoLogHasBeenRecorded,
      columns: [
        TextColumn(
          'provider',
          appL10n().provider,
          width: ColumnWidth.small,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: [
            const FilterOption(value: 'openai', label: 'OpenAI'),
            const FilterOption(value: 'azure', label: 'Azure OpenAI'),
            const FilterOption(value: 'anthropic', label: 'Anthropic'),
            const FilterOption(value: 'local', label: 'Local'),
            FilterOption(value: 'hesabix', label: BrandConfig.displayName(languageCode: 'en')),
          ],
          formatter: (item) => _providerLabel((item as AIUsageLog).provider),
        ),
        TextColumn(
          'model',
          appL10n().aiUseModel,
          width: ColumnWidth.medium,
          formatter: (item) => (item as AIUsageLog).model,
        ),
        NumberColumn(
          'input_tokens',
          appL10n().aiUseInputTokens,
          width: ColumnWidth.medium,
          formatter: (item) => _numberFormatter.format((item as AIUsageLog).inputTokens),
        ),
        NumberColumn(
          'output_tokens',
          appL10n().aiUseOutputTokens,
          width: ColumnWidth.medium,
          formatter: (item) => _numberFormatter.format((item as AIUsageLog).outputTokens),
        ),
        NumberColumn(
          'total_tokens',
          appL10n().aiUseTotalTokens,
          width: ColumnWidth.medium,
          formatter: (item) => _numberFormatter.format((item as AIUsageLog).totalTokens),
        ),
        NumberColumn(
          'cost',
          appL10n().documentTypeExpense,
          width: ColumnWidth.medium,
          decimalPlaces: 2,
          formatter: (item) => appL10n().ntfLeftP0Toman('${_numberFormatter.format((item as AIUsageLog).cost)}'),
        ),
        TextColumn(
          'payment_method',
          appL10n().workflowConfigPaymentMethod,
          width: ColumnWidth.medium,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: [
            FilterOption(value: 'free', label: appL10n().free),
            FilterOption(value: 'subscription', label: appL10n().labelPdfShare),
            FilterOption(value: 'wallet', label: appL10n().wallet),
          ],
          formatter: (item) => _paymentMethodLabel((item as AIUsageLog).paymentMethod),
        ),
        DateColumn(
          'created_at',
          appL10n().dateLabel,
          width: ColumnWidth.large,
          showTime: true,
          filterType: ColumnFilterType.dateRange,
          formatter: (item) => _formatLogDate((item as AIUsageLog).createdAt),
        ),
      ],
      expandBodyHeightToFitRows: true,
    );
  }

  DataTableConfig<Map<String, dynamic>> _buildDailyTableConfig() {
    final params = <String, dynamic>{};
    if (widget.businessId != null) {
      params['business_id'] = widget.businessId;
    }

    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/ai/usage/daily/table',
      title: appL10n().aiUseDailyStats,
      tableId: 'ai_usage_daily',
      showTableIcon: false,
      showSearch: true,
      showFilters: true,
      showColumnSearch: false,
      showPagination: true,
      enableSorting: true,
      defaultSortBy: 'date',
      defaultSortDesc: true,
      additionalParams: params.isEmpty ? null : params,
      columns: [
        DateColumn(
          'date',
          appL10n().dateLabel,
          showTime: false,
          filterType: ColumnFilterType.dateRange,
          formatter: (item) => _formatDailyDate((item as Map<String, dynamic>)['date']),
        ),
        NumberColumn(
          'tokens',
          appL10n().aiUseTotalTokens,
          width: ColumnWidth.medium,
          formatter: (item) => _formatNumberField(item as Map<String, dynamic>, 'tokens'),
        ),
        NumberColumn(
          'cost',
          appL10n().documentTypeExpense,
          width: ColumnWidth.medium,
          decimalPlaces: 2,
          formatter: (item) => _formatCurrencyField(item as Map<String, dynamic>, 'cost'),
        ),
        NumberColumn(
          'requests',
          appL10n().aZohalStatisticsPageRequests,
          width: ColumnWidth.medium,
          formatter: (item) => _formatNumberField(item as Map<String, dynamic>, 'requests'),
        ),
      ],
      expandBodyHeightToFitRows: true,
    );
  }

  String _formatNumberField(Map<String, dynamic> item, String key) {
    final value = item[key] ?? 0;
    return _numberFormatter.format(value);
  }

  String _formatCurrencyField(Map<String, dynamic> item, String key) {
    final value = item[key] ?? 0;
    return appL10n().ntfLeftP0Toman('${_numberFormatter.format(value)}');
  }

  String _formatDailyDate(dynamic value) {
    if (value == null) return '-';
    try {
      final date = value is DateTime ? value : DateTime.parse(value.toString());
      return _dailyDateFormat.format(date.toLocal());
    } catch (_) {
      return value.toString();
    }
  }

  String _providerLabel(String? provider) {
    final value = provider?.toLowerCase() ?? '';
    switch (value) {
      case 'openai':
        return 'OpenAI';
      case 'azure':
        return 'Azure OpenAI';
      case 'anthropic':
        return 'Anthropic';
      case 'local':
        return appL10n().aiUseLocalModel;
      case 'hesabix':
        return BrandConfig.displayName(languageCode: 'en');
      default:
        return provider ?? '-';
    }
  }

  String _paymentMethodLabel(String? method) {
    final value = method?.toLowerCase() ?? '';
    switch (value) {
      case 'free':
        return appL10n().free;
      case 'subscription':
        return appL10n().labelPdfShare;
      case 'wallet':
        return appL10n().wallet;
      default:
        return method ?? '-';
    }
  }

  String _formatLogDate(DateTime? date) {
    if (date == null) return '-';
    try {
      return _logDateFormat.format(date.toLocal());
    } catch (_) {
      return date.toString();
    }
  }
}

class _FreePlanUpgradeCard extends StatelessWidget {
  const _FreePlanUpgradeCard({this.onUpgrade});

  final VoidCallback? onUpgrade;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      color: theme.colorScheme.primaryContainer.withValues(alpha: 0.45),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              appL10n().aiSubUpgradeForHigherUsage,
              style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text(appL10n().aiSubUpgradeForHigherUsageBody),
            if (onUpgrade != null) ...[
              const SizedBox(height: 12),
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: FilledButton(
                  onPressed: onUpgrade,
                  child: Text(appL10n().aiChatUpgradePlan),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _CreditWindowsCard extends StatelessWidget {
  const _CreditWindowsCard({required this.credits});

  final Map<String, dynamic> credits;

  @override
  Widget build(BuildContext context) {
    final payload = credits['credits'] is Map
        ? Map<String, dynamic>.from(credits['credits'] as Map)
        : credits;
    final windows = payload['windows'] is Map
        ? Map<String, dynamic>.from(payload['windows'] as Map)
        : const <String, dynamic>{};
    final fa = Localizations.localeOf(context).languageCode == 'fa';
    Widget bar(String key, String faLabel, String enLabel) {
      final raw = windows[key];
      final window = raw is Map ? Map<String, dynamic>.from(raw) : const <String, dynamic>{};
      final used = (window['used'] as num?)?.toDouble() ?? 0;
      final limit = (window['limit'] as num?)?.toDouble();
      final capped = window['capped'] == true && limit != null && limit > 0;
      final percent = capped ? (used / limit).clamp(0.0, 1.0) : 0.0;
      return Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(child: Text(fa ? faLabel : enLabel)),
                Text(capped ? '${used.toStringAsFixed(0)} / ${limit.toStringAsFixed(0)}' : used.toStringAsFixed(0)),
              ],
            ),
            const SizedBox(height: 6),
            LinearProgressIndicator(value: capped ? percent : 0),
          ],
        ),
      );
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              fa ? 'پلن و مصرف کردیت' : 'Plan and credit usage',
              style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 12),
            bar('daily', 'روزانه', 'Daily'),
            bar('weekly', 'هفتگی', 'Weekly'),
            bar('monthly', 'ماهانه', 'Monthly'),
          ],
        ),
      ),
    );
  }
}

class _StatCard extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;
  final Color color;

  const _StatCard({
    required this.label,
    required this.value,
    required this.icon,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: color.withOpacity(0.1),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Icon(icon, color: color, size: 24),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    label,
                    style: theme.textTheme.bodyMedium,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              value,
              style: (theme.textTheme.headlineSmall ?? theme.textTheme.titleLarge ?? theme.textTheme.titleMedium)?.copyWith(
                fontWeight: FontWeight.bold,
              ) ?? TextStyle(
                fontSize: 24,
                fontWeight: FontWeight.bold,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

