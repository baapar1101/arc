import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:ion/update/app_release_version.dart';
import 'package:ion/update/app_update_prefs.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:path_provider/path_provider.dart';

const String ionUpdateApiBase = 'https://source.hesabix.ir/api/v1';
const String ionUpdateOwner = 'hesabix';
const String ionUpdateRepo = 'ion';
const String ionUpdateChannel = 'ir.hesabix.ion/apk_installer';

bool get supportsAppPackageUpdate {
  if (kIsWeb) return false;
  return Platform.isAndroid || Platform.isWindows;
}

bool get skipAppUpdateInTests =>
    Platform.environment.containsKey('FLUTTER_TEST');

class AppUpdateService {
  AppUpdateService({http.Client? client, MethodChannel? channel})
    : _client = client ?? http.Client(),
      _channel = channel ?? const MethodChannel(ionUpdateChannel);

  final http.Client _client;
  final MethodChannel _channel;

  Future<AppUpdateCheckResult> checkForUpdate() async {
    if (!supportsAppPackageUpdate) {
      return const AppUpdateCheckResult(
        availability: AppUpdateAvailability.unsupported,
      );
    }
    final info = await PackageInfo.fromPlatform();
    final installedLabel = info.version;
    final installed = AppReleaseVersion.tryParse(installedLabel);
    try {
      final remote = await fetchLatestRelease();
      if (remote == null) {
        return AppUpdateCheckResult(
          availability: AppUpdateAvailability.unknown,
          installedVersion: installed,
          installedVersionLabel: installedLabel,
        );
      }
      if (installed != null && remote.version <= installed) {
        return AppUpdateCheckResult(
          availability: AppUpdateAvailability.upToDate,
          installedVersion: installed,
          installedVersionLabel: installedLabel,
          remote: remote,
        );
      }
      return AppUpdateCheckResult(
        availability: AppUpdateAvailability.updateAvailable,
        installedVersion: installed,
        installedVersionLabel: installedLabel,
        remote: remote,
      );
    } catch (error, stack) {
      debugPrint('AppUpdateService.checkForUpdate failed: $error\n$stack');
      return AppUpdateCheckResult(
        availability: AppUpdateAvailability.unknown,
        installedVersion: installed,
        installedVersionLabel: installedLabel,
      );
    }
  }

  Future<AppRemoteRelease?> fetchLatestRelease() async {
    final url = Uri.parse(
      '$ionUpdateApiBase/repos/$ionUpdateOwner/$ionUpdateRepo/releases/latest',
    );
    final response = await _client.get(
      url,
      headers: const {
        'Accept': 'application/json',
        'User-Agent': 'IonAppUpdate/1.0',
      },
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      return null;
    }
    final decoded = jsonDecode(response.body);
    if (decoded is! Map) return null;
    return parseForgejoRelease(
      Map<String, dynamic>.from(decoded),
      preferredNameTokens: Platform.isAndroid
          ? const ['ion-android', 'android', 'app-release']
          : const ['ion-windows', 'windows'],
      fileExtension: Platform.isAndroid ? '.apk' : '.msi',
    );
  }

  Future<String> downloadRelease(
    AppRemoteRelease release, {
    void Function(AppUpdateDownloadProgress progress)? onProgress,
    bool Function()? isCancelled,
  }) async {
    final directory = await getTemporaryDirectory();
    final file = File('${directory.path}/${release.asset.name}');
    final request = http.Request('GET', Uri.parse(release.asset.downloadUrl));
    request.headers['User-Agent'] = 'IonAppUpdate/1.0';
    final response = await _client.send(request);
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw StateError('Download failed (${response.statusCode})');
    }
    final sink = file.openWrite();
    var received = 0;
    final total = response.contentLength ?? release.asset.size;
    try {
      await for (final chunk in response.stream) {
        if (isCancelled?.call() == true) {
          throw StateError('cancelled');
        }
        sink.add(chunk);
        received += chunk.length;
        onProgress?.call(
          AppUpdateDownloadProgress(received: received, total: total),
        );
      }
      await sink.flush();
    } catch (error) {
      try {
        await sink.close();
      } catch (_) {}
      try {
        await file.delete();
      } catch (_) {}
      rethrow;
    }
    await sink.close();
    if (!await file.exists() || await file.length() == 0) {
      throw StateError('Downloaded package is missing or empty');
    }
    return file.path;
  }

  Future<bool> canRequestPackageInstalls() async {
    if (!Platform.isAndroid) return true;
    try {
      return await _channel.invokeMethod<bool>('canRequestPackageInstalls') ??
          false;
    } catch (error) {
      debugPrint('canRequestPackageInstalls failed: $error');
      return false;
    }
  }

  Future<void> openInstallPermissionSettings() async {
    if (!Platform.isAndroid) return;
    await _channel.invokeMethod<void>('openInstallPermissionSettings');
  }

  Future<void> installPackage(String filePath) async {
    final file = File(filePath);
    if (!await file.exists() || await file.length() == 0) {
      throw StateError('Downloaded package is missing or empty');
    }
    if (Platform.isAndroid) {
      final allowed = await canRequestPackageInstalls();
      if (!allowed) {
        throw AppUpdateInstallPermissionException();
      }
      await _channel.invokeMethod<void>('installApk', {'filePath': filePath});
      return;
    }
    if (Platform.isWindows) {
      await Process.start('msiexec', ['/i', filePath]);
      return;
    }
    throw UnsupportedError('In-app update is not supported on this platform');
  }

  Future<bool> isSkipped(AppReleaseVersion remote) async {
    final skipped = AppReleaseVersion.tryParse(
      await AppUpdatePrefs.getSkippedVersion(),
    );
    if (skipped == null) return false;
    return remote <= skipped;
  }
}
