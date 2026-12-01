import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';

import '../../services/admin_operations_service.dart';
import '../../theme/tokens/extensions.dart';
import 'admin_compact_scaffold.dart';

AdminOperationsService _ops() => AdminOperationsService(ApiClient());

class AdminOperationsHomePage extends StatefulWidget {
  const AdminOperationsHomePage({super.key});

  @override
  State<AdminOperationsHomePage> createState() => _AdminOperationsHomePageState();
}

class _AdminOperationsHomePageState extends State<AdminOperationsHomePage> {
  bool _loading = true;
  String? _error;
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
      final data = await _ops().home();
      if (!mounted) return;
      setState(() => _data = data);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hub = context.settingsHub;
    final outbox = _data['outbox'] as Map? ?? {};
    final auth = _data['auth_24h'] as Map? ?? {};
    final storage = _data['storage'] as Map? ?? {};
    final businesses = _data['businesses'] as Map? ?? {};
    final jobs = _data['scheduled_jobs'] as Map? ?? {};
    final support = _data['support_billing'] as Map? ?? {};
    final superAdmin = ApiClient.getAuthStore()?.isSuperAdmin == true;
    final fileCount = storage['files'];
    final cards = [
      _Stat(
        AppLocalizations.of(context).aAdminOperationsPagesReadyToSend,
        '${outbox['retry_due_now'] ?? '—'}',
        route: superAdmin ? '/user/profile/system-settings/notification-outbox' : null,
      ),
      _Stat(
        AppLocalizations.of(context).aAdminOperationsPagesPendingNotifications,
        '${outbox['pending'] ?? '—'}',
        route: superAdmin ? '/user/profile/system-settings/notification-outbox' : null,
      ),
      _Stat(
        AppLocalizations.of(context).aAdminOperationsPagesFailedSignIns24h,
        '${auth['failed_logins'] ?? '—'}',
        route: '/user/profile/system-settings/reports-failed-logins',
      ),
      _Stat(
        AppLocalizations.of(context).aAdminOperationsPagesStoredFiles,
        '${_bytes(storage['bytes'])}${fileCount == null ? '' : ' · $fileCount'}',
        route: '/user/profile/system-settings/reports-storage',
      ),
      _Stat(
        AppLocalizations.of(context).aAdminOperationsPagesSupportRevenue30Days,
        '${support['revenue'] ?? '—'}',
        route: '/user/profile/system-settings/reports-support-revenue',
      ),
      _Stat(
        AppLocalizations.of(context).aAdminOperationsPagesQuietBusinesses90Days,
        '${businesses['inactive_90d'] ?? '—'}',
        route: '/user/profile/system-settings/reports-inactive-businesses',
      ),
      _Stat(
        AppLocalizations.of(context).aAdminOperationsPagesActiveWorkflowCronJobs,
        '${jobs['workflow_cron'] ?? '—'}',
        route: '/user/profile/system-settings/schedules',
      ),
      _Stat(
        AppLocalizations.of(context).aAdminOperationsPagesScheduledAiEvaluation,
        jobs['ai_eval_enabled'] == true
            ? AppLocalizations.of(context).light
            : AppLocalizations.of(context).basalamReportsOverviewStateOff,
        route: '/user/profile/system-settings/ai-eval',
      ),
    ];
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).systemAdminOpsHomeTitle,
      subtitle: AppLocalizations.of(context).aAdminOperationsPagesQueueSignInStorageAndSchedules,
      actions: [
        IconButton(onPressed: _load, icon: const Icon(Icons.refresh)),
      ],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        child: ListView(
          padding: hub.pagePadding,
          children: [
            for (final card in cards) _statTile(context, card),
            SizedBox(height: hub.listTitleGap),
            Text(
              AppLocalizations.of(context).authContinue,
              style: hub.listTitleStyle(Theme.of(context).textTheme, color: Theme.of(context).colorScheme.onSurface),
            ),
            _statTile(
              context,
              _Stat(
                AppLocalizations.of(context).systemAdminAuditTitle,
                AppLocalizations.of(context).aAdminOperationsPagesConfigurationBackupGiftsRefundsAndThe,
                route: '/user/profile/system-settings/audit-log',
              ),
            ),
            _statTile(
              context,
              _Stat(
                AppLocalizations.of(context).aAdminOperationsPagesWallets,
                AppLocalizations.of(context).aAdminOperationsPagesBalancesAndRefunds,
                route: '/user/profile/system-settings/wallets',
              ),
            ),
            _statTile(
              context,
              _Stat(
                AppLocalizations.of(context).systemAdminHscriptTitle,
                AppLocalizations.of(context).aAdminOperationsPagesCustomReportAudit,
                route: '/user/profile/system-settings/hscript-runs',
              ),
            ),
            _statTile(
              context,
              _Stat(
                AppLocalizations.of(context).systemAdminLicensesTitle,
                AppLocalizations.of(context).aAdminOperationsPagesNext30DaysAndOverdueActive,
                route: '/user/profile/system-settings/license-expiry',
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class AdminAuditLogPage extends StatefulWidget {
  const AdminAuditLogPage({super.key});

  @override
  State<AdminAuditLogPage> createState() => _AdminAuditLogPageState();
}

class _AdminAuditLogPageState extends State<AdminAuditLogPage> {
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _items = [];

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
      final data = await _ops().auditLogs();
      final raw = data['items'];
      if (!mounted) return;
      setState(() {
        _items = raw is List ? raw.map((e) => Map<String, dynamic>.from(e as Map)).toList() : [];
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).systemAdminAuditTitle,
      subtitle: AppLocalizations.of(context).aAdminOperationsPagesConfigurationBackupGiftsRefundsScriptsAnd,
      actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh))],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        child: _recordList(
          context,
          _items,
          titleOf: (item) => _auditActionLabel(context, '${item['action'] ?? ''}'),
          subtitleOf: (item) => _auditSubtitle(context, item),
        ),
      ),
    );
  }
}

class AdminSchedulesPage extends StatefulWidget {
  const AdminSchedulesPage({super.key});

  @override
  State<AdminSchedulesPage> createState() => _AdminSchedulesPageState();
}

class _AdminSchedulesPageState extends State<AdminSchedulesPage> {
  bool _loading = true;
  String? _error;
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
      final data = await _ops().schedules();
      if (!mounted) return;
      setState(() => _data = data);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ai = _data['ai_eval'] as Map? ?? {};
    final workflows = (_data['workflows'] as List? ?? const [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).systemAdminSchedulesTitle,
      subtitle: AppLocalizations.of(context).systemAdminSchedulesDescription,
      actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh))],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        child: ListView(
          padding: context.settingsHub.pagePadding,
          children: [
            _statTile(
              context,
              _Stat(
                AppLocalizations.of(context).aAdminOperationsPagesAiEvaluation,
                ai['enabled'] == true
                    ? '${ai['cron_expression'] ?? '—'} · ${ai['timezone'] ?? ''}'
                    : AppLocalizations.of(context).basalamReportsOverviewStateOff,
                route: '/user/profile/system-settings/ai-eval',
              ),
            ),
            Text(
              AppLocalizations.of(context).aAdminOperationsPagesScheduledWorkflows,
              style: context.settingsHub.listTitleStyle(
                Theme.of(context).textTheme,
                color: Theme.of(context).colorScheme.onSurface,
              ),
            ),
            _recordList(
              context,
              workflows,
              titleOf: (item) => AppLocalizations.of(context).aAdminOperationsPagesP0BusinessP1('${item['name'] ?? 'ورک‌فلو'}', '${item['business_id']}'),
              subtitleOf: (item) => '${item['cron'] ?? '—'} · ${item['timezone'] ?? ''}',
              shrink: true,
            ),
          ],
        ),
      ),
    );
  }
}

class AdminWalletsPage extends StatefulWidget {
  const AdminWalletsPage({super.key});

  @override
  State<AdminWalletsPage> createState() => _AdminWalletsPageState();
}

class _AdminWalletsPageState extends State<AdminWalletsPage> {
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _items = [];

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
      final items = await _ops().wallets();
      if (!mounted) return;
      setState(() => _items = items);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _refund(Map<String, dynamic> wallet) async {
    final txController = TextEditingController();
    final confirmController = TextEditingController();
    final reasonController = TextEditingController();
    final businessId = int.tryParse('${wallet['business_id']}') ?? 0;
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialogContext) {
        var phraseError = '';
        return StatefulBuilder(
          builder: (context, setLocal) {
            return AlertDialog(
              title: Text(AppLocalizations.of(context).aAdminOperationsPagesRefundBusinessP0('${businessId}')),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextField(
                    controller: txController,
                    keyboardType: TextInputType.number,
                    decoration: InputDecoration(
                      labelText: AppLocalizations.of(context).aAdminOperationsPagesTransactionId,
                    ),
                  ),
                  TextField(
                    controller: reasonController,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).reportsBasalamColumnReason),
                  ),
                  TextField(
                    controller: confirmController,
                    decoration: InputDecoration(
                      labelText: AppLocalizations.of(context).aAdminOperationsPagesTypeOrRefund,
                      errorText: phraseError.isEmpty ? null : phraseError,
                    ),
                  ),
                ],
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialogContext, false),
                  child: Text(AppLocalizations.of(context).cancel),
                ),
                FilledButton(
                  onPressed: () {
                    final phrase = confirmController.text.trim();
                    final txId = int.tryParse(txController.text.trim());
                    if (txId == null || txId <= 0) {
                      setLocal(() {
                        phraseError = AppLocalizations.of(context).aAdminOperationsPagesInvalidTransactionId;
                      });
                      return;
                    }
                    if (phrase != 'استرداد' && phrase != 'REFUND') {
                      setLocal(() {
                        phraseError = AppLocalizations.of(context).aAdminOperationsPagesConfirmationMustBeOrRefund;
                      });
                      return;
                    }
                    Navigator.pop(dialogContext, true);
                  },
                  child: Text(AppLocalizations.of(context).submit),
                ),
              ],
            );
          },
        );
      },
    );
    if (ok != true || !mounted) {
      txController.dispose();
      confirmController.dispose();
      reasonController.dispose();
      return;
    }
    try {
      await _ops().refund(
        businessId: businessId,
        transactionId: int.parse(txController.text.trim()),
        confirmation: confirmController.text.trim(),
        reason: reasonController.text.trim(),
      );
      if (!mounted) return;
      SnackBarHelper.showSuccess(
        context,
        message: AppLocalizations.of(context).aAdminOperationsPagesRefundRecorded,
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      txController.dispose();
      confirmController.dispose();
      reasonController.dispose();
    }
  }

  @override
  Widget build(BuildContext context) {
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).aAdminOperationsPagesWallets,
      subtitle: AppLocalizations.of(context).systemAdminWalletsDescription,
      actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh))],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        child: ListView.builder(
          padding: context.settingsHub.pagePadding,
          itemCount: _items.length,
          itemBuilder: (context, index) {
            final item = _items[index];
            return ListTile(
              dense: true,
              title: Text(
                '${item['business_name'] ?? AppLocalizations.of(context).aAdminOperationsPagesBusiness} · ${item['business_id']}',
                style: context.settingsHub.cardTitleStyle(
                  Theme.of(context).textTheme,
                  color: Theme.of(context).colorScheme.onSurface,
                ),
              ),
              subtitle: Text(
                AppLocalizations.of(context).aAdminOperationsPagesAvailableP0PendingP1P2('${item['available_balance']}', '${item['pending_balance']}', '${item['status']}'),
                style: context.settingsHub.cardSubtitleStyle(
                  Theme.of(context).textTheme,
                  color: Theme.of(context).colorScheme.onSurface.withValues(alpha: 0.65),
                ),
              ),
              trailing: ApiClient.getAuthStore()?.isSuperAdmin == true
                  ? TextButton(
                      onPressed: () => _refund(item),
                      child: Text(AppLocalizations.of(context).walletTypeRefund),
                    )
                  : null,
            );
          },
        ),
      ),
    );
  }
}

class AdminHscriptRunsPage extends StatefulWidget {
  const AdminHscriptRunsPage({super.key});

  @override
  State<AdminHscriptRunsPage> createState() => _AdminHscriptRunsPageState();
}

class _AdminHscriptRunsPageState extends State<AdminHscriptRunsPage> {
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _items = [];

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
      final data = await _ops().hscriptRuns();
      final raw = data['items'];
      if (!mounted) return;
      setState(() {
        _items = raw is List ? raw.map((e) => Map<String, dynamic>.from(e as Map)).toList() : [];
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).systemAdminHscriptTitle,
      subtitle: AppLocalizations.of(context).monAllBusinesses,
      actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh))],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        child: _recordList(
          context,
          _items,
          titleOf: (item) => AppLocalizations.of(context).aAdminOperationsPagesBusinessP0ReportP1P2('${item['business_id']}', '${item['report_id']}', '${item['status']}'),
          subtitleOf: (item) =>
              '${item['created_at'] ?? ''} · ${item['duration_ms'] ?? '—'} ms · ${item['error_message'] ?? ''}',
        ),
      ),
    );
  }
}

class AdminLicenseExpiryPage extends StatefulWidget {
  const AdminLicenseExpiryPage({super.key});

  @override
  State<AdminLicenseExpiryPage> createState() => _AdminLicenseExpiryPageState();
}

class _AdminLicenseExpiryPageState extends State<AdminLicenseExpiryPage> {
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _items = [];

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
      final data = await _ops().expiringLicenses();
      final raw = data['items'];
      if (!mounted) return;
      setState(() {
        _items = raw is List ? raw.map((e) => Map<String, dynamic>.from(e as Map)).toList() : [];
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).aAdminOperationsPagesPluginLicenseExpiry,
      subtitle: AppLocalizations.of(context).aAdminOperationsPagesNext30DaysRecentlyExpiredAnd,
      actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh))],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        child: _recordList(
          context,
          _items,
          titleOf: (item) => '${item['plugin_name'] ?? item['plugin_code']} · ${item['business_name']}',
          subtitleOf: (item) =>
              '${item['status']} · ${item['ends_at'] ?? '—'}'
              '${item['expired'] == true ? AppLocalizations.of(context).aAdminOperationsPagesExpired : ''}',
        ),
      ),
    );
  }
}

class AdminSystemReportPage extends StatefulWidget {
  final String title;
  final String subtitle;
  final Future<Map<String, dynamic>> Function(AdminOperationsService ops) load;

  const AdminSystemReportPage({
    super.key,
    required this.title,
    required this.subtitle,
    required this.load,
  });

  @override
  State<AdminSystemReportPage> createState() => _AdminSystemReportPageState();
}

class _AdminSystemReportPageState extends State<AdminSystemReportPage> {
  bool _loading = true;
  String? _error;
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
      final data = await widget.load(_ops());
      if (!mounted) return;
      setState(() => _data = data);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scalars = <_Stat>[];
    final lists = <({String key, List<Map<String, dynamic>> rows, int total})>[];
    _data.forEach((key, value) {
      if (value is List) {
        final rows = value.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList();
        if (rows.isNotEmpty) {
          lists.add((
            key: key,
            rows: rows.length > 20 ? rows.sublist(0, 20) : rows,
            total: rows.length,
          ));
        }
        return;
      }
      if (value is Map) {
        final flat = value.entries.every((e) => e.value is! Map && e.value is! List);
        if (flat) {
          for (final entry in value.entries) {
            scalars.add(_Stat('$key.${entry.key}', _formatStatValue('$key.${entry.key}', entry.value)));
          }
        }
        return;
      }
      if (value == null) return;
      scalars.add(_Stat(key, _formatStatValue(key, value)));
    });
    return AdminCompactScaffold(
      title: widget.title,
      subtitle: widget.subtitle,
      backFallback: '/user/profile/system-settings/reports',
      actions: [IconButton(onPressed: _load, tooltip: AppLocalizations.of(context).workflowRefresh, icon: const Icon(Icons.refresh, size: 20))],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        child: ListView(
          padding: context.settingsHub.pagePadding,
          children: [
            for (final stat in scalars)
              _statTile(context, _Stat(_reportLabel(context, stat.label), stat.value)),
            for (final group in lists) ...[
              SizedBox(height: context.settingsHub.listTitleGap),
              Text(
                _reportLabel(context, group.key),
                style: context.settingsHub.listTitleStyle(
                  Theme.of(context).textTheme,
                  color: Theme.of(context).colorScheme.onSurface,
                ),
              ),
              _recordList(
                context,
                group.rows,
                titleOf: (item) => item.values.take(2).map((v) => '$v').join(' · '),
                subtitleOf: (item) => item.entries
                    .map((e) => '${_reportLabel(context, e.key)}: ${_formatStatValue(e.key, e.value)}')
                    .join(' · '),
                shrink: true,
              ),
              if (group.total > group.rows.length)
                Padding(
                  padding: const EdgeInsets.only(top: 4, bottom: 8),
                  child: Text(
                    AppLocalizations.of(context).aAdminOperationsPagesP0OfP1('${group.rows.length}', '${group.total}'),
                    style: context.settingsHub.cardSubtitleStyle(
                      Theme.of(context).textTheme,
                      color: Theme.of(context).colorScheme.onSurfaceVariant,
                    ),
                  ),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

class NotificationOutboxAdminPage extends StatefulWidget {
  const NotificationOutboxAdminPage({super.key});

  @override
  State<NotificationOutboxAdminPage> createState() => _NotificationOutboxAdminPageState();
}

class _NotificationOutboxAdminPageState extends State<NotificationOutboxAdminPage> {
  bool _loading = true;
  String? _error;
  Map<String, dynamic> _summary = {};
  final _phrase = TextEditingController();
  final _eventKey = TextEditingController();
  final _note = TextEditingController();
  bool _running = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _phrase.dispose();
    _eventKey.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await _ops().outboxSummary();
      if (!mounted) return;
      setState(() => _summary = data);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _abandon() async {
    final expected = '${_summary['abandon_confirm_phrase'] ?? ''}'.trim();
    final typed = _phrase.text.trim();
    if (expected.isEmpty || typed != expected) {
      SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).aAdminOperationsPagesTypeTheServerConfirmationPhraseExactly,
      );
      return;
    }
    setState(() => _running = true);
    try {
      final result = await _ops().abandonOutbox(
        confirmPhrase: _phrase.text.trim(),
        eventKey: _eventKey.text.trim(),
        adminNote: _note.text.trim(),
      );
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: '${AppLocalizations.of(context).aAdminOperationsPagesAbandoned}: ${result['abandoned_count'] ?? result}');
      _phrase.clear();
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _running = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final phrase = '${_summary['abandon_confirm_phrase'] ?? ''}';
    final retry = _summary['retry_queue'] as Map? ?? {};
    final pending = _summary['pending'] as Map? ?? {};
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).systemAdminOutboxTitle,
      subtitle: AppLocalizations.of(context).aAdminOperationsPagesSuperAdminOnlyAbandonRequiresThe,
      actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh))],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: _load,
        child: ListView(
          padding: context.settingsHub.pagePadding,
          children: [
            _statTile(
              context,
              _Stat(AppLocalizations.of(context).aAdminOperationsPagesReadyToRetry, '${retry['failed_due_now'] ?? '—'}'),
            ),
            _statTile(
              context,
              _Stat(AppLocalizations.of(context).pending, '${pending['all_channels'] ?? '—'}'),
            ),
            Text(
              AppLocalizations.of(context).aAdminOperationsPagesServerConfirmationPhraseP0('${phrase}'),
              style: context.settingsHub.cardSubtitleStyle(
                Theme.of(context).textTheme,
                color: Theme.of(context).colorScheme.error,
              ),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _phrase,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).bizListConfirmationPhrase,
                isDense: true,
              ),
            ),
            TextField(
              controller: _eventKey,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).aAdminOperationsPagesEventKeyOptional,
                isDense: true,
              ),
            ),
            TextField(
              controller: _note,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).loanFacilityFieldNotes,
                isDense: true,
              ),
            ),
            const SizedBox(height: 8),
            FilledButton(
              onPressed: _running ? null : _abandon,
              child: Text(
                _running
                    ? AppLocalizations.of(context).aiSubagentStatusRunning
                    : AppLocalizations.of(context).aAdminOperationsPagesAbandonMatchingRows,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class AiOpsMetricsBanner extends StatefulWidget {
  const AiOpsMetricsBanner({super.key});

  @override
  State<AiOpsMetricsBanner> createState() => _AiOpsMetricsBannerState();
}

class _AiOpsMetricsBannerState extends State<AiOpsMetricsBanner> {
  String _text = '';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final data = await _ops().aiOpsMetrics();
      if (!mounted) return;
      setState(() {
        _text = AppLocalizations.of(context).aAdminOperationsPagesReasoningLanguageMismatchP0ToolErrors('${data['reasoning_language_mismatch'] ?? 0}', '${data['tool_error'] ?? 0}');
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _text = ErrorExtractor.forContext(e, context));
    }
  }

  @override
  Widget build(BuildContext context) {
    final value = _text.isEmpty
        ? AppLocalizations.of(context).aAdminOperationsPagesLoading
        : _text;
    return _statTile(context, _Stat(AppLocalizations.of(context).aAdminOperationsPagesThisProcess, value));
  }
}

class _Stat {
  final String label;
  final String value;
  final String? route;
  const _Stat(this.label, this.value, {this.route});
}

Widget _statTile(BuildContext context, _Stat stat) {
  final theme = Theme.of(context);
  final hub = context.settingsHub;
  final rtl = Directionality.of(context) == TextDirection.rtl;
  return ListTile(
    dense: true,
    contentPadding: EdgeInsets.zero,
    onTap: stat.route == null ? null : () => context.push(stat.route!),
    title: Text(stat.label, style: hub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface)),
    subtitle: Text(stat.value, style: hub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurface.withValues(alpha: 0.7))),
    trailing: stat.route == null
        ? null
        : Icon(rtl ? Icons.chevron_left : Icons.chevron_right, size: 18),
  );
}

Widget _recordList(
  BuildContext context,
  List<Map<String, dynamic>> items, {
  required String Function(Map<String, dynamic>) titleOf,
  required String Function(Map<String, dynamic>) subtitleOf,
  bool shrink = false,
}) {
  if (items.isEmpty) {
    return Padding(
      padding: const EdgeInsets.all(12),
      child: Text(AppLocalizations.of(context).aAdminOperationsPagesNothingToShow),
    );
  }
  final list = ListView.separated(
    shrinkWrap: shrink,
    physics: shrink ? const NeverScrollableScrollPhysics() : null,
    itemCount: items.length,
    separatorBuilder: (_, __) => const Divider(height: 1),
    itemBuilder: (context, index) {
      final item = items[index];
      final hub = context.settingsHub;
      final theme = Theme.of(context);
      return ListTile(
        dense: true,
        title: Text(
          titleOf(item),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: hub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
        ),
        subtitle: Text(
          subtitleOf(item),
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          style: hub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurface.withValues(alpha: 0.65)),
        ),
      );
    },
  );
  if (shrink) return list;
  return list;
}

String _formatStatValue(String key, Object? value) {
  if (key == 'bytes' || key.endsWith('.bytes') || key == 'total_bytes') {
    return _bytes(value);
  }
  return '${value ?? '—'}';
}

String _auditSubtitle(BuildContext context, Map<String, dynamic> item) {
  final who = item['actor_name'] ?? item['actor_user_id'] ?? '—';
  final base = '${item['created_at'] ?? ''} · $who · ${item['summary'] ?? ''}';
  final meta = item['metadata'];
  if (meta is! Map) return base;
  final fields = meta['fields'];
  final names = fields is List
      ? fields.map((e) => '$e').where((e) => e.isNotEmpty).join(', ')
      : '';
  final keyChanged = meta['api_key_changed'] == true
      ? AppLocalizations.of(context).aAdminOperationsPagesKeyChanged
      : '';
  final extra = [names, keyChanged].where((part) => part.isNotEmpty).join(' · ');
  if (extra.isEmpty) return base;
  return '$base · $extra';
}

String _auditActionLabel(BuildContext context, String action) {
  final t = AppLocalizations.of(context);
  return switch (action) {
    'system_configuration.update' => t.adminAuditSystemConfigurationUpdate,
    'database.backup' => t.adminAuditDatabaseBackup,
    'database.restore' => t.adminAuditDatabaseRestore,
    'wallet.gift' => t.adminAuditWalletGift,
    'wallet.refund' => t.adminAuditWalletRefund,
    'admin_script.run' => t.adminAuditAdminScriptRun,
    'legacy_import.run' => t.adminAuditLegacyImportRun,
    'notifications.outbox_abandon' => t.adminAuditNotificationsOutboxAbandon,
    'notifications.channels_update' => t.adminAuditNotificationsChannelsUpdate,
    'ai.credential_update' => t.adminAuditAiCredentialUpdate,
    _ => action,
  };
}

String _reportLabel(BuildContext context, String key) {
  final t = AppLocalizations.of(context);
  String one(String part) => switch (part) {
        'revenue' => t.adminRptRevenue,
        'paid_count' => t.adminRptPaidCount,
        'failed_count' => t.adminRptFailedCount,
        'awaiting_payment_count' => t.adminRptAwaitingPaymentCount,
        'success_rate_pct' => t.adminRptSuccessRatePct,
        'active_subscriptions' => t.adminRptActiveSubscriptions,
        'active_only' => t.adminRptActiveOnly,
        'grace_subscriptions' => t.adminRptGraceSubscriptions,
        'expiring_in_7_days' => t.adminRptExpiringIn7Days,
        'approximate_mrr' => t.adminRptApproximateMrr,
        'total_bytes' => t.adminRptTotalBytes,
        'period_hours' => t.adminRptPeriodHours,
        'days' => t.adminRptDays,
        'date_from' => t.adminRptDateFrom,
        'date_to' => t.adminRptDateTo,
        'items' => t.adminRptItems,
        'recent' => t.adminRptRecent,
        'revenue_by_plan' => t.adminRptRevenueByPlan,
        'revenue_by_gateway' => t.adminRptRevenueByGateway,
        'subscriptions_by_plan' => t.adminRptSubscriptionsByPlan,
        'timeseries' => t.adminRptTimeseries,
        'by_type' => t.adminRptByType,
        _ => part,
      };
  if (key.contains('.')) {
    return key.split('.').map(one).join(' · ');
  }
  return one(key);
}

String _bytes(Object? value) {
  if (value == null) return '—';
  final n = value is num ? value.toDouble() : double.tryParse('$value');
  if (n == null) return '—';
  if (n >= 1024 * 1024 * 1024) return '${(n / (1024 * 1024 * 1024)).toStringAsFixed(1)} GB';
  if (n >= 1024 * 1024) return '${(n / (1024 * 1024)).toStringAsFixed(1)} MB';
  if (n >= 1024) return '${(n / 1024).toStringAsFixed(1)} KB';
  return '${n.toStringAsFixed(0)} B';
}
