import 'package:ion/voice/dictation_stt.dart';

class FakeLiveDictation implements LiveDictation {
  int starts = 0;
  int stops = 0;
  int cancels = 0;
  Duration startDelay = Duration.zero;
  DictationException? startError;
  List<DictationEvent> emitOnStart = const [];
  void Function(DictationEvent event)? onEvent;

  @override
  Future<void> start({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required void Function(DictationEvent event) onEvent,
  }) async {
    starts++;
    this.onEvent = onEvent;
    if (startDelay > Duration.zero) {
      await Future<void>.delayed(startDelay);
    }
    final error = startError;
    if (error != null) throw error;
    for (final event in emitOnStart) {
      onEvent(event);
    }
  }

  @override
  Future<void> stop() async {
    stops++;
    onEvent?.call(const DictationEnded());
  }

  @override
  Future<void> cancel() async {
    cancels++;
  }

  void push(DictationEvent event) {
    onEvent?.call(event);
  }
}
