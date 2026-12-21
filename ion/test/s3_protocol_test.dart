import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_pb.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';
import 'package:ion/voice/s3/s3_transcript.dart';

void main() {
  test('partial hypothesis from RecognitionEvent field 7', () {
    final payload = envelope(S3Pb.msg(7, hypothesis('hel')));
    final update = S3Transcript.parse(payload);
    expect(update, isA<S3TranscriptUpdate>());
    update as S3TranscriptUpdate;
    expect(update.text, 'hel');
    expect(update.isFinal, isFalse);
  });

  test('final hypothesis from RecognitionEvent field 3', () {
    final payload = envelope(S3Pb.msg(3, hypothesis('hello')));
    final update = S3Transcript.parse(payload)! as S3TranscriptUpdate;
    expect(update.text, 'hello');
    expect(update.isFinal, isTrue);
  });

  test('chunker emits 224-byte pieces', () {
    final chunker = S3Chunker(224);
    expect(chunker.add(List<int>.filled(100, 1)), isEmpty);
    final out = chunker.add(List<int>.filled(200, 2));
    expect(out, hasLength(1));
    expect(out.first, hasLength(224));
    expect(chunker.drain().single, hasLength(76));
  });

  test('ogg header starts with OpusHead page', () {
    final encoder = OggOpusEncoder();
    addTearDown(encoder.flush);
    final head = encoder.encode(Uint8List(0));
    expect(String.fromCharCodes(head.sublist(0, 4)), 'OggS');
    expect(String.fromCharCodes(head.sublist(28, 36)), 'OpusHead');
  });

  test('encodes 64 ms of PCM into an Ogg page', () {
    final encoder = OggOpusEncoder();
    encoder.encode(Uint8List(0));
    final page = encoder.encode(Uint8List(2048));
    encoder.flush();
    expect(page, isNotEmpty);
    expect(String.fromCharCodes(page.sublist(0, 4)), 'OggS');
  });
}

Uint8List hypothesis(String text) => S3Pb.msg(3, S3Pb.str(1, text));

Uint8List envelope(List<int> recognition) => S3Pb.join([
      S3Pb.intField(1, 0),
      S3Pb.msg(1253625, S3Pb.msg(1, recognition)),
    ]);
