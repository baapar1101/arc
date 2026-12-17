import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

class BusinessPicker extends StatelessWidget {
  const BusinessPicker({required this.workspace, super.key});

  final WorkspaceController workspace;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final name = workspace.business?.name ?? AppLocalizations.of(context).businessesLabel;
    return Align(
      alignment: AlignmentDirectional.centerStart,
      child: InkWell(
        key: const Key('business-picker'),
        borderRadius: BorderRadius.circular(10),
        onTap: workspace.businesses.isEmpty ? null : () => _open(context),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Flexible(
                child: Text(
                  name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: ionText(size: 13, weight: FontWeight.w600, color: scheme.onSurface),
                ),
              ),
              Icon(Icons.keyboard_arrow_down_rounded, size: 18, color: scheme.onSurfaceVariant),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _open(BuildContext context) {
    return showDialog<void>(
      context: context,
      builder: (context) => _BusinessDialog(workspace: workspace),
    );
  }
}

class _BusinessDialog extends StatefulWidget {
  const _BusinessDialog({required this.workspace});

  final WorkspaceController workspace;

  @override
  State<_BusinessDialog> createState() => _BusinessDialogState();
}

class _BusinessDialogState extends State<_BusinessDialog> {
  final TextEditingController _search = TextEditingController();

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final query = _search.text.trim();
    final items = [
      for (final business in widget.workspace.businesses)
        if (query.isEmpty || business.name.contains(query)) business,
    ];
    return Dialog(
      backgroundColor: scheme.surface,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 420, maxHeight: 480),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: _search,
                autofocus: true,
                onChanged: (_) => setState(() {}),
                style: ionText(size: 15),
                decoration: ionBareField(hint: l10n.searchChats).copyWith(
                  filled: true,
                  fillColor: scheme.surfaceContainerHighest,
                  contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(14),
                    borderSide: BorderSide.none,
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Flexible(
                child: items.isEmpty
                    ? Padding(
                        padding: const EdgeInsets.all(24),
                        child: Text(
                          l10n.nothingFound,
                          style: ionText(size: 14, color: scheme.onSurfaceVariant),
                        ),
                      )
                    : ListView.builder(
                        shrinkWrap: true,
                        itemCount: items.length,
                        itemBuilder: (context, index) {
                          final business = items[index];
                          final selected = widget.workspace.business?.id == business.id;
                          return _BusinessRow(
                            business: business,
                            selected: selected,
                            onTap: () {
                              Navigator.of(context).pop();
                              widget.workspace.selectBusiness(business);
                            },
                          );
                        },
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _BusinessRow extends StatelessWidget {
  const _BusinessRow({
    required this.business,
    required this.selected,
    required this.onTap,
  });

  final IonBusiness business;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
        child: Row(
          children: [
            Expanded(
              child: Text(
                business.name,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: ionText(size: 15, weight: selected ? FontWeight.w700 : FontWeight.w500),
              ),
            ),
            if (selected) Icon(Icons.check_rounded, size: 18, color: scheme.onSurface),
          ],
        ),
      ),
    );
  }
}
