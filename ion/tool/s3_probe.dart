import 'dart:async';
import 'dart:math';
import 'dart:typed_data';

import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';
import 'package:ion/voice/s3/s3_transcript.dart';

/// Sends a short tone (or silence) to Google S3Bidi and prints every event.
/// Usage: dart run tool/s3_probe.dart [en-US]
Future<void> main(List<String> args) async {
  final language = args.isEmpty ? 'en-US' : args.first;
  final encoder = OggOpusEncoder();
  final done = Completer<S3Result>();
  final stream = S3SpeechStream(
    request: S3Request(language: language),
    onText: (text, isFinal) {
      stdoutPrint('${isFinal ? 'final' : 'partial'}: $text');
    },
    onDone: (result) {
      if (!done.isCompleted) done.complete(result);
    },
  );
  stdoutPrint('connecting S3Bidi…');
  await stream.start();
  final header = encoder.encode(Uint8List(0));
  stdoutPrint('ogg header ${header.length} bytes');
  stream.feed(header);

  const sampleRate = 16000;
  const frame = 2048; // 64 ms
  final pcm = Uint8List(frame);
  final view = ByteData.sublistView(pcm);
  var sample = 0;
  // ~1.6 s of a 440 Hz tone so the server sees real Opus frames.
  for (var n = 0; n < 25; n++) {
    for (var i = 0; i < frame ~/ 2; i++) {
      final v = (sin(2 * pi * 440 * sample / sampleRate) * 8000).round();
      view.setInt16(i * 2, v, Endian.little);
      sample++;
    }
    final page = encoder.encode(pcm);
    if (page.isNotEmpty) stream.feed(page);
    await Future<void>.delayed(const Duration(milliseconds: 64));
  }
  final tail = encoder.flush();
  if (tail.isNotEmpty) stream.feed(tail);
  stream.finish();
  stdoutPrint('audio ended, waiting for result…');
  final result = await done.future.timeout(const Duration(seconds: 20));
  if (result.isOk) {
    stdoutPrint('done text="${result.text}"');
  } else {
    stdoutPrint('done error=${result.error}');
    final err = result.error;
    if (err is S3Exception) {
      stdoutPrint('grpc ${err.grpcStatus} ${err.message}');
    }
  }
  await stream.cancel();
}

void stdoutPrint(String line) {
  // ignore: avoid_print
  print(line);
}

// Keep the transcript import live so a parse regression fails the probe compile.
// ignore: unused_element
S3Update? _keep(List<int> payload) => S3Transcript.parse(payload);
