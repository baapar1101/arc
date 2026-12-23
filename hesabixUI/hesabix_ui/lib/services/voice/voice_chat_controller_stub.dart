import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

/// نسخه‌ی stub برای پلتفرم‌های غیرپشتیبانی‌شده.
/// هدف: build وب نشکند و UI بتواند پیام مناسب نشان دهد.
class VoiceChatController {
  VoiceChatController({
    required this.sessionId,
    required this.collectDataOptIn,
    required this.onEvent,
    required this.onError,
    this.modelCode,
    this.executionMode,
    this.webSearchEnabled,
    this.sttCode,
    this.ttsCode,
    this.language,
  });

  final int sessionId;
  final bool collectDataOptIn;
  final void Function(Map<String, dynamic> event) onEvent;
  final void Function(String message) onError;
  final String? modelCode;
  final String? executionMode;
  final bool? webSearchEnabled;
  final String? sttCode;
  final String? ttsCode;
  final String? language;

  bool get isActive => false;

  Future<void> applyStarted(Map<String, dynamic> event) async {}

  void sendSettings({String? voiceId, double? speed, String? language}) {}
  bool get isRecording => false;

  Future<void> start() async {
    onError(_svcL10n().voiceNotSupportedOnPlatform);
  }

  Future<void> startRecording() async {}
  void bargeIn() {}
  Future<void> stopRecording() async {}
  Future<void> stop() async {}
  Future<void> dispose() async {}
}


