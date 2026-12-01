import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/models/person_model.dart';
import 'package:hesabix_ui/services/crm_service.dart';
import 'package:hesabix_ui/services/person_service.dart';
import 'package:hesabix_ui/services/business_user_service.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/crm/crm_delete_confirm_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_deal_picker_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_lead_picker_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_responsive_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_custom_field_form.dart';
import 'package:hesabix_ui/widgets/crm/crm_section_card.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/widgets/jalali_date_picker.dart';
import 'package:hesabix_ui/widgets/invoice/person_combobox_widget.dart';
import 'package:hesabix_ui/widgets/permission/permission_widgets.dart';
import 'package:intl/intl.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

/// صفحه لیست فعالیت‌های CRM
class CrmActivitiesPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final CalendarController? calendarController;

  const CrmActivitiesPage({
    super.key,
    required this.businessId,
    required this.authStore,
    this.calendarController,
  });

  @override
  State<CrmActivitiesPage> createState() => _CrmActivitiesPageState();
}

class _CrmActivitiesPageState extends State<CrmActivitiesPage> {
  final CrmService _crmService = CrmService(apiClient: ApiClient());
  final PersonService _personService = PersonService(apiClient: ApiClient());
  List<Map<String, dynamic>> _items = [];
  List<Map<String, dynamic>> _filterPersons = [];
  int? _filterPersonId;
  String? _filterActivityType;
  bool _openTasksOnly = false;
  bool _loading = true;
  String? _error;
  int? _pendingActivityId;

  List<Map<String, dynamic>> get _visibleItems {
    if (!_openTasksOnly) return _items;
    return _items.where((e) => e['is_task'] == true && (e['status'] == null || e['status'] == 'open')).toList();
  }

  Map<String, String> _activityTypes(BuildContext context) => {
    'call': AppLocalizations.of(context).authStepContact,
    'email': AppLocalizations.of(context).email,
    'meeting': AppLocalizations.of(context).crmActivityTypeMeeting,
    'note': AppLocalizations.of(context).loanFacilityFieldNotes,
  };

  @override
  void initState() {
    super.initState();
    final query = GoRouterState.of(context).uri.queryParameters;
    final openAdd = query['openAdd'] == '1';
    _pendingActivityId = int.tryParse(query['activityId'] ?? '');
    _loadFilterPersons().then((_) {
      if (mounted && openAdd) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) _onAdd();
        });
      }
    });
    _load().then((_) => _openPendingActivity());
  }

  Future<void> _loadFilterPersons() async {
    try {
      final result = await _personService.getPersons(
        businessId: widget.businessId,
        page: 1,
        limit: 500,
      );
      if (!mounted) return;
      final data = Map<String, dynamic>.from(result);
      final list = data['items'] ?? [];
      setState(() {
        _filterPersons = list is List
            ? list.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map)).toList()
            : <Map<String, dynamic>>[];
      });
    } catch (_) {}
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await _crmService.listActivities(
        businessId: widget.businessId,
        personId: _filterPersonId,
        activityType: _filterActivityType,
        page: 1,
        limit: 100,
      );
      if (!mounted) return;
      final data = Map<String, dynamic>.from(result as Map);
      final items = data['items'] is List ? (data['items'] as List).cast<Map<String, dynamic>>() : <Map<String, dynamic>>[];
      setState(() {
        _items = items;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).personDlgErrorLoadingP0('${ErrorExtractor.forContext(e, context)}'),
        isError: true,
      );
    }
  }

  IconData _activityIcon(String type) {
    switch (type) {
      case 'call':
        return Icons.phone;
      case 'email':
        return Icons.email;
      case 'meeting':
        return Icons.event;
      case 'note':
        return Icons.note;
      default:
        return Icons.history;
    }
  }

  String _activityLabel(String type) => _activityTypes(context)[type] ?? type;

  String _priorityLabel(String? priority) {
    switch (priority) {
      case 'urgent':
        return AppLocalizations.of(context).urgent;
      case 'high':
        return AppLocalizations.of(context).crmActHigh;
      case 'low':
        return AppLocalizations.of(context).low;
      default:
        return AppLocalizations.of(context).crmActNormal;
    }
  }

  Future<void> _completeTask(int id) async {
    try {
      await _crmService.updateActivity(
        businessId: widget.businessId,
        activityId: id,
        status: 'done',
        completedAt: DateTime.now(),
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmActTaskCompleted);
      _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.authStore.canReadSection('crm')) {
      return AccessDeniedPage(message: AppLocalizations.of(context).crmWebChatAccessDenied);
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).crmMenuActivities),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          if (widget.authStore.hasBusinessPermission('crm', 'write'))
            IconButton(
              icon: const Icon(Icons.add),
              onPressed: _onAdd,
              tooltip: AppLocalizations.of(context).crmActNewActivity,
            ),
        ],
      ),
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                SizedBox(
                  width: 200,
                  child: DropdownButtonFormField<int?>(
                    value: _filterPersonId,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).personTypeCustomer, isDense: true),
                    items: [
                      DropdownMenuItem(value: null, child: Text(AppLocalizations.of(context).expiryReportAllStatuses)),
                      ..._filterPersons.map((p) => DropdownMenuItem<int?>(
                            value: p['id'] as int?,
                            child: Text(
                              p['display_name']?.toString() ?? p['alias_name']?.toString() ?? '-',
                              overflow: TextOverflow.ellipsis,
                            ),
                          )),
                    ],
                    onChanged: (v) {
                      setState(() => _filterPersonId = v);
                      _load();
                    },
                  ),
                ),
                SizedBox(
                  width: 150,
                  child: DropdownButtonFormField<String?>(
                    value: _filterActivityType,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).categoryType, isDense: true),
                    items: [
                      DropdownMenuItem<String?>(value: null, child: Text(AppLocalizations.of(context).expiryReportAllStatuses)),
                      ..._activityTypes(context).entries.map((e) => DropdownMenuItem<String?>(
                            value: e.key,
                            child: Text(e.value),
                          )),
                    ],
                    onChanged: (v) {
                      setState(() => _filterActivityType = v);
                      _load();
                    },
                  ),
                ),
                FilterChip(
                  label: Text(AppLocalizations.of(context).crmActOpenTasksOnly),
                  selected: _openTasksOnly,
                  onSelected: (v) => setState(() => _openTasksOnly = v),
                ),
              ],
            ),
          ),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                            const SizedBox(height: 16),
                            TextButton.icon(
                              onPressed: _load,
                              icon: const Icon(Icons.refresh),
                              label: Text(AppLocalizations.of(context).loanFacilityRetry),
                            ),
                          ],
                        ),
                      )
                    : _visibleItems.isEmpty
                        ? Center(
                            child: Column(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Icon(Icons.history, size: 64, color: Theme.of(context).colorScheme.outline),
                                const SizedBox(height: 16),
                                Text(_openTasksOnly ? AppLocalizations.of(context).crmActNoOpenTaskWasFound : AppLocalizations.of(context).personDlgNoActivityHasBeenRecordedYet),
                                const SizedBox(height: 8),
                                Text(
                                  AppLocalizations.of(context).crmActUseTheAddButtonToRecord,
                                  textAlign: TextAlign.center,
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              ],
                            ),
                          )
                        : RefreshIndicator(
                            onRefresh: _load,
                            child: ListView.builder(
                              padding: const EdgeInsets.all(16),
                              itemCount: _visibleItems.length,
                              itemBuilder: (context, index) {
                                final item = _visibleItems[index];
                                final type = item['activity_type']?.toString() ?? '';
                                final code = item['code']?.toString() ?? '';
                                final subject = item['subject']?.toString() ?? '';
                                final desc = item['description']?.toString() ?? '';
                                final date = item['activity_date'];
                                final dateStr = date != null ? _formatDate(date.toString()) : '';
                                final typeLabel = _activityLabel(type);
                                final id = item['id'] as int?;
                                final isTask = item['is_task'] == true;
                                final status = item['status']?.toString();
                                final isOpenTask = isTask && (status == null || status == 'open');
                                final dueRaw = item['due_at']?.toString();
                                final dueDt = (dueRaw != null && dueRaw.isNotEmpty) ? DateTime.tryParse(dueRaw) : null;
                                final overdue = isOpenTask && dueDt != null && dueDt.isBefore(DateTime.now());
                                final priority = item['priority']?.toString();
                                final canWrite = widget.authStore.hasBusinessPermission('crm', 'write');
                                final personName = item['person_name']?.toString() ?? '';
                                final leadName = item['lead_name']?.toString() ?? '';
                                final dealLabel = [
                                  item['deal_code']?.toString() ?? '',
                                  item['deal_title']?.toString() ?? '',
                                ].where((part) => part.isNotEmpty).join(' — ');
                                final subtitleParts = <String>[
                                  if (personName.isNotEmpty) personName,
                                  if (leadName.isNotEmpty) leadName,
                                  if (dealLabel.isNotEmpty) dealLabel,
                                  if (code.isNotEmpty) code,
                                  if (desc.isNotEmpty) desc,
                                  if (dateStr.isNotEmpty) dateStr,
                                  if (isTask && dueDt != null) AppLocalizations.of(context).crmActDueP0('${_formatDate(dueRaw!)}'),
                                  if (isTask && status == 'done') AppLocalizations.of(context).oaProviderCompleted,
                                ];
                                return Card(
                                  margin: const EdgeInsets.only(bottom: 8),
                                  child: ListTile(
                                    leading: CircleAvatar(
                                      backgroundColor: isTask
                                          ? (overdue ? SemanticColorResolver.negative(context).withValues(alpha: 0.18) : Theme.of(context).colorScheme.tertiaryContainer)
                                          : Theme.of(context).colorScheme.primaryContainer,
                                      child: Icon(
                                        isTask ? (isOpenTask ? Icons.check_box_outlined : Icons.check_box) : _activityIcon(type),
                                        color: overdue ? SemanticColorResolver.negative(context) : Theme.of(context).colorScheme.onPrimaryContainer,
                                      ),
                                    ),
                                    title: Row(
                                      children: [
                                        Expanded(child: Text(subject.isNotEmpty ? subject : typeLabel)),
                                        if (isTask && priority != null && priority.isNotEmpty && priority != 'normal')
                                          Chip(
                                            label: Text(_priorityLabel(priority), style: TextStyle(fontSize: 11)),
                                            visualDensity: VisualDensity.compact,
                                          ),
                                      ],
                                    ),
                                    subtitle: Text(
                                      subtitleParts.join(' · '),
                                      style: overdue ? TextStyle(color: SemanticColorResolver.negative(context)) : null,
                                    ),
                                    trailing: canWrite
                                        ? Row(
                                            mainAxisSize: MainAxisSize.min,
                                            children: [
                                              if (isOpenTask)
                                                IconButton(
                                                  icon: const Icon(Icons.done),
                                                  tooltip: AppLocalizations.of(context).crmActCompleteTask,
                                                  onPressed: id == null ? null : () => _completeTask(id),
                                                ),
                                              PopupMenuButton<String>(
                                                onSelected: (v) {
                                                  if (v == 'edit') _onEdit(item);
                                                  if (v == 'delete' && id != null) _onDelete(id, subject);
                                                },
                                                itemBuilder: (_) => [
                                                  PopupMenuItem(value: 'edit', child: Text(AppLocalizations.of(context).reportTemplateEdit)),
                                                  PopupMenuItem(value: 'delete', child: Text(AppLocalizations.of(context).reportTemplateDelete)),
                                                ],
                                              ),
                                            ],
                                          )
                                        : null,
                                    onTap: () => _onEdit(item),
                                  ),
                                );
                              },
                            ),
                          ),
          ),
        ],
      ),
    );
  }

  String _formatDate(String iso) {
    try {
      final dt = DateTime.parse(iso);
      return DateFormat('y/MM/dd HH:mm').format(dt);
    } catch (_) {
      return iso;
    }
  }

  Future<void> _openPendingActivity() async {
    final id = _pendingActivityId;
    _pendingActivityId = null;
    if (id == null || !mounted) return;
    try {
      final item = await _crmService.getActivity(businessId: widget.businessId, activityId: id);
      if (!mounted) return;
      _onEdit(item);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: ErrorExtractor.forContext(e, context), isError: true);
    }
  }

  void _onEdit(Map<String, dynamic> item) {
    showDialog<void>(
      context: context,
      builder: (ctx) => _ActivityFormDialog(
        businessId: widget.businessId,
        crmService: _crmService,
        calendarController: widget.calendarController,
        initial: item,
        onSaved: _load,
      ),
    );
  }

  void _onAdd() {
    if (!widget.authStore.hasBusinessPermission('crm', 'write')) return;
    showDialog<void>(
      context: context,
      builder: (ctx) => _ActivityFormDialog(
        businessId: widget.businessId,
        crmService: _crmService,
        calendarController: widget.calendarController,
        initial: null,
        onSaved: _load,
      ),
    );
  }

  Future<void> _onDelete(int id, String subject) async {
    final t = AppLocalizations.of(context);
    final ok = await showCrmDeleteConfirmDialog(
      context,
      title: t.crmDeleteActivityTitle,
      message: subject.trim().isNotEmpty ? t.crmDeleteActivityMessageNamed(subject.trim()) : t.crmDeleteActivityMessageUnnamed,
    );
    if (ok != true || !mounted) return;
    try {
      await _crmService.deleteActivity(businessId: widget.businessId, activityId: id);
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).personDlgActivityDeleted);
      _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }
}

Person _minimalPersonForActivityDisplay(BuildContext context, int businessId, int? id, String? name) {
  return Person(
    id: id,
    businessId: businessId,
    aliasName: name?.trim().isNotEmpty == true ? name! : AppLocalizations.of(context).personTypeCustomer,
    personTypes: [PersonType.customer],
    createdAt: DateTime(2020, 1, 1),
    updatedAt: DateTime(2020, 1, 1),
  );
}

class _ActivityFormDialog extends StatefulWidget {
  final int businessId;
  final CrmService crmService;
  final CalendarController? calendarController;
  final Map<String, dynamic>? initial;
  final VoidCallback onSaved;

  const _ActivityFormDialog({
    required this.businessId,
    required this.crmService,
    this.calendarController,
    this.initial,
    required this.onSaved,
  });

  @override
  State<_ActivityFormDialog> createState() => _ActivityFormDialogState();
}

class _ActivityFormDialogState extends State<_ActivityFormDialog> {
  late TextEditingController _subjectController;
  late TextEditingController _descController;
  late TextEditingController _codeController;
  int? _leadId;
  String _leadLabel = '';
  int? _dealPersonId;
  String _dealLabel = '';
  bool _codeAuto = true;
  String _activityType = 'call';
  DateTime _activityDate = DateTime.now();
  int? _personId;
  Person? _selectedPerson;
  int? _dealId;
  bool _saving = false;
  bool _loadingSuggest = false;
  bool _isTask = false;
  DateTime? _dueAt;
  String _priority = 'normal';
  String _status = 'open';
  int? _assignedToUserId;
  List<Map<String, dynamic>> _businessUsers = [];
  Map<String, dynamic> _customFieldValues = {};

  @override
  void initState() {
    super.initState();
    final i = widget.initial ?? <String, dynamic>{};
    _isTask = i['is_task'] == true;
    final dueRaw = i['due_at']?.toString();
    if (dueRaw != null && dueRaw.isNotEmpty) _dueAt = DateTime.tryParse(dueRaw);
    _priority = i['priority']?.toString() ?? 'normal';
    _status = i['status']?.toString() ?? 'open';
    _assignedToUserId = (i['assigned_to_user_id'] as num?)?.toInt();
    _loadBusinessUsers();
    _subjectController = TextEditingController(text: i['subject']?.toString() ?? '');
    _codeController = TextEditingController(text: i['code']?.toString() ?? '');
    _codeAuto = i['id'] == null;
    _descController = TextEditingController(text: i['description']?.toString() ?? '');
    _customFieldValues = crmCustomValuesFromRecord(i);
    _leadId = (i['lead_id'] as num?)?.toInt();
    final lc = i['lead_code']?.toString();
    final ln = i['lead_name']?.toString();
    if (_leadId != null) {
      final parts = <String>[];
      if (lc != null && lc.isNotEmpty) parts.add(lc);
      if (ln != null && ln.isNotEmpty) parts.add(ln);
      _leadLabel = parts.isEmpty ? 'ID: $_leadId' : parts.join(' — ');
    }
    _activityType = i['activity_type']?.toString() ?? 'call';
    final pid = (i['person_id'] as num?)?.toInt();
    _personId = pid;
    final pName = i['person_name']?.toString();
    if (pid != null) _selectedPerson = _minimalPersonForActivityDisplay(context, widget.businessId, pid, pName);
    _dealId = (i['deal_id'] as num?)?.toInt();
    _dealPersonId = (i['deal_person_id'] as num?)?.toInt();
    final dealCode = i['deal_code']?.toString() ?? '';
    final dealTitle = i['deal_title']?.toString() ?? '';
    _dealLabel = [dealCode, dealTitle].where((part) => part.isNotEmpty).join(' — ');
    if (_dealId != null && _dealLabel.isEmpty) _dealLabel = AppLocalizations.of(context).crmEntLeftOpportunity;
    final date = i['activity_date'];
    _activityDate = date != null ? DateTime.tryParse(date.toString()) ?? DateTime.now() : DateTime.now();
  }

  Future<void> _loadBusinessUsers() async {
    try {
      final service = BusinessUserService(ApiClient());
      final res = await service.getBusinessUsers(widget.businessId);
      if (!mounted) return;
      setState(() {
        _businessUsers = res.users.map((u) => <String, dynamic>{'id': u.userId, 'name': u.userName}).toList();
      });
    } catch (_) {}
  }

  @override
  void dispose() {
    _subjectController.dispose();
    _codeController.dispose();
    _descController.dispose();
    super.dispose();
  }

  Future<void> _pickLead() async {
    if ((widget.initial?['id']) != null) return;
    final m = await showCrmLeadPickerDialog(context, businessId: widget.businessId);
    if (m != null && mounted) {
      setState(() {
        _leadId = (m['id'] as num?)?.toInt();
        final name = (m['name'] ?? '').toString();
        final code = (m['code'] ?? '').toString();
        _leadLabel = [code, name].where((s) => s.isNotEmpty).join(' — ');
      });
    }
  }

  void _clearLead() {
    setState(() {
      _leadId = null;
      _leadLabel = '';
    });
  }

  Future<void> _pickDeal() async {
    final m = await showCrmDealPickerDialog(
      context,
      businessId: widget.businessId,
      personId: _selectedPerson?.id ?? _personId,
    );
    if (m == null || !mounted) return;
    setState(() {
      _dealId = (m['id'] as num?)?.toInt();
      _dealPersonId = (m['person_id'] as num?)?.toInt();
      final title = (m['title'] ?? '').toString();
      final code = (m['code'] ?? '').toString();
      _dealLabel = [code, title].where((part) => part.isNotEmpty).join(' — ');
    });
  }

  void _clearDeal() {
    setState(() {
      _dealId = null;
      _dealPersonId = null;
      _dealLabel = '';
    });
  }

  Future<void> _pickDateTimeFull() async {
    final picked = await showAdaptiveDatePicker(
      context: context,
      calendarController: widget.calendarController,
      initialDate: _activityDate,
      firstDate: DateTime(2000),
      lastDate: DateTime(2100),
    );
    if (picked == null || !mounted) return;
    final tod = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(_activityDate),
    );
    if (tod != null && mounted) {
      setState(() => _activityDate = DateTime(picked.year, picked.month, picked.day, tod.hour, tod.minute));
    } else if (mounted) {
      setState(() => _activityDate = DateTime(picked.year, picked.month, picked.day, _activityDate.hour, _activityDate.minute));
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final isEdit = (widget.initial?['id']) != null;
    final cal = widget.calendarController;
    return CrmResponsiveDialog(
      title: isEdit ? AppLocalizations.of(context).personDlgEditActivity : AppLocalizations.of(context).personDlgLogActivity,
      subtitle: t.crmActivityFormSubtitle,
      actions: [
        TextButton(onPressed: _saving ? null : () => Navigator.of(context).pop(), child: Text(AppLocalizations.of(context).cancel)),
        FilledButton(
          onPressed: _saving ? null : _save,
          child: _saving ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2)) : Text(AppLocalizations.of(context).save),
        ),
      ],
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (isEdit)
            TextFormField(
              controller: _codeController,
              decoration: InputDecoration(labelText: AppLocalizations.of(context).code, border: OutlineInputBorder()),
              textCapitalization: TextCapitalization.characters,
            ),
          if (isEdit) const SizedBox(height: 12),
          if (!isEdit) ...[
            SwitchListTile(
              title: Text(AppLocalizations.of(context).crmActAutomaticCode),
              subtitle: Text(_codeAuto ? AppLocalizations.of(context).crmActTheCodeIsGeneratedAutomatically : AppLocalizations.of(context).crmActEnterAManualCode),
              value: _codeAuto,
              onChanged: (v) => setState(() => _codeAuto = v),
              contentPadding: EdgeInsets.zero,
            ),
            if (!_codeAuto) ...[
              TextFormField(
                controller: _codeController,
                decoration: InputDecoration(labelText: AppLocalizations.of(context).crmActManualCode, hintText: AppLocalizations.of(context).crmActExampleA001, border: OutlineInputBorder()),
                textCapitalization: TextCapitalization.characters,
              ),
              const SizedBox(height: 12),
            ],
          ],
          CrmSectionCard(
            title: t.crmSectionActivityLink,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                PersonComboboxWidget(
                  businessId: widget.businessId,
                  label: AppLocalizations.of(context).crmActCustomerCanStayEmptyForA,
                  hintText: AppLocalizations.of(context).repairShopCustomerHint,
                  isRequired: false,
                  personTypes: [PersonType.customer.persianName],
                  selectedPerson: _selectedPerson,
                  onChanged: (p) {
                    setState(() {
                      _selectedPerson = p;
                      _personId = p?.id;
                      if (_dealId != null && _dealPersonId != null && p?.id != _dealPersonId) {
                        _dealId = null;
                        _dealPersonId = null;
                        _dealLabel = '';
                      }
                    });
                  },
                ),
                const SizedBox(height: 12),
                if (!isEdit) ...[
                  if (_leadId != null)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8), side: BorderSide(color: Theme.of(context).colorScheme.outlineVariant)),
                      title: Text(t.crmActivityPickLead, style: Theme.of(context).textTheme.labelMedium),
                      subtitle: Text(_leadLabel, maxLines: 2, overflow: TextOverflow.ellipsis),
                      trailing: IconButton(
                        tooltip: t.crmActivityClearLead,
                        icon: const Icon(Icons.clear),
                        onPressed: _clearLead,
                      ),
                    )
                  else
                    OutlinedButton.icon(
                      onPressed: _pickLead,
                      icon: const Icon(Icons.person_search_outlined),
                      label: Text(t.crmActivityPickLead),
                    ),
                ] else if (_leadLabel.isNotEmpty)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(t.crmActivityPickLead, style: Theme.of(context).textTheme.labelMedium),
                    subtitle: Text(_leadLabel),
                  ),
                const SizedBox(height: 12),
                if (_dealId != null)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(8),
                      side: BorderSide(color: Theme.of(context).colorScheme.outlineVariant),
                    ),
                    title: Text(t.crmActivityPickDeal, style: Theme.of(context).textTheme.labelMedium),
                    subtitle: Text(_dealLabel, maxLines: 2, overflow: TextOverflow.ellipsis),
                    trailing: IconButton(
                      tooltip: t.crmActivityClearDeal,
                      icon: const Icon(Icons.clear),
                      onPressed: _clearDeal,
                    ),
                  )
                else
                  OutlinedButton.icon(
                    onPressed: _pickDeal,
                    icon: const Icon(Icons.handshake_outlined),
                    label: Text(t.crmActivityPickDeal),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          CrmSectionCard(
            title: t.crmSectionActivityDetails,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: SegmentedButton<String>(
                    segments: [
                      ButtonSegment(value: 'call', label: Text(t.crmActivityTypeCall), icon: const Icon(Icons.phone_outlined, size: 18)),
                      ButtonSegment(value: 'email', label: Text(t.crmActivityTypeEmail), icon: const Icon(Icons.email_outlined, size: 18)),
                      ButtonSegment(value: 'meeting', label: Text(t.crmActivityTypeMeeting), icon: const Icon(Icons.event_outlined, size: 18)),
                      ButtonSegment(value: 'note', label: Text(t.crmActivityTypeNote), icon: const Icon(Icons.sticky_note_2_outlined, size: 18)),
                    ],
                    selected: {_activityType},
                    emptySelectionAllowed: false,
                    showSelectedIcon: false,
                    onSelectionChanged: (s) {
                      if (s.isEmpty) return;
                      setState(() => _activityType = s.first);
                    },
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _subjectController,
                  decoration: InputDecoration(labelText: AppLocalizations.of(context).workflowConfigFieldSubject, border: OutlineInputBorder()),
                ),
                const SizedBox(height: 12),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(AppLocalizations.of(context).reportTemplateFieldDescription, style: Theme.of(context).textTheme.labelLarge),
                    if (_personId != null)
                      TextButton.icon(
                        onPressed: _loadingSuggest ? null : _suggestActivityText,
                        icon: _loadingSuggest ? const SizedBox(width: 14, height: 14, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.auto_awesome, size: 16),
                        label: Text(_loadingSuggest ? '...' : AppLocalizations.of(context).aiTicketSuggestionLabel),
                      ),
                  ],
                ),
                const SizedBox(height: 4),
                TextField(
                  controller: _descController,
                  decoration: InputDecoration(labelText: AppLocalizations.of(context).reportTemplateFieldDescription, alignLabelWithHint: true, border: OutlineInputBorder()),
                  maxLines: 3,
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          CrmCustomFieldInputs(
            businessId: widget.businessId,
            crmService: widget.crmService,
            entityType: 'activity',
            initialValues: _customFieldValues,
            onChanged: (values) => _customFieldValues = values,
          ),
          const SizedBox(height: 16),
          CrmSectionCard(
            title: t.crmSectionActivityScheduling,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (cal != null) ...[
                  DateInputField(
                    calendarController: cal,
                    labelText: AppLocalizations.of(context).crmActActivityDate,
                    value: DateTime(_activityDate.year, _activityDate.month, _activityDate.day),
                    onChanged: (d) {
                      if (d != null) setState(() => _activityDate = DateTime(d.year, d.month, d.day, _activityDate.hour, _activityDate.minute));
                    },
                  ),
                  const SizedBox(height: 12),
                  OutlinedButton.icon(
                    onPressed: () async {
                      final tod = await showTimePicker(
                        context: context,
                        initialTime: TimeOfDay.fromDateTime(_activityDate),
                      );
                      if (tod != null && mounted) {
                        setState(() => _activityDate = DateTime(_activityDate.year, _activityDate.month, _activityDate.day, tod.hour, tod.minute));
                      }
                    },
                    icon: const Icon(Icons.schedule),
                    label: Text('${t.crmNotesPickDateTime} · ${DateFormat('HH:mm').format(_activityDate)}'),
                  ),
                ] else ...[
                  Text(DateFormat('y/MM/dd HH:mm').format(_activityDate), style: Theme.of(context).textTheme.titleSmall),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    onPressed: _pickDateTimeFull,
                    icon: const Icon(Icons.edit_calendar_outlined),
                    label: Text(t.crmNotesPickDateTime),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 16),
          CrmSectionCard(
            title: AppLocalizations.of(context).crmActTaskFollowUp,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(AppLocalizations.of(context).crmActSaveAsATask),
                  subtitle: Text(AppLocalizations.of(context).crmActForFollowUpWithADue),
                  value: _isTask,
                  onChanged: (v) => setState(() => _isTask = v),
                ),
                if (_isTask) ...[
                  const SizedBox(height: 8),
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8), side: BorderSide(color: Theme.of(context).colorScheme.outlineVariant)),
                    title: Text(_dueAt == null ? AppLocalizations.of(context).crmActDueNotSet : AppLocalizations.of(context).crmActDueP0('${DateFormat('y/MM/dd HH:mm').format(_dueAt!)}')),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        TextButton(
                          onPressed: _pickDueAt,
                          child: Text(AppLocalizations.of(context).loanFacilityFieldContractDateHint),
                        ),
                        if (_dueAt != null)
                          TextButton(
                            onPressed: () => setState(() => _dueAt = null),
                            child: Text(AppLocalizations.of(context).clear),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    value: _priority,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).priority, isDense: true, border: OutlineInputBorder()),
                    items: [
                      DropdownMenuItem(value: 'low', child: Text(AppLocalizations.of(context).low)),
                      DropdownMenuItem(value: 'normal', child: Text(AppLocalizations.of(context).crmActNormal)),
                      DropdownMenuItem(value: 'high', child: Text(AppLocalizations.of(context).crmActHigh)),
                      DropdownMenuItem(value: 'urgent', child: Text(AppLocalizations.of(context).urgent)),
                    ],
                    onChanged: (v) => setState(() => _priority = v ?? 'normal'),
                  ),
                  const SizedBox(height: 12),
                  if (_businessUsers.isNotEmpty)
                    DropdownButtonFormField<int?>(
                      value: _assignedToUserId,
                      decoration: InputDecoration(labelText: AppLocalizations.of(context).crmActOwner, isDense: true, border: OutlineInputBorder()),
                      items: [
                        DropdownMenuItem<int?>(value: null, child: Text(AppLocalizations.of(context).workflowConfigNotSelected)),
                        ..._businessUsers.map((u) => DropdownMenuItem<int?>(
                              value: (u['id'] as num?)?.toInt(),
                              child: Text(u['name']?.toString() ?? ''),
                            )),
                      ],
                      onChanged: (v) => setState(() => _assignedToUserId = v),
                    ),
                  if (_businessUsers.isNotEmpty) const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    value: _status,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).loanFacilitySummaryStatus, isDense: true, border: OutlineInputBorder()),
                    items: [
                      DropdownMenuItem(value: 'open', child: Text(AppLocalizations.of(context).open)),
                      DropdownMenuItem(value: 'done', child: Text(AppLocalizations.of(context).oaProviderCompleted)),
                      DropdownMenuItem(value: 'cancelled', child: Text(AppLocalizations.of(context).distributionStatusCancelled)),
                    ],
                    onChanged: (v) => setState(() => _status = v ?? 'open'),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _pickDueAt() async {
    final picked = await showAdaptiveDatePicker(
      context: context,
      calendarController: widget.calendarController,
      initialDate: _dueAt ?? DateTime.now(),
      firstDate: DateTime(2000),
      lastDate: DateTime(2100),
    );
    if (picked == null || !mounted) return;
    final tod = await showTimePicker(
      context: context,
      initialTime: _dueAt != null ? TimeOfDay.fromDateTime(_dueAt!) : TimeOfDay.now(),
    );
    if (!mounted) return;
    setState(() => _dueAt = DateTime(picked.year, picked.month, picked.day, tod?.hour ?? 9, tod?.minute ?? 0));
  }

  Future<void> _suggestActivityText() async {
    if (_personId == null) return;
    setState(() => _loadingSuggest = true);
    try {
      final data = await widget.crmService.aiSuggestActivityText(
        businessId: widget.businessId,
        personId: _personId!,
        activityType: _activityType,
        dealId: _dealId,
      );
      if (!mounted) return;
      final text = data['suggested_text']?.toString();
      setState(() {
        _loadingSuggest = false;
        if (text != null) _descController.text = text;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loadingSuggest = false);
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _save() async {
    final isEdit = (widget.initial?['id']) != null;
    final personId = _selectedPerson?.id ?? _personId;
    final leadId = _leadId;
    if (!isEdit && personId == null && leadId == null) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmActSelectEitherACustomerOrA, isError: true);
      return;
    }
    setState(() => _saving = true);
    try {
      final id = (widget.initial?['id'] as num?)?.toInt();
      if (id != null) {
        await widget.crmService.updateActivity(
          businessId: widget.businessId,
          activityId: id,
          code: _codeController.text.trim().isEmpty ? null : _codeController.text.trim(),
          activityType: _activityType,
          subject: _subjectController.text.trim().isEmpty ? null : _subjectController.text.trim(),
          description: _descController.text.trim().isEmpty ? null : _descController.text.trim(),
          activityDate: _activityDate,
          dealId: _dealId,
          clearDeal: _dealId == null && (widget.initial?['deal_id'] != null),
          isTask: _isTask,
          dueAt: _isTask ? _dueAt : null,
          status: _isTask ? _status : null,
          priority: _isTask ? _priority : null,
          assignedToUserId: _isTask ? _assignedToUserId : null,
          customFields: _customFieldValues,
        );
      } else {
        await widget.crmService.createActivity(
          businessId: widget.businessId,
          personId: personId,
          leadId: leadId,
          activityType: _activityType,
          code: _codeAuto ? null : (_codeController.text.trim().isEmpty ? null : _codeController.text.trim()),
          subject: _subjectController.text.trim().isEmpty ? null : _subjectController.text.trim(),
          description: _descController.text.trim().isEmpty ? null : _descController.text.trim(),
          activityDate: _activityDate,
          dealId: _dealId,
          isTask: _isTask,
          dueAt: _isTask ? _dueAt : null,
          status: _isTask ? _status : null,
          priority: _isTask ? _priority : null,
          assignedToUserId: _isTask ? _assignedToUserId : null,
          customFields: _customFieldValues,
        );
      }
      if (!mounted) return;
      Navigator.of(context).pop();
      widget.onSaved();
      SnackBarHelper.show(context, message: AppLocalizations.of(context).saved);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }
}
