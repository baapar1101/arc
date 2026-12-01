import 'dart:async';

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/services/crm_service.dart';
import 'package:hesabix_ui/services/person_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/crm/crm_ai_assistant_widget.dart';
import 'package:hesabix_ui/widgets/crm/crm_close_deal_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_deal_form_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_next_action_banner.dart';
import 'package:hesabix_ui/widgets/crm/crm_delete_confirm_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_follow_up_field.dart';
import 'package:hesabix_ui/widgets/crm/crm_section_card.dart';
import 'package:hesabix_ui/widgets/crm/crm_sequence_enroll_button.dart';
import 'package:hesabix_ui/widgets/permission/permission_widgets.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:intl/intl.dart';

/// صفحه رکورد فرصت فروش: هدر، اکشن سریع، پایپلاین، تایم‌لاین.
class CrmDealRecordPage extends StatefulWidget {
  final int businessId;
  final int dealId;
  final AuthStore authStore;
  final CalendarController? calendarController;

  const CrmDealRecordPage({
    super.key,
    required this.businessId,
    required this.dealId,
    required this.authStore,
    this.calendarController,
  });

  @override
  State<CrmDealRecordPage> createState() => _CrmDealRecordPageState();
}

class _CrmDealRecordPageState extends State<CrmDealRecordPage> {
  final CrmService _crm = CrmService(apiClient: ApiClient());
  final PersonService _personService = PersonService(apiClient: ApiClient());
  Map<String, dynamic>? _deal;
  List<Map<String, dynamic>> _processDefs = [];
  List<Map<String, dynamic>> _stages = [];
  List<Map<String, dynamic>> _lines = [];
  List<dynamic> _activities = [];
  List<dynamic> _history = [];
  bool _loading = true;
  bool _timelineLoading = false;
  String? _error;
  bool _savingStage = false;

  bool get _canWrite => widget.authStore.hasBusinessPermission('crm', 'write');
  bool get _isClosed => _deal?['closed_at'] != null;

  @override
  void initState() {
    super.initState();
    _bootstrap();
  }

  Future<void> _bootstrap() async {
    await _loadProcessDefs();
    await _load();
  }

  Future<void> _loadProcessDefs() async {
    try {
      final result = await _crm.listProcessDefinitions(
        businessId: widget.businessId,
        processType: 'sales_pipeline',
        isActive: true,
      );
      final list = result is List
          ? result
          : (result is Map && result['data'] is List ? result['data'] as List : <dynamic>[]);
      if (!mounted) return;
      setState(() {
        _processDefs = list.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map)).toList();
      });
    } catch (_) {}
  }

  void _syncStages() {
    final pid = _deal?['process_definition_id'] as int?;
    final proc = _processDefs.cast<Map<String, dynamic>?>().firstWhere(
          (p) => p?['id'] == pid,
          orElse: () => null,
        );
    _stages = (proc?['stages'] is List
            ? (proc!['stages'] as List).cast<Map<String, dynamic>>()
            : <Map<String, dynamic>>[])
        .toList();
    _stages.sort((a, b) => ((a['order_index'] ?? 0) as num).compareTo((b['order_index'] ?? 0) as num));
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final deal = await _crm.getDeal(businessId: widget.businessId, dealId: widget.dealId);
      List<Map<String, dynamic>> lines = [];
      try {
        lines = await _crm.getDealLines(businessId: widget.businessId, dealId: widget.dealId);
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _deal = deal;
        _lines = lines;
        _loading = false;
      });
      _syncStages();
      unawaited(_loadTimeline());
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  Future<void> _loadTimeline() async {
    setState(() => _timelineLoading = true);
    try {
      final results = await Future.wait([
        _crm.listActivities(businessId: widget.businessId, dealId: widget.dealId, limit: 40),
        _crm.getDealHistory(businessId: widget.businessId, dealId: widget.dealId, limit: 40),
      ]);
      if (!mounted) return;
      final actData = results[0] as Map<String, dynamic>;
      final acts = actData['items'] is List ? actData['items'] as List : <dynamic>[];
      setState(() {
        _activities = acts;
        _history = results[1] as List<dynamic>;
        _timelineLoading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _timelineLoading = false);
    }
  }

  bool _isTerminalStage(int? stageId) {
    final s = _stages.cast<Map<String, dynamic>?>().firstWhere((e) => e?['id'] == stageId, orElse: () => null);
    return s?['is_win'] == true || s?['is_lost'] == true;
  }

  Future<void> _changeStage(int? stageId) async {
    if (stageId == null || !_canWrite || _isClosed) return;
    if (_isTerminalStage(stageId)) {
      await showCrmCloseDealDialog(
        context,
        businessId: widget.businessId,
        dealId: widget.dealId,
        crmService: _crm,
        stages: _stages,
        currentStageId: stageId,
        documentId: (_deal?['document_id'] as num?)?.toInt(),
        onClosed: _load,
      );
      return;
    }
    setState(() => _savingStage = true);
    try {
      final updated = await _crm.updateDeal(
        businessId: widget.businessId,
        dealId: widget.dealId,
        stageId: stageId,
      );
      if (!mounted) return;
      setState(() {
        _deal = {...?_deal, ...updated};
        _savingStage = false;
      });
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmDlRStageUpdated);
      unawaited(_loadTimeline());
    } catch (e) {
      if (!mounted) return;
      setState(() => _savingStage = false);
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _setFollowUp(DateTime? at) async {
    if (!_canWrite || _isClosed) return;
    try {
      final updated = await _crm.updateDeal(
        businessId: widget.businessId,
        dealId: widget.dealId,
        nextFollowUpAt: at,
        clearNextFollowUp: at == null,
      );
      if (!mounted) return;
      setState(() => _deal = {...?_deal, ...updated, 'next_follow_up_at': at?.toIso8601String()});
      SnackBarHelper.show(context, message: at == null ? AppLocalizations.of(context).crmDlRFollowUpCleared : AppLocalizations.of(context).crmDlRFollowUpSet);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _openFullEdit() async {
    if (_deal == null) return;
    await showDialog<void>(
      context: context,
      builder: (ctx) => CrmDealFormDialog(
        businessId: widget.businessId,
        authStore: widget.authStore,
        processDefs: _processDefs,
        crmService: _crm,
        personService: _personService,
        calendarController: widget.calendarController,
        initial: _deal,
        onSaved: () {},
      ),
    );
    if (mounted) await _load();
  }

  Future<void> _closeDeal() async {
    await showCrmCloseDealDialog(
      context,
      businessId: widget.businessId,
      dealId: widget.dealId,
      crmService: _crm,
      stages: _stages,
      currentStageId: _deal?['stage_id'] as int?,
      documentId: (_deal?['document_id'] as num?)?.toInt(),
      onClosed: _load,
    );
  }

  Future<void> _issueProforma() async {
    try {
      await _crm.convertDealToInvoice(
        businessId: widget.businessId,
        dealId: widget.dealId,
        isProforma: true,
        closeAsWon: false,
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmDlRProformaIssued);
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _setForecast(String? category) async {
    try {
      await _crm.setDealForecast(businessId: widget.businessId, dealId: widget.dealId, forecastCategory: category);
      if (!mounted) return;
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  bool _organizationIncludesPerson(Map<String, dynamic> org, int personId) {
    if ((org['billing_person_id'] as num?)?.toInt() == personId) return true;
    final ids = org['contact_ids'];
    if (ids is List) {
      for (final item in ids) {
        if (item is num && item.toInt() == personId) return true;
      }
    }
    return false;
  }

  Future<void> _attachOrganization() async {
    try {
      final orgs = await _crm.listOrganizations(businessId: widget.businessId);
      if (!mounted) return;
      final personId = (_deal?['person_id'] as num?)?.toInt();
      final compatible = personId == null
          ? <Map<String, dynamic>>[]
          : orgs.where((org) => _organizationIncludesPerson(org, personId)).toList();
      final selected = await showDialog<int?>(
        context: context,
        builder: (ctx) => SimpleDialog(
          title: Text(AppLocalizations.of(context).crmDlROrganization),
          children: [
            SimpleDialogOption(onPressed: () => Navigator.pop(ctx, 0), child: Text(AppLocalizations.of(context).crmDlRNoOrganization)),
            if (compatible.isEmpty)
              Padding(
                padding: EdgeInsets.fromLTRB(24, 8, 24, 12),
                child: Text(AppLocalizations.of(context).crmDlRNoOrganizationHasThisPersonAs),
              ),
            for (final org in compatible)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(ctx, org['id'] as int?),
                child: Text(org['name']?.toString() ?? ''),
              ),
          ],
        ),
      );
      if (selected == null || !mounted) return;
      await _crm.setDealOrganization(
        businessId: widget.businessId,
        dealId: widget.dealId,
        organizationId: selected == 0 ? null : selected,
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _delete() async {
    final t = AppLocalizations.of(context);
    final title = _deal?['title']?.toString() ?? '';
    final ok = await showCrmDeleteConfirmDialog(
      context,
      title: t.crmDeleteDealTitle,
      message: t.crmDeleteDealMessage(title),
    );
    if (ok != true || !mounted) return;
    try {
      await _crm.deleteDeal(businessId: widget.businessId, dealId: widget.dealId);
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmDlRSalesOpportunityDeleted);
      context.go('/business/${widget.businessId}/crm/deals');
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  Future<void> _quickLogActivity(String type) async {
    if (!_canWrite) return;
    final labels = {'call': AppLocalizations.of(context).authStepContact, 'email': AppLocalizations.of(context).email, 'meeting': AppLocalizations.of(context).crmActivityTypeMeeting, 'note': AppLocalizations.of(context).loanFacilityFieldNotes};
    final subjectCtrl = TextEditingController(text: labels[type] ?? type);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).crmDlRRecordP0('${labels[type] ?? type}')),
        content: TextField(
          controller: subjectCtrl,
          decoration: InputDecoration(labelText: AppLocalizations.of(context).workflowConfigFieldSubject, border: OutlineInputBorder()),
          autofocus: true,
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).submit)),
        ],
      ),
    );
    final subject = subjectCtrl.text.trim();
    subjectCtrl.dispose();
    if (ok != true || !mounted) return;
    try {
      await _crm.createActivity(
        businessId: widget.businessId,
        dealId: widget.dealId,
        personId: (_deal?['person_id'] as num?)?.toInt(),
        activityType: type,
        subject: subject.isEmpty ? (labels[type] ?? type) : subject,
        activityDate: DateTime.now(),
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).personDlgActivityRecorded);
      unawaited(_loadTimeline());
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    }
  }

  String _money(dynamic v) => NumberFormat('#,##0').format((v as num?) ?? 0);

  String _fmtDt(dynamic iso) {
    final s = iso?.toString();
    if (s == null || s.isEmpty) return '';
    final dt = DateTime.tryParse(s);
    if (dt == null) return s;
    final jalali = widget.calendarController?.isJalali ?? ApiClient.getCalendarController()?.isJalali ?? true;
    return HesabixDateUtils.formatDateTime(dt, jalali);
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.authStore.canReadSection('crm')) {
      return AccessDeniedPage(message: AppLocalizations.of(context).crmWebChatAccessDenied);
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(_deal?['title']?.toString() ?? AppLocalizations.of(context).oaLinkDeal),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loading ? null : _load, tooltip: AppLocalizations.of(context).pluginMarketplaceRefresh),
          if (_canWrite)
            IconButton(icon: const Icon(Icons.edit_outlined), onPressed: _deal == null ? null : _openFullEdit, tooltip: AppLocalizations.of(context).crmDlRFullEdit),
          if (_canWrite)
            PopupMenuButton<String>(
              onSelected: (v) {
                if (v == 'close' && !_isClosed) _closeDeal();
                if (v == 'proforma') _issueProforma();
                if (v == 'delete') _delete();
              },
              itemBuilder: (_) => [
                if (!_isClosed) PopupMenuItem(value: 'close', child: Text(AppLocalizations.of(context).crmDlRCloseDeal)),
                PopupMenuItem(value: 'proforma', child: Text(AppLocalizations.of(context).crmDlRIssueProforma)),
                PopupMenuItem(value: 'delete', child: Text(AppLocalizations.of(context).reportTemplateDelete)),
              ],
            ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                      const SizedBox(height: 12),
                      FilledButton.tonal(onPressed: _load, child: Text(AppLocalizations.of(context).loanFacilityRetry)),
                    ],
                  ),
                )
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView(
                    padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
                    children: [
                      _buildHeader(),
                      const SizedBox(height: 12),
                      if (_deal?['next_action'] is Map) ...[
                        CrmNextActionBanner(
                          action: Map<String, dynamic>.from(_deal!['next_action'] as Map),
                          businessId: widget.businessId,
                        ),
                        const SizedBox(height: 12),
                      ],
                      CrmSectionCard(
                        title: AppLocalizations.of(context).crmDlRForecastCategory,
                        subtitle: AppLocalizations.of(context).crmDlRClosedWonIsClosedLostIs,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(_forecastLabel(context, _deal?['forecast_category']?.toString())),
                            if (_canWrite && !_isClosed) ...[
                              const SizedBox(height: 8),
                              Wrap(
                                spacing: 8,
                                children: [
                                  for (final item in [('pipeline', AppLocalizations.of(context).crmDlRPipeline), ('best_case', AppLocalizations.of(context).crmDlRLikely), ('commit', AppLocalizations.of(context).finalized)])
                                    ActionChip(
                                      label: Text(item.$2),
                                      onPressed: () => _setForecast(item.$1),
                                    ),
                                  ActionChip(label: Text(AppLocalizations.of(context).bizInfoAutomatic), onPressed: () => _setForecast(null)),
                                ],
                              ),
                            ],
                            if (_canWrite) ...[
                              const SizedBox(height: 8),
                              TextButton(
                                onPressed: _attachOrganization,
                                child: Text(
                                  _deal?['organization_id'] == null
                                      ? AppLocalizations.of(context).crmDlRLinkToOrganization
                                      : (_deal?['organization_name']?.toString().trim().isNotEmpty == true
                                          ? _deal!['organization_name'].toString()
                                          : AppLocalizations.of(context).crmDlROrganization),
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                      const SizedBox(height: 12),
                      if (_deal?['predictive'] is Map) ...[
                        _PredictiveNote(predictive: Map<String, dynamic>.from(_deal!['predictive'] as Map)),
                        const SizedBox(height: 12),
                      ],
                      if (_deal?['documents'] is List && (_deal!['documents'] as List).isNotEmpty) ...[
                        CrmLinkedDocumentsCard(
                          businessId: widget.businessId,
                          documents: _deal!['documents'] as List,
                        ),
                        const SizedBox(height: 12),
                      ],
                      if (_canWrite && !_isClosed) ...[
                        _buildQuickActions(),
                        const SizedBox(height: 12),
                      ],
                      _buildStageCard(),
                      const SizedBox(height: 12),
                      _buildMoneyCard(),
                      if (_lines.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        _buildLinesCard(),
                      ],
                      const SizedBox(height: 12),
                      if (_canWrite && !_isClosed) ...[
                        CrmSectionCard(
                          title: AppLocalizations.of(context).oaFollowUp,
                          child: CrmFollowUpField(
                            value: DateTime.tryParse(_deal?['next_follow_up_at']?.toString() ?? ''),
                            onChanged: _setFollowUp,
                            calendarController: widget.calendarController,
                          ),
                        ),
                        const SizedBox(height: 12),
                      ],
                      if (_deal != null)
                        CrmAIAssistantWidget(
                          businessId: widget.businessId,
                          crmService: _crm,
                          dealId: widget.dealId,
                        ),
                      const SizedBox(height: 12),
                      _buildTimeline(),
                    ],
                  ),
                ),
    );
  }

  Widget _buildHeader() {
    final theme = Theme.of(context);
    final cs = theme.colorScheme;
    final title = _deal?['title']?.toString() ?? '-';
    final code = _deal?['code']?.toString() ?? '';
    final person = _deal?['person_name']?.toString() ?? '';
    final stageName = _deal?['stage_name']?.toString() ?? '';
    final personId = (_deal?['person_id'] as num?)?.toInt();

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                CircleAvatar(
                  radius: 28,
                  backgroundColor: _isClosed ? cs.tertiaryContainer : cs.primaryContainer,
                  child: Icon(
                    _isClosed ? Icons.check_circle : Icons.trending_up,
                    color: _isClosed ? cs.onTertiaryContainer : cs.onPrimaryContainer,
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(title, style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold)),
                      if (person.isNotEmpty)
                        InkWell(
                          onTap: personId == null
                              ? null
                              : () => context.go('/business/${widget.businessId}/crm/customer-360?personId=$personId'),
                          child: Padding(
                            padding: const EdgeInsets.only(top: 4),
                            child: Text(
                              person,
                              style: theme.textTheme.bodyMedium?.copyWith(
                                color: personId != null ? cs.primary : null,
                                decoration: personId != null ? TextDecoration.underline : null,
                              ),
                            ),
                          ),
                        ),
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 8,
                        runSpacing: 6,
                        children: [
                          if (code.isNotEmpty) Chip(label: Text(code), visualDensity: VisualDensity.compact),
                          if (stageName.isNotEmpty)
                            Chip(
                              avatar: const Icon(Icons.flag_outlined, size: 16),
                              label: Text(stageName),
                              visualDensity: VisualDensity.compact,
                            ),
                          if (_isClosed)
                            Chip(
                              label: Text(AppLocalizations.of(context).crmDlRClosed),
                              visualDensity: VisualDensity.compact,
                              backgroundColor: cs.tertiaryContainer,
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildQuickActions() {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: [
          FilledButton.tonalIcon(
            onPressed: () => _quickLogActivity('call'),
            icon: const Icon(Icons.phone_outlined, size: 18),
            label: Text(AppLocalizations.of(context).authStepContact),
          ),
          const SizedBox(width: 8),
          OutlinedButton.icon(
            onPressed: () => _quickLogActivity('note'),
            icon: const Icon(Icons.sticky_note_2_outlined, size: 18),
            label: Text(AppLocalizations.of(context).loanFacilityFieldNotes),
          ),
          const SizedBox(width: 8),
          OutlinedButton.icon(
            onPressed: () => _quickLogActivity('meeting'),
            icon: const Icon(Icons.event_outlined, size: 18),
            label: Text(AppLocalizations.of(context).crmActivityTypeMeeting),
          ),
          const SizedBox(width: 8),
          OutlinedButton.icon(
            onPressed: _issueProforma,
            icon: const Icon(Icons.request_quote_outlined, size: 18),
            label: Text(AppLocalizations.of(context).proforma),
          ),
          const SizedBox(width: 8),
          CrmSequenceEnrollButton(
            businessId: widget.businessId,
            entityId: widget.dealId,
            entityType: 'deal',
            crmService: _crm,
            enabled: _canWrite,
          ),
          const SizedBox(width: 8),
          FilledButton.icon(
            onPressed: _closeDeal,
            icon: const Icon(Icons.check_circle_outline, size: 18),
            label: Text(AppLocalizations.of(context).close),
          ),
        ],
      ),
    );
  }

  Widget _buildStageCard() {
    final current = _deal?['stage_id'] as int?;
    return CrmSectionCard(
      title: AppLocalizations.of(context).crmDlRPipelineStage,
      child: _stages.isEmpty
          ? Text(AppLocalizations.of(context).crmDlRPipelineStagesAreNotAvailable)
          : Wrap(
              spacing: 8,
              runSpacing: 8,
              children: _stages.map((s) {
                final id = s['id'] as int?;
                final selected = id == current;
                final terminal = s['is_win'] == true || s['is_lost'] == true;
                return ChoiceChip(
                  label: Text(s['name']?.toString() ?? ''),
                  selected: selected,
                  avatar: terminal
                      ? Icon(s['is_win'] == true ? Icons.emoji_events_outlined : Icons.sentiment_dissatisfied_outlined, size: 16)
                      : null,
                  onSelected: (!_canWrite || _isClosed || _savingStage)
                      ? null
                      : (v) {
                          if (v) _changeStage(id);
                        },
                );
              }).toList(),
            ),
    );
  }

  Widget _buildMoneyCard() {
    final amount = _deal?['amount'];
    final prob = (_deal?['probability_percent'] as num?)?.toInt();
    final expected = _deal?['expected_close_date']?.toString() ?? '';
    final desc = _deal?['description']?.toString() ?? '';
    return CrmSectionCard(
      title: AppLocalizations.of(context).crmDlRAmountAndDetails,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(_money(amount), style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold)),
          if (prob != null) Text(AppLocalizations.of(context).crmDlRWinProbabilityP0('${prob}')),
          if (expected.isNotEmpty) Text(AppLocalizations.of(context).crmDlRExpectedCloseDateP0('${_fmtDt(expected)}')),
          if (desc.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(desc),
          ],
        ],
      ),
    );
  }

  Widget _buildLinesCard() {
    return CrmSectionCard(
      title: AppLocalizations.of(context).crmDlROpportunityLinesP0('${_lines.length}'),
      child: Column(
        children: _lines.map((line) {
          final desc = line['description']?.toString() ?? line['product_name']?.toString() ?? AppLocalizations.of(context).barcodeLabelToolLine;
          final qty = line['quantity'];
          final price = line['unit_price'];
          return ListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            title: Text(desc),
            subtitle: Text('${qty ?? 1} × ${_money(price)}'),
            trailing: Text(_money(((qty as num?) ?? 1) * ((price as num?) ?? 0))),
          );
        }).toList(),
      ),
    );
  }

  Widget _buildTimeline() {
    final events = <_DealTimelineItem>[];
    for (final a in _activities) {
      final m = Map<String, dynamic>.from(a as Map);
      events.add(_DealTimelineItem(
        at: DateTime.tryParse(m['activity_at']?.toString() ?? m['created_at']?.toString() ?? '') ?? DateTime.fromMillisecondsSinceEpoch(0),
        icon: Icons.history_edu_outlined,
        title: m['subject']?.toString() ?? m['activity_type']?.toString() ?? AppLocalizations.of(context).rptLeftActivity,
        subtitle: m['activity_type']?.toString() ?? '',
      ));
    }
    for (final h in _history) {
      final m = Map<String, dynamic>.from(h as Map);
      events.add(_DealTimelineItem(
        at: DateTime.tryParse(m['changed_at']?.toString() ?? '') ?? DateTime.fromMillisecondsSinceEpoch(0),
        icon: Icons.history,
        title: '${m['field_name'] ?? ''}: ${m['old_value'] ?? ''} → ${m['new_value'] ?? ''}',
        subtitle: m['changed_by_name']?.toString() ?? '',
      ));
    }
    events.sort((a, b) => b.at.compareTo(a.at));

    return CrmSectionCard(
      title: AppLocalizations.of(context).crmDlRTimeline,
      child: _timelineLoading
          ? const Padding(
              padding: EdgeInsets.all(16),
              child: Center(child: SizedBox(width: 24, height: 24, child: CircularProgressIndicator(strokeWidth: 2))),
            )
          : events.isEmpty
              ? Padding(
                  padding: EdgeInsets.symmetric(vertical: 8),
                  child: Text(AppLocalizations.of(context).crmNotesAuditEmpty),
                )
              : Column(
                  children: events.take(50).map((e) {
                    return ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: Icon(e.icon, size: 20),
                      title: Text(e.title, maxLines: 2, overflow: TextOverflow.ellipsis),
                      subtitle: Text(
                        [if (e.subtitle.isNotEmpty) e.subtitle, _fmtDt(e.at.toIso8601String())]
                            .where((x) => x.isNotEmpty)
                            .join(' · '),
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    );
                  }).toList(),
                ),
    );
  }
}

String _forecastLabel(BuildContext context, String? code) {
  switch (code) {
    case 'commit':
      return AppLocalizations.of(context).finalized;
    case 'best_case':
      return AppLocalizations.of(context).crmDlRLikely;
    case 'closed':
      return AppLocalizations.of(context).crmDlRClosedWon;
    case 'omitted':
      return AppLocalizations.of(context).crmDlRDiscarded;
    default:
      return AppLocalizations.of(context).crmDlRPipeline;
  }
}

class _PredictiveNote extends StatelessWidget {
  final Map<String, dynamic> predictive;

  const _PredictiveNote({required this.predictive});

  @override
  Widget build(BuildContext context) {
    final available = predictive['available'] == true;
    final score = predictive['score'];
    final closed = predictive['closed_deals'];
    final requiredCount = predictive['required'];
    final text = available
        ? AppLocalizations.of(context).crmDlRWinChanceBasedOnThisBusiness('${score}')
        : AppLocalizations.of(context).crmDlRTheForecastScoreActivatesAfterP0('${requiredCount}', '${closed}');
    return CrmSectionCard(
      title: AppLocalizations.of(context).crmDlRForecastScore,
      subtitle: available ? AppLocalizations.of(context).crmDlRHistoricalWinRateNotABlack : AppLocalizations.of(context).crmDlRClosedOpportunityVolumeIsNotEnough,
      child: Text(text),
    );
  }
}

class _DealTimelineItem {
  final DateTime at;
  final IconData icon;
  final String title;
  final String subtitle;
  _DealTimelineItem({required this.at, required this.icon, required this.title, required this.subtitle});
}
