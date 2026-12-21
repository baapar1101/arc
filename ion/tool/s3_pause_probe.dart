import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http2/http2.dart';
import 'package:ion/voice/s3/google_speech_identity.dart';
import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_pb.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';
import 'package:ion/voice/s3/s3_transcript.dart';

/// Streams speech, then silence, and prints any recognition that arrives
/// BEFORE end-of-data. Gboard shows partials in this window.
Future<void> main() async {
  final pcm = await File('/tmp/speech/osr16_8s.raw').readAsBytes();
  final socket = await SecureSocket.connect(
    GoogleSpeechIdentity.host,
    443,
    supportedProtocols: const ['h2'],
  );
  final transport = ClientTransportConnection.viaSocket(socket);
  final stream = transport.makeRequest(
    [
      Header.ascii(':method', 'POST'),
      Header.ascii(':path', GoogleSpeechIdentity.path),
      Header.ascii(':scheme', 'https'),
      Header.ascii(':authority', GoogleSpeechIdentity.host),
      Header.ascii('content-type', 'application/grpc'),
      Header.ascii('te', 'trailers'),
      Header.ascii('user-agent', GoogleSpeechIdentity.grpcUserAgent),
      Header.ascii('x-goog-api-key', GoogleSpeechIdentity.apiKey),
      Header.ascii('x-android-package', GoogleSpeechIdentity.package),
      Header.ascii('x-android-cert', GoogleSpeechIdentity.cert),
    ],
    endStream: false,
  );

  var ended = false;
  final buf = BytesBuilder(copy: false);
  stream.incomingMessages.listen((message) {
    if (message is! DataStreamMessage) return;
    buf.add(message.bytes);
    _drain(buf, ended);
  });

  final t0 = DateTime.now();
  int elapsed() => DateTime.now().difference(t0).inMilliseconds;
  stream.sendData(grpcFrame(s3Header(const S3Request(language: 'en-US'), 0)));

  final encoder = OggOpusEncoder();
  void sendOgg(List<int> ogg) {
    final chunker = S3Chunker(GoogleSpeechIdentity.chunk);
    for (final c in [...chunker.add(ogg), ...chunker.drain()]) {
      stream.sendData(grpcFrame(s3Audio(c, elapsed())));
    }
  }

  sendOgg(encoder.encode(Uint8List(0)));
  const frame = 2048;
  Future<void> sendPcm(List<int> bytes) async {
    var offset = 0;
    while (offset < bytes.length) {
      final end = offset + frame > bytes.length ? bytes.length : offset + frame;
      sendOgg(encoder.encode(bytes.sublist(offset, end)));
      offset = end;
      await Future<void>.delayed(const Duration(milliseconds: 64));
    }
  }

  stdout.writeln('sending speech');
  await sendPcm(pcm);
  stdout.writeln('sending 2s silence, stream still open');
  await sendPcm(Uint8List(16000 * 2 * 2));
  stdout.writeln('silence done, still no end-of-data');
  await Future<void>.delayed(const Duration(seconds: 2));
  ended = true;
  sendOgg(encoder.flush());
  stream.sendData(grpcFrame(s3End), endStream: true);
  await Future<void>.delayed(const Duration(seconds: 3));
  transport.finish();
  socket.destroy();
}

void _drain(BytesBuilder buf, bool ended) {
  final data = buf.takeBytes();
  var offset = 0;
  while (offset + 5 <= data.length) {
    final len = (data[offset + 1] << 24) |
        (data[offset + 2] << 16) |
        (data[offset + 3] << 8) |
        data[offset + 4];
    if (offset + 5 + len > data.length) break;
    final payload = data.sublist(offset + 5, offset + 5 + len);
    final aawe = S3Pb.first(payload, 1253625);
    if (aawe != null) {
      final parsed = S3Transcript.parse(payload);
      stdout.writeln(
        '${ended ? 'after-end' : 'OPEN'} aawe=${S3Transcript.fieldNums(aawe)} parse=$parsed',
      );
      if (parsed is S3TranscriptUpdate) {
        stdout.writeln('  text=${parsed.text} final=${parsed.isFinal}');
      }
    }
    offset += 5 + len;
  }
  if (offset < data.length) buf.add(data.sublist(offset));
}
