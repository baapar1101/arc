import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/system_reports_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

import '../admin_compact_scaffold.dart';
import '../ops/admin_ops_widgets.dart';

class StorageUsageReportPage extends StatefulWidget {
  const StorageUsageReportPage({super.key});

  @override
  State<StorageUsageReportPage> createState() => _StorageUsageReportPageState();
}

class _StorageUsageReportPageState extends State<StorageUsageReportPage> {
  static const _pageSize = 40;

  final _service = SystemReportsService(ApiClient());
  final _search = TextEditingController();
  Timer? _debounce;
  bool _loading = true;
  bool _loadingMore = false;
  bool _ready = false;
  String? _error;
  String _query = '';
  int _total = 0;
  int _totalFiles = 0;
  int _totalBytes = 0;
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
      final data = await _service.storageReport(
        limit: _pageSize,
        skip: append ? _items.length : 0,
        search: _query.trim(),
      );
      final raw = adminOpsMapList(data['items']);
      if (!mounted) return;
      setState(() {
        _items = append ? [..._items, ...raw] : raw;
        _total = adminOpsInt(data['total']) ?? raw.length;
        _totalFiles = adminOpsInt(data['total_files']) ?? 0;
        _totalBytes = adminOpsInt(data['total_bytes']) ?? 0;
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
      title: t.systemReportStorageUsageTitle,
      subtitle: t.systemReportStorageUsageDescription,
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
                  icon: Icons.sd_storage_outlined,
                  label: t.adminRptTotalBytes,
                  value: adminOpsBytes(_totalBytes),
                ),
                AdminOpsKpiCard(
                  icon: Icons.insert_drive_file_outlined,
                  label: t.adminOpsFiles,
                  value: adminOpsNumber(_totalFiles),
                ),
                AdminOpsKpiCard(
                  icon: Icons.business_outlined,
                  label: t.systemReportBusinessesWithFiles,
                  value: adminOpsNumber(_total),
                ),
              ],
            ),
            const SizedBox(height: 12),
            AdminOpsSearchField(
              controller: _search,
              hint: t.systemReportStorageSearchHint,
              onChanged: _onSearch,
            ),
            AdminOpsSection(
              title: t.systemReportStorageUsageTitle,
              subtitle: t.adminOpsShowingCount('${_items.length}', '$_total'),
              child: _items.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.cloud_off_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.adminOpsReportEmptyBody,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final item in _items)
                          AdminOpsRecordCard(
                            title: adminOpsText(
                              item['business_name'],
                              fallback: t.adminOpsBusinessId(
                                '${item['business_id'] ?? '—'}',
                              ),
                            ),
                            subtitle: t.adminOpsBusinessId(
                              '${item['business_id'] ?? '—'}',
                            ),
                            meta: [
                              AdminOpsMeta(
                                icon: Icons.folder_outlined,
                                text:
                                    '${t.adminOpsFiles}: ${adminOpsNumber(item['files'])}',
                              ),
                              AdminOpsMeta(
                                icon: Icons.sd_storage_outlined,
                                text: adminOpsBytes(item['bytes']),
                              ),
                              if (_totalBytes > 0)
                                AdminOpsMeta(
                                  icon: Icons.pie_chart_outline,
                                  text: t.systemReportShareOfTotal(
                                    adminOpsNumber(
                                      ((adminOpsDouble(item['bytes']) ?? 0) /
                                              _totalBytes) *
                                          100,
                                      decimals: 1,
                                    ),
                                  ),
                                ),
                            ],
                            footer: _ShareBar(
                              value: adminOpsDouble(item['bytes']) ?? 0,
                              total: _totalBytes.toDouble(),
                            ),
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

class _ShareBar extends StatelessWidget {
  const _ShareBar({required this.value, required this.total});

  final double value;
  final double total;

  @override
  Widget build(BuildContext context) {
    final ratio = total <= 0 ? 0.0 : (value / total).clamp(0.0, 1.0);
    return ClipRRect(
      borderRadius: BorderRadius.circular(999),
      child: LinearProgressIndicator(
        value: ratio,
        minHeight: 6,
        backgroundColor: Theme.of(context).colorScheme.outline
            .withValues(alpha: 0.12),
      ),
    );
  }
}
