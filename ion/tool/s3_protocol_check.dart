import 'dart:typed_data';

import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_pb.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';
import 'package:ion/voice/s3/s3_transcript.dart';

void main() {
  final partial = S3Transcript.parse(
    envelope(S3Pb.msg(7, hypothesis('hel'))),
  )! as S3TranscriptUpdate;
  _eq(partial.text, 'hel');
  _eq(partial.isFinal, false);

  final fin = S3Transcript.parse(
    envelope(S3Pb.msg(3, hypothesis('hello'))),
  )! as S3TranscriptUpdate;
  _eq(fin.text, 'hello');
  _eq(fin.isFinal, true);

  final chunker = S3Chunker(224);
  _eq(chunker.add(List<int>.filled(100, 1)).isEmpty, true);
  final out = chunker.add(List<int>.filled(200, 2));
  _eq(out.length, 1);
  _eq(out.first.length, 224);
  _eq(chunker.drain().single.length, 76);

  final encoder = OggOpusEncoder();
  final head = encoder.encode(Uint8List(0));
  _eq(String.fromCharCodes(head.sublist(0, 4)), 'OggS');
  _eq(String.fromCharCodes(head.sublist(28, 36)), 'OpusHead');
  final page = encoder.encode(Uint8List(2048));
  encoder.flush();
  if (page.isEmpty) throw StateError('expected an Ogg page for 64 ms PCM');
  _eq(String.fromCharCodes(page.sublist(0, 4)), 'OggS');
  print('s3 protocol checks ok');
}

Uint8List hypothesis(String text) => S3Pb.msg(3, S3Pb.str(1, text));

Uint8List envelope(List<int> recognition) => S3Pb.join([
      S3Pb.intField(1, 0),
      S3Pb.msg(1253625, S3Pb.msg(1, recognition)),
    ]);

void _eq(Object? a, Object? b) {
  if (a != b) throw StateError('expected $b, got $a');
}
