import 'dart:async';

import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/shell/business_picker.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

class ChatContextBar extends StatelessWidget {
  const ChatContextBar({required this.workspace, super.key});

  final WorkspaceController workspace;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Flexible(child: BusinessPicker(workspace: workspace)),
        const SizedBox(width: 4),
        ModePicker(workspace: workspace),
      ],
    );
  }
}

class ModePicker extends StatelessWidget {
  const ModePicker({required this.workspace, super.key});

  final WorkspaceController workspace;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final mode = workspace.executionMode;
    return PopupMenuButton<String>(
      key: const Key('execution-mode'),
      initialValue: mode,
      tooltip: l10n.modeLabel,
      onSelected: (next) => unawaited(workspace.setExecutionMode(next)),
      itemBuilder: (context) => [
        for (final item in const ['analyzer', 'supervised', 'autonomous', 'sovereign'])
          PopupMenuItem(
            value: item,
            child: _ModeLine(mode: item, selected: item == mode),
          ),
      ],
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(_modeIcon(mode), size: 16, color: scheme.onSurfaceVariant),
            const SizedBox(width: 4),
            Text(
              _modeLabel(l10n, mode),
              style: ionText(size: 13, weight: FontWeight.w600, color: scheme.onSurface),
            ),
            Icon(Icons.keyboard_arrow_down_rounded, size: 18, color: scheme.onSurfaceVariant),
          ],
        ),
      ),
    );
  }
}

class _ModeLine extends StatelessWidget {
  const _ModeLine({required this.mode, required this.selected});

  final String mode;
  final bool selected;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    return SizedBox(
      width: 240,
      child: Row(
        children: [
          Icon(_modeIcon(mode), size: 18, color: scheme.onSurfaceVariant),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(_modeLabel(l10n, mode), style: ionText(size: 14, weight: FontWeight.w600)),
                Text(
                  _modeHint(l10n, mode),
                  style: ionText(size: 12, height: 1.4, color: scheme.onSurfaceVariant),
                ),
              ],
            ),
          ),
          if (selected) Icon(Icons.check_rounded, size: 18, color: scheme.primary),
        ],
      ),
    );
  }
}

String _modeLabel(AppLocalizations l10n, String mode) {
  switch (mode) {
    case 'supervised':
      return l10n.modeConfirm;
    case 'analyzer':
      return l10n.modeAnalyze;
    case 'autonomous':
      return l10n.modeAutomatic;
    default:
      return l10n.modeSovereign;
  }
}

String _modeHint(AppLocalizations l10n, String mode) {
  switch (mode) {
    case 'supervised':
      return l10n.modeConfirmHint;
    case 'analyzer':
      return l10n.modeAnalyzeHint;
    case 'autonomous':
      return l10n.modeAutomaticHint;
    default:
      return l10n.modeSovereignHint;
  }
}

IconData _modeIcon(String mode) {
  switch (mode) {
    case 'supervised':
      return Icons.verified_user_outlined;
    case 'analyzer':
      return Icons.analytics_outlined;
    case 'autonomous':
      return Icons.bolt_outlined;
    default:
      return Icons.all_inclusive_rounded;
  }
}
