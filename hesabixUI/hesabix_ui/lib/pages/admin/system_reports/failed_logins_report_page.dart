import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/system_reports_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

import '../admin_compact_scaffold.dart';
import '../ops/admin_ops_widgets.dart';

class FailedLoginsReportPage extends StatefulWidget {
  const FailedLoginsReportPage({super.key});

  @override
  State<FailedLoginsReportPage> createState() => _FailedLoginsReportPageState();
}

class _FailedLoginsReportPageState extends State<FailedLoginsReportPage> {
  static const _pageSize = 40;

  final _service = SystemReportsService(ApiClient());
  final _search = TextEditingController();
  Timer? _debounce;
  bool _loading = true;
  bool _loadingMore = false;
  bool _ready = false;
  String? _error;
  String _query = '';
  int _hours = 24;
  int _total = 0;
  int _failedCount = 0;
  Map<String, dynamic> _byType = {};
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
      final data = await _service.failedLogins(
        hours: _hours,
        limit: _pageSize,
        skip: append ? _items.length : 0,
        search: _query.trim(),
      );
      final raw = adminOpsMapList(data['recent']);
      if (!mounted) return;
      setState(() {
        _items = append ? [..._items, ...raw] : raw;
        _total = adminOpsInt(data['total']) ?? raw.length;
        _failedCount = adminOpsInt(data['failed_count']) ?? _total;
        _byType = adminOpsMap(data['by_type']);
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

  String _eventLabel(String? type) {
    final t = appL10n();
    return switch ((type ?? '').toLowerCase()) {
      'login_password_failed' => t.systemReportEventPasswordFailed,
      'login_failed' => t.systemReportEventLoginFailed,
      'captcha_failed' => t.systemReportEventCaptchaFailed,
      'otp_failed' => t.systemReportEventOtpFailed,
      _ => adminOpsText(type),
    };
  }

  String? _detailText(Object? detail) {
    if (detail == null) return null;
    if (detail is Map) {
      final map = adminOpsMap(detail);
      final parts = [
        map['reason'],
        map['message'],
        map['username'],
        map['email'],
      ].where((e) => e != null && '$e'.trim().isNotEmpty).map((e) => '$e');
      final text = parts.join(' · ');
      return text.isEmpty ? null : text;
    }
    final text = '$detail'.trim();
    return text.isEmpty ? null : text;
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    return AdminCompactScaffold(
      title: t.systemReportFailedLoginsTitle,
      subtitle: t.systemReportFailedLoginsDescription,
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
                  icon: Icons.lock_outline,
                  label: t.systemReportFailedLoginsTitle,
                  value: adminOpsNumber(_failedCount),
                  tone: _failedCount > 0
                      ? AdminOpsTone.danger
                      : AdminOpsTone.success,
                ),
                AdminOpsKpiCard(
                  icon: Icons.schedule,
                  label: t.adminRptPeriodHours,
                  value: adminOpsNumber(_hours),
                ),
              ],
            ),
            const SizedBox(height: 12),
            AdminOpsFilterChips(
              selected: '$_hours',
              onSelected: (value) {
                setState(() => _hours = int.parse(value));
                _load();
              },
              options: [
                (id: '24', label: t.systemReportWindowHours24),
                (id: '168', label: t.systemReportRange7),
                (id: '720', label: t.systemReportRange30),
              ],
            ),
            if (_byType.isNotEmpty)
              AdminOpsSection(
                title: t.adminRptByType,
                child: AdminOpsKpiGrid(
                  children: [
                    for (final entry in _byType.entries)
                      AdminOpsKpiCard(
                        icon: Icons.report_gmailerrorred_outlined,
                        label: _eventLabel(entry.key),
                        value: adminOpsNumber(entry.value),
                        tone: AdminOpsTone.danger,
                      ),
                  ],
                ),
              ),
            const SizedBox(height: 10),
            AdminOpsSearchField(
              controller: _search,
              hint: t.systemReportFailedSearchHint,
              onChanged: _onSearch,
            ),
            AdminOpsSection(
              title: t.adminRptRecent,
              subtitle: t.adminOpsShowingCount('${_items.length}', '$_total'),
              child: _items.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.verified_user_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.systemReportFailedEmpty,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final item in _items)
                          AdminOpsRecordCard(
                            title: _eventLabel('${item['event_type']}'),
                            subtitle: adminOpsDateTime(item['created_at']),
                            meta: [
                              if (item['client_ip'] != null)
                                AdminOpsMeta(
                                  icon: Icons.lan_outlined,
                                  text: '${item['client_ip']}',
                                ),
                              if (item['account_key'] != null)
                                AdminOpsMeta(
                                  icon: Icons.person_outline,
                                  text: '${item['account_key']}',
                                ),
                              if (_detailText(item['detail']) != null)
                                AdminOpsMeta(
                                  icon: Icons.info_outline,
                                  text: _detailText(item['detail'])!,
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
