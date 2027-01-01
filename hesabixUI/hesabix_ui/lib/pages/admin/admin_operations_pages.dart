import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';

import '../../services/admin_operations_service.dart';
import 'admin_compact_scaffold.dart';
import 'ops/admin_ops_widgets.dart';

AdminOperationsService _ops() => AdminOperationsService(ApiClient());

bool _isSuperAdmin() => ApiClient.getAuthStore()?.isSuperAdmin == true;

class AdminOperationsHomePage extends StatefulWidget {
  const AdminOperationsHomePage({super.key});

  @override
  State<AdminOperationsHomePage> createState() =>
      _AdminOperationsHomePageState();
}

class _AdminOperationsHomePageState extends State<AdminOperationsHomePage> {
  bool _loading = true;
  bool _ready = false;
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

  void _open(String route) => context.push(route);

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final outbox = adminOpsMap(_data['outbox']);
    final auth = adminOpsMap(_data['auth_24h']);
    final storage = adminOpsMap(_data['storage']);
    final businesses = adminOpsMap(_data['businesses']);
    final jobs = adminOpsMap(_data['scheduled_jobs']);
    final support = adminOpsMap(_data['support_billing']);
    final superAdmin = _isSuperAdmin();
    final retryDue = adminOpsInt(outbox['retry_due_now']) ?? 0;
    final pending = adminOpsInt(outbox['pending']) ?? 0;
    final failedLogins = adminOpsInt(auth['failed_logins']) ?? 0;
    final quiet = adminOpsInt(businesses['inactive_90d']) ?? 0;
    final fileCount = adminOpsInt(storage['files']);
    final aiOn = jobs['ai_eval_enabled'] == true;

    final alerts = <Widget>[
      if (superAdmin && retryDue > 0)
        AdminOpsAlertBanner(
          icon: Icons.outgoing_mail,
          title: t.adminOpsAttentionOutbox('$retryDue'),
          body: t.adminOpsAttentionOutboxBody,
          actionLabel: t.adminOpsOpen,
          onAction: () =>
              _open('/user/profile/system-settings/notification-outbox'),
        ),
      if (failedLogins > 0)
        AdminOpsAlertBanner(
          icon: Icons.lock_outline,
          title: t.adminOpsAttentionLogins('$failedLogins'),
          body: t.adminOpsAttentionLoginsBody,
          tone: AdminOpsTone.danger,
          actionLabel: t.adminOpsOpen,
          onAction: () =>
              _open('/user/profile/system-settings/reports-failed-logins'),
        ),
    ];

    return AdminCompactScaffold(
      title: t.systemAdminOpsHomeTitle,
      subtitle: t.adminOpsHomeSubtitle,
      actions: [
        IconButton(
          tooltip: t.workflowRefresh,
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
            if (alerts.isEmpty)
              AdminOpsAlertBanner(
                icon: Icons.check_circle_outline,
                title: t.adminOpsAllClear,
                body: t.adminOpsAllClearBody,
                tone: AdminOpsTone.success,
              )
            else
              ...alerts,
            AdminOpsSection(
              title: t.adminOpsLiveStatus,
              subtitle: t.adminOpsLiveStatusHint,
              child: AdminOpsKpiGrid(
                children: [
                  AdminOpsKpiCard(
                    icon: Icons.replay,
                    label: t.aAdminOperationsPagesReadyToSend,
                    value: adminOpsNumber(outbox['retry_due_now']),
                    hint: t.adminOpsKpiRetryHint,
                    tone: retryDue > 0
                        ? AdminOpsTone.warning
                        : AdminOpsTone.success,
                    onTap: superAdmin
                        ? () => _open(
                            '/user/profile/system-settings/notification-outbox',
                          )
                        : null,
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.notifications_paused_outlined,
                    label: t.aAdminOperationsPagesPendingNotifications,
                    value: adminOpsNumber(outbox['pending']),
                    hint: t.adminOpsKpiPendingHint,
                    tone: pending > 0
                        ? AdminOpsTone.info
                        : AdminOpsTone.neutral,
                    onTap: superAdmin
                        ? () => _open(
                            '/user/profile/system-settings/notification-outbox',
                          )
                        : null,
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.lock_outline,
                    label: t.aAdminOperationsPagesFailedSignIns24h,
                    value: adminOpsNumber(auth['failed_logins']),
                    hint: t.adminOpsKpiLoginsHint,
                    tone: failedLogins > 0
                        ? AdminOpsTone.danger
                        : AdminOpsTone.success,
                    onTap: () => _open(
                      '/user/profile/system-settings/reports-failed-logins',
                    ),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.folder_outlined,
                    label: t.aAdminOperationsPagesStoredFiles,
                    value: adminOpsBytes(storage['bytes']),
                    hint: fileCount == null
                        ? t.adminOpsKpiStorageHint
                        : t.adminOpsFilesCount('$fileCount'),
                    onTap: () =>
                        _open('/user/profile/system-settings/reports-storage'),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.payments_outlined,
                    label: t.aAdminOperationsPagesSupportRevenue30Days,
                    value: adminOpsNumber(support['revenue'], decimals: 0),
                    hint: t.adminOpsKpiRevenueHint,
                    tone: AdminOpsTone.success,
                    onTap: () => _open(
                      '/user/profile/system-settings/reports-support-revenue',
                    ),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.business_outlined,
                    label: t.aAdminOperationsPagesQuietBusinesses90Days,
                    value: adminOpsNumber(businesses['inactive_90d']),
                    hint: t.adminOpsKpiQuietHint,
                    tone: quiet > 0
                        ? AdminOpsTone.warning
                        : AdminOpsTone.success,
                    onTap: () => _open(
                      '/user/profile/system-settings/reports-inactive-businesses',
                    ),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.account_tree_outlined,
                    label: t.aAdminOperationsPagesActiveWorkflowCronJobs,
                    value: adminOpsNumber(jobs['workflow_cron']),
                    hint: t.adminOpsKpiWorkflowHint,
                    onTap: () =>
                        _open('/user/profile/system-settings/schedules'),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.science_outlined,
                    label: t.aAdminOperationsPagesScheduledAiEvaluation,
                    value: aiOn ? t.adminOpsOn : t.adminOpsOff,
                    hint: t.adminOpsKpiAiEvalHint,
                    tone: aiOn ? AdminOpsTone.success : AdminOpsTone.neutral,
                    onTap: () => _open('/user/profile/system-settings/ai-eval'),
                  ),
                ],
              ),
            ),
            AdminOpsSection(
              title: t.adminOpsShortcuts,
              subtitle: t.adminOpsShortcutsHint,
              child: AdminOpsShortcutGrid(
                children: [
                  AdminOpsShortcutCard(
                    icon: Icons.fact_check_outlined,
                    title: t.systemAdminAuditTitle,
                    subtitle: t.systemAdminAuditDescription,
                    color: const Color(0xFF455A64),
                    onTap: () =>
                        _open('/user/profile/system-settings/audit-log'),
                  ),
                  AdminOpsShortcutCard(
                    icon: Icons.schedule_outlined,
                    title: t.systemAdminSchedulesTitle,
                    subtitle: t.systemAdminSchedulesDescription,
                    color: const Color(0xFF00838F),
                    onTap: () =>
                        _open('/user/profile/system-settings/schedules'),
                  ),
                  AdminOpsShortcutCard(
                    icon: Icons.account_balance_outlined,
                    title: t.systemAdminWalletsTitle,
                    subtitle: t.systemAdminWalletsDescription,
                    color: const Color(0xFF00695C),
                    onTap: () => _open('/user/profile/system-settings/wallets'),
                  ),
                  AdminOpsShortcutCard(
                    icon: Icons.code_outlined,
                    title: t.systemAdminHscriptTitle,
                    subtitle: t.systemAdminHscriptDescription,
                    color: const Color(0xFF5E35B1),
                    onTap: () =>
                        _open('/user/profile/system-settings/hscript-runs'),
                  ),
                  AdminOpsShortcutCard(
                    icon: Icons.event_busy_outlined,
                    title: t.systemAdminLicensesTitle,
                    subtitle: t.systemAdminLicensesDescription,
                    color: const Color(0xFFEF6C00),
                    onTap: () =>
                        _open('/user/profile/system-settings/license-expiry'),
                  ),
                  if (superAdmin)
                    AdminOpsShortcutCard(
                      icon: Icons.sms_failed_outlined,
                      title: t.systemAdminOutboxTitle,
                      subtitle: t.systemAdminOutboxDescription,
                      color: const Color(0xFFC62828),
                      onTap: () => _open(
                        '/user/profile/system-settings/notification-outbox',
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

class AdminAuditLogPage extends StatefulWidget {
  const AdminAuditLogPage({super.key});

  @override
  State<AdminAuditLogPage> createState() => _AdminAuditLogPageState();
}

class _AdminAuditLogPageState extends State<AdminAuditLogPage> {
  static const _pageSize = 50;
  bool _loading = true;
  bool _ready = false;
  bool _loadingMore = false;
  String? _error;
  String _action = '';
  String _query = '';
  int _total = 0;
  List<Map<String, dynamic>> _items = [];
  final _search = TextEditingController();

  static const _actions = [
    'system_configuration.update',
    'database.backup',
    'database.restore',
    'wallet.gift',
    'wallet.refund',
    'admin_script.run',
    'legacy_import.run',
    'notifications.outbox_abandon',
    'notifications.channels_update',
    'ai.credential_update',
  ];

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
      final data = await _ops().auditLogs(
        action: _action.isEmpty ? null : _action,
        skip: append ? _items.length : 0,
        take: _pageSize,
      );
      final raw = adminOpsMapList(data['items']);
      if (!mounted) return;
      setState(() {
        _total = adminOpsInt(data['total']) ?? raw.length;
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

  List<Map<String, dynamic>> get _visible {
    final q = _query.trim().toLowerCase();
    if (q.isEmpty) return _items;
    return _items.where((item) {
      final hay = [
        item['action'],
        item['summary'],
        item['actor_name'],
        item['actor_user_id'],
        item['client_ip'],
        item['target_type'],
        item['target_id'],
      ].map((e) => '$e'.toLowerCase()).join(' ');
      return hay.contains(q);
    }).toList();
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final visible = _visible;
    return AdminCompactScaffold(
      title: t.systemAdminAuditTitle,
      subtitle: t.systemAdminAuditDescription,
      backFallback: '/user/profile/system-settings/operations',
      actions: [
        IconButton(
          tooltip: t.workflowRefresh,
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
            AdminOpsSearchField(
              controller: _search,
              hint: t.adminOpsAuditSearchHint,
              onChanged: (value) => setState(() => _query = value),
            ),
            const SizedBox(height: 10),
            AdminOpsFilterChips(
              selected: _action,
              onSelected: (value) {
                setState(() => _action = value);
                _load();
              },
              options: [
                (id: '', label: t.adminOpsAll),
                for (final action in _actions)
                  (id: action, label: _auditActionLabel(action)),
              ],
            ),
            AdminOpsSection(
              title: t.adminOpsAuditTimeline,
              subtitle: t.adminOpsShowingCount('${visible.length}', '$_total'),
              child: visible.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.fact_check_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.adminOpsAuditEmptyBody,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final item in visible) _auditCard(context, item),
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

class AdminSchedulesPage extends StatefulWidget {
  const AdminSchedulesPage({super.key});

  @override
  State<AdminSchedulesPage> createState() => _AdminSchedulesPageState();
}

class _AdminSchedulesPageState extends State<AdminSchedulesPage> {
  bool _loading = true;
  bool _ready = false;
  String? _error;
  Map<String, dynamic> _data = {};
  String _query = '';
  final _search = TextEditingController();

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
      final data = await _ops().schedules();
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

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final ai = adminOpsMap(_data['ai_eval']);
    final workflows = adminOpsMapList(_data['workflows']);
    final q = _query.trim().toLowerCase();
    final visible = q.isEmpty
        ? workflows
        : workflows.where((item) {
            final hay = [
              item['name'],
              item['business_id'],
              item['cron'],
              item['timezone'],
            ].map((e) => '$e'.toLowerCase()).join(' ');
            return hay.contains(q);
          }).toList();
    final aiOn = ai['enabled'] == true;

    return AdminCompactScaffold(
      title: t.systemAdminSchedulesTitle,
      subtitle: t.systemAdminSchedulesDescription,
      backFallback: '/user/profile/system-settings/operations',
      actions: [
        IconButton(
          tooltip: t.workflowRefresh,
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
            AdminOpsRecordCard(
              leading: Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.primary
                      .withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(
                  Icons.science_outlined,
                  color: Theme.of(context).colorScheme.primary,
                ),
              ),
              title: t.aAdminOperationsPagesAiEvaluation,
              subtitle: t.adminOpsSchedulesAiHint,
              chips: [
                AdminOpsStatusChip(
                  label: aiOn ? t.adminOpsOn : t.adminOpsOff,
                  tone: aiOn ? AdminOpsTone.success : AdminOpsTone.neutral,
                ),
              ],
              meta: [
                AdminOpsMeta(
                  icon: Icons.schedule,
                  text: adminOpsText(ai['cron_expression']),
                ),
                AdminOpsMeta(
                  icon: Icons.public,
                  text: adminOpsText(ai['timezone'], fallback: 'Asia/Tehran'),
                ),
              ],
              trailing: TextButton(
                onPressed: () =>
                    context.push('/user/profile/system-settings/ai-eval'),
                child: Text(t.adminOpsConfigure),
              ),
            ),
            AdminOpsSection(
              title: t.aAdminOperationsPagesScheduledWorkflows,
              subtitle: t.adminOpsShowingCount(
                '${visible.length}',
                '${workflows.length}',
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  AdminOpsSearchField(
                    controller: _search,
                    hint: t.adminOpsSchedulesSearchHint,
                    onChanged: (value) => setState(() => _query = value),
                  ),
                  const SizedBox(height: 10),
                  if (visible.isEmpty)
                    AdminOpsEmptyState(
                      icon: Icons.account_tree_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.adminOpsSchedulesEmptyBody,
                    )
                  else
                    for (final item in visible)
                      AdminOpsRecordCard(
                        title: adminOpsText(
                          item['name'],
                          fallback: t.adminOpsUntitledWorkflow,
                        ),
                        subtitle: t.adminOpsBusinessId(
                          '${item['business_id'] ?? '—'}',
                        ),
                        chips: [
                          AdminOpsStatusChip(
                            label: t.adminOpsOn,
                            tone: AdminOpsTone.success,
                          ),
                        ],
                        meta: [
                          AdminOpsMeta(
                            icon: Icons.schedule,
                            text: adminOpsText(item['cron']),
                          ),
                          AdminOpsMeta(
                            icon: Icons.public,
                            text: adminOpsText(
                              item['timezone'],
                              fallback: 'Asia/Tehran',
                            ),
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

class AdminWalletsPage extends StatefulWidget {
  const AdminWalletsPage({super.key});

  @override
  State<AdminWalletsPage> createState() => _AdminWalletsPageState();
}

class _AdminWalletsPageState extends State<AdminWalletsPage> {
  bool _loading = true;
  bool _ready = false;
  String? _error;
  String _query = '';
  List<Map<String, dynamic>> _items = [];
  final _search = TextEditingController();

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
      final items = await _ops().wallets();
      if (!mounted) return;
      setState(() {
        _items = items;
        _ready = true;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  List<Map<String, dynamic>> get _visible {
    final q = _query.trim().toLowerCase();
    if (q.isEmpty) return _items;
    return _items.where((item) {
      final hay = [
        item['business_name'],
        item['business_id'],
        item['status'],
        item['id'],
      ].map((e) => '$e'.toLowerCase()).join(' ');
      return hay.contains(q);
    }).toList();
  }

  Future<void> _refund(Map<String, dynamic> wallet) async {
    final txController = TextEditingController();
    final confirmController = TextEditingController();
    final reasonController = TextEditingController();
    final businessId = int.tryParse('${wallet['business_id']}') ?? 0;
    final name = adminOpsText(
      wallet['business_name'],
      fallback: '#$businessId',
    );
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialogContext) {
        var phraseError = '';
        return StatefulBuilder(
          builder: (context, setLocal) {
            final t = appL10n();
            return AlertDialog(
              title: Text(t.adminOpsRefundTitle(name)),
              content: SizedBox(
                width: 420,
                child: SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(t.adminOpsRefundHint),
                      const SizedBox(height: 12),
                      AdminOpsKeyValue(
                        label: t.adminOpsAvailable,
                        value: adminOpsNumber(
                          wallet['available_balance'],
                          decimals: 0,
                        ),
                      ),
                      AdminOpsKeyValue(
                        label: t.adminOpsPendingBalance,
                        value: adminOpsNumber(
                          wallet['pending_balance'],
                          decimals: 0,
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: txController,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(
                          labelText: t.aAdminOperationsPagesTransactionId,
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: reasonController,
                        decoration: InputDecoration(
                          labelText: t.reportsBasalamColumnReason,
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: confirmController,
                        decoration: InputDecoration(
                          labelText: t.aAdminOperationsPagesTypeOrRefund,
                          errorText: phraseError.isEmpty ? null : phraseError,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialogContext, false),
                  child: Text(t.cancel),
                ),
                FilledButton(
                  onPressed: () {
                    final phrase = confirmController.text.trim();
                    final txId = int.tryParse(txController.text.trim());
                    if (txId == null || txId <= 0) {
                      setLocal(
                        () => phraseError =
                            t.aAdminOperationsPagesInvalidTransactionId,
                      );
                      return;
                    }
                    if (phrase != 'استرداد' && phrase != 'REFUND') {
                      setLocal(
                        () => phraseError =
                            t.aAdminOperationsPagesConfirmationMustBeOrRefund,
                      );
                      return;
                    }
                    Navigator.pop(dialogContext, true);
                  },
                  child: Text(t.walletTypeRefund),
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
        message: appL10n().aAdminOperationsPagesRefundRecorded,
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    } finally {
      txController.dispose();
      confirmController.dispose();
      reasonController.dispose();
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final visible = _visible;
    final available = _items.fold<double>(
      0,
      (sum, item) => sum + (adminOpsDouble(item['available_balance']) ?? 0),
    );
    final pending = _items.fold<double>(
      0,
      (sum, item) => sum + (adminOpsDouble(item['pending_balance']) ?? 0),
    );
    return AdminCompactScaffold(
      title: t.systemAdminWalletsTitle,
      subtitle: t.systemAdminWalletsDescription,
      actions: [
        IconButton(
          tooltip: t.workflowRefresh,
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
                  icon: Icons.account_balance_wallet_outlined,
                  label: t.adminOpsWalletCountLabel,
                  value: adminOpsNumber(_items.length),
                ),
                AdminOpsKpiCard(
                  icon: Icons.savings_outlined,
                  label: t.adminOpsAvailable,
                  value: adminOpsNumber(available, decimals: 0),
                  tone: AdminOpsTone.success,
                ),
                AdminOpsKpiCard(
                  icon: Icons.lock_clock_outlined,
                  label: t.adminOpsPendingBalance,
                  value: adminOpsNumber(pending, decimals: 0),
                  tone: pending > 0
                      ? AdminOpsTone.warning
                      : AdminOpsTone.neutral,
                ),
              ],
            ),
            const SizedBox(height: 12),
            AdminOpsSearchField(
              controller: _search,
              hint: t.adminOpsWalletsSearchHint,
              onChanged: (value) => setState(() => _query = value),
            ),
            AdminOpsSection(
              title: t.systemAdminWalletsTitle,
              subtitle: t.adminOpsShowingCount(
                '${visible.length}',
                '${_items.length}',
              ),
              child: visible.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.account_balance_wallet_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.adminOpsWalletsEmptyBody,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final item in visible)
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
                            chips: [
                              AdminOpsStatusChip(
                                label: adminOpsText(item['status']),
                                tone: adminOpsStatusTone('${item['status']}'),
                              ),
                            ],
                            meta: [
                              AdminOpsMeta(
                                icon: Icons.savings_outlined,
                                text:
                                    '${t.adminOpsAvailable}: ${adminOpsNumber(item['available_balance'], decimals: 0)}',
                              ),
                              AdminOpsMeta(
                                icon: Icons.lock_clock_outlined,
                                text:
                                    '${t.adminOpsPendingBalance}: ${adminOpsNumber(item['pending_balance'], decimals: 0)}',
                              ),
                            ],
                            trailing: _isSuperAdmin()
                                ? TextButton(
                                    onPressed: () => _refund(item),
                                    child: Text(t.walletTypeRefund),
                                  )
                                : null,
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

class AdminHscriptRunsPage extends StatefulWidget {
  const AdminHscriptRunsPage({super.key});

  @override
  State<AdminHscriptRunsPage> createState() => _AdminHscriptRunsPageState();
}

class _AdminHscriptRunsPageState extends State<AdminHscriptRunsPage> {
  static const _pageSize = 80;
  bool _loading = true;
  bool _ready = false;
  bool _loadingMore = false;
  String? _error;
  String _status = '';
  String _query = '';
  int _total = 0;
  List<Map<String, dynamic>> _items = [];
  final _search = TextEditingController();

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
      final data = await _ops().hscriptRuns(
        status: _status.isEmpty ? null : _status,
        skip: append ? _items.length : 0,
        take: _pageSize,
      );
      if (!mounted) return;
      final raw = adminOpsMapList(data['items']);
      setState(() {
        _items = append ? [..._items, ...raw] : raw;
        _total = adminOpsInt(data['total']) ?? _items.length;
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

  List<Map<String, dynamic>> get _visible {
    final q = _query.trim().toLowerCase();
    if (q.isEmpty) return _items;
    return _items.where((item) {
      final hay = [
        item['business_id'],
        item['report_id'],
        item['status'],
        item['error_message'],
        item['error_code'],
      ].map((e) => '$e'.toLowerCase()).join(' ');
      return hay.contains(q);
    }).toList();
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final visible = _visible;
    return AdminCompactScaffold(
      title: t.systemAdminHscriptTitle,
      subtitle: t.systemAdminHscriptDescription,
      actions: [
        IconButton(
          tooltip: t.workflowRefresh,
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
            AdminOpsSearchField(
              controller: _search,
              hint: t.adminOpsHscriptSearchHint,
              onChanged: (value) => setState(() => _query = value),
            ),
            const SizedBox(height: 10),
            AdminOpsFilterChips(
              selected: _status,
              onSelected: (value) {
                setState(() => _status = value);
                _load();
              },
              options: [
                (id: '', label: t.adminOpsAll),
                (id: 'success', label: t.adminOpsSucceeded),
                (id: 'error', label: t.adminOpsFailed),
              ],
            ),
            AdminOpsSection(
              title: t.systemAdminHscriptTitle,
              subtitle: t.adminOpsShowingCount('${visible.length}', '$_total'),
              child: visible.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.code_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.adminOpsHscriptEmptyBody,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final item in visible)
                          AdminOpsRecordCard(
                            title: t.adminOpsHscriptRunTitle(
                              '${item['report_id'] ?? '—'}',
                              '${item['business_id'] ?? '—'}',
                            ),
                            subtitle: adminOpsText(
                              item['error_message'],
                              fallback: '',
                            ),
                            chips: [
                              AdminOpsStatusChip(
                                label: adminOpsText(item['status']),
                                tone: adminOpsStatusTone('${item['status']}'),
                              ),
                              if (item['is_preview'] == true)
                                AdminOpsStatusChip(
                                  label: t.adminOpsPreview,
                                  tone: AdminOpsTone.info,
                                ),
                            ],
                            meta: [
                              AdminOpsMeta(
                                icon: Icons.timer_outlined,
                                text: '${adminOpsText(item['duration_ms'])} ms',
                              ),
                              AdminOpsMeta(
                                icon: Icons.schedule,
                                text: adminOpsDateTime(item['created_at']),
                              ),
                              if (item['error_code'] != null)
                                AdminOpsMeta(
                                  icon: Icons.error_outline,
                                  text: '${item['error_code']}',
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

class AdminLicenseExpiryPage extends StatefulWidget {
  const AdminLicenseExpiryPage({super.key});

  @override
  State<AdminLicenseExpiryPage> createState() => _AdminLicenseExpiryPageState();
}

class _AdminLicenseExpiryPageState extends State<AdminLicenseExpiryPage> {
  bool _loading = true;
  bool _ready = false;
  String? _error;
  String _filter = 'all';
  String _query = '';
  List<Map<String, dynamic>> _items = [];
  final _search = TextEditingController();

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
      final data = await _ops().expiringLicenses();
      if (!mounted) return;
      setState(() {
        _items = adminOpsMapList(data['items']);
        _ready = true;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  List<Map<String, dynamic>> get _visible {
    final q = _query.trim().toLowerCase();
    return _items.where((item) {
      final expired = item['expired'] == true;
      if (_filter == 'expired' && !expired) return false;
      if (_filter == 'soon' && expired) return false;
      if (_filter == 'trial' && item['is_trial'] != true) return false;
      if (q.isEmpty) return true;
      final hay = [
        item['plugin_name'],
        item['plugin_code'],
        item['business_name'],
        item['business_id'],
        item['status'],
      ].map((e) => '$e'.toLowerCase()).join(' ');
      return hay.contains(q);
    }).toList();
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final visible = _visible;
    final expiredCount = _items.where((item) => item['expired'] == true).length;
    final soonCount = _items.length - expiredCount;
    return AdminCompactScaffold(
      title: t.systemAdminLicensesTitle,
      subtitle: t.systemAdminLicensesDescription,
      actions: [
        IconButton(
          tooltip: t.workflowRefresh,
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
                  icon: Icons.event_busy_outlined,
                  label: t.adminOpsExpired,
                  value: adminOpsNumber(expiredCount),
                  tone: expiredCount > 0
                      ? AdminOpsTone.danger
                      : AdminOpsTone.success,
                  onTap: () => setState(() => _filter = 'expired'),
                ),
                AdminOpsKpiCard(
                  icon: Icons.event_outlined,
                  label: t.adminOpsExpiringSoon,
                  value: adminOpsNumber(soonCount),
                  tone: soonCount > 0
                      ? AdminOpsTone.warning
                      : AdminOpsTone.success,
                  onTap: () => setState(() => _filter = 'soon'),
                ),
                AdminOpsKpiCard(
                  icon: Icons.workspace_premium_outlined,
                  label: t.adminOpsLicensesTotal,
                  value: adminOpsNumber(_items.length),
                  onTap: () => setState(() => _filter = 'all'),
                ),
              ],
            ),
            const SizedBox(height: 12),
            AdminOpsSearchField(
              controller: _search,
              hint: t.adminOpsLicensesSearchHint,
              onChanged: (value) => setState(() => _query = value),
            ),
            const SizedBox(height: 10),
            AdminOpsFilterChips(
              selected: _filter,
              onSelected: (value) => setState(() => _filter = value),
              options: [
                (id: 'all', label: t.adminOpsAll),
                (id: 'expired', label: t.adminOpsExpired),
                (id: 'soon', label: t.adminOpsExpiringSoon),
                (id: 'trial', label: t.adminOpsTrial),
              ],
            ),
            AdminOpsSection(
              title: t.systemAdminLicensesTitle,
              subtitle: t.adminOpsShowingCount(
                '${visible.length}',
                '${_items.length}',
              ),
              child: visible.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.verified_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: t.adminOpsLicensesEmptyBody,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final item in visible)
                          AdminOpsRecordCard(
                            title: adminOpsText(
                              item['plugin_name'] ?? item['plugin_code'],
                            ),
                            subtitle: adminOpsText(item['business_name']),
                            chips: [
                              AdminOpsStatusChip(
                                label: item['expired'] == true
                                    ? t.adminOpsExpired
                                    : adminOpsText(item['status']),
                                tone: item['expired'] == true
                                    ? AdminOpsTone.danger
                                    : AdminOpsTone.warning,
                              ),
                              if (item['is_trial'] == true)
                                AdminOpsStatusChip(
                                  label: t.adminOpsTrial,
                                  tone: AdminOpsTone.info,
                                ),
                            ],
                            meta: [
                              AdminOpsMeta(
                                icon: Icons.business_outlined,
                                text: t.adminOpsBusinessId(
                                  '${item['business_id'] ?? '—'}',
                                ),
                              ),
                              AdminOpsMeta(
                                icon: Icons.event,
                                text:
                                    '${t.adminOpsEndsAt}: ${adminOpsDateTime(item['ends_at'])}',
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
  bool _ready = false;
  String? _error;
  Map<String, dynamic> _data = {};
  String _query = '';
  final _search = TextEditingController();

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
      final data = await widget.load(_ops());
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

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final scalars = <({String key, String label, String value})>[];
    final maps = <({String key, Map<String, dynamic> value})>[];
    final lists = <({String key, List<Map<String, dynamic>> rows})>[];

    _data.forEach((key, value) {
      if (value is List) {
        final rows = adminOpsMapList(value);
        if (rows.isNotEmpty) lists.add((key: key, rows: rows));
        return;
      }
      if (value is Map) {
        final map = adminOpsMap(value);
        final flat = map.values.every((v) => v is! Map && v is! List);
        if (flat) {
          maps.add((key: key, value: map));
        } else {
          map.forEach((innerKey, innerValue) {
            if (innerValue is List) {
              final rows = adminOpsMapList(innerValue);
              if (rows.isNotEmpty) {
                lists.add((key: '$key.$innerKey', rows: rows));
              }
            } else if (innerValue is! Map) {
              scalars.add((
                key: '$key.$innerKey',
                label: _reportLabel('$key.$innerKey'),
                value: _formatReportValue('$key.$innerKey', innerValue),
              ));
            }
          });
        }
        return;
      }
      if (value == null) return;
      scalars.add((
        key: key,
        label: _reportLabel(key),
        value: _formatReportValue(key, value),
      ));
    });

    final q = _query.trim().toLowerCase();

    return AdminCompactScaffold(
      title: widget.title,
      subtitle: widget.subtitle,
      backFallback: '/user/profile/system-settings/reports',
      actions: [
        IconButton(
          tooltip: t.workflowRefresh,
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
            if (scalars.isNotEmpty)
              AdminOpsKpiGrid(
                children: [
                  for (final stat in scalars)
                    AdminOpsKpiCard(
                      icon: Icons.insights_outlined,
                      label: stat.label,
                      value: stat.value,
                    ),
                ],
              ),
            for (final group in maps)
              AdminOpsSection(
                title: _reportLabel(group.key),
                child: AdminOpsKpiGrid(
                  children: [
                    for (final entry in group.value.entries)
                      AdminOpsKpiCard(
                        icon: Icons.stacked_bar_chart,
                        label: _reportLabel(entry.key),
                        value: _formatReportValue(entry.key, entry.value),
                      ),
                  ],
                ),
              ),
            if (lists.isNotEmpty) ...[
              const SizedBox(height: 12),
              AdminOpsSearchField(
                controller: _search,
                hint: t.adminOpsReportSearchHint,
                onChanged: (value) => setState(() => _query = value),
              ),
            ],
            for (final group in lists)
              AdminOpsSection(
                title: _reportLabel(group.key),
                subtitle: t.adminOpsShowingCount(
                  '${_filterRows(group.rows, q).length}',
                  '${group.rows.length}',
                ),
                child: _filterRows(group.rows, q).isEmpty
                    ? AdminOpsEmptyState(
                        icon: Icons.inbox_outlined,
                        title: t.adminOpsEmptyTitle,
                        body: t.adminOpsReportEmptyBody,
                      )
                    : Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          for (final row in _filterRows(group.rows, q))
                            _reportRowCard(row),
                        ],
                      ),
              ),
            if (scalars.isEmpty && maps.isEmpty && lists.isEmpty)
              AdminOpsEmptyState(
                icon: Icons.inbox_outlined,
                title: t.adminOpsEmptyTitle,
                body: t.adminOpsReportEmptyBody,
              ),
          ],
        ),
      ),
    );
  }
}

class NotificationOutboxAdminPage extends StatefulWidget {
  const NotificationOutboxAdminPage({super.key});

  @override
  State<NotificationOutboxAdminPage> createState() =>
      _NotificationOutboxAdminPageState();
}

class _NotificationOutboxAdminPageState
    extends State<NotificationOutboxAdminPage> {
  bool _loading = true;
  bool _ready = false;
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
      setState(() {
        _summary = data;
        _ready = true;
      });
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
        message: appL10n()
            .aAdminOperationsPagesTypeTheServerConfirmationPhraseExactly,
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
      SnackBarHelper.showSuccess(
        context,
        message: appL10n().adminOpsOutboxAbandonedCount(
          '${result['abandoned_count'] ?? result}',
        ),
      );
      _phrase.clear();
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    } finally {
      if (mounted) setState(() => _running = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final phrase = '${_summary['abandon_confirm_phrase'] ?? ''}';
    final retry = adminOpsMap(_summary['retry_queue']);
    final pending = adminOpsMap(_summary['pending']);
    final created = adminOpsMap(_summary['created_last_24h']);
    final warnings = _summary['warnings'] is List
        ? _summary['warnings'] as List
        : const [];
    final topFailed = adminOpsMapList(_summary['top_failed_sms_events_7d']);
    final dueNow = adminOpsInt(retry['failed_due_now']) ?? 0;

    return AdminCompactScaffold(
      title: t.systemAdminOutboxTitle,
      subtitle: t.systemAdminOutboxDescription,
      backFallback: '/user/profile/system-settings/operations',
      actions: [
        IconButton(
          tooltip: t.workflowRefresh,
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
            if (warnings.isNotEmpty)
              for (final warning in warnings)
                AdminOpsAlertBanner(
                  icon: Icons.warning_amber_outlined,
                  title: warning is Map
                      ? adminOpsText(warning['message'] ?? warning['code'])
                      : '$warning',
                  tone: AdminOpsTone.warning,
                )
            else
              AdminOpsAlertBanner(
                icon: Icons.check_circle_outline,
                title: t.adminOpsOutboxHealthy,
                body: t.adminOpsOutboxHealthyBody,
                tone: AdminOpsTone.success,
              ),
            AdminOpsSection(
              title: t.adminOpsLiveStatus,
              child: AdminOpsKpiGrid(
                children: [
                  AdminOpsKpiCard(
                    icon: Icons.replay,
                    label: t.aAdminOperationsPagesReadyToRetry,
                    value: adminOpsNumber(retry['failed_due_now']),
                    tone: dueNow > 0
                        ? AdminOpsTone.warning
                        : AdminOpsTone.success,
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.schedule,
                    label: t.adminOpsOutboxRetryFuture,
                    value: adminOpsNumber(retry['failed_scheduled_future']),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.notifications_paused_outlined,
                    label: t.pending,
                    value: adminOpsNumber(pending['all_channels']),
                    tone: AdminOpsTone.info,
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.sms_outlined,
                    label: t.adminOpsOutboxPendingSms,
                    value: adminOpsNumber(pending['sms']),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.sms_failed_outlined,
                    label: t.adminOpsOutboxSms24h,
                    value: adminOpsNumber(created['sms_total']),
                  ),
                  AdminOpsKpiCard(
                    icon: Icons.history,
                    label: t.adminOpsOutboxOldestDue,
                    value: adminOpsDateTime(retry['oldest_due_at_utc']),
                  ),
                ],
              ),
            ),
            if (topFailed.isNotEmpty)
              AdminOpsSection(
                title: t.adminOpsOutboxTopFailed,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    for (final item in topFailed)
                      AdminOpsRecordCard(
                        title: adminOpsText(item['event_key']),
                        trailing: AdminOpsStatusChip(
                          label: adminOpsNumber(item['count']),
                          tone: AdminOpsTone.danger,
                        ),
                      ),
                  ],
                ),
              ),
            AdminOpsSection(
              title: t.adminOpsOutboxDangerTitle,
              subtitle: t.adminOpsOutboxDangerBody,
              child: Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.error
                      .withValues(alpha: 0.06),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(
                    color: Theme.of(context).colorScheme.error
                        .withValues(alpha: 0.25),
                  ),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      t.aAdminOperationsPagesServerConfirmationPhraseP0(phrase),
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.error,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _phrase,
                      decoration: InputDecoration(
                        labelText: t.bizListConfirmationPhrase,
                        hintText: t.adminOpsOutboxPhraseHint,
                      ),
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      controller: _eventKey,
                      decoration: InputDecoration(
                        labelText: t.aAdminOperationsPagesEventKeyOptional,
                      ),
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      controller: _note,
                      decoration: InputDecoration(
                        labelText: t.loanFacilityFieldNotes,
                      ),
                    ),
                    const SizedBox(height: 12),
                    FilledButton.icon(
                      style: FilledButton.styleFrom(
                        backgroundColor: Theme.of(context).colorScheme.error,
                        foregroundColor: Theme.of(context).colorScheme.onError,
                      ),
                      onPressed: _running ? null : _abandon,
                      icon: const Icon(Icons.block),
                      label: Text(
                        _running
                            ? t.aiSubagentStatusRunning
                            : t.adminOpsOutboxAbandon,
                      ),
                    ),
                  ],
                ),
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
  String? _error;
  Map<String, dynamic> _data = {};
  bool _loading = true;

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
        _data = data;
        _error = null;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 8),
        child: LinearProgressIndicator(minHeight: 2),
      );
    }
    if (_error != null) {
      return AdminOpsAlertBanner(
        icon: Icons.error_outline,
        title: _error!,
        tone: AdminOpsTone.danger,
      );
    }
    return AdminOpsKpiGrid(
      children: [
        AdminOpsKpiCard(
          icon: Icons.translate,
          label: t.adminOpsAiReasoningMismatch,
          value: adminOpsNumber(_data['reasoning_language_mismatch']),
          tone: AdminOpsTone.warning,
        ),
        AdminOpsKpiCard(
          icon: Icons.build_circle_outlined,
          label: t.adminOpsAiToolErrors,
          value: adminOpsNumber(_data['tool_error']),
          tone: AdminOpsTone.danger,
        ),
      ],
    );
  }
}

Widget _auditCard(BuildContext context, Map<String, dynamic> item) {
  final t = appL10n();
  final meta = adminOpsMap(item['metadata']);
  final fields = meta['fields'];
  final fieldNames = fields is List
      ? fields.map((e) => '$e').where((e) => e.isNotEmpty).join(', ')
      : '';
  return AdminOpsRecordCard(
    title: _auditActionLabel('${item['action'] ?? ''}'),
    subtitle: adminOpsText(item['summary'], fallback: ''),
    chips: [
      AdminOpsStatusChip(
        label: adminOpsText(item['action']),
        tone: AdminOpsTone.info,
      ),
      if (meta['api_key_changed'] == true)
        AdminOpsStatusChip(
          label: t.aAdminOperationsPagesKeyChanged,
          tone: AdminOpsTone.warning,
        ),
    ],
    meta: [
      AdminOpsMeta(
        icon: Icons.person_outline,
        text: adminOpsText(item['actor_name'] ?? item['actor_user_id']),
      ),
      AdminOpsMeta(
        icon: Icons.schedule,
        text: adminOpsDateTime(item['created_at']),
      ),
      if (item['client_ip'] != null)
        AdminOpsMeta(icon: Icons.lan_outlined, text: '${item['client_ip']}'),
      if (item['target_type'] != null || item['target_id'] != null)
        AdminOpsMeta(
          icon: Icons.flag_outlined,
          text:
              '${adminOpsText(item['target_type'])} ${adminOpsText(item['target_id'], fallback: '')}'
                  .trim(),
        ),
    ],
    footer: fieldNames.isEmpty
        ? null
        : Text(
            '${t.adminOpsAuditFields}: $fieldNames',
            style: Theme.of(context).textTheme.bodySmall,
          ),
  );
}

List<Map<String, dynamic>> _filterRows(
  List<Map<String, dynamic>> rows,
  String query,
) {
  if (query.isEmpty) return rows;
  return rows.where((row) {
    return row.values.any((value) => '$value'.toLowerCase().contains(query));
  }).toList();
}

Widget _reportRowCard(Map<String, dynamic> row) {
  final title = _reportRowTitle(row);
  final subtitle = _reportRowSubtitle(row);
  final chips = <Widget>[];
  if (row['status'] != null) {
    chips.add(
      AdminOpsStatusChip(
        label: '${row['status']}',
        tone: adminOpsStatusTone('${row['status']}'),
      ),
    );
  }
  if (row['expired'] == true) {
    chips.add(
      AdminOpsStatusChip(
        label: appL10n().adminOpsExpired,
        tone: AdminOpsTone.danger,
      ),
    );
  }
  final meta = <Widget>[];
  row.forEach((key, value) {
    if (value is Map || value is List) return;
    if (_reportTitleKeys.contains(key) || key == 'status') return;
    meta.add(
      AdminOpsMeta(
        icon: _reportFieldIcon(key),
        text: '${_reportLabel(key)}: ${_formatReportValue(key, value)}',
      ),
    );
  });
  return AdminOpsRecordCard(
    title: title,
    subtitle: subtitle,
    chips: chips,
    meta: meta,
  );
}

const _reportTitleKeys = {
  'business_name',
  'name',
  'plan_name',
  'event_type',
  'gateway',
  'plugin_name',
};

String _reportRowTitle(Map<String, dynamic> row) {
  for (final key in _reportTitleKeys) {
    final value = row[key];
    if (value != null && '$value'.trim().isNotEmpty) return '$value';
  }
  if (row['business_id'] != null) {
    return appL10n().adminOpsBusinessId('${row['business_id']}');
  }
  if (row['id'] != null) return '#${row['id']}';
  return appL10n().adminOpsRecord;
}

String? _reportRowSubtitle(Map<String, dynamic> row) {
  if (row['business_name'] != null &&
      row['name'] != null &&
      row['business_name'] != row['name']) {
    return '${row['business_name']}';
  }
  if (row['created_at'] != null) return adminOpsDateTime(row['created_at']);
  if (row['updated_at'] != null) return adminOpsDateTime(row['updated_at']);
  if (row['ends_at'] != null) return adminOpsDateTime(row['ends_at']);
  return null;
}

IconData _reportFieldIcon(String key) {
  if (key.contains('byte') || key == 'files') return Icons.folder_outlined;
  if (key.contains('revenue') || key.contains('amount')) {
    return Icons.payments_outlined;
  }
  if (key.contains('ip')) return Icons.lan_outlined;
  if (key.contains('date') || key.contains('_at') || key == 'days') {
    return Icons.schedule;
  }
  if (key.contains('user') || key.contains('owner')) {
    return Icons.person_outline;
  }
  return Icons.label_outline;
}

String _formatReportValue(String key, Object? value) {
  if (value == null) return '—';
  if (value is bool) {
    return value ? appL10n().adminOpsOn : appL10n().adminOpsOff;
  }
  if (key.contains('byte') || key == 'bytes' || key == 'total_bytes') {
    return adminOpsBytes(value);
  }
  if (key.endsWith('_at') || key.contains('date')) {
    return adminOpsDateTime(value);
  }
  if (value is num) {
    return adminOpsNumber(value, decimals: value is int ? 0 : 2);
  }
  return '$value';
}

String _auditActionLabel(String action) {
  final t = appL10n();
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

String _reportLabel(String key) {
  final t = appL10n();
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
    'business_id' => t.adminOpsBusiness,
    'business_name' => t.adminOpsBusinessName,
    'files' => t.adminOpsFiles,
    'bytes' => t.adminOpsBytesLabel,
    'owner_id' => t.adminOpsOwner,
    'updated_at' => t.adminOpsLastUpdate,
    'created_at' => t.adminOpsTime,
    'event_type' => t.adminOpsEventType,
    'client_ip' => t.adminOpsIp,
    'plan_name' => t.adminOpsPlan,
    'plan_id' => t.adminOpsPlan,
    'gateway' => t.adminOpsGateway,
    'user_id' => t.adminOpsUser,
    'ends_at' => t.adminOpsEndsAt,
    'status' => t.adminOpsStatus,
    'name' => t.adminOpsName,
    'id' => t.adminOpsId,
    'count' => t.adminOpsCount,
    'expiring_soon' => t.adminRptExpiringIn7Days,
    'expired_in_period' => t.adminOpsExpiredInPeriod,
    'invoices_by_status' => t.adminOpsInvoicesByStatus,
    'period_months' => t.adminRptDays,
    'detail' => t.adminOpsRecord,
    _ => part,
  };
  if (key.contains('.')) {
    return key.split('.').map(one).join(' · ');
  }
  return one(key);
}
