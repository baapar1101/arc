import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';

/// Streams a 16 kHz mono PCM file to Google S3Bidi and prints partials.
/// Usage: dart run tool/s3_speech_probe.dart /tmp/hello16.raw [en-US]
Future<void> main(List<String> args) async {
  if (args.isEmpty) {
    stderr.writeln('need pcm path');
    exit(2);
  }
  final pcm = await File(args[0]).readAsBytes();
  final language = args.length > 1 ? args[1] : 'en-US';
  stdout.writeln('pcm ${pcm.length} bytes lang=$language');
  final encoder = OggOpusEncoder();
  final done = Completer<S3Result>();
  final partials = <String>[];
  final stream = S3SpeechStream(
    request: S3Request(language: language),
    onText: (text, isFinal) {
      partials.add('${isFinal ? 'final' : 'partial'}: $text');
      stdout.writeln(partials.last);
    },
    onDone: (result) {
      if (!done.isCompleted) done.complete(result);
    },
  );
  await stream.start();
  stream.feed(encoder.encode(Uint8List(0)));
  const frame = 2048;
  var offset = 0;
  while (offset < pcm.length) {
    final end = (offset + frame > pcm.length) ? pcm.length : offset + frame;
    final page = encoder.encode(pcm.sublist(offset, end));
    if (page.isNotEmpty) stream.feed(page);
    offset = end;
    await Future<void>.delayed(const Duration(milliseconds: 64));
  }
  // trailing silence helps the endpointer emit a final
  final silence = Uint8List(frame);
  for (var i = 0; i < 12; i++) {
    final page = encoder.encode(silence);
    if (page.isNotEmpty) stream.feed(page);
    await Future<void>.delayed(const Duration(milliseconds: 64));
  }
  final tail = encoder.flush();
  if (tail.isNotEmpty) stream.feed(tail);
  stream.finish();
  final result = await done.future.timeout(const Duration(seconds: 20));
  stdout.writeln(result.isOk
      ? 'done text="${result.text}" events=${partials.length}'
      : 'done error=${result.error}');
  await stream.cancel();
  if (!result.isOk || ((result.text ?? '').isEmpty && partials.isEmpty)) {
    exit(1);
  }
}
