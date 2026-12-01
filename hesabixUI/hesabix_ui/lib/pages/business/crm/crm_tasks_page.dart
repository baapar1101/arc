import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/services/crm_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/permission/permission_widgets.dart';
import 'package:intl/intl.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

/// صف کار فروشنده: تسک‌های باز، پیگیری‌های سررسید و نقض SLA
class CrmTasksPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const CrmTasksPage({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  State<CrmTasksPage> createState() => _CrmTasksPageState();
}

class _CrmTasksPageState extends State<CrmTasksPage> with SingleTickerProviderStateMixin {
  final CrmService _crmService = CrmService(apiClient: ApiClient());
  late TabController _tabController;
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _tasks = [];
  List<Map<String, dynamic>> _followUpLeads = [];
  List<Map<String, dynamic>> _followUpDeals = [];
  List<Map<String, dynamic>> _slaBreachedLeads = [];
  List<Map<String, dynamic>> _suggestions = [];

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
    _load();
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  static List<Map<String, dynamic>> _asMapList(dynamic v) {
    if (v is List) {
      return v.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map)).toList();
    }
    return <Map<String, dynamic>>[];
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await _crmService.getMyWorkQueue(businessId: widget.businessId);
      if (!mounted) return;
      final tasks = _asMapList(data['tasks']);
      final leads = _asMapList(data['lead_follow_ups'] ?? data['follow_up_leads']);
      final deals = _asMapList(data['deal_follow_ups'] ?? data['follow_up_deals']);
      List<Map<String, dynamic>> sla = _asMapList(data['sla_breached_leads']);
      if (sla.isEmpty) {
        // در صورت نبود کلید مستقیم، از سرنخ‌های دارای SLA گذشته استخراج می‌شود
        final now = DateTime.now();
        sla = leads.where((l) {
          final due = l['sla_due_at']?.toString();
          if (due == null || due.isEmpty) return false;
          final dt = DateTime.tryParse(due);
          return dt != null && dt.isBefore(now);
        }).toList();
      }
      setState(() {
        _tasks = tasks;
        _followUpLeads = leads;
        _followUpDeals = deals;
        _slaBreachedLeads = sla;
        _suggestions = _asMapList(data['suggested_actions']);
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

  String _formatDateTime(dynamic iso) {
    final s = iso?.toString();
    if (s == null || s.isEmpty) return '';
    final dt = DateTime.tryParse(s);
    if (dt == null) return s;
    return DateFormat('yyyy/MM/dd HH:mm').format(dt);
  }

  bool _isOverdue(dynamic iso) {
    final s = iso?.toString();
    if (s == null || s.isEmpty) return false;
    final dt = DateTime.tryParse(s);
    return dt != null && dt.isBefore(DateTime.now());
  }

  void _navigateForEntity({int? dealId, int? leadId, int? personId}) {
    final base = '/business/${widget.businessId}/crm';
    if (dealId != null) {
      context.go('$base/deals/$dealId');
    } else if (leadId != null) {
      context.go('$base/leads/$leadId');
    } else if (personId != null) {
      context.go('$base/customer-360?personId=$personId');
    }
  }

  Future<void> _completeTask(Map<String, dynamic> task) async {
    final id = (task['id'] as num?)?.toInt();
    if (id == null) return;
    try {
      await _crmService.updateActivity(
        businessId: widget.businessId,
        activityId: id,
        status: 'done',
        completedAt: DateTime.now(),
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmTkTaskCompleted);
      _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _snoozeTask(Map<String, dynamic> task) async {
    final id = (task['id'] as num?)?.toInt();
    if (id == null) return;
    final tomorrow = DateTime.now().add(const Duration(days: 1));
    final due = DateTime(tomorrow.year, tomorrow.month, tomorrow.day, 10, 0);
    try {
      await _crmService.updateActivity(
        businessId: widget.businessId,
        activityId: id,
        dueAt: due,
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmTkDueDateMovedToTomorrow10);
      _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Color _priorityColor(String? priority) {
    switch (priority) {
      case 'urgent':
        return SemanticColorResolver.negative(context);
      case 'high':
        return SemanticColorResolver.warning(context);
      case 'low':
        return Colors.blueGrey;
      default:
        return SemanticColorResolver.info(context);
    }
  }

  String _priorityLabel(String? priority) {
    switch (priority) {
      case 'urgent':
        return AppLocalizations.of(context).urgent;
      case 'high':
        return AppLocalizations.of(context).crmTkHigh;
      case 'low':
        return AppLocalizations.of(context).low;
      case 'normal':
        return AppLocalizations.of(context).crmTkNormal;
      default:
        return '';
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.authStore.canReadSection('crm')) {
      return AccessDeniedPage(message: AppLocalizations.of(context).crmWebChatAccessDenied);
    }
    final canWrite = widget.authStore.hasBusinessPermission('crm', 'write');

    return Scaffold(
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).crmMenuTasks),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: _loading ? null : _load,
            tooltip: AppLocalizations.of(context).pluginMarketplaceRefresh,
          ),
        ],
        bottom: TabBar(
          controller: _tabController,
          tabs: [
            Tab(text: AppLocalizations.of(context).crmTkOpenTasksP0('${_tasks.length}')),
            Tab(text: AppLocalizations.of(context).crmTkFollowUpsP0('${_followUpLeads.length + _followUpDeals.length}')),
            Tab(text: AppLocalizations.of(context).crmTkSlaBreachesP0('${_slaBreachedLeads.length}')),
          ],
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                      const SizedBox(height: 16),
                      TextButton.icon(onPressed: _load, icon: const Icon(Icons.refresh), label: Text(AppLocalizations.of(context).loanFacilityRetry)),
                    ],
                  ),
                )
              : Column(
                  children: [
                    if (_suggestions.isNotEmpty)
                      SizedBox(
                        height: 88,
                        child: ListView.separated(
                          scrollDirection: Axis.horizontal,
                          padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
                          itemCount: _suggestions.length,
                          separatorBuilder: (_, __) => const SizedBox(width: 8),
                          itemBuilder: (context, index) {
                            final item = _suggestions[index];
                            final dealId = (item['deal_id'] as num?)?.toInt();
                            final leadId = (item['lead_id'] as num?)?.toInt();
                            final personId = (item['person_id'] as num?)?.toInt();
                            final canOpen = dealId != null || leadId != null || personId != null;
                            return ActionChip(
                              label: Text('${item['title'] ?? ''} · ${item['reason'] ?? ''}'),
                              onPressed: canOpen
                                  ? () => _navigateForEntity(dealId: dealId, leadId: leadId, personId: personId)
                                  : null,
                            );
                          },
                        ),
                      ),
                    Expanded(
                      child: TabBarView(
                        controller: _tabController,
                        children: [
                          _buildTasksTab(canWrite),
                          _buildFollowUpsTab(),
                          _buildSlaTab(),
                        ],
                      ),
                    ),
                  ],
                ),
    );
  }

  Widget _emptyState(IconData icon, String message) {
    return LayoutBuilder(
      builder: (context, constraints) => RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          children: [
            SizedBox(
              height: constraints.maxHeight,
              child: Center(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(icon, size: 64, color: Theme.of(context).colorScheme.outline),
                    const SizedBox(height: 16),
                    Text(message),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildTasksTab(bool canWrite) {
    if (_tasks.isEmpty) {
      return _emptyState(Icons.task_alt, AppLocalizations.of(context).crmTkNoOpenTaskIsAssignedTo);
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _tasks.length,
        itemBuilder: (context, index) {
          final task = _tasks[index];
          final subject = task['subject']?.toString() ?? task['activity_type']?.toString() ?? AppLocalizations.of(context).crmTkTask;
          final due = task['due_at'];
          final overdue = _isOverdue(due);
          final priority = task['priority']?.toString();
          final personName = task['person_name']?.toString();
          final leadName = task['lead_name']?.toString();
          final dealId = (task['deal_id'] as num?)?.toInt();
          final leadId = (task['lead_id'] as num?)?.toInt();
          final personId = (task['person_id'] as num?)?.toInt();
          final subtitleParts = <String>[
            if (personName != null && personName.isNotEmpty) personName,
            if (leadName != null && leadName.isNotEmpty) AppLocalizations.of(context).crmEntLeftLeadP0('${leadName}'),
            if (due != null && due.toString().isNotEmpty) AppLocalizations.of(context).crmTkDueP0('${_formatDateTime(due)}'),
          ];
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              leading: CircleAvatar(
                backgroundColor: overdue ? SemanticColorResolver.negative(context).withValues(alpha: 0.18) : Theme.of(context).colorScheme.primaryContainer,
                child: Icon(
                  overdue ? Icons.warning_amber_rounded : Icons.check_box_outlined,
                  color: overdue ? SemanticColorResolver.negative(context) : Theme.of(context).colorScheme.onPrimaryContainer,
                ),
              ),
              title: Row(
                children: [
                  Expanded(child: Text(subject, overflow: TextOverflow.ellipsis)),
                  if (priority != null && priority.isNotEmpty && priority != 'normal')
                    Padding(
                      padding: const EdgeInsets.only(left: 4),
                      child: Chip(
                        label: Text(_priorityLabel(priority), style: TextStyle(fontSize: 11)),
                        visualDensity: VisualDensity.compact,
                        backgroundColor: _priorityColor(priority).withValues(alpha: 0.15),
                        side: BorderSide(color: _priorityColor(priority).withValues(alpha: 0.4)),
                      ),
                    ),
                ],
              ),
              subtitle: subtitleParts.isEmpty
                  ? null
                  : Text(
                      subtitleParts.join(' · '),
                      style: TextStyle(color: overdue ? SemanticColorResolver.negative(context) : null),
                    ),
              trailing: canWrite
                  ? Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          icon: const Icon(Icons.snooze_outlined),
                          tooltip: AppLocalizations.of(context).crmTkSnoozeToTomorrow,
                          onPressed: () => _snoozeTask(task),
                        ),
                        IconButton(
                          icon: const Icon(Icons.done),
                          tooltip: AppLocalizations.of(context).crmTkCompleteTask,
                          onPressed: () => _completeTask(task),
                        ),
                      ],
                    )
                  : null,
              onTap: () => _navigateForEntity(dealId: dealId, leadId: leadId, personId: personId),
            ),
          );
        },
      ),
    );
  }

  Widget _buildFollowUpsTab() {
    final total = _followUpLeads.length + _followUpDeals.length;
    if (total == 0) {
      return _emptyState(Icons.notifications_off_outlined, AppLocalizations.of(context).crmTkThereIsNoDueFollowUp);
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          ..._followUpLeads.map((l) {
            final at = l['next_follow_up_at'];
            final overdue = _isOverdue(at);
            return Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                leading: Icon(Icons.contact_phone_outlined),
                title: Text(l['name']?.toString() ?? '-', overflow: TextOverflow.ellipsis),
                subtitle: Text(
                  [
                    AppLocalizations.of(context).crmEntLeftLead,
                    if ((l['person_name']?.toString() ?? '').trim().isNotEmpty) l['person_name'],
                    _formatDateTime(at),
                  ].join(' · '),
                  style: TextStyle(color: overdue ? SemanticColorResolver.negative(context) : null),
                ),
                onTap: () => _navigateForEntity(leadId: (l['id'] as num?)?.toInt()),
              ),
            );
          }),
          ..._followUpDeals.map((d) {
            final at = d['next_follow_up_at'];
            final overdue = _isOverdue(at);
            return Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                leading: Icon(Icons.trending_up),
                title: Text(d['title']?.toString() ?? '-', overflow: TextOverflow.ellipsis),
                subtitle: Text(
                  '${d['person_name'] ?? ''} · ${_formatDateTime(at)}',
                  style: TextStyle(color: overdue ? SemanticColorResolver.negative(context) : null),
                  overflow: TextOverflow.ellipsis,
                ),
                onTap: () => _navigateForEntity(dealId: (d['id'] as num?)?.toInt()),
              ),
            );
          }),
        ],
      ),
    );
  }

  Widget _buildSlaTab() {
    if (_slaBreachedLeads.isEmpty) {
      return _emptyState(Icons.verified_outlined, AppLocalizations.of(context).crmTkThereIsNoSlaBreach);
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _slaBreachedLeads.length,
        itemBuilder: (context, index) {
          final l = _slaBreachedLeads[index];
          final due = l['sla_due_at'];
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              leading: CircleAvatar(
                backgroundColor: SemanticColorResolver.negative(context).withValues(alpha: 0.18),
                child: Icon(Icons.timer_off_outlined, color: SemanticColorResolver.negative(context)),
              ),
              title: Text(l['name']?.toString() ?? '-', overflow: TextOverflow.ellipsis),
              subtitle: Text(
                AppLocalizations.of(context).crmTkSlaDeadlineP0('${_formatDateTime(due)}'),
                style: TextStyle(color: SemanticColorResolver.negative(context)),
              ),
              onTap: () => _navigateForEntity(leadId: (l['id'] as num?)?.toInt()),
            ),
          );
        },
      ),
    );
  }
}
