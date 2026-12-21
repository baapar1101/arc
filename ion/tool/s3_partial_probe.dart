import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';

Future<void> main(List<String> args) async {
  final pcm = await File('/tmp/speech/osr16_8s.raw').readAsBytes();
  final encoder = OggOpusEncoder();
  final done = Completer<S3Result>();
  var partials = 0;
  final stream = S3SpeechStream(
    request: const S3Request(language: 'en-US'),
    onText: (text, isFinal) {
      if (!isFinal) partials++;
      stdout.writeln('${isFinal ? 'FINAL' : 'partial'} $text');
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
    final end = offset + frame > pcm.length ? pcm.length : offset + frame;
    final page = encoder.encode(pcm.sublist(offset, end));
    if (page.isNotEmpty) stream.feed(page);
    offset = end;
    await Future<void>.delayed(const Duration(milliseconds: 64));
  }
  stdout.writeln('audio done partials=$partials');
  final tail = encoder.flush();
  if (tail.isNotEmpty) stream.feed(tail);
  stream.finish();
  final result = await done.future.timeout(const Duration(seconds: 15));
  stdout.writeln('done partials=$partials text="${result.text}"');
  await stream.cancel();
}
