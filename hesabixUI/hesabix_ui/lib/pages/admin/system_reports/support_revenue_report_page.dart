import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/system_reports_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

import '../admin_compact_scaffold.dart';
import '../ops/admin_ops_widgets.dart';
import 'system_report_widgets.dart';

class SupportRevenueReportPage extends StatefulWidget {
  const SupportRevenueReportPage({super.key});

  @override
  State<SupportRevenueReportPage> createState() =>
      _SupportRevenueReportPageState();
}

class _SupportRevenueReportPageState extends State<SupportRevenueReportPage> {
  final _service = SystemReportsService(ApiClient());
  bool _loading = true;
  bool _ready = false;
  String? _error;
  String _preset = '30';
  DateTimeRange _range = DateTimeRange(
    start: DateTime.now().subtract(const Duration(days: 29)),
    end: DateTime.now(),
  );
  Map<String, dynamic> _data = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final from = DateTime.utc(
        _range.start.year,
        _range.start.month,
        _range.start.day,
      );
      final to = DateTime.utc(
        _range.end.year,
        _range.end.month,
        _range.end.day,
        23,
        59,
        59,
      );
      final data = await _service.supportStats(
        dateFrom: from.toIso8601String(),
        dateTo: to.toIso8601String(),
      );
      if (!mounted) return;
      setState(() {
        _data = data;
        _ready = true;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _applyPreset(String value) {
    if (value == 'custom') {
      _pickRange();
      return;
    }
    final days = int.tryParse(value);
    if (days == null) return;
    setState(() {
      _preset = value;
      _range = DateTimeRange(
        start: DateTime.now().subtract(Duration(days: days - 1)),
        end: DateTime.now(),
      );
    });
    _load();
  }

  Future<void> _pickRange() async {
    final picked = await pickSystemReportRange(context, current: _range);
    if (picked == null || !mounted) return;
    setState(() {
      _range = picked;
      _preset = 'custom';
    });
    await _load();
  }

  String _statusLabel(String status) {
    final t = appL10n();
    return switch (status) {
      'draft' => t.aSupportBillingStatusDraft,
      'awaiting_payment' => t.aSupportBillingStatusAwaitingPayment,
      'paid' => t.aSupportBillingStatusPaid,
      'failed' => t.aSupportBillingStatusFailed,
      'expired' => t.aSupportBillingStatusExpired,
      'void' => t.aSupportBillingStatusVoid,
      'refunded' => t.aSupportBillingStatusRefunded,
      _ => status,
    };
  }

  String _subscriptionLabel(String status) {
    final t = appL10n();
    return switch (status) {
      'active' => t.adminRptActiveOnly,
      'grace' => t.adminRptGraceSubscriptions,
      'expired' => t.aSupportBillingStatusExpired,
      _ => status,
    };
  }

  String _billingModeLabel(String mode) {
    final t = appL10n();
    return switch (mode) {
      'free' => t.systemReportBillingFree,
      'paid' => t.systemReportBillingPaid,
      'hybrid' => t.systemReportBillingHybrid,
      _ => adminOpsText(mode),
    };
  }

  List<Map<String, dynamic>> _filledSeries(List<Map<String, dynamic>> series) {
    final byDate = <String, double>{
      for (final row in series)
        '${row['date']}': adminOpsDouble(row['revenue']) ?? 0,
    };
    final start = DateTime(
      _range.start.year,
      _range.start.month,
      _range.start.day,
    );
    final end = DateTime(_range.end.year, _range.end.month, _range.end.day);
    final filled = <Map<String, dynamic>>[];
    for (
      var day = start;
      !day.isAfter(end);
      day = day.add(const Duration(days: 1))
    ) {
      final key = systemReportIsoDate(day);
      filled.add({'date': key, 'revenue': byDate[key] ?? 0});
    }
    return filled;
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final series = _filledSeries(adminOpsMapList(_data['timeseries']));
    final byPlan = adminOpsMapList(_data['revenue_by_plan']);
    final byGateway = adminOpsMapList(_data['revenue_by_gateway']);
    final byStatus = adminOpsMap(_data['invoices_by_status']);
    final csat = adminOpsMap(_data['csat']);
    final hybrid = adminOpsMap(_data['hybrid_usage']);
    final expiring = adminOpsMapList(_data['expiring_soon']);

    return AdminCompactScaffold(
      title: t.systemReportSupportRevenueTitle,
      subtitle: t.systemReportSupportRevenueDescription,
      backFallback: '/user/profile/system-settings/reports',
      actions: [
        IconButton(
          tooltip: t.systemReportOpenBillingStats,
          onPressed: () => context.push(
            '/user/profile/system-settings/support-billing-stats',
          ),
          icon: const Icon(Icons.bar_chart_outlined),
        ),
        IconButton(
          tooltip: t.systemReportRefresh,
          onPressed: _load,
          icon: const Icon(Icons.refresh),
        ),
      ],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        keepContent: _ready,
        child: AdminOpsPageBody(
          onRefresh: _load,
          children: [
            AdminOpsFilterChips(
              selected: _preset,
              onSelected: _applyPreset,
              options: [
                (id: '7', label: t.systemReportRange7),
                (id: '30', label: t.systemReportRange30),
                (id: '90', label: t.systemReportRange90),
                (id: 'custom', label: t.systemReportSignupsPickRange),
              ],
            ),
            const SizedBox(height: 8),
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: SystemReportRangeButton(
                range: _range,
                onPressed: _pickRange,
              ),
            ),
            const SizedBox(height: 12),
            AdminOpsKpiGrid(
              children: [
                AdminOpsKpiCard(
                  icon: Icons.payments_outlined,
                  label: t.adminRptRevenue,
                  value: adminOpsNumber(_data['revenue'], decimals: 0),
                  tone: AdminOpsTone.success,
                ),
                AdminOpsKpiCard(
                  icon: Icons.trending_up,
                  label: t.adminRptApproximateMrr,
                  value: adminOpsNumber(_data['approximate_mrr'], decimals: 0),
                ),
                AdminOpsKpiCard(
                  icon: Icons.check_circle_outline,
                  label: t.adminRptPaidCount,
                  value: adminOpsNumber(_data['paid_count']),
                ),
                AdminOpsKpiCard(
                  icon: Icons.percent,
                  label: t.adminRptSuccessRatePct,
                  value: _data['success_rate_pct'] == null
                      ? '—'
                      : '${adminOpsNumber(_data['success_rate_pct'], decimals: 1)}%',
                ),
                AdminOpsKpiCard(
                  icon: Icons.error_outline,
                  label: t.adminRptFailedCount,
                  value: adminOpsNumber(_data['failed_count']),
                  tone: (adminOpsInt(_data['failed_count']) ?? 0) > 0
                      ? AdminOpsTone.danger
                      : AdminOpsTone.neutral,
                ),
                AdminOpsKpiCard(
                  icon: Icons.hourglass_empty,
                  label: t.adminRptAwaitingPaymentCount,
                  value: adminOpsNumber(_data['awaiting_payment_count']),
                  tone: (adminOpsInt(_data['awaiting_payment_count']) ?? 0) > 0
                      ? AdminOpsTone.warning
                      : AdminOpsTone.neutral,
                ),
                AdminOpsKpiCard(
                  icon: Icons.card_membership_outlined,
                  label: t.adminRptActiveSubscriptions,
                  value: adminOpsNumber(_data['active_subscriptions']),
                ),
                AdminOpsKpiCard(
                  icon: Icons.hourglass_bottom,
                  label: t.adminRptExpiringIn7Days,
                  value: adminOpsNumber(_data['expiring_in_7_days']),
                  tone: (adminOpsInt(_data['expiring_in_7_days']) ?? 0) > 0
                      ? AdminOpsTone.warning
                      : AdminOpsTone.neutral,
                ),
              ],
            ),
            AdminOpsSection(
              title: t.adminRptTimeseries,
              child: SystemReportLineChart(
                values: [
                  for (final row in series) adminOpsDouble(row['revenue']) ?? 0,
                ],
                labels: [
                  for (final row in series)
                    formatSystemReportChartLabel(
                      DateTime.tryParse('${row['date']}') ?? DateTime.now(),
                    ),
                ],
                color: const Color(0xFF2E7D32),
              ),
            ),
            if (byStatus.isNotEmpty)
              AdminOpsSection(
                title: t.adminOpsInvoicesByStatus,
                child: AdminOpsKpiGrid(
                  children: [
                    for (final entry in byStatus.entries)
                      AdminOpsKpiCard(
                        icon: Icons.receipt_long_outlined,
                        label: _statusLabel(entry.key),
                        value: adminOpsNumber(entry.value),
                        tone: adminOpsStatusTone(entry.key),
                      ),
                  ],
                ),
              ),
            if (byPlan.isNotEmpty)
              AdminOpsSection(
                title: t.adminRptRevenueByPlan,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    for (final row in byPlan)
                      AdminOpsRecordCard(
                        title: adminOpsText(row['plan_name']),
                        meta: [
                          AdminOpsMeta(
                            icon: Icons.payments_outlined,
                            text: adminOpsNumber(row['revenue'], decimals: 0),
                          ),
                          AdminOpsMeta(
                            icon: Icons.receipt_outlined,
                            text:
                                '${t.adminRptPaidCount}: ${adminOpsNumber(row['paid_count'])}',
                          ),
                        ],
                      ),
                  ],
                ),
              ),
            if (byGateway.isNotEmpty)
              AdminOpsSection(
                title: t.adminRptRevenueByGateway,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    for (final row in byGateway)
                      AdminOpsRecordCard(
                        title: adminOpsText(row['gateway']),
                        meta: [
                          AdminOpsMeta(
                            icon: Icons.payments_outlined,
                            text: adminOpsNumber(row['revenue'], decimals: 0),
                          ),
                          AdminOpsMeta(
                            icon: Icons.receipt_outlined,
                            text:
                                '${t.adminRptPaidCount}: ${adminOpsNumber(row['paid_count'])}',
                          ),
                        ],
                      ),
                  ],
                ),
              ),
            AdminOpsSection(
              title: t.systemReportSupportHealth,
              child: AdminOpsKpiGrid(
                children: [
                  AdminOpsKpiCard(
                    icon: Icons.sentiment_satisfied_alt_outlined,
                    label: t.systemReportCsatSubscribers,
                    value: csat['subscribers_avg'] == null
                        ? '—'
                        : adminOpsNumber(csat['subscribers_avg'], decimals: 2),
                    hint: t.systemReportCsatCount(
                      adminOpsNumber(csat['subscribers_count']),
                    ),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.confirmation_number_outlined,
                    label: t.systemReportTicketsPerSubscriber,
                    value: adminOpsNumber(
                      _data['tickets_per_subscriber'],
                      decimals: 2,
                    ),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.tune,
                    label: t.systemReportBillingMode,
                    value: _billingModeLabel('${hybrid['billing_mode'] ?? ''}'),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.speed_outlined,
                    label: t.systemReportQuotaUtilization,
                    value: hybrid['quota_utilization_pct'] == null
                        ? '—'
                        : '${adminOpsNumber(hybrid['quota_utilization_pct'], decimals: 1)}%',
                  ),
                ],
              ),
            ),
            if (expiring.isNotEmpty)
              AdminOpsSection(
                title: t.adminRptExpiringIn7Days,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    for (final row in expiring)
                      AdminOpsRecordCard(
                        title: adminOpsText(row['plan_name']),
                        subtitle: '${t.adminOpsUser} ${row['user_id'] ?? '—'}',
                        chips: [
                          AdminOpsStatusChip(
                            label: _subscriptionLabel('${row['status'] ?? ''}'),
                            tone: adminOpsStatusTone('${row['status']}'),
                          ),
                        ],
                        meta: [
                          AdminOpsMeta(
                            icon: Icons.person_outline,
                            text: '${row['user_id'] ?? '—'}',
                          ),
                          AdminOpsMeta(
                            icon: Icons.event,
                            text: adminOpsDateTime(row['ends_at']),
                          ),
                        ],
                      ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}
