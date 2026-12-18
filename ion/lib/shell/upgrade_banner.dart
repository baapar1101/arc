import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/shell/package_offer.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

class UpgradeBanner extends StatelessWidget {
  const UpgradeBanner({required this.workspace, super.key});

  final WorkspaceController workspace;

  @override
  Widget build(BuildContext context) {
    if (!workspace.onBasePlan) return const SizedBox.shrink();
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final blocked =
        workspace.quotaBlocked || workspace.errorCode == 'QUOTA_EXCEEDED';
    final near = workspace.creditPressure >= 80;
    final message = blocked
        ? l10n.upgradeQuotaReached
        : near
            ? l10n.upgradeNearLimit
            : l10n.upgradeForHigherUsage;
    return Padding(
      key: const Key('upgrade-banner'),
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
      child: Material(
        color: ionRaised(scheme),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: scheme.outline),
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 10, 10, 10),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  message,
                  style: ionText(size: 13, height: 1.55),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton(
                key: const Key('upgrade-banner-action'),
                onPressed: () => openPackageOffer(context, workspace),
                child: Text(l10n.upgradeNow),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
