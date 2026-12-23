import 'package:ion/voice/voice_host.dart';

class FakeVoiceHost implements VoiceHost {
  int liveStarts = 0;
  int captures = 0;

  String languageCode = '';
  String executionMode = '';
  bool webSearchEnabled = true;

  @override
  Future<void> startLive({
    required String apiKey,
    required int sessionId,
    required String languageCode,
    required String executionMode,
    bool webSearchEnabled = true,
    required void Function(Map<String, dynamic> event) onEvent,
    required void Function(String message) onError,
  }) async {
    this.languageCode = languageCode;
    this.executionMode = executionMode;
    this.webSearchEnabled = webSearchEnabled;
    liveStarts++;
    onEvent({'type': 'started'});
  }

  @override
  Future<void> stopLive() async {}

  @override
  void sendLiveSettings({String? voiceId, double? speed, String? language}) {}

  @override
  Future<void> startCapture() async {
    captures++;
  }

  @override
  Future<List<int>> stopCapture() async => const [1, 2, 3];

  void Function(List<int> chunk)? onPcm;

  @override
  Future<void> startCaptureStream(void Function(List<int> chunk) onChunk) async {
    captures++;
    onPcm = onChunk;
  }

  @override
  Future<void> stopCaptureStream() async {
    onPcm = null;
  }
}
