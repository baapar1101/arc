import 'package:flutter/material.dart';
import 'package:hesabix_ui/services/distribution_service.dart';
import 'package:hesabix_ui/theme/glass.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';

String _legacyText(BuildContext context, String en, String fa) =>
    Localizations.localeOf(context).languageCode == 'fa' ? fa : en;

Map<String, dynamic> _legacyMap(dynamic value) =>
    value is Map ? Map<String, dynamic>.from(value) : <String, dynamic>{};

List<Map<String, dynamic>> _legacyMapList(dynamic value) => value is List
    ? value.whereType<Map>().map((row) => Map<String, dynamic>.from(row)).toList()
    : <Map<String, dynamic>>[];

int? _legacyInt(dynamic value) =>
    value is int ? value : int.tryParse(value?.toString() ?? '');

String _legacyStatusLabel(BuildContext context, String status) {
  switch (status) {
    case 'candidate_requires_review':
      return _legacyText(context, 'Ready for manager review', 'آماده بررسی مدیر');
    case 'quantity_mismatch':
      return _legacyText(context, 'Stock quantity mismatch', 'عدم تطابق مقدار موجودی');
    case 'ambiguous_identity':
      return _legacyText(context, 'Ambiguous lot identity', 'شناسه لات مبهم');
    case 'no_identity_match':
      return _legacyText(context, 'No matching native lot', 'لات متناظر یافت نشد');
    case 'existing_native_mirror':
      return _legacyText(context, 'Already linked', 'از قبل متصل شده');
    case 'foreign_product':
      return _legacyText(context, 'Product outside this business', 'کالا متعلق به این کسب‌وکار نیست');
    case 'not_native_bulk_lot':
      return _legacyText(context, 'Not eligible for bulk-lot mapping', 'برای تطبیق لات حجمی مناسب نیست');
    default:
      return _legacyText(context, 'Unresolved', 'تعیین‌تکلیف‌نشده');
  }
}

Future<bool> showDistributionLegacyVanLotsDialog({
  required BuildContext context,
  required int businessId,
  required int vanId,
  required DistributionService service,
}) async {
  final result = await showGlassDialog<bool>(
    context: context,
    builder: (_) => _DistributionLegacyVanLotsDialog(
      businessId: businessId,
      vanId: vanId,
      service: service,
    ),
  );
  return result == true;
}

class _DistributionLegacyVanLotsDialog extends StatefulWidget {
  final int businessId;
  final int vanId;
  final DistributionService service;

  const _DistributionLegacyVanLotsDialog({
    required this.businessId,
    required this.vanId,
    required this.service,
  });

  @override
  State<_DistributionLegacyVanLotsDialog> createState() =>
      _DistributionLegacyVanLotsDialogState();
}

class _DistributionLegacyVanLotsDialogState
    extends State<_DistributionLegacyVanLotsDialog> {
  List<Map<String, dynamic>> _rows = [];
  List<Map<String, dynamic>> _approvals = [];
  List<Map<String, dynamic>> _remediations = [];
  bool _loading = true;
  String? _loadError;
  int? _busyRowId;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _reload());
  }

  Future<void> _reload() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _loadError = null;
    });
    try {
      final results = await Future.wait([
        widget.service.listLegacyVanLots(
          businessId: widget.businessId,
          vanId: widget.vanId,
        ),
        widget.service.listLegacyVanLotApprovals(
          businessId: widget.businessId,
          vanId: widget.vanId,
        ),
        widget.service.listLegacyVanLotRemediations(
          businessId: widget.businessId,
          vanId: widget.vanId,
        ),
      ]);
      if (!mounted) return;
      setState(() {
        _rows = _legacyMapList(_legacyMap(results[0])['rows']);
        _approvals = _legacyMapList(_legacyMap(results[1])['items']);
        _remediations = _legacyMapList(_legacyMap(results[2])['items']);
      });
    } catch (error) {
      if (mounted) {
        setState(() {
          _loadError = ErrorExtractor.forContext(error, context);
          _rows = [];
          _approvals = [];
          _remediations = [];
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Map<String, dynamic>? _approvalFor(int rowId, String reviewHash) {
    for (final approval in _approvals) {
      if (_legacyInt(approval['legacy_row_id']) == rowId &&
          approval['review_hash']?.toString() == reviewHash) {
        return approval;
      }
    }
    return null;
  }

  Future<void> _reviewRow(Map<String, dynamic> row) async {
    final rowId = _legacyInt(row['legacy_row_id']);
    if (rowId == null) return;
    setState(() => _busyRowId = rowId);
    try {
      final review = await widget.service.reviewLegacyVanLot(
        businessId: widget.businessId,
        vanId: widget.vanId,
        legacyRowId: rowId,
      );
      if (!mounted) return;
      setState(() => _busyRowId = null);
      final candidate = _legacyMap(review['candidate']);
      final candidateIds = candidate['candidate_ids'] is List
          ? (candidate['candidate_ids'] as List).map(_legacyInt).whereType<int>().toList()
          : <int>[];
      final nativeLotId = candidateIds.length == 1 ? candidateIds.single : null;
      final evidence = _legacyMapList(review['posted_warehouse_evidence']);
      final eligibleEvidence = evidence.where((item) =>
          nativeLotId != null &&
          item['movement'] == 'in' &&
          _legacyInt(item['native_lot_id']) == nativeLotId &&
          _legacyInt(item['allocation_id']) != null).toList();
      // A manager must deliberately select the supporting allocations.
      final selectedEvidenceIds = <int>{};
      final reviewHash = review['review_hash']?.toString() ?? '';
      final approval = _approvalFor(rowId, reviewHash);
      if (approval != null && approval['evidence_allocation_ids'] is List) {
        selectedEvidenceIds.addAll((approval['evidence_allocation_ids'] as List)
            .map(_legacyInt).whereType<int>());
      }
      final ready = candidate['status'] == 'candidate_requires_review' &&
          nativeLotId != null &&
          eligibleEvidence.isNotEmpty;
      String reasonInput = '';
      bool submitting = false;

      final result = await showGlassDialog<bool>(
        context: context,
        builder: (dialogContext) => StatefulBuilder(
          builder: (dialogContext, setDialogState) => AlertDialog(
            title: Text(_legacyText(dialogContext, 'Review legacy lot #$rowId', 'بررسی لات قدیمی #$rowId')),
            content: ConstrainedBox(
              constraints: BoxConstraints(
                maxWidth: 620,
                maxHeight: MediaQuery.of(dialogContext).size.height * 0.62,
              ),
              child: SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        Chip(label: Text(_legacyStatusLabel(
                          dialogContext,
                          candidate['status']?.toString() ?? 'unresolved',
                        ))),
                        Chip(label: Text(
                          '${_legacyText(dialogContext, 'Product', 'کالا')}: ${candidate['product_id'] ?? '—'}',
                        )),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text('${_legacyText(dialogContext, 'Lot code', 'کد لات')}: ${candidate['lot_code'] ?? '—'}'),
                    Text('${_legacyText(dialogContext, 'Legacy quantity', 'مقدار قدیمی')}: ${candidate['legacy_quantity'] ?? '—'}'),
                    if (candidate['native_quantity'] != null)
                      Text('${_legacyText(dialogContext, 'Warehouse quantity', 'موجودی انبار')}: ${candidate['native_quantity']}'),
                    Text('${_legacyText(dialogContext, 'Candidate IDs', 'شناسه‌های پیشنهادی')}: ${candidateIds.isEmpty ? '—' : candidateIds.join(', ')}'),
                    const SizedBox(height: 12),
                    Text(
                      _legacyText(dialogContext, 'Posted incoming evidence', 'مستندات ورودی ثبت‌شده'),
                      style: Theme.of(dialogContext).textTheme.titleSmall,
                    ),
                    const SizedBox(height: 6),
                    if (eligibleEvidence.isEmpty)
                      Text(
                        _legacyText(
                          dialogContext,
                          'No eligible posted incoming allocations were found.',
                          'مستند ورودی ثبت‌شده و قابل انتخابی برای این لات پیدا نشد.',
                        ),
                        style: TextStyle(color: Theme.of(dialogContext).colorScheme.error),
                      )
                    else
                      ...eligibleEvidence.map((item) {
                        final allocationId = _legacyInt(item['allocation_id'])!;
                        final document = item['document_code']?.toString() ?? '#${item['document_id']}';
                        final date = item['document_date']?.toString() ?? '';
                        final quantity = item['quantity_main']?.toString() ?? '';
                        return CheckboxListTile(
                          dense: true,
                          contentPadding: EdgeInsets.zero,
                          controlAffinity: ListTileControlAffinity.leading,
                          value: selectedEvidenceIds.contains(allocationId),
                          title: Text('$document · $date'),
                          subtitle: Text(
                            '${_legacyText(dialogContext, 'Quantity', 'مقدار')}: $quantity · ${_legacyText(dialogContext, 'Allocation', 'تخصیص')}: $allocationId',
                          ),
                          onChanged: submitting || approval != null
                              ? null
                              : (checked) => setDialogState(() {
                                    if (checked == true) {
                                      selectedEvidenceIds.add(allocationId);
                                    } else {
                                      selectedEvidenceIds.remove(allocationId);
                                    }
                                  }),
                        );
                      }),
                    if (approval == null && ready) ...[
                      const SizedBox(height: 12),
                      TextField(
                        onChanged: (value) => reasonInput = value,
                        minLines: 2,
                        maxLines: 4,
                        maxLength: 4000,
                        decoration: InputDecoration(
                          labelText: _legacyText(dialogContext, 'Manager review reason', 'دلیل تأیید مدیر'),
                          hintText: _legacyText(
                            dialogContext,
                            'Reference the signed loading manifest or other source evidence.',
                            'به حواله بارگیری امضاشده یا مستند مرجع اشاره کنید.',
                          ),
                          border: const OutlineInputBorder(),
                        ),
                      ),
                    ],
                    if (approval != null) ...[
                      const SizedBox(height: 12),
                      Card(
                        child: ListTile(
                          leading: const Icon(Icons.verified_outlined),
                          title: Text(_legacyText(dialogContext, 'Manager approval recorded', 'تأیید مدیر ثبت شده است')),
                          subtitle: Text(
                            '${_legacyText(dialogContext, 'Approval', 'تأیید')}: #${approval['approval_id'] ?? approval['id']} · ${_legacyText(dialogContext, 'User', 'کاربر')}: ${approval['approved_by_user_id'] ?? '—'}',
                          ),
                        ),
                      ),
                    ],
                    const SizedBox(height: 8),
                    Text(
                      _legacyText(
                        dialogContext,
                        'This operation only links the legacy row to a native lot. It does not create a warehouse movement or change quantity.',
                        'این عملیات فقط رکورد قدیمی را به لات اصلی متصل می‌کند؛ گردش انبار ایجاد نمی‌کند و مقدار موجودی را تغییر نمی‌دهد.',
                      ),
                      style: Theme.of(dialogContext).textTheme.bodySmall?.copyWith(
                        color: Theme.of(dialogContext).colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: submitting ? null : () => Navigator.of(dialogContext).pop(),
                child: Text(_legacyText(dialogContext, 'Close', 'بستن')),
              ),
              if (approval != null && ready)
                FilledButton.icon(
                  onPressed: submitting ? null : () async {
                    final confirmed = await showGlassDialog<bool>(
                      context: dialogContext,
                      builder: (confirmContext) => AlertDialog(
                        title: Text(_legacyText(confirmContext, 'Apply approved identity link?', 'اصلاح شناسه تأییدشده اعمال شود؟')),
                        content: Text(_legacyText(
                          confirmContext,
                          'The current stock and evidence will be checked again. Quantity and warehouse documents remain unchanged.',
                          'موجودی و مستندات دوباره بررسی می‌شوند. مقدار کالا و اسناد انبار بدون تغییر می‌مانند.',
                        )),
                        actions: [
                          TextButton(
                            onPressed: () => Navigator.of(confirmContext).pop(false),
                            child: Text(_legacyText(confirmContext, 'Cancel', 'انصراف')),
                          ),
                          FilledButton(
                            onPressed: () => Navigator.of(confirmContext).pop(true),
                            child: Text(_legacyText(confirmContext, 'Apply', 'اعمال')),
                          ),
                        ],
                      ),
                    );
                    if (confirmed != true) return;
                    setDialogState(() => submitting = true);
                    try {
                      await widget.service.remediateLegacyVanLot(
                        businessId: widget.businessId,
                        vanId: widget.vanId,
                        legacyRowId: rowId,
                        approvalId: _legacyInt(approval['approval_id'] ?? approval['id'])!,
                      );
                      if (mounted) {
                        SnackBarHelper.showSuccess(
                          context,
                          message: _legacyText(context, 'Legacy lot identity reconciled.', 'شناسه لات قدیمی اصلاح شد.'),
                        );
                      }
                      if (dialogContext.mounted) Navigator.of(dialogContext).pop(true);
                    } catch (error) {
                      if (dialogContext.mounted) {
                        SnackBarHelper.showError(
                          dialogContext,
                          message: ErrorExtractor.forContext(error, dialogContext),
                        );
                      }
                    } finally {
                      if (dialogContext.mounted) setDialogState(() => submitting = false);
                    }
                  },
                  icon: const Icon(Icons.link),
                  label: Text(_legacyText(dialogContext, 'Apply approved link', 'اعمال اتصال تأییدشده')),
                )
              else if (approval == null && ready)
                FilledButton.icon(
                  onPressed: submitting ? null : () async {
                    final reason = reasonInput.trim();
                    if (reason.isEmpty || selectedEvidenceIds.isEmpty) {
                      SnackBarHelper.showError(
                        dialogContext,
                        message: _legacyText(
                          dialogContext,
                          'Add a reason and select at least one incoming evidence allocation.',
                          'دلیل تأیید را وارد و حداقل یک مستند ورودی را انتخاب کنید.',
                        ),
                      );
                      return;
                    }
                    setDialogState(() => submitting = true);
                    try {
                      await widget.service.approveLegacyVanLot(
                        businessId: widget.businessId,
                        vanId: widget.vanId,
                        legacyRowId: rowId,
                        payload: <String, dynamic>{
                          'native_lot_id': nativeLotId,
                          'review_hash': reviewHash,
                          'evidence_allocation_ids': selectedEvidenceIds.toList()..sort(),
                          'reason': reason,
                        },
                      );
                      if (dialogContext.mounted) Navigator.of(dialogContext).pop(false);
                      if (mounted) {
                        SnackBarHelper.showSuccess(
                          context,
                          message: _legacyText(context, 'Manager approval recorded.', 'تأیید مدیر ثبت شد.'),
                        );
                      }
                    } catch (error) {
                      if (dialogContext.mounted) {
                        SnackBarHelper.showError(
                          dialogContext,
                          message: ErrorExtractor.forContext(error, dialogContext),
                        );
                      }
                    } finally {
                      if (dialogContext.mounted) setDialogState(() => submitting = false);
                    }
                  },
                  icon: const Icon(Icons.verified_outlined),
                  label: Text(_legacyText(dialogContext, 'Approve mapping', 'تأیید تطبیق')),
                ),
            ],
          ),
        ),
      );
      if (result == false && mounted) {
        await _reload();
      } else if (result == true && mounted) {
        Navigator.of(context).pop(true);
      }
    } catch (error) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.forContext(error, context),
        );
      }
    } finally {
      if (mounted) setState(() => _busyRowId = null);
    }
  }

  Widget _legacyRowCard(Map<String, dynamic> row) {
    final theme = Theme.of(context);
    final cs = theme.colorScheme;
    final rowId = _legacyInt(row['legacy_row_id']);
    final status = row['status']?.toString() ?? 'unresolved';
    final candidateIds = row['candidate_ids'] is List
        ? (row['candidate_ids'] as List).join(', ')
        : '—';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${row['lot_code'] ?? '—'} · ${_legacyText(context, 'Row', 'رکورد')} #${rowId ?? '—'}',
                        style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${_legacyText(context, 'Product', 'کالا')}: ${row['product_id'] ?? '—'} · ${_legacyText(context, 'Quantity', 'مقدار')}: ${row['legacy_quantity'] ?? '—'}',
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                Flexible(
                  child: Chip(
                    visualDensity: VisualDensity.compact,
                    label: Text(_legacyStatusLabel(context, status), maxLines: 2, overflow: TextOverflow.ellipsis),
                  ),
                ),
              ],
            ),
            if (candidateIds != '—')
              Text(
                '${_legacyText(context, 'Candidate IDs', 'شناسه‌های پیشنهادی')}: $candidateIds',
                style: theme.textTheme.bodySmall?.copyWith(color: cs.onSurfaceVariant),
              ),
            const SizedBox(height: 8),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: OutlinedButton.icon(
                onPressed: rowId == null || _busyRowId != null ? null : () => _reviewRow(row),
                icon: _busyRowId == rowId
                    ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.fact_check_outlined),
                label: Text(_legacyText(context, 'Review evidence', 'بررسی مستندات')),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _historyCard() {
    if (_approvals.isEmpty && _remediations.isEmpty) return const SizedBox.shrink();
    return Card(
      child: ExpansionTile(
        leading: const Icon(Icons.history),
        title: Text(_legacyText(context, 'Approval and remediation history', 'تاریخچه تأیید و اصلاح')),
        subtitle: Text(
          '${_approvals.length} ${_legacyText(context, 'approvals', 'تأیید')} · ${_remediations.length} ${_legacyText(context, 'remediations', 'اصلاح')}',
        ),
        children: [
          ..._approvals.take(10).map((item) => ListTile(
            dense: true,
            leading: const Icon(Icons.verified_outlined),
            title: Text('${_legacyText(context, 'Legacy row', 'رکورد قدیمی')} #${item['legacy_row_id']} → Lot #${item['native_lot_id']}'),
            subtitle: Text('${_legacyText(context, 'Approved by', 'تأییدکننده')}: ${item['approved_by_user_id']} · ${item['created_at'] ?? ''}'),
          )),
          ..._remediations.take(10).map((item) => ListTile(
            dense: true,
            leading: const Icon(Icons.link),
            title: Text('${_legacyText(context, 'Remediated row', 'رکورد اصلاح‌شده')} #${item['legacy_row_id']} → Lot #${item['native_lot_id']}'),
            subtitle: Text('${_legacyText(context, 'Applied by', 'اعمال‌کننده')}: ${item['applied_by_user_id']} · ${item['created_at'] ?? ''}'),
          )),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Dialog(
      backgroundColor: Colors.transparent,
      insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 20),
      child: GlassSurface(
        borderRadius: BorderRadius.circular(24),
        padding: const EdgeInsets.all(16),
        child: SizedBox(
          width: 760,
          height: MediaQuery.of(context).size.height * 0.82,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  const Icon(Icons.fact_check_outlined),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      _legacyText(context, 'Legacy lot reconciliation', 'تطبیق لات‌های قدیمی'),
                      style: theme.textTheme.titleLarge,
                    ),
                  ),
                  IconButton(
                    tooltip: _legacyText(context, 'Refresh', 'تازه‌سازی'),
                    onPressed: _loading ? null : _reload,
                    icon: const Icon(Icons.refresh),
                  ),
                  IconButton(
                    tooltip: _legacyText(context, 'Close', 'بستن'),
                    onPressed: () => Navigator.of(context).pop(),
                    icon: const Icon(Icons.close),
                  ),
                ],
              ),
              Text(
                _legacyText(
                  context,
                  'Review warehouse evidence, record a manager approval, then apply the identity-only link. Quantities are never changed.',
                  'مستندات انبار را بررسی کنید، تأیید مدیر را ثبت کنید و سپس اتصال شناسه را اعمال کنید. مقدار موجودی تغییر نمی‌کند.',
                ),
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
              ),
              const Divider(height: 20),
              Expanded(
                child: _loading
                    ? const Center(child: CircularProgressIndicator())
                    : _loadError != null
                    ? Center(child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(_legacyText(context, 'Unable to verify legacy lots', 'بررسی لات‌های قدیمی ممکن نیست'), textAlign: TextAlign.center),
                          const SizedBox(height: 8),
                          Text(_loadError!, textAlign: TextAlign.center),
                          TextButton(onPressed: _reload, child: Text(_legacyText(context, 'Retry', 'تلاش مجدد'))),
                        ],
                      ))
                    : RefreshIndicator(
                        onRefresh: _reload,
                        child: ListView(
                          children: [
                            if (_rows.isEmpty)
                              Padding(
                                padding: const EdgeInsets.symmetric(vertical: 28),
                                child: Column(
                                  children: [
                                    Icon(Icons.verified_outlined, size: 42, color: theme.colorScheme.primary),
                                    const SizedBox(height: 8),
                                    Text(
                                      _legacyText(
                                        context,
                                        'No unresolved legacy lot rows were found.',
                                        'رکورد لات قدیمیِ تعیین‌تکلیف‌نشده‌ای پیدا نشد.',
                                      ),
                                      textAlign: TextAlign.center,
                                    ),
                                  ],
                                ),
                              )
                            else
                              ..._rows.map(_legacyRowCard),
                            _historyCard(),
                          ],
                        ),
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
