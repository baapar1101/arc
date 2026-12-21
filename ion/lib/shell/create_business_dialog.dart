import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

Future<void> showCreateBusinessDialog(
  BuildContext context,
  WorkspaceController workspace,
) {
  return showDialog<void>(
    context: context,
    barrierDismissible: true,
    builder: (context) => _CreateBusinessDialog(workspace: workspace),
  );
}

class _CreateBusinessDialog extends StatefulWidget {
  const _CreateBusinessDialog({required this.workspace});

  final WorkspaceController workspace;

  @override
  State<_CreateBusinessDialog> createState() => _CreateBusinessDialogState();
}

class _CreateBusinessDialogState extends State<_CreateBusinessDialog> {
  final TextEditingController _name = TextEditingController();
  final TextEditingController _prompt = TextEditingController();
  bool _ai = true;
  String _type = 'فروشگاه';
  String _field = 'بازرگانی';

  @override
  void dispose() {
    _name.dispose();
    _prompt.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_ai) {
      final description = _prompt.text.trim();
      if (description.length < 2) return;
      await widget.workspace.createBusinessFromDescription(description);
    } else {
      final name = _name.text.trim();
      if (name.length < 2) return;
      await widget.workspace.createBusiness(
        name: name,
        businessType: _type,
        businessField: _field,
      );
    }
    if (!mounted) return;
    if (widget.workspace.hasBusiness) Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final workspace = widget.workspace;
    return ListenableBuilder(
      listenable: workspace,
      builder: (context, _) {
        final busy = workspace.creatingBusiness;
        final error = workspace.errorMessage?.trim() ?? '';
        return AlertDialog(
          title: Text(
            l10n.createBusinessTitle,
            style: ionText(size: 18, weight: FontWeight.w600),
          ),
          content: SizedBox(
            width: 420,
            child: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    l10n.createBusinessBody,
                    style: ionText(size: 14, height: 1.55),
                  ),
                  const SizedBox(height: 16),
                  SegmentedButton<bool>(
                    segments: [
                      ButtonSegment(
                        value: true,
                        label: Text(l10n.createBusinessAi),
                      ),
                      ButtonSegment(
                        value: false,
                        label: Text(l10n.createBusinessManual),
                      ),
                    ],
                    selected: {_ai},
                    onSelectionChanged: busy
                        ? null
                        : (value) => setState(() => _ai = value.first),
                  ),
                  const SizedBox(height: 16),
                  if (_ai)
                    TextField(
                      key: const Key('create-business-ai'),
                      controller: _prompt,
                      enabled: !busy,
                      minLines: 2,
                      maxLines: 4,
                      decoration: InputDecoration(
                        hintText: l10n.createBusinessAiHint,
                      ),
                    )
                  else ...[
                    TextField(
                      key: const Key('create-business-name'),
                      controller: _name,
                      enabled: !busy,
                      decoration: InputDecoration(
                        labelText: l10n.createBusinessName,
                      ),
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      value: _type,
                      decoration: InputDecoration(labelText: l10n.createBusinessType),
                      items: [
                        DropdownMenuItem(
                          value: 'فروشگاه',
                          child: Text(l10n.businessTypeStore),
                        ),
                        DropdownMenuItem(
                          value: 'مغازه',
                          child: Text(l10n.businessTypeShop),
                        ),
                        DropdownMenuItem(
                          value: 'شرکت',
                          child: Text(l10n.businessTypeCompany),
                        ),
                        DropdownMenuItem(
                          value: 'موسسه',
                          child: Text(l10n.businessTypeInstitute),
                        ),
                        DropdownMenuItem(
                          value: 'باشگاه',
                          child: Text(l10n.businessTypeClub),
                        ),
                        DropdownMenuItem(
                          value: 'اتحادیه',
                          child: Text(l10n.businessTypeUnion),
                        ),
                        DropdownMenuItem(
                          value: 'شخصی',
                          child: Text(l10n.businessTypeIndividual),
                        ),
                      ],
                      onChanged: busy
                          ? null
                          : (value) {
                              if (value != null) setState(() => _type = value);
                            },
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      value: _field,
                      decoration: InputDecoration(
                        labelText: l10n.createBusinessField,
                      ),
                      items: [
                        DropdownMenuItem(
                          value: 'بازرگانی',
                          child: Text(l10n.businessFieldCommercial),
                        ),
                        DropdownMenuItem(
                          value: 'تولیدی',
                          child: Text(l10n.businessFieldManufacturing),
                        ),
                        DropdownMenuItem(
                          value: 'خدماتی',
                          child: Text(l10n.businessFieldService),
                        ),
                        DropdownMenuItem(
                          value: 'سایر',
                          child: Text(l10n.businessFieldOther),
                        ),
                      ],
                      onChanged: busy
                          ? null
                          : (value) {
                              if (value != null) setState(() => _field = value);
                            },
                    ),
                  ],
                  if (error.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Text(
                      error,
                      style: ionText(
                        size: 13,
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
          actions: [
            if (busy) const SizedBox(
              width: 22,
              height: 22,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
            FilledButton(
              key: const Key('create-business-submit'),
              onPressed: busy ? null : _submit,
              child: Text(
                _ai ? l10n.createBusinessAiSubmit : l10n.createBusinessSubmit,
              ),
            ),
          ],
        );
      },
    );
  }
}
