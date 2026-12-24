import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class OpeningBalanceWarehouseRepairDialog extends StatefulWidget {
  final Map<String, dynamic> preview;

  const OpeningBalanceWarehouseRepairDialog({super.key, required this.preview});

  static Future<List<int>?> show(
    BuildContext context, {
    required Map<String, dynamic> preview,
  }) {
    return showDialog<List<int>>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => OpeningBalanceWarehouseRepairDialog(preview: preview),
    );
  }

  @override
  State<OpeningBalanceWarehouseRepairDialog> createState() =>
      _OpeningBalanceWarehouseRepairDialogState();
}

class _OpeningBalanceWarehouseRepairDialogState
    extends State<OpeningBalanceWarehouseRepairDialog> {
  late final Set<int> _selected;

  List<Map<String, dynamic>> get _items {
    final raw = widget.preview['items'];
    if (raw is! List) return const <Map<String, dynamic>>[];
    return raw.whereType<Map>().map((row) => Map<String, dynamic>.from(row)).toList();
  }

  Map<String, dynamic> get _counts {
    final raw = widget.preview['counts'];
    if (raw is Map) return Map<String, dynamic>.from(raw);
    return const <String, dynamic>{};
  }

  @override
  void initState() {
    super.initState();
    _selected = {
      for (final item in _items)
        if (item['selected_by_default'] == true)
          (item['product_id'] as num).toInt(),
    };
  }

  List<Map<String, dynamic>> _ofStatus(String status) =>
      _items.where((item) => item['status'] == status).toList();

  Set<int> get _overlapIds => {
        for (final item in _ofStatus('manual_overlap')) (item['product_id'] as num).toInt(),
      };

  String _countLabel(dynamic value) => '${value ?? 0}';

  String _qty(dynamic value) {
    if (value is num) {
      if (value == value.roundToDouble()) return value.toInt().toString();
      return value.toString();
    }
    return '$value';
  }

  String _skipReason(AppLocalizations t, String? reason) {
    switch (reason) {
      case 'no_track_inventory':
        return t.openingBalRepairWarehouseSkipReasonNoTrack;
      case 'unique_inventory':
        return t.openingBalRepairWarehouseSkipReasonUnique;
      case 'opening_warehouse_exceeds_balance':
        return t.openingBalRepairWarehouseSkipReasonExceeds;
      default:
        return t.openingBalRepairWarehouseSkipReasonOther;
    }
  }

  String _productTitle(Map<String, dynamic> item) {
    final name = '${item['product_name'] ?? ''}'.trim();
    final code = '${item['product_code'] ?? ''}'.trim();
    final warehouse = '${item['warehouse_name'] ?? ''}'.trim();
    final label = [
      if (name.isNotEmpty) name,
      if (code.isNotEmpty) code,
    ].join(' · ');
    if (warehouse.isEmpty) return label;
    return '$label — $warehouse';
  }

  Future<void> _confirm() async {
    if (_selected.isEmpty) return;
    final t = appL10n();
    if (_selected.intersection(_overlapIds).isNotEmpty) {
      final ok = await showDialog<bool>(
            context: context,
            builder: (ctx) => AlertDialog(
              title: Text(t.openingBalRepairWarehouseTitle),
              content: Text(t.openingBalRepairWarehouseOverlapConfirm),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(ctx).pop(false),
                  child: Text(t.openingBalRepairWarehouseCancel),
                ),
                FilledButton(
                  onPressed: () => Navigator.of(ctx).pop(true),
                  child: Text(t.openingBalRepairWarehouseConfirm),
                ),
              ],
            ),
          ) ??
          false;
      if (!ok || !mounted) return;
    }
    Navigator.of(context).pop(_selected.toList()..sort());
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final theme = Theme.of(context);
    final willCreate = _ofStatus('will_create');
    final overlap = _ofStatus('manual_overlap');
    final synced = _ofStatus('already_synced');
    final skipped = _ofStatus('skipped');
    final hasWork = willCreate.isNotEmpty || overlap.isNotEmpty;

    return AlertDialog(
      title: Text(t.openingBalRepairWarehouseTitle),
      content: SizedBox(
        width: 560,
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _banner(
                context,
                icon: Icons.info_outline,
                color: SemanticColorResolver.info(context),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(t.openingBalRepairWarehouseIntro),
                    const SizedBox(height: 8),
                    Text(t.openingBalRepairWarehouseDoes),
                    const SizedBox(height: 8),
                    Text(t.openingBalRepairWarehouseDoesNot),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              if (!hasWork)
                Text(
                  t.openingBalRepairWarehouseNothing,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: theme.colorScheme.primary,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              if (willCreate.isNotEmpty)
                _section(
                  context,
                  title: t.openingBalRepairWarehouseWillCreate(_countLabel(_counts['will_create'])),
                  children: [
                    for (final item in willCreate) _productTile(item, enabled: true),
                  ],
                ),
              if (overlap.isNotEmpty) ...[
                _banner(
                  context,
                  icon: Icons.warning_amber_rounded,
                  color: SemanticColorResolver.warning(context),
                  child: _section(
                    context,
                    title: t.openingBalRepairWarehouseManualOverlap(
                      _countLabel(_counts['manual_overlap']),
                    ),
                    bottom: 0,
                    children: [
                      for (final item in overlap) _productTile(item, enabled: true, warning: true),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
              ],
              if (synced.isNotEmpty)
                _section(
                  context,
                  title: t.openingBalRepairWarehouseAlreadySynced(
                    _countLabel(_counts['already_synced']),
                  ),
                  children: [
                    for (final item in synced.take(8))
                      ListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        title: Text(_productTitle(item)),
                        subtitle: Text(
                          t.openingBalRepairWarehouseQtyP0P1(
                            _qty(item['opening_quantity']),
                            _qty(item['missing_quantity']),
                          ),
                        ),
                      ),
                    if (synced.length > 8)
                      Text('… ${synced.length - 8}', style: theme.textTheme.bodySmall),
                  ],
                ),
              if (hasWork && _selected.isEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(
                    t.openingBalRepairWarehouseSelectNone,
                    style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.error),
                  ),
                ),
              if (skipped.isNotEmpty)
                _section(
                  context,
                  title: t.openingBalRepairWarehouseSkipped(_countLabel(_counts['skipped'])),
                  children: [
                    for (final item in skipped.take(8))
                      ListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        title: Text(_productTitle(item)),
                        subtitle: Text(_skipReason(t, item['reason'] as String?)),
                      ),
                    if (skipped.length > 8)
                      Text('… ${skipped.length - 8}', style: theme.textTheme.bodySmall),
                  ],
                ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: Text(t.openingBalRepairWarehouseCancel),
        ),
        if (hasWork)
          FilledButton(
            onPressed: _selected.isEmpty ? null : _confirm,
            child: Text(t.openingBalRepairWarehouseConfirm),
          ),
      ],
    );
  }

  Widget _banner(
    BuildContext context, {
    required IconData icon,
    required Color color,
    required Widget child,
  }) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: color.withValues(alpha: 0.35)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: color, size: 20),
          const SizedBox(width: 8),
          Expanded(child: child),
        ],
      ),
    );
  }

  Widget _section(
    BuildContext context, {
    required String title,
    required List<Widget> children,
    double bottom = 12,
  }) {
    return Padding(
      padding: EdgeInsets.only(bottom: bottom),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleSmall),
          const SizedBox(height: 4),
          ...children,
        ],
      ),
    );
  }

  Widget _productTile(Map<String, dynamic> item, {required bool enabled, bool warning = false}) {
    final t = appL10n();
    final id = (item['product_id'] as num).toInt();
    final salesNote = item['has_unrelated_posted_history'] == true
        ? t.openingBalRepairWarehouseHasSales
        : null;
    return CheckboxListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      value: _selected.contains(id),
      onChanged: enabled
          ? (checked) {
              setState(() {
                if (checked == true) {
                  _selected.add(id);
                } else {
                  _selected.remove(id);
                }
              });
            }
          : null,
      title: Text(_productTitle(item)),
      subtitle: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            t.openingBalRepairWarehouseQtyP0P1(
              _qty(item['opening_quantity']),
              _qty(item['missing_quantity']),
            ),
          ),
          if (salesNote != null) Text(salesNote, style: Theme.of(context).textTheme.bodySmall),
        ],
      ),
      selected: warning && _selected.contains(id),
    );
  }
}
