import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/crm_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/crm/crm_responsive_dialog.dart';
import 'package:hesabix_ui/widgets/crm/crm_section_card.dart';

/// ویزارد جداگانه بستن فرصت فروش (برد / باخت).
Future<bool> showCrmCloseDealDialog(
  BuildContext context, {
  required int businessId,
  required int dealId,
  required CrmService crmService,
  required List<Map<String, dynamic>> stages,
  int? currentStageId,
  int? documentId,
  VoidCallback? onClosed,
}) async {
  final result = await showDialog<bool>(
    context: context,
    barrierDismissible: false,
    builder: (ctx) => _CrmCloseDealDialog(
      businessId: businessId,
      dealId: dealId,
      crmService: crmService,
      stages: stages,
      currentStageId: currentStageId,
      documentId: documentId,
    ),
  );
  if (result == true) onClosed?.call();
  return result == true;
}

class _CrmCloseDealDialog extends StatefulWidget {
  final int businessId;
  final int dealId;
  final CrmService crmService;
  final List<Map<String, dynamic>> stages;
  final int? currentStageId;
  final int? documentId;

  const _CrmCloseDealDialog({
    required this.businessId,
    required this.dealId,
    required this.crmService,
    required this.stages,
    this.currentStageId,
    this.documentId,
  });

  @override
  State<_CrmCloseDealDialog> createState() => _CrmCloseDealDialogState();
}

class _CrmCloseDealDialogState extends State<_CrmCloseDealDialog> {
  bool _isWon = true;
  int? _stageId;
  String? _reasonCode;
  final _competitorCtrl = TextEditingController();
  List<Map<String, dynamic>> _reasons = [];
  bool _loadingReasons = true;
  bool _saving = false;

  List<Map<String, dynamic>> get _winStages =>
      widget.stages.where((s) => s['is_win'] == true).toList();
  List<Map<String, dynamic>> get _lostStages =>
      widget.stages.where((s) => s['is_lost'] == true).toList();

  @override
  void initState() {
    super.initState();
    final target = widget.currentStageId;
    Map<String, dynamic>? dropped;
    for (final stage in widget.stages) {
      if ((stage['id'] as num?)?.toInt() == target) {
        dropped = stage;
        break;
      }
    }
    if (dropped != null && dropped['is_lost'] == true) {
      _isWon = false;
      _stageId = target;
    } else if (dropped != null && dropped['is_win'] == true) {
      _isWon = true;
      _stageId = target;
    } else if (_winStages.isNotEmpty) {
      _stageId = (_winStages.first['id'] as num?)?.toInt();
    } else if (_lostStages.isNotEmpty) {
      _isWon = false;
      _stageId = (_lostStages.first['id'] as num?)?.toInt();
    }
    _loadReasons();
  }

  @override
  void dispose() {
    _competitorCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadReasons() async {
    setState(() => _loadingReasons = true);
    try {
      final list = await widget.crmService.listCloseReasons(
        businessId: widget.businessId,
        reasonType: _isWon ? 'won' : 'lost',
      );
      if (!mounted) return;
      setState(() {
        _reasons = list;
        _reasonCode = null;
        _loadingReasons = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loadingReasons = false);
    }
  }

  Future<void> _submit() async {
    if (_stageId == null) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).crmClNoCloseStageIsDefined, isError: true);
      return;
    }
    if (_reasonCode == null || _reasonCode!.trim().isEmpty) {
      SnackBarHelper.show(context, message: _isWon ? AppLocalizations.of(context).crmClSelectAWinReason : AppLocalizations.of(context).crmClSelectALossReason, isError: true);
      return;
    }
    setState(() => _saving = true);
    try {
      await widget.crmService.updateDeal(
        businessId: widget.businessId,
        dealId: widget.dealId,
        stageId: _stageId,
        documentId: widget.documentId,
        closedAt: DateTime.now(),
        wonReasonCode: _isWon ? _reasonCode : null,
        lostReasonCode: !_isWon ? _reasonCode : null,
        competitorName: !_isWon && _competitorCtrl.text.trim().isNotEmpty
            ? _competitorCtrl.text.trim()
            : null,
      );
      if (!mounted) return;
      Navigator.of(context).pop(true);
      SnackBarHelper.show(context, message: _isWon ? AppLocalizations.of(context).crmClTheDealWasClosedAsWon : AppLocalizations.of(context).crmClTheDealWasClosedAsLost);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'), isError: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final outcomeStages = _isWon ? _winStages : _lostStages;
    return CrmResponsiveDialog(
      title: AppLocalizations.of(context).crmClCloseDeal,
      subtitle: AppLocalizations.of(context).crmClSetTheOutcomeAndTheReason,
      actions: [
        TextButton(onPressed: _saving ? null : () => Navigator.of(context).pop(false), child: Text(AppLocalizations.of(context).cancel)),
        FilledButton(
          onPressed: _saving ? null : _submit,
          child: _saving
              ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
              : Text(_isWon ? AppLocalizations.of(context).crmClRecordWin : AppLocalizations.of(context).crmClRecordLoss),
        ),
      ],
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          CrmSectionCard(
            title: AppLocalizations.of(context).results,
            child: SegmentedButton<bool>(
              segments: [
                ButtonSegment(value: true, label: Text(AppLocalizations.of(context).crmProcWon), icon: Icon(Icons.emoji_events_outlined, size: 18)),
                ButtonSegment(value: false, label: Text(AppLocalizations.of(context).crmProcLost), icon: Icon(Icons.sentiment_dissatisfied_outlined, size: 18)),
              ],
              selected: {_isWon},
              onSelectionChanged: (s) {
                if (s.isEmpty) return;
                setState(() {
                  _isWon = s.first;
                  final stages = _isWon ? _winStages : _lostStages;
                  _stageId = stages.isNotEmpty ? stages.first['id'] as int? : null;
                });
                _loadReasons();
              },
            ),
          ),
          const SizedBox(height: 16),
          CrmSectionCard(
            title: AppLocalizations.of(context).crmClFinalStage,
            child: outcomeStages.isEmpty
                ? Text(AppLocalizations.of(context).crmClNoWinLossStageIsDefined)
                : DropdownButtonFormField<int?>(
                    value: _stageId,
                    decoration: InputDecoration(labelText: AppLocalizations.of(context).step, border: OutlineInputBorder()),
                    items: outcomeStages
                        .map((s) => DropdownMenuItem<int?>(
                              value: s['id'] as int?,
                              child: Text(s['name']?.toString() ?? ''),
                            ))
                        .toList(),
                    onChanged: (v) => setState(() => _stageId = v),
                  ),
          ),
          const SizedBox(height: 16),
          CrmSectionCard(
            title: _isWon ? AppLocalizations.of(context).crmSeqWinReason : AppLocalizations.of(context).crmSeqLossReason,
            child: _loadingReasons
                ? const Center(child: Padding(padding: EdgeInsets.all(12), child: CircularProgressIndicator(strokeWidth: 2)))
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (_reasons.isEmpty)
                        Text(AppLocalizations.of(context).crmClNoReasonIsDefinedYouCan)
                      else
                        DropdownButtonFormField<String?>(
                          value: _reasonCode,
                          decoration: InputDecoration(labelText: AppLocalizations.of(context).reportsBasalamColumnReason, border: OutlineInputBorder()),
                          items: [
                            DropdownMenuItem<String?>(value: null, child: Text(AppLocalizations.of(context).workflowConfigNotSelected)),
                            ..._reasons.map((r) => DropdownMenuItem<String?>(
                                  value: r['code']?.toString(),
                                  child: Text(r['name']?.toString() ?? r['code']?.toString() ?? ''),
                                )),
                          ],
                          onChanged: (v) => setState(() => _reasonCode = v),
                        ),
                      if (!_isWon) ...[
                        const SizedBox(height: 12),
                        TextField(
                          controller: _competitorCtrl,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(context).crmClCompetitorNameOptional,
                            border: OutlineInputBorder(),
                          ),
                        ),
                      ],
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}
