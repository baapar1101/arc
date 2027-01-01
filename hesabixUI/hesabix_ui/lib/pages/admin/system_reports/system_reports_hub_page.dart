import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/system_reports_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

import '../admin_compact_scaffold.dart';
import '../ops/admin_ops_widgets.dart';
import 'system_report_registry.dart';
import 'system_report_widgets.dart';

class SystemReportsHubPage extends StatefulWidget {
  const SystemReportsHubPage({super.key});

  @override
  State<SystemReportsHubPage> createState() => _SystemReportsHubPageState();
}

class _SystemReportsHubPageState extends State<SystemReportsHubPage> {
  final _service = SystemReportsService(ApiClient());
  final _search = TextEditingController();
  bool _loading = true;
  bool _ready = false;
  String? _error;
  String _query = '';
  Map<String, dynamic> _users = {};
  Map<String, dynamic> _online = {};
  Map<String, dynamic> _ops = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        _service.usersSummary(),
        _service.onlineUsers(windowMinutes: 15),
        if (systemReportsCanViewOps()) _service.operationsHome(),
      ]);
      final users = results[0];
      final online = results[1];
      final ops = results.length > 2 ? results[2] : <String, dynamic>{};
      if (!mounted) return;
      setState(() {
        _users = users;
        _online = online;
        _ops = ops;
        _ready = true;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _groupTitle(SystemReportGroup group) {
    final t = appL10n();
    return switch (group) {
      SystemReportGroup.users => t.systemReportGroupUsers,
      SystemReportGroup.operations => t.systemReportGroupOperations,
      SystemReportGroup.security => t.systemReportGroupSecurity,
      SystemReportGroup.revenue => t.systemReportGroupRevenue,
    };
  }

  String? _cardHint(SystemReportDefinition def) {
    final t = appL10n();
    final storage = adminOpsMap(_ops['storage']);
    final businesses = adminOpsMap(_ops['businesses']);
    final auth = adminOpsMap(_ops['auth_24h']);
    final support = adminOpsMap(_ops['support_billing']);
    return switch (def.id) {
      'active_users' => t.systemReportHubOnlineHint(
        adminOpsNumber(_online['recently_active_count']),
      ),
      'signups_timeline' => t.systemReportHubUsersHint(
        adminOpsNumber(_users['total_users']),
      ),
      'storage_usage' => adminOpsBytes(storage['bytes']),
      'inactive_businesses' => t.systemReportHubInactiveHint(
        adminOpsNumber(businesses['inactive_90d']),
      ),
      'failed_logins' => t.systemReportHubFailedHint(
        adminOpsNumber(auth['failed_logins']),
      ),
      'support_revenue' => adminOpsNumber(support['revenue'], decimals: 0),
      _ => null,
    };
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final q = _query.trim().toLowerCase();
    final visible = SystemReportRegistry.items.where((item) {
      if (!item.isVisible) return false;
      if (q.isEmpty) return true;
      final hay =
          '${item.titleBuilder(t)} ${item.descriptionBuilder(t)} ${_cardHint(item) ?? ''}'
              .toLowerCase();
      return hay.contains(q);
    }).toList();
    final storage = adminOpsMap(_ops['storage']);
    final businesses = adminOpsMap(_ops['businesses']);
    final auth = adminOpsMap(_ops['auth_24h']);
    final support = adminOpsMap(_ops['support_billing']);

    return AdminCompactScaffold(
      title: t.settingsSystemReports,
      subtitle: t.systemReportsHubIntro,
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
                  icon: Icons.groups_outlined,
                  label: t.systemReportSummaryTotal,
                  value: adminOpsNumber(_users['total_users']),
                  onTap: () => context.push(
                    '/user/profile/system-settings/reports-active-users',
                  ),
                ),
                AdminOpsKpiCard(
                  icon: Icons.sensors_rounded,
                  label: t.systemReportOnlineApprox,
                  value: adminOpsNumber(_online['recently_active_count']),
                  hint: t.systemReportHubWindowHint,
                  tone: AdminOpsTone.info,
                  onTap: () => context.push(
                    '/user/profile/system-settings/reports-active-users',
                  ),
                ),
                if (systemReportsCanViewOps()) ...[
                  AdminOpsKpiCard(
                    icon: Icons.cloud_outlined,
                    label: t.systemReportStorageUsageTitle,
                    value: adminOpsBytes(storage['bytes']),
                    onTap: () => context.push(
                      '/user/profile/system-settings/reports-storage',
                    ),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.lock_outline,
                    label: t.systemReportFailedLoginsTitle,
                    value: adminOpsNumber(auth['failed_logins']),
                    tone: (adminOpsInt(auth['failed_logins']) ?? 0) > 0
                        ? AdminOpsTone.danger
                        : AdminOpsTone.success,
                    onTap: () => context.push(
                      '/user/profile/system-settings/reports-failed-logins',
                    ),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.business_outlined,
                    label: t.systemReportInactiveBusinessesTitle,
                    value: adminOpsNumber(businesses['inactive_90d']),
                    tone: (adminOpsInt(businesses['inactive_90d']) ?? 0) > 0
                        ? AdminOpsTone.warning
                        : AdminOpsTone.success,
                    onTap: () => context.push(
                      '/user/profile/system-settings/reports-inactive-businesses',
                    ),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.payments_outlined,
                    label: t.systemReportSupportRevenueTitle,
                    value: adminOpsNumber(support['revenue'], decimals: 0),
                    tone: AdminOpsTone.success,
                    onTap: () => context.push(
                      '/user/profile/system-settings/reports-support-revenue',
                    ),
                  ),
                ],
              ],
            ),
            const SizedBox(height: 12),
            AdminOpsSearchField(
              controller: _search,
              hint: t.systemReportHubSearchHint,
              onChanged: (value) => setState(() => _query = value),
            ),
            if (visible.isEmpty)
              AdminOpsEmptyState(
                icon: Icons.assessment_outlined,
                title: t.adminOpsEmptyTitle,
                body: t.systemReportHubEmpty,
              )
            else
              for (final group in SystemReportGroup.values)
                if (visible.any((item) => item.group == group))
                  AdminOpsSection(
                    title: _groupTitle(group),
                    child: AdminOpsShortcutGrid(
                      children: [
                        for (final item in visible.where(
                          (entry) => entry.group == group,
                        ))
                          AdminOpsShortcutCard(
                            icon: item.icon,
                            title: item.titleBuilder(t),
                            subtitle: [
                              item.descriptionBuilder(t),
                              if (_cardHint(item) != null) _cardHint(item)!,
                            ].join(' · '),
                            color: item.iconColor,
                            onTap: () => context.push(item.fullPath),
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
