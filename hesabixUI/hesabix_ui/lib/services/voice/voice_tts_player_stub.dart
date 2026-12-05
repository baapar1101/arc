import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class VoiceTtsPlayer {
  Future<void> playWav(List<int> wavBytes) async {
    throw UnsupportedError(_svcL10n().voicePlaybackNotSupported);
  }

  Future<void> stop() async {}
  Future<void> dispose() async {}
  bool get isPlaying => false;
}
