import 'dart:async';
import 'dart:math';
import 'dart:typed_data';

import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';

/// Holds S3Bidi open with live 64 ms Opus pages, like in-field dictation.
Future<void> main(List<String> args) async {
  final seconds = args.isEmpty ? 45 : int.parse(args.first);
  final encoder = OggOpusEncoder();
  final done = Completer<S3Result>();
  var partials = 0;
  final stream = S3SpeechStream(
    request: const S3Request(language: 'en-US'),
    onText: (text, isFinal) {
      partials++;
      print('${isFinal ? 'final' : 'partial'}: $text');
    },
    onDone: (result) {
      if (!done.isCompleted) done.complete(result);
    },
  );
  await stream.start();
  stream.feed(encoder.encode(Uint8List(0)));
  const frame = 2048;
  final pcm = Uint8List(frame);
  final view = ByteData.sublistView(pcm);
  var sample = 0;
  final frames = (seconds * 1000 / 64).round();
  print('holding S3Bidi for ${seconds}s ($frames frames)');
  for (var n = 0; n < frames; n++) {
    if (done.isCompleted) break;
    for (var i = 0; i < frame ~/ 2; i++) {
      final v = (sin(2 * pi * 220 * sample / 16000) * 4000).round();
      view.setInt16(i * 2, v, Endian.little);
      sample++;
    }
    final page = encoder.encode(pcm);
    if (page.isNotEmpty) stream.feed(page);
    await Future<void>.delayed(const Duration(milliseconds: 64));
  }
  if (!done.isCompleted) {
    final tail = encoder.flush();
    if (tail.isNotEmpty) stream.feed(tail);
    stream.finish();
  }
  final result = await done.future.timeout(const Duration(seconds: 20));
  print(result.isOk
      ? 'hold ok text="${result.text}" partials=$partials'
      : 'hold error=${result.error}');
  await stream.cancel();
  if (!result.isOk) {
    throw StateError('${result.error}');
  }
}
