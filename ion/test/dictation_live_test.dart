import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:ion/voice/dictation_stt.dart';

import 'support/fake_live_dictation.dart';
import 'support/fake_voice_host.dart';
import 'support/fake_workspace_api.dart';

void main() {
  test('cancel during android start stops that session', () async {
    final android = _GateDictation();
    final live = PlatformLiveDictation(
      stt: HesabixDictationStt(FakeWorkspaceApi()),
      voiceHost: FakeVoiceHost(),
      android: android,
      useAndroid: true,
    );
    final started = live.start(
      languageCode: 'fa',
      businessId: 1,
      apiKey: 'k',
      onEvent: (_) {},
    );
    await Future<void>.delayed(Duration.zero);
    expect(android.starts, 1);
    await live.cancel();
    android.gate.complete();
    await started;
    expect(android.cancels, greaterThanOrEqualTo(2));
    expect(android.finishedStart, isTrue);
  });

  test('a later partial still reaches the field session after start', () async {
    final android = FakeLiveDictation();
    final events = <DictationEvent>[];
    final live = PlatformLiveDictation(
      stt: HesabixDictationStt(FakeWorkspaceApi()),
      voiceHost: FakeVoiceHost(),
      android: android,
      useAndroid: true,
    );
    await live.start(
      languageCode: 'fa',
      businessId: 1,
      apiKey: 'k',
      onEvent: events.add,
    );
    android.push(const DictationPartial('hello'));
    expect(events.whereType<DictationPartial>().single.text, 'hello');
    await live.cancel();
  });
}

class _GateDictation implements LiveDictation {
  final gate = Completer<void>();
  int starts = 0;
  int cancels = 0;
  var finishedStart = false;

  @override
  Future<void> start({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required void Function(DictationEvent event) onEvent,
  }) async {
    starts++;
    await gate.future;
    finishedStart = true;
  }

  @override
  Future<void> stop() async {}

  @override
  Future<void> cancel() async {
    cancels++;
  }
}
