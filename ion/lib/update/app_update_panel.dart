import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/update/app_release_version.dart';
import 'package:ion/update/app_update_gate.dart';
import 'package:ion/update/app_update_prefs.dart';
import 'package:material_ui/material_ui.dart';
import 'package:package_info_plus/package_info_plus.dart';

class AppUpdatePanel extends StatefulWidget {
  const AppUpdatePanel({super.key});

  @override
  State<AppUpdatePanel> createState() => _AppUpdatePanelState();
}

class _AppUpdatePanelState extends State<AppUpdatePanel> {
  String _version = '';
  bool _checking = false;
  bool _autoCheck = true;
  String? _status;
  AppUpdateCheckResult? _result;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    var version = '';
    try {
      version = (await PackageInfo.fromPlatform()).version;
    } catch (_) {}
    final autoCheck = await AppUpdatePrefs.isAutoCheckEnabled();
    if (!mounted) return;
    setState(() {
      _version = version;
      _autoCheck = autoCheck;
    });
  }

  Future<void> _check() async {
    final l10n = AppLocalizations.of(context);
    setState(() {
      _checking = true;
      _status = null;
    });
    final result = await AppUpdateFlow.service.checkForUpdate();
    if (!mounted) return;
    setState(() {
      _checking = false;
      _result = result;
      switch (result.availability) {
        case AppUpdateAvailability.unsupported:
          _status = l10n.updateUnsupported;
        case AppUpdateAvailability.unknown:
          _status = l10n.updateCheckFailed;
        case AppUpdateAvailability.upToDate:
          _status = l10n.updateUpToDate;
        case AppUpdateAvailability.updateAvailable:
          _status = null;
      }
    });
    if (result.hasUpdate && mounted) {
      await AppUpdateFlow.promptAndInstall(context, result, manual: true);
    }
  }

  Future<void> _setAutoCheck(bool enabled) async {
    await AppUpdatePrefs.setAutoCheckEnabled(enabled);
    if (!mounted) return;
    setState(() => _autoCheck = enabled);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final remote = _result?.remote;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          l10n.updateCurrentVersion(_version.isEmpty ? '—' : _version),
          style: ionText(size: 15, height: 1.55),
        ),
        if (remote != null && _result?.hasUpdate == true) ...[
          const SizedBox(height: 8),
          Text(
            l10n.updateAvailableMessage(
              remote.version.toString(),
              _result?.installedVersionLabel ?? _version,
            ),
            style: ionText(size: 14, height: 1.55),
          ),
        ],
        if (_status != null) ...[
          const SizedBox(height: 8),
          Text(
            _status!,
            style: ionText(size: 13, color: scheme.onSurfaceVariant),
          ),
        ],
        const SizedBox(height: 12),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Text(
                l10n.updateAutoCheck,
                style: ionText(size: 13, color: scheme.onSurfaceVariant),
              ),
            ),
            Switch(value: _autoCheck, onChanged: _setAutoCheck),
          ],
        ),
        const SizedBox(height: 8),
        FilledButton(
          key: const Key('check-app-update'),
          onPressed: _checking ? null : _check,
          child: Text(_checking ? l10n.updateChecking : l10n.updateCheck),
        ),
      ],
    );
  }
}
