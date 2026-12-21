import 'dart:async';

import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/shell/package_offer.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/workspace/quota_reset.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

class QuotaBanner extends StatefulWidget {
  const QuotaBanner({required this.workspace, super.key});

  final WorkspaceController workspace;

  @override
  State<QuotaBanner> createState() => _QuotaBannerState();
}

class _QuotaBannerState extends State<QuotaBanner> {
  Timer? _tick;

  @override
  void initState() {
    super.initState();
    _tick = Timer.periodic(const Duration(seconds: 30), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _tick?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final workspace = widget.workspace;
    final window = _windowLabel(l10n, workspace.credits?.blockedWindow);
    final reset = _resetLine(l10n, workspace);
    return Padding(
      key: const Key('quota-banner'),
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
      child: Material(
        color: ionRaised(scheme),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: scheme.outline),
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 12, 12, 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                l10n.quotaReachedTitle,
                style: ionText(size: 15, weight: FontWeight.w600),
              ),
              const SizedBox(height: 6),
              Text(
                l10n.quotaReachedBody(window),
                style: ionText(size: 13, height: 1.55),
              ),
              const SizedBox(height: 6),
              Text(
                reset,
                style: ionText(size: 13, height: 1.55, color: scheme.primary),
              ),
              const SizedBox(height: 12),
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: FilledButton(
                  key: const Key('quota-upgrade'),
                  onPressed: () => openPackageOffer(context, workspace),
                  child: Text(l10n.upgradeNow),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

String quotaWindowLabel(AppLocalizations l10n, String? window) {
  switch ((window ?? '').trim()) {
    case 'weekly':
      return l10n.quotaWindowWeekly;
    case 'monthly':
      return l10n.quotaWindowMonthly;
    default:
      return l10n.quotaWindowDaily;
  }
}

String quotaResetLine(AppLocalizations l10n, WorkspaceController workspace) {
  final parts = quotaResetParts(workspace.blockedCreditWindow?.resetAt ?? '');
  if (parts == null ||
      (parts.days == 0 && parts.hours == 0 && parts.minutes == 0)) {
    return l10n.quotaResetSoon;
  }
  final when = parts.days > 0
      ? l10n.quotaResetDaysHoursMinutes(parts.days, parts.hours, parts.minutes)
      : parts.hours > 0
      ? l10n.quotaResetHoursMinutes(parts.hours, parts.minutes)
      : l10n.quotaResetMinutes(parts.minutes);
  return l10n.quotaResetIn(when);
}

String _windowLabel(AppLocalizations l10n, String? window) =>
    quotaWindowLabel(l10n, window);

String _resetLine(AppLocalizations l10n, WorkspaceController workspace) =>
    quotaResetLine(l10n, workspace);
