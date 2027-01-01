import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/system_reports_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

import '../admin_compact_scaffold.dart';
import '../ops/admin_ops_widgets.dart';
import 'system_report_widgets.dart';

class SignupsTimelineReportPage extends StatefulWidget {
  const SignupsTimelineReportPage({super.key});

  @override
  State<SignupsTimelineReportPage> createState() =>
      _SignupsTimelineReportPageState();
}

class _SignupsTimelineReportPageState extends State<SignupsTimelineReportPage> {
  final _service = SystemReportsService(ApiClient());
  bool _loading = true;
  bool _ready = false;
  String? _error;
  DateTimeRange _range = DateTimeRange(
    start: DateTime.now().subtract(const Duration(days: 29)),
    end: DateTime.now(),
  );
  String _preset = '30';
  String _granularity = 'day';
  List<Map<String, dynamic>> _rows = [];
  int _totalInRange = 0;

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
      final data = await _service.signupsTimeline(
        startDate: systemReportIsoDate(_range.start),
        endDate: systemReportIsoDate(_range.end),
        granularity: _granularity,
      );
      if (!mounted) return;
      setState(() {
        _rows = adminOpsMapList(data['buckets']);
        _totalInRange = adminOpsInt(data['total_in_range']) ?? 0;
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
      _granularity = days >= 90 ? 'week' : 'day';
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

  DateTime? _periodDate(Object? value) {
    if (value == null) return null;
    return DateTime.tryParse('$value'.replaceFirst(' ', 'T'));
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final peak = _rows.fold<int>(
      0,
      (max, row) => (adminOpsInt(row['count']) ?? 0) > max
          ? (adminOpsInt(row['count']) ?? 0)
          : max,
    );
    return AdminCompactScaffold(
      title: t.systemReportSignupsTitle,
      subtitle: t.systemReportSignupsDescription,
      backFallback: '/user/profile/system-settings/reports',
      actions: [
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
            AdminOpsKpiGrid(
              children: [
                AdminOpsKpiCard(
                  icon: Icons.person_add_alt_1_outlined,
                  label: t.systemReportTotalInRange,
                  value: adminOpsNumber(_totalInRange),
                  tone: AdminOpsTone.success,
                ),
                AdminOpsKpiCard(
                  icon: Icons.insights_outlined,
                  label: t.systemReportPeakPeriod,
                  value: adminOpsNumber(peak),
                ),
                AdminOpsKpiCard(
                  icon: Icons.calendar_view_week_outlined,
                  label: t.systemReportPeriodCount,
                  value: adminOpsNumber(_rows.length),
                ),
              ],
            ),
            const SizedBox(height: 12),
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
            const SizedBox(height: 10),
            AdminOpsFilterChips(
              selected: _granularity,
              onSelected: (value) {
                setState(() => _granularity = value);
                _load();
              },
              options: [
                (id: 'day', label: t.systemReportGranularityDay),
                (id: 'week', label: t.systemReportGranularityWeek),
                (id: 'month', label: t.systemReportGranularityMonth),
              ],
            ),
            AdminOpsSection(
              title: t.systemReportSignupsChart,
              child: SystemReportLineChart(
                values: [
                  for (final row in _rows) (adminOpsDouble(row['count']) ?? 0),
                ],
                labels: [
                  for (final row in _rows)
                    formatSystemReportChartLabel(
                      _periodDate(row['period_start']) ?? DateTime.now(),
                    ),
                ],
                color: const Color(0xFF6A1B9A),
              ),
            ),
            AdminOpsSection(
              title: t.systemReportPeriodColumn,
              subtitle: t.adminOpsShowingCount(
                '${_rows.length}',
                '${_rows.length}',
              ),
              child: _rows.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.timeline_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.systemReportSignupsEmptyHint,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final row in _rows)
                          AdminOpsRecordCard(
                            title: formatSystemReportDate(
                              _periodDate(row['period_start']) ??
                                  DateTime.now(),
                            ),
                            trailing: AdminOpsStatusChip(
                              label: adminOpsNumber(row['count']),
                              tone: (adminOpsInt(row['count']) ?? 0) > 0
                                  ? AdminOpsTone.success
                                  : AdminOpsTone.neutral,
                            ),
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
