import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/widgets/jalali_date_picker.dart';

import '../ops/admin_ops_widgets.dart';

bool systemReportsCanViewUsers() {
  final auth = ApiClient.getAuthStore();
  return auth?.isSuperAdmin == true ||
      auth?.hasAppPermission('system_settings') == true ||
      auth?.hasAppPermission('user_management') == true;
}

bool systemReportsCanViewOps() {
  final auth = ApiClient.getAuthStore();
  return auth?.isSuperAdmin == true ||
      auth?.hasAppPermission('system_settings') == true;
}

String systemReportIsoDate(DateTime value) =>
    '${value.year.toString().padLeft(4, '0')}-'
    '${value.month.toString().padLeft(2, '0')}-'
    '${value.day.toString().padLeft(2, '0')}';

String formatSystemReportDate(DateTime value) {
  final isJalali = ApiClient.getCalendarController()?.isJalali ?? false;
  return HesabixDateUtils.formatForDisplay(value, isJalali);
}

String formatSystemReportRange(DateTimeRange range) =>
    '${formatSystemReportDate(range.start)}  —  ${formatSystemReportDate(range.end)}';

String formatSystemReportChartLabel(DateTime value) {
  final full = formatSystemReportDate(value);
  final parts = full.split('/');
  if (parts.length == 3) return '${parts[1]}/${parts[2]}';
  return full;
}

Future<DateTimeRange?> pickSystemReportRange(
  BuildContext context, {
  required DateTimeRange current,
  DateTime? firstDate,
  DateTime? lastDate,
}) async {
  final t = appL10n();
  final first = firstDate ?? DateTime(2020);
  final last = lastDate ?? DateTime.now().add(const Duration(days: 1));
  final isJalali = ApiClient.getCalendarController()?.isJalali ?? false;
  if (!isJalali) {
    return showDateRangePicker(
      context: context,
      firstDate: first,
      lastDate: last,
      initialDateRange: current,
      helpText: t.systemReportSignupsPickRange,
    );
  }
  final start = await showAdaptiveDatePicker(
    context: context,
    initialDate: current.start,
    firstDate: first,
    lastDate: last,
    helpText: t.adminRptDateFrom,
  );
  if (start == null || !context.mounted) return null;
  final end = await showAdaptiveDatePicker(
    context: context,
    initialDate: current.end.isBefore(start) ? start : current.end,
    firstDate: start,
    lastDate: last,
    helpText: t.adminRptDateTo,
  );
  if (end == null) return null;
  return DateTimeRange(start: start, end: end);
}

class SystemReportLineChart extends StatelessWidget {
  const SystemReportLineChart({
    super.key,
    required this.values,
    required this.labels,
    this.color,
  });

  final List<double> values;
  final List<String> labels;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final tone = color ?? theme.colorScheme.primary;
    if (values.isEmpty) {
      return AdminOpsEmptyState(
        icon: Icons.show_chart,
        title: appL10n().adminOpsEmptyTitle,
        body: appL10n().systemReportChartEmpty,
      );
    }
    final maxValue = values.reduce((a, b) => a > b ? a : b);
    final maxY = maxValue <= 0 ? 1.0 : maxValue * 1.15;
    return SizedBox(
      height: 220,
      child: LineChart(
        LineChartData(
          minY: 0,
          maxY: maxY,
          gridData: FlGridData(
            show: true,
            drawVerticalLine: false,
            horizontalInterval: maxY / 4,
            getDrawingHorizontalLine: (value) => FlLine(
              color: theme.colorScheme.outline.withValues(alpha: 0.12),
              strokeWidth: 1,
            ),
          ),
          borderData: FlBorderData(show: false),
          titlesData: FlTitlesData(
            topTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            rightTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            leftTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 36,
                interval: maxY / 4,
                getTitlesWidget: (value, meta) => Text(
                  adminOpsNumber(value, decimals: value >= 10 ? 0 : 1),
                  style: theme.textTheme.labelSmall,
                ),
              ),
            ),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: labels.isNotEmpty,
                reservedSize: 28,
                interval: labels.length <= 6
                    ? 1
                    : (labels.length / 4).ceilToDouble(),
                getTitlesWidget: (value, meta) {
                  final index = value.round();
                  if (index < 0 || index >= labels.length) {
                    return const SizedBox.shrink();
                  }
                  return Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(
                      labels[index],
                      style: theme.textTheme.labelSmall,
                    ),
                  );
                },
              ),
            ),
          ),
          lineTouchData: LineTouchData(
            touchTooltipData: LineTouchTooltipData(
              getTooltipItems: (spots) => [
                for (final spot in spots)
                  LineTooltipItem(
                    '${labels[spot.x.round().clamp(0, labels.length - 1)]}\n${adminOpsNumber(spot.y, decimals: 0)}',
                    const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
              ],
            ),
          ),
          lineBarsData: [
            LineChartBarData(
              spots: [
                for (var i = 0; i < values.length; i++)
                  FlSpot(i.toDouble(), values[i]),
              ],
              isCurved: true,
              color: tone,
              barWidth: 2.5,
              isStrokeCapRound: true,
              dotData: FlDotData(show: values.length <= 16),
              belowBarData: BarAreaData(
                show: true,
                color: tone.withValues(alpha: 0.12),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class SystemReportRangeButton extends StatelessWidget {
  const SystemReportRangeButton({
    super.key,
    required this.range,
    required this.onPressed,
  });

  final DateTimeRange range;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return OutlinedButton.icon(
      onPressed: onPressed,
      icon: const Icon(Icons.date_range, size: 18),
      label: Text(formatSystemReportRange(range)),
    );
  }
}
