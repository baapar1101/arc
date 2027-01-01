import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/system_reports_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

import '../admin_compact_scaffold.dart';
import '../ops/admin_ops_widgets.dart';

class InactiveBusinessesReportPage extends StatefulWidget {
  const InactiveBusinessesReportPage({super.key});

  @override
  State<InactiveBusinessesReportPage> createState() =>
      _InactiveBusinessesReportPageState();
}

class _InactiveBusinessesReportPageState
    extends State<InactiveBusinessesReportPage> {
  static const _pageSize = 40;

  final _service = SystemReportsService(ApiClient());
  final _search = TextEditingController();
  Timer? _debounce;
  bool _loading = true;
  bool _loadingMore = false;
  bool _ready = false;
  String? _error;
  String _query = '';
  int _days = 90;
  int _total = 0;
  List<Map<String, dynamic>> _items = [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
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
      final data = await _service.inactiveBusinesses(
        days: _days,
        limit: _pageSize,
        skip: append ? _items.length : 0,
        search: _query.trim(),
      );
      final raw = adminOpsMapList(data['items']);
      if (!mounted) return;
      setState(() {
        _items = append ? [..._items, ...raw] : raw;
        _total = adminOpsInt(data['total']) ?? raw.length;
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

  int? _idleDays(Object? value) {
    final parsed = DateTime.tryParse('$value'.replaceFirst(' ', 'T'));
    if (parsed == null) return null;
    return DateTime.now().toUtc().difference(parsed.toUtc()).inDays;
  }

  void _onSearch(String value) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 350), () {
      _query = value;
      _load();
    });
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    return AdminCompactScaffold(
      title: t.systemReportInactiveBusinessesTitle,
      subtitle: t.systemReportInactiveBusinessesDescription,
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
                  icon: Icons.business_outlined,
                  label: t.systemReportInactiveBusinessesTitle,
                  value: adminOpsNumber(_total),
                  tone: _total > 0
                      ? AdminOpsTone.warning
                      : AdminOpsTone.success,
                ),
                AdminOpsKpiCard(
                  icon: Icons.timelapse,
                  label: t.adminRptDays,
                  value: adminOpsNumber(_days),
                ),
              ],
            ),
            const SizedBox(height: 12),
            AdminOpsFilterChips(
              selected: '$_days',
              onSelected: (value) {
                setState(() => _days = int.parse(value));
                _load();
              },
              options: [
                (id: '30', label: t.systemReportInactiveDays('30')),
                (id: '90', label: t.systemReportInactiveDays('90')),
                (id: '180', label: t.systemReportInactiveDays('180')),
                (id: '365', label: t.systemReportInactiveDays('365')),
              ],
            ),
            const SizedBox(height: 10),
            AdminOpsSearchField(
              controller: _search,
              hint: t.systemReportInactiveSearchHint,
              onChanged: _onSearch,
            ),
            AdminOpsSection(
              title: t.systemReportInactiveBusinessesTitle,
              subtitle: t.adminOpsShowingCount('${_items.length}', '$_total'),
              child: _items.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.business_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.systemReportInactiveEmpty,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final item in _items)
                          AdminOpsRecordCard(
                            title: adminOpsText(item['name']),
                            subtitle: t.adminOpsBusinessId('${item['id']}'),
                            meta: [
                              AdminOpsMeta(
                                icon: Icons.person_outline,
                                text:
                                    '${t.adminOpsOwner}: ${adminOpsText(item['owner_id'])}',
                              ),
                              AdminOpsMeta(
                                icon: Icons.schedule,
                                text: adminOpsDateTime(item['updated_at']),
                              ),
                              if (_idleDays(item['updated_at']) != null)
                                AdminOpsMeta(
                                  icon: Icons.timelapse,
                                  text: t.systemReportIdleDays(
                                    '${_idleDays(item['updated_at'])}',
                                  ),
                                ),
                            ],
                          ),
                        if (_items.length < _total)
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
