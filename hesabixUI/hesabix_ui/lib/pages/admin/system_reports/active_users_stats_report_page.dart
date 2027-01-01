import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/system_reports_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

import '../admin_compact_scaffold.dart';
import '../ops/admin_ops_widgets.dart';

class ActiveUsersStatsReportPage extends StatefulWidget {
  const ActiveUsersStatsReportPage({super.key});

  @override
  State<ActiveUsersStatsReportPage> createState() =>
      _ActiveUsersStatsReportPageState();
}

class _ActiveUsersStatsReportPageState
    extends State<ActiveUsersStatsReportPage> {
  static const _pageSize = 40;
  static const _windows = [5, 15, 60, 120];

  final _service = SystemReportsService(ApiClient());
  bool _loading = true;
  bool _loadingMore = false;
  bool _ready = false;
  String? _error;
  int _windowMinutes = 15;
  int _totalUsers = 0;
  int _activeUsers = 0;
  int _inactiveUsers = 0;
  double? _activePct;
  int _recentlyActive = 0;
  int _listed = 0;
  List<Map<String, dynamic>> _items = [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({bool append = false}) async {
    setState(() {
      if (append) {
        _loadingMore = true;
      } else {
        _loading = true;
        _error = null;
      }
    });
    try {
      if (!append) {
        final summary = await _service.usersSummary();
        if (!mounted) return;
        _totalUsers = adminOpsInt(summary['total_users']) ?? 0;
        _activeUsers = adminOpsInt(summary['active_users']) ?? 0;
        _inactiveUsers = adminOpsInt(summary['inactive_users']) ?? 0;
        _activePct = adminOpsDouble(summary['active_percentage']);
      }
      final online = await _service.onlineUsers(
        windowMinutes: _windowMinutes,
        includeUsers: true,
        limit: _pageSize,
        skip: append ? _items.length : 0,
      );
      final raw = adminOpsMapList(online['items']);
      if (!mounted) return;
      setState(() {
        _recentlyActive = adminOpsInt(online['recently_active_count']) ?? 0;
        _listed = adminOpsInt(online['total']) ?? _recentlyActive;
        _items = append ? [..._items, ...raw] : raw;
        _ready = true;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
          _loadingMore = false;
        });
      }
    }
  }

  String _userName(Map<String, dynamic> user) {
    final name = [user['first_name'], user['last_name']]
        .map((e) => '$e'.trim())
        .where((e) => e.isNotEmpty && e != 'null')
        .join(' ');
    if (name.isNotEmpty) return name;
    return adminOpsText(
      user['email'] ?? user['mobile'],
      fallback: '#${user['id'] ?? '—'}',
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    return AdminCompactScaffold(
      title: t.systemReportActiveUsersTitle,
      subtitle: t.systemReportActiveUsersDescription,
      backFallback: '/user/profile/system-settings/reports',
      actions: [
        IconButton(
          tooltip: t.systemReportRefresh,
          onPressed: () => _load(),
          icon: const Icon(Icons.refresh),
        ),
      ],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: () => _load(),
        keepContent: _ready,
        child: AdminOpsPageBody(
          onRefresh: () => _load(),
          children: [
            AdminOpsKpiGrid(
              children: [
                AdminOpsKpiCard(
                  icon: Icons.groups_outlined,
                  label: t.systemReportSummaryTotal,
                  value: adminOpsNumber(_totalUsers),
                ),
                AdminOpsKpiCard(
                  icon: Icons.verified_user_outlined,
                  label: t.systemReportSummaryActive,
                  value: adminOpsNumber(_activeUsers),
                  tone: AdminOpsTone.success,
                ),
                AdminOpsKpiCard(
                  icon: Icons.person_off_outlined,
                  label: t.systemReportSummaryInactive,
                  value: adminOpsNumber(_inactiveUsers),
                ),
                AdminOpsKpiCard(
                  icon: Icons.percent,
                  label: t.systemReportSummaryActivePct,
                  value: _activePct == null
                      ? '—'
                      : '${adminOpsNumber(_activePct, decimals: 1)}%',
                ),
                AdminOpsKpiCard(
                  icon: Icons.sensors_rounded,
                  label: t.systemReportOnlineApprox,
                  value: adminOpsNumber(_recentlyActive),
                  hint: t.systemReportOnlineNote,
                  tone: AdminOpsTone.info,
                ),
              ],
            ),
            const SizedBox(height: 12),
            AdminOpsFilterChips(
              selected: '$_windowMinutes',
              onSelected: (value) {
                setState(() => _windowMinutes = int.parse(value));
                _load();
              },
              options: [
                for (final minutes in _windows)
                  (
                    id: '$minutes',
                    label: t.systemReportWindowMinutes('$minutes'),
                  ),
              ],
            ),
            AdminOpsSection(
              title: t.systemReportOnlineUsersTitle,
              subtitle: t.adminOpsShowingCount('${_items.length}', '$_listed'),
              child: _items.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.sensors_off_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.systemReportOnlineEmpty,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final user in _items)
                          AdminOpsRecordCard(
                            title: _userName(user),
                            subtitle: [
                              if ('${user['email'] ?? ''}'.trim().isNotEmpty)
                                '${user['email']}'.trim(),
                              if ('${user['mobile'] ?? ''}'.trim().isNotEmpty)
                                '${user['mobile']}'.trim(),
                            ].join(' · '),
                            meta: [
                              AdminOpsMeta(
                                icon: Icons.schedule,
                                text: adminOpsDateTime(
                                  user['last_activity_at'],
                                ),
                              ),
                            ],
                          ),
                        if (_items.length < _listed)
                          Padding(
                            padding: const EdgeInsets.only(top: 8),
                            child: OutlinedButton(
                              onPressed: _loadingMore
                                  ? null
                                  : () => _load(append: true),
                              child: Text(
                                _loadingMore
                                    ? t.adminOpsLoadingMore
                                    : t.adminOpsLoadMore,
                              ),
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
