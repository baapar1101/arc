import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class VoiceDictationController {
  Future<void> start({required void Function(List<int> pcmChunk) onPcm}) async {
    throw UnsupportedError(_svcL10n().voiceDictationNotSupported);
  }

  Future<List<int>> stop() async => const [];
  Future<void> dispose() async {}
}
