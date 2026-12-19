class AppReleaseVersion implements Comparable<AppReleaseVersion> {
  const AppReleaseVersion(this.major, this.minor, this.patch);

  final int major;
  final int minor;
  final int patch;

  static AppReleaseVersion? tryParse(String? raw) {
    if (raw == null) return null;
    var text = raw.trim();
    if (text.isEmpty) return null;
    if (text.startsWith('v') || text.startsWith('V')) {
      text = text.substring(1).trim();
    }
    final plus = text.indexOf('+');
    if (plus >= 0) text = text.substring(0, plus);
    final dash = text.indexOf('-');
    if (dash >= 0) text = text.substring(0, dash);
    text = text.trim();
    final parts = text.split('.');
    if (parts.length != 3) return null;
    final major = int.tryParse(parts[0]);
    final minor = int.tryParse(parts[1]);
    final patch = int.tryParse(parts[2]);
    if (major == null || minor == null || patch == null) return null;
    if (major < 0 || minor < 0 || patch < 0) return null;
    return AppReleaseVersion(major, minor, patch);
  }

  @override
  int compareTo(AppReleaseVersion other) {
    final majorDelta = major.compareTo(other.major);
    if (majorDelta != 0) return majorDelta;
    final minorDelta = minor.compareTo(other.minor);
    if (minorDelta != 0) return minorDelta;
    return patch.compareTo(other.patch);
  }

  bool operator >(AppReleaseVersion other) => compareTo(other) > 0;
  bool operator <(AppReleaseVersion other) => compareTo(other) < 0;
  bool operator >=(AppReleaseVersion other) => compareTo(other) >= 0;
  bool operator <=(AppReleaseVersion other) => compareTo(other) <= 0;

  @override
  bool operator ==(Object other) =>
      other is AppReleaseVersion &&
      other.major == major &&
      other.minor == minor &&
      other.patch == patch;

  @override
  int get hashCode => Object.hash(major, minor, patch);

  @override
  String toString() => '$major.$minor.$patch';
}

class AppReleaseAsset {
  const AppReleaseAsset({
    required this.name,
    required this.size,
    required this.downloadUrl,
  });

  final String name;
  final int size;
  final String downloadUrl;
}

class AppRemoteRelease {
  const AppRemoteRelease({
    required this.tagName,
    required this.version,
    required this.name,
    required this.body,
    required this.publishedAt,
    required this.asset,
  });

  final String tagName;
  final AppReleaseVersion version;
  final String name;
  final String body;
  final DateTime? publishedAt;
  final AppReleaseAsset asset;
}

enum AppUpdateAvailability { unsupported, unknown, upToDate, updateAvailable }

class AppUpdateCheckResult {
  const AppUpdateCheckResult({
    required this.availability,
    this.installedVersion,
    this.installedVersionLabel,
    this.remote,
  });

  final AppUpdateAvailability availability;
  final AppReleaseVersion? installedVersion;
  final String? installedVersionLabel;
  final AppRemoteRelease? remote;

  bool get hasUpdate =>
      availability == AppUpdateAvailability.updateAvailable && remote != null;
}

class AppUpdateDownloadProgress {
  const AppUpdateDownloadProgress({required this.received, required this.total});

  final int received;
  final int total;

  double? get fraction {
    if (total <= 0) return null;
    return (received / total).clamp(0.0, 1.0);
  }
}

class AppUpdateInstallPermissionException implements Exception {
  @override
  String toString() => 'Install unknown apps permission required';
}

AppRemoteRelease? parseForgejoRelease(
  Map<String, dynamic> data, {
  required List<String> preferredNameTokens,
  required String fileExtension,
}) {
  if (data['draft'] == true || data['prerelease'] == true) return null;
  final tagName = (data['tag_name'] ?? '').toString().trim();
  final version = AppReleaseVersion.tryParse(tagName);
  if (version == null) return null;
  final assetsRaw = data['assets'];
  if (assetsRaw is! List) return null;
  final extension = fileExtension.toLowerCase();
  if (!extension.startsWith('.')) return null;
  final assets = <AppReleaseAsset>[];
  for (final item in assetsRaw) {
    if (item is! Map) continue;
    final name = (item['name'] ?? '').toString();
    final downloadUrl = (item['browser_download_url'] ?? '').toString();
    if (!name.toLowerCase().endsWith(extension) || downloadUrl.isEmpty) {
      continue;
    }
    final size = item['size'] is int
        ? item['size'] as int
        : int.tryParse('${item['size']}') ?? 0;
    assets.add(
      AppReleaseAsset(name: name, size: size, downloadUrl: downloadUrl),
    );
  }
  if (assets.isEmpty) return null;
  final tokens = [
    for (final token in preferredNameTokens) token.toLowerCase(),
  ];
  assets.sort((a, b) {
    final aName = a.name.toLowerCase();
    final bName = b.name.toLowerCase();
    final aScore = tokens.indexWhere(aName.contains);
    final bScore = tokens.indexWhere(bName.contains);
    final aRank = aScore < 0 ? tokens.length : aScore;
    final bRank = bScore < 0 ? tokens.length : bScore;
    return aRank.compareTo(bRank);
  });
  DateTime? publishedAt;
  final publishedRaw = data['published_at']?.toString();
  if (publishedRaw != null && publishedRaw.isNotEmpty) {
    publishedAt = DateTime.tryParse(publishedRaw);
  }
  return AppRemoteRelease(
    tagName: tagName,
    version: version,
    name: (data['name'] ?? tagName).toString(),
    body: (data['body'] ?? '').toString().trim(),
    publishedAt: publishedAt,
    asset: assets.first,
  );
}

String formatUpdateBytes(int bytes) {
  if (bytes < 1024) return '$bytes B';
  if (bytes < 1024 * 1024) {
    return '${(bytes / 1024).toStringAsFixed(0)} KB';
  }
  return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
}
