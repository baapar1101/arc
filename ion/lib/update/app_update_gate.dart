import 'dart:async';

import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/update/app_release_version.dart';
import 'package:ion/update/app_update_prefs.dart';
import 'package:ion/update/app_update_service.dart';
import 'package:material_ui/material_ui.dart';

class AppUpdateGate extends StatefulWidget {
  const AppUpdateGate({required this.child, super.key});

  final Widget child;

  @override
  State<AppUpdateGate> createState() => _AppUpdateGateState();
}

class _AppUpdateGateState extends State<AppUpdateGate> {
  bool _scheduled = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _schedule());
  }

  void _schedule() {
    if (_scheduled || !mounted) return;
    if (!supportsAppPackageUpdate || skipAppUpdateInTests) return;
    _scheduled = true;
    Future<void>.delayed(const Duration(seconds: 3), () async {
      if (!mounted) return;
      await AppUpdateFlow.runStartupCheck(context);
    });
  }

  @override
  Widget build(BuildContext context) => widget.child;
}

class AppUpdateFlow {
  AppUpdateFlow._();

  static final AppUpdateService service = AppUpdateService();

  static Future<void> runStartupCheck(BuildContext context) async {
    if (!supportsAppPackageUpdate || skipAppUpdateInTests) return;
    if (!await AppUpdatePrefs.isAutoCheckEnabled()) return;
    final result = await service.checkForUpdate();
    if (!context.mounted || !result.hasUpdate || result.remote == null) return;
    if (await service.isSkipped(result.remote!.version)) return;
    if (!context.mounted) return;
    await promptAndInstall(context, result);
  }

  static Future<void> promptAndInstall(
    BuildContext context,
    AppUpdateCheckResult result, {
    bool manual = false,
  }) async {
    final remote = result.remote;
    if (remote == null) return;
    final proceed = await confirmUpdate(context, result);
    if (!context.mounted) return;
    if (!proceed) {
      if (!manual) {
        await AppUpdatePrefs.setSkippedVersion(remote.tagName);
      }
      return;
    }
    await downloadAndInstall(context, remote);
  }

  static Future<bool> confirmUpdate(
    BuildContext context,
    AppUpdateCheckResult result,
  ) async {
    final remote = result.remote!;
    final l10n = AppLocalizations.of(context);
    final action = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) {
        return AlertDialog(
          icon: Icon(
            Icons.system_update_alt,
            color: Theme.of(ctx).colorScheme.primary,
            size: 36,
          ),
          title: Text(l10n.updateAvailableTitle, style: ionText(size: 18, weight: FontWeight.w600)),
          content: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  l10n.updateAvailableMessage(
                    remote.version.toString(),
                    result.installedVersionLabel ?? '—',
                  ),
                  style: ionText(size: 15, height: 1.6),
                ),
                if (remote.body.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text(
                    l10n.updateChangelogTitle,
                    style: ionText(size: 14, weight: FontWeight.w600),
                  ),
                  const SizedBox(height: 6),
                  Text(remote.body, style: ionText(size: 14, height: 1.55)),
                ],
                const SizedBox(height: 8),
                Text(
                  l10n.updatePackageSize(formatUpdateBytes(remote.asset.size)),
                  style: ionText(
                    size: 13,
                    color: Theme.of(ctx).colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: Text(l10n.updateLater),
            ),
            FilledButton(
              onPressed: () => Navigator.of(ctx).pop(true),
              child: Text(l10n.updateDownloadAndInstall),
            ),
          ],
        );
      },
    );
    return action == true;
  }

  static Future<void> downloadAndInstall(
    BuildContext context,
    AppRemoteRelease remote,
  ) async {
    final l10n = AppLocalizations.of(context);
    var cancelled = false;
    String? errorMessage;
    try {
      final path = await showDialog<String>(
        context: context,
        barrierDismissible: false,
        builder: (ctx) {
          return _DownloadDialog(
            release: remote,
            onCancel: () => cancelled = true,
            onError: (error) => errorMessage = error,
            download: ({onProgress, isCancelled}) {
              return service.downloadRelease(
                remote,
                onProgress: onProgress,
                isCancelled: isCancelled,
              );
            },
          );
        },
      );
      if (!context.mounted) return;
      if (cancelled) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(l10n.updateDownloadCancelled)));
        return;
      }
      if (path == null || path.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              l10n.updateDownloadFailed(errorMessage ?? 'unknown'),
            ),
          ),
        );
        return;
      }
      await AppUpdatePrefs.clearSkippedVersion();
      if (!context.mounted) return;
      await installDownloaded(context, path);
    } catch (error) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(l10n.updateDownloadFailed(error.toString()))),
      );
    }
  }

  static Future<void> installDownloaded(BuildContext context, String path) async {
    final l10n = AppLocalizations.of(context);
    try {
      final allowed = await service.canRequestPackageInstalls();
      if (!allowed) {
        if (!context.mounted) return;
        final openSettings = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: Text(l10n.updatePermissionTitle, style: ionText(size: 18, weight: FontWeight.w600)),
            content: Text(l10n.updatePermissionMessage, style: ionText(size: 15, height: 1.6)),
            actions: [
              TextButton(
                onPressed: () => Navigator.of(ctx).pop(false),
                child: Text(l10n.backLabel),
              ),
              FilledButton(
                onPressed: () => Navigator.of(ctx).pop(true),
                child: Text(l10n.updateOpenPermissionSettings),
              ),
            ],
          ),
        );
        if (openSettings == true) {
          await service.openInstallPermissionSettings();
        }
        return;
      }
      await service.installPackage(path);
      if (context.mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(l10n.updateInstallStarted)));
      }
    } on AppUpdateInstallPermissionException {
      if (context.mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(l10n.updatePermissionMessage)));
      }
    } catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(l10n.updateInstallFailed(error.toString()))),
        );
      }
    }
  }
}

class _DownloadDialog extends StatefulWidget {
  const _DownloadDialog({
    required this.release,
    required this.download,
    required this.onCancel,
    required this.onError,
  });

  final AppRemoteRelease release;
  final Future<String> Function({
    void Function(AppUpdateDownloadProgress progress)? onProgress,
    bool Function()? isCancelled,
  })
  download;
  final VoidCallback onCancel;
  final void Function(String error) onError;

  @override
  State<_DownloadDialog> createState() => _DownloadDialogState();
}

class _DownloadDialogState extends State<_DownloadDialog> {
  AppUpdateDownloadProgress? _progress;
  bool _cancelled = false;

  @override
  void initState() {
    super.initState();
    unawaited(_start());
  }

  Future<void> _start() async {
    try {
      final path = await widget.download(
        onProgress: (progress) {
          if (mounted) setState(() => _progress = progress);
        },
        isCancelled: () => _cancelled,
      );
      if (!mounted) return;
      Navigator.of(context).pop(path);
    } catch (error) {
      widget.onError(error.toString());
      if (!mounted) return;
      Navigator.of(context).pop();
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final fraction = _progress?.fraction;
    return AlertDialog(
      title: Text(l10n.updateDownloading, style: ionText(size: 18, weight: FontWeight.w600)),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          LinearProgressIndicator(value: fraction),
          const SizedBox(height: 12),
          Text(
            fraction == null
                ? l10n.updateDownloading
                : '${(fraction * 100).round()}%',
            style: ionText(size: 14),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () {
            _cancelled = true;
            widget.onCancel();
            Navigator.of(context).pop();
          },
          child: Text(l10n.backLabel),
        ),
      ],
    );
  }
}
