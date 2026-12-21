import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';

/// Capture default mic like the Linux app, stream to S3, print events.
Future<void> main(List<String> args) async {
  final language = args.isEmpty ? 'fa-IR' : args.first;
  final encoder = OggOpusEncoder();
  final done = Completer<S3Result>();
  final stream = S3SpeechStream(
    request: S3Request(language: language),
    onText: (text, isFinal) {
      stdout.writeln('${isFinal ? 'final' : 'partial'}: $text');
    },
    onDone: (result) {
      if (!done.isCompleted) done.complete(result);
    },
  );
  await stream.start();
  stream.feed(encoder.encode(Uint8List(0)));

  final rec = await Process.start('pw-record', const [
    '--raw',
    '--format',
    's16',
    '--rate',
    '16000',
    '--channels',
    '1',
    '--channel-map',
    'mono',
    '--media-category',
    'Capture',
    '--media-role',
    'Communication',
    '--latency',
    '40ms',
    '-',
  ]);
  unawaited(rec.stderr.drain<void>());
  final pcm = BytesBuilder(copy: false);
  var bytes = 0;
  final sub = rec.stdout.listen((chunk) {
    bytes += chunk.length;
    pcm.add(chunk);
    while (pcm.length >= 2048) {
      final all = pcm.takeBytes();
      final frame = all.sublist(0, 2048);
      if (all.length > 2048) pcm.add(all.sublist(2048));
      final encoded = encoder.encode(frame);
      if (encoded.isNotEmpty) stream.feed(encoded);
    }
  });

  stdout.writeln('capturing 8s lang=$language');
  await Future<void>.delayed(const Duration(seconds: 8));
  rec.kill(ProcessSignal.sigint);
  await sub.cancel();
  stdout.writeln('captured $bytes bytes');
  final leftover = pcm.takeBytes();
  if (leftover.isNotEmpty) {
    final encoded = encoder.encode(leftover);
    if (encoded.isNotEmpty) stream.feed(encoded);
  }
  final tail = encoder.flush();
  if (tail.isNotEmpty) stream.feed(tail);
  stream.finish();
  final result = await done.future.timeout(const Duration(seconds: 15));
  stdout.writeln(result.isOk ? 'done "${result.text}"' : 'error ${result.error}');
  await stream.cancel();
}
