import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/crm_service.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/crm/crm_delete_confirm_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_responsive_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_section_card.dart';
import 'package:hesabix_ui/widgets/permission/permission_widgets.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

/// صفحه لیست فرایندهای CRM (فانل سرنخ، pipeline فروش و ...)
class CrmProcessDefinitionsPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const CrmProcessDefinitionsPage({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  State<CrmProcessDefinitionsPage> createState() => _CrmProcessDefinitionsPageState();
}

class _CrmProcessDefinitionsPageState extends State<CrmProcessDefinitionsPage> {
  final CrmService _crmService = CrmService(apiClient: ApiClient());
  List<dynamic> _items = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    final openAdd = GoRouterState.of(context).uri.queryParameters['openAdd'] == '1';
    if (openAdd) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _onAdd();
      });
    }
    _load();
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await _crmService.listProcessDefinitions(businessId: widget.businessId);
      if (!mounted) return;
      final list = result is List ? result : (result['data'] is List ? result['data'] as List : <dynamic>[]);
      setState(() {
        _items = List<dynamic>.from(list);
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

  @override
  Widget build(BuildContext context) {
    if (!widget.authStore.canReadSection('crm')) {
      return AccessDeniedPage(message: AppLocalizations.of(context).crmWebChatAccessDenied);
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).crmMenuProcessDefinitions),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          if (widget.authStore.hasBusinessPermission('crm', 'write'))
            IconButton(
              icon: const Icon(Icons.add),
              onPressed: _onAdd,
              tooltip: AppLocalizations.of(context).crmProcNewProcess,
            ),
        ],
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
                      TextButton.icon(
                        onPressed: _load,
                        icon: const Icon(Icons.refresh),
                        label: Text(AppLocalizations.of(context).loanFacilityRetry),
                      ),
                    ],
                  ),
                )
              : _items.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(Icons.account_tree_outlined, size: 64, color: Theme.of(context).colorScheme.outline),
                          const SizedBox(height: 16),
                          Text(AppLocalizations.of(context).crmProcNoProcessIsDefinedYet),
                          if (widget.authStore.hasBusinessPermission('crm', 'write')) ...[
                            const SizedBox(height: 8),
                            FilledButton.icon(
                              onPressed: _onAdd,
                              icon: const Icon(Icons.add),
                              label: Text(AppLocalizations.of(context).crmProcessSectionMain),
                            ),
                          ],
                        ],
                      ),
                    )
                  : RefreshIndicator(
                      onRefresh: _load,
                      child: ListView.builder(
                        padding: const EdgeInsets.all(16),
                        itemCount: _items.length,
                        itemBuilder: (context, index) {
                          final item = _items[index] as Map<String, dynamic>?;
                          if (item == null) return const SizedBox.shrink();
                          final id = item['id'] as int?;
                          final name = item['name'] as String? ?? '';
                          final code = item['code'] as String? ?? '';
                          final processType = item['process_type'] as String? ?? '';
                          final stages = item['stages'] as List<dynamic>? ?? [];
                          final isActive = item['is_active'] == true;
                          final typeLabel = _processTypeLabel(processType);
                          return Card(
                            margin: const EdgeInsets.only(bottom: 8),
                            child: ListTile(
                              leading: CircleAvatar(
                                backgroundColor: isActive ? Theme.of(context).colorScheme.primaryContainer : Theme.of(context).colorScheme.surfaceContainerHighest,
                                child: Icon(Icons.account_tree, color: isActive ? Theme.of(context).colorScheme.onPrimaryContainer : Theme.of(context).colorScheme.outline),
                              ),
                              title: Text(name),
                              subtitle: Text(AppLocalizations.of(context).crmProcP0P1P2Stages('${typeLabel}', '${code}', '${stages.length}')),
                              trailing: widget.authStore.hasBusinessPermission('crm', 'write')
                                  ? PopupMenuButton<String>(
                                      onSelected: (value) {
                                        if (value == 'edit') _onEdit(item);
                                        if (value == 'stages') _onManageStages(item);
                                        if (value == 'delete') _onDelete(id, name);
                                      },
                                      itemBuilder: (_) => [
                                        PopupMenuItem(value: 'edit', child: Text(AppLocalizations.of(context).reportTemplateEdit)),
                                        PopupMenuItem(value: 'stages', child: Text(AppLocalizations.of(context).crmProcManageStages)),
                                        PopupMenuItem(value: 'delete', child: Text(AppLocalizations.of(context).reportTemplateDelete)),
                                      ],
                                    )
                                  : null,
                              onTap: () => _onEdit(item),
                            ),
                          );
                        },
                      ),
                    ),
      floatingActionButton: widget.authStore.hasBusinessPermission('crm', 'write') && _items.isNotEmpty
          ? FloatingActionButton(
              onPressed: _onAdd,
              child: const Icon(Icons.add),
              tooltip: AppLocalizations.of(context).crmProcNewProcess,
            )
          : null,
    );
  }

  String _processTypeLabel(String type) {
    switch (type) {
      case 'lead_funnel':
        return AppLocalizations.of(context).crmProcLeadFunnel;
      case 'sales_pipeline':
        return AppLocalizations.of(context).crmConvertPipelineLabel;
      case 'activity_type':
        return AppLocalizations.of(context).personDlgActivityType;
      case 'lead_source':
        return AppLocalizations.of(context).crmProcLeadSource;
      default:
        return type;
    }
  }

  void _onAdd() {
    if (!widget.authStore.hasBusinessPermission('crm', 'write')) return;
    showDialog<void>(
      context: context,
      builder: (ctx) => _ProcessDefinitionFormDialog(
        businessId: widget.businessId,
        onSaved: () {
          _load();
        },
      ),
    );
  }

  void _onEdit(Map<String, dynamic> item) {
    showDialog<void>(
      context: context,
      builder: (ctx) => _ProcessDefinitionFormDialog(
        businessId: widget.businessId,
        initial: item,
        onSaved: () {
          _load();
        },
      ),
    );
  }

  void _onManageStages(Map<String, dynamic> item) {
    final defId = item['id'] as int?;
    if (defId == null) return;
    showDialog<void>(
      context: context,
      builder: (ctx) => _StagesManagementDialog(
        businessId: widget.businessId,
        definitionId: defId,
        processName: item['name']?.toString() ?? '',
        stages: List<Map<String, dynamic>>.from(
          (item['stages'] is List) ? (item['stages'] as List).map((e) => Map<String, dynamic>.from(e as Map)) : [],
        ),
        crmService: _crmService,
        canWrite: widget.authStore.hasBusinessPermission('crm', 'write'),
        onSaved: () => _load(),
      ),
    );
  }

  Future<void> _onDelete(int? id, String name) async {
    if (id == null) return;
    final t = AppLocalizations.of(context);
    final ok = await showCrmDeleteConfirmDialog(
      context,
      title: t.crmDeleteProcessTitle,
      message: t.crmDeleteProcessMessage(name),
    );
    if (ok != true || !mounted) return;
    try {
      await _crmService.deleteProcessDefinition(businessId: widget.businessId, definitionId: id);
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmProcProcessDeleted);
      _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }
}

/// دیالوگ ایجاد/ویرایش فرایند
class _ProcessDefinitionFormDialog extends StatefulWidget {
  final int businessId;
  final Map<String, dynamic>? initial;
  final VoidCallback onSaved;

  const _ProcessDefinitionFormDialog({
    required this.businessId,
    this.initial,
    required this.onSaved,
  });

  @override
  State<_ProcessDefinitionFormDialog> createState() => _ProcessDefinitionFormDialogState();
}

class _StageInput {
  final TextEditingController code;
  final TextEditingController name;
  int orderIndex;
  _StageInput({required this.code, required this.name, this.orderIndex = 0});
}

class _ProcessDefinitionFormDialogState extends State<_ProcessDefinitionFormDialog> {
  final CrmService _crmService = CrmService(apiClient: ApiClient());
  final _formKey = GlobalKey<FormState>();
  late TextEditingController _codeController;
  late TextEditingController _nameController;
  late TextEditingController _descController;
  String _processType = 'lead_funnel';
  bool _isDefault = false;
  bool _isActive = true;
  bool _saving = false;
  final List<_StageInput> _stageInputs = [];

  @override
  void initState() {
    super.initState();
    final i = widget.initial;
    _codeController = TextEditingController(text: i?['code']?.toString() ?? '');
    _nameController = TextEditingController(text: i?['name']?.toString() ?? '');
    _descController = TextEditingController(text: i?['description']?.toString() ?? '');
    _processType = i?['process_type']?.toString() ?? 'lead_funnel';
    _isDefault = i?['is_default'] == true;
    _isActive = i?['is_active'] != false;
  }

  void _addStageInput() {
    setState(() {
      _stageInputs.add(_StageInput(
        code: TextEditingController(),
        name: TextEditingController(),
        orderIndex: _stageInputs.length,
      ));
    });
  }

  void _removeStageInput(int index) {
    setState(() {
      final s = _stageInputs.removeAt(index);
      s.code.dispose();
      s.name.dispose();
      for (var i = 0; i < _stageInputs.length; i++) {
        _stageInputs[i].orderIndex = i;
      }
    });
  }

  @override
  void dispose() {
    _codeController.dispose();
    _nameController.dispose();
    _descController.dispose();
    for (final s in _stageInputs) {
      s.code.dispose();
      s.name.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isEdit = widget.initial != null;
    final t = AppLocalizations.of(context);
    return CrmResponsiveDialog(
      title: isEdit ? AppLocalizations.of(context).crmProcEditProcess : AppLocalizations.of(context).crmProcNewProcess,
      subtitle: t.crmProcessFormSubtitle,
      actions: [
        TextButton(onPressed: _saving ? null : () => Navigator.of(context).pop(), child: Text(t.cancel)),
        FilledButton(
          onPressed: _saving ? null : _save,
          child: _saving ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2)) : Text(AppLocalizations.of(context).save),
        ),
      ],
      child: Form(
        key: _formKey,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            CrmSectionCard(
              title: t.crmProcessSectionMain,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (!isEdit)
                    DropdownButtonFormField<String>(
                      value: _processType,
                      decoration: InputDecoration(labelText: AppLocalizations.of(context).crmProcProcessType, border: OutlineInputBorder()),
                      items: [
                        DropdownMenuItem(value: 'lead_funnel', child: Text(AppLocalizations.of(context).crmProcLeadFunnel)),
                        DropdownMenuItem(value: 'sales_pipeline', child: Text(AppLocalizations.of(context).crmConvertPipelineLabel)),
                        DropdownMenuItem(value: 'activity_type', child: Text(AppLocalizations.of(context).personDlgActivityType)),
                        DropdownMenuItem(value: 'lead_source', child: Text(AppLocalizations.of(context).crmProcLeadSource)),
                      ],
                      onChanged: (v) => setState(() => _processType = v ?? _processType),
                    ),
                  if (!isEdit) const SizedBox(height: 12),
                  TextFormField(
                    controller: _codeController,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).code, border: OutlineInputBorder()),
                    readOnly: isEdit,
                    validator: (v) => v == null || v.trim().isEmpty ? AppLocalizations.of(context).aiVoiceAdminRequired : null,
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _nameController,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).firstName, border: OutlineInputBorder()),
                    validator: (v) => v == null || v.trim().isEmpty ? AppLocalizations.of(context).aiVoiceAdminRequired : null,
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _descController,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).reportTemplateFieldDescription, border: OutlineInputBorder()),
                    maxLines: 2,
                  ),
                  const SizedBox(height: 8),
                  CheckboxListTile(
                    title: Text(AppLocalizations.of(context).isActive),
                    value: _isActive,
                    onChanged: (v) => setState(() => _isActive = v ?? true),
                    controlAffinity: ListTileControlAffinity.leading,
                    contentPadding: EdgeInsets.zero,
                  ),
                  CheckboxListTile(
                    title: Text(AppLocalizations.of(context).crmProcDefaultForThisType),
                    value: _isDefault,
                    onChanged: (v) => setState(() => _isDefault = v ?? false),
                    controlAffinity: ListTileControlAffinity.leading,
                    contentPadding: EdgeInsets.zero,
                  ),
                ],
              ),
            ),
            if (!isEdit) ...[
              const SizedBox(height: 16),
              CrmSectionCard(
                title: t.crmProcessSectionStages,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Align(
                      alignment: AlignmentDirectional.centerEnd,
                      child: TextButton.icon(
                        onPressed: _addStageInput,
                        icon: const Icon(Icons.add, size: 18),
                        label: Text(AppLocalizations.of(context).crmProcAddStage),
                      ),
                    ),
                    ...List.generate(_stageInputs.length, (i) {
                      final s = _stageInputs[i];
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: Row(
                          children: [
                            Expanded(
                              child: TextField(
                                controller: s.code,
                                decoration: InputDecoration(labelText: AppLocalizations.of(context).code, isDense: true, border: OutlineInputBorder()),
                                textCapitalization: TextCapitalization.none,
                              ),
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              flex: 2,
                              child: TextField(
                                controller: s.name,
                                decoration: InputDecoration(labelText: AppLocalizations.of(context).firstName, isDense: true, border: OutlineInputBorder()),
                              ),
                            ),
                            IconButton(
                              icon: const Icon(Icons.remove_circle_outline),
                              onPressed: () => _removeStageInput(i),
                              tooltip: AppLocalizations.of(context).reportTemplateDelete,
                            ),
                          ],
                        ),
                      );
                    }),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      if (widget.initial != null) {
        final id = widget.initial!['id'] as int?;
        if (id == null) throw Exception(AppLocalizations.of(context).crmProcInvalidProcessId);
        await _crmService.updateProcessDefinition(
          businessId: widget.businessId,
          definitionId: id,
          name: _nameController.text.trim(),
          description: _descController.text.trim().isEmpty ? null : _descController.text.trim(),
          isDefault: _isDefault,
          isActive: _isActive,
        );
      } else {
        final stages = <Map<String, dynamic>>[];
        for (var i = 0; i < _stageInputs.length; i++) {
          final s = _stageInputs[i];
          final code = s.code.text.trim();
          final name = s.name.text.trim();
          if (code.isNotEmpty && name.isNotEmpty) {
            stages.add({'stage_code': code, 'name': name, 'order_index': i});
          }
        }
        await _crmService.createProcessDefinition(
          businessId: widget.businessId,
          processType: _processType,
          code: _codeController.text.trim(),
          name: _nameController.text.trim(),
          description: _descController.text.trim().isEmpty ? null : _descController.text.trim(),
          isDefault: _isDefault,
          isActive: _isActive,
          stages: stages,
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

/// دیالوگ مدیریت مراحل یک فرایند
class _StagesManagementDialog extends StatefulWidget {
  final int businessId;
  final int definitionId;
  final String processName;
  final List<Map<String, dynamic>> stages;
  final CrmService crmService;
  final bool canWrite;
  final VoidCallback onSaved;

  const _StagesManagementDialog({
    required this.businessId,
    required this.definitionId,
    required this.processName,
    required this.stages,
    required this.crmService,
    required this.canWrite,
    required this.onSaved,
  });

  @override
  State<_StagesManagementDialog> createState() => _StagesManagementDialogState();
}

class _StagesManagementDialogState extends State<_StagesManagementDialog> {
  late List<Map<String, dynamic>> _stages;

  @override
  void initState() {
    super.initState();
    _stages = List.from(widget.stages);
  }

  Future<void> _loadStages() async {
    try {
      final result = await widget.crmService.listStages(
        businessId: widget.businessId,
        definitionId: widget.definitionId,
      );
      if (!mounted) return;
      List<dynamic> list = [];
      if (result is List) {
        list = List<dynamic>.from(result as List);
      } else if (result is Map) {
        final d = result['data'];
        final i = result['items'];
        if (d is List) {
          list = List<dynamic>.from(d);
        } else if (i is List) {
          list = List<dynamic>.from(i);
        }
      }
      final stages = list.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map)).toList();
      stages.sort((a, b) => ((a['order_index'] as num?) ?? 0).compareTo((b['order_index'] as num?) ?? 0));
      setState(() {
        _stages = stages;
      });
    } catch (_) {}
  }

  Future<void> _onAddStage() async {
    final code = TextEditingController();
    final name = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).crmProcAddStage),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: code,
              decoration: InputDecoration(labelText: AppLocalizations.of(context).crmProcStageCode),
              textCapitalization: TextCapitalization.none,
            ),
            const SizedBox(height: 12),
            TextField(
              controller: name,
              decoration: InputDecoration(labelText: AppLocalizations.of(context).firstName),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text(AppLocalizations.of(context).add)),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    if (code.text.trim().isEmpty || name.text.trim().isEmpty) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmProcCodeAndNameAreRequired, isError: true);
      return;
    }
    try {
      await widget.crmService.createStage(
        businessId: widget.businessId,
        definitionId: widget.definitionId,
        stageCode: code.text.trim(),
        name: name.text.trim(),
        orderIndex: _stages.length,
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmProcStageAdded);
      _loadStages();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _moveStage(int index, int delta) async {
    final target = index + delta;
    if (target < 0 || target >= _stages.length) return;
    final current = _stages[index];
    final other = _stages[target];
    final currentId = current['id'] as int?;
    final otherId = other['id'] as int?;
    if (currentId == null || otherId == null) return;
    try {
      await widget.crmService.updateStage(
        businessId: widget.businessId,
        definitionId: widget.definitionId,
        stageId: currentId,
        orderIndex: target,
      );
      await widget.crmService.updateStage(
        businessId: widget.businessId,
        definitionId: widget.definitionId,
        stageId: otherId,
        orderIndex: index,
      );
      if (!mounted) return;
      _loadStages();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _editStage(Map<String, dynamic> stage) async {
    final id = stage['id'] as int?;
    if (id == null) return;
    final name = TextEditingController(text: stage['name']?.toString() ?? '');
    final color = TextEditingController(text: stage['color']?.toString() ?? '');
    var isWin = stage['is_win'] == true;
    var isLost = stage['is_lost'] == true;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: Text(AppLocalizations.of(context).crmProcEditStage),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: name, decoration: InputDecoration(labelText: AppLocalizations.of(context).firstName)),
              TextField(controller: color, decoration: InputDecoration(labelText: AppLocalizations.of(context).crmProcColorSuchAs1d4ed8)),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(AppLocalizations.of(context).crmProcWonStage),
                value: isWin,
                onChanged: (v) => setLocal(() {
                  isWin = v;
                  if (v) isLost = false;
                }),
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(AppLocalizations.of(context).crmProcLostStage),
                value: isLost,
                onChanged: (v) => setLocal(() {
                  isLost = v;
                  if (v) isWin = false;
                }),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).save)),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) {
      name.dispose();
      color.dispose();
      return;
    }
    final stageName = name.text.trim();
    final stageColor = color.text.trim();
    name.dispose();
    color.dispose();
    if (stageName.isEmpty) return;
    if (stageColor.isNotEmpty && !RegExp(r'^#[0-9A-Fa-f]{6}$').hasMatch(stageColor)) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmProcColorMustLookLike1d4ed8, isError: true);
      return;
    }
    try {
      await widget.crmService.updateStage(
        businessId: widget.businessId,
        definitionId: widget.definitionId,
        stageId: id,
        name: stageName,
        color: stageColor,
        isWin: isWin,
        isLost: isLost,
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmProcStageSaved);
      _loadStages();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _onDeleteStage(Map<String, dynamic> stage) async {
    final id = stage['id'] as int?;
    if (id == null) return;
    final stageName = stage['name']?.toString() ?? '';
    final t = AppLocalizations.of(context);
    final ok = await showCrmDeleteConfirmDialog(
      context,
      title: t.crmDeleteStageTitle,
      message: t.crmDeleteStageMessage(stageName),
    );
    if (ok != true || !mounted) return;
    try {
      await widget.crmService.deleteStage(
        businessId: widget.businessId,
        definitionId: widget.definitionId,
        stageId: id,
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmProcStageDeleted);
      _loadStages();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(AppLocalizations.of(context).crmProcProcessStagesP0('${widget.processName}')),
      content: SizedBox(
        width: 400,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (widget.canWrite)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: FilledButton.icon(
                  onPressed: _onAddStage,
                  icon: const Icon(Icons.add),
                  label: Text(AppLocalizations.of(context).crmProcAddStage),
                ),
              ),
            Flexible(
              child: _stages.isEmpty
                  ? Center(child: Text(AppLocalizations.of(context).crmProcNoStageIsDefined))
                  : ListView.builder(
                      shrinkWrap: true,
                      itemCount: _stages.length,
                      itemBuilder: (context, index) {
                        final s = _stages[index];
                        final name = s['name']?.toString() ?? '';
                        final code = s['stage_code']?.toString() ?? '';
                        final id = s['id'] as int?;
                        final isWin = s['is_win'] == true;
                        final isLost = s['is_lost'] == true;
                        final colorHex = s['color']?.toString() ?? '';
                        final parsed = RegExp(r'^#[0-9A-Fa-f]{6}$').hasMatch(colorHex)
                            ? Color(int.parse(colorHex.replaceFirst('#', '0xFF')))
                            : null;
                        final onColor = parsed == null ? null : (parsed.computeLuminance() > 0.5 ? Colors.black : Colors.white);
                        return ListTile(
                          leading: CircleAvatar(
                            backgroundColor: parsed ?? Theme.of(context).colorScheme.surfaceContainerHighest,
                            child: Text('${index + 1}', style: TextStyle(color: onColor)),
                          ),
                          title: Text(name),
                          subtitle: Text([
                            code,
                            if (isWin) AppLocalizations.of(context).crmProcWon,
                            if (isLost) AppLocalizations.of(context).crmProcLost,
                          ].join(' · ')),
                          trailing: widget.canWrite && id != null
                              ? Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    IconButton(
                                      icon: const Icon(Icons.arrow_upward),
                                      tooltip: AppLocalizations.of(context).crmProcMoveUp,
                                      onPressed: index == 0 ? null : () => _moveStage(index, -1),
                                    ),
                                    IconButton(
                                      icon: const Icon(Icons.arrow_downward),
                                      tooltip: AppLocalizations.of(context).crmProcMoveDown,
                                      onPressed: index == _stages.length - 1 ? null : () => _moveStage(index, 1),
                                    ),
                                    IconButton(
                                      icon: const Icon(Icons.edit_outlined),
                                      tooltip: AppLocalizations.of(context).reportTemplateEdit,
                                      onPressed: () => _editStage(s),
                                    ),
                                    IconButton(
                                      icon: const Icon(Icons.delete_outline),
                                      onPressed: () => _onDeleteStage(s),
                                      tooltip: AppLocalizations.of(context).reportTemplateDelete,
                                    ),
                                  ],
                                )
                              : null,
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () {
            widget.onSaved();
            Navigator.of(context).pop();
          },
          child: Text(AppLocalizations.of(context).close),
        ),
      ],
    );
  }
}
