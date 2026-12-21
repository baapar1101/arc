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

Future<void> main(List<String> args) async {
  final pcmPath = args.isEmpty ? '/tmp/hello16.raw' : args[0];
  final language = args.length > 1 ? args[1] : 'en-US';
  final pcm = await File(pcmPath).readAsBytes();
  stdout.writeln('pcm=${pcm.length} lang=$language');

  final socket = await SecureSocket.connect(
    GoogleSpeechIdentity.host,
    443,
    supportedProtocols: const ['h2'],
  );
  stdout.writeln('tls alpn=${socket.selectedProtocol} peer=${socket.peerCertificate?.subject}');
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

  var incoming = 0;
  var dataBytes = 0;
  final buf = BytesBuilder(copy: false);
  final readDone = Completer<void>();
  stream.incomingMessages.listen((message) {
    incoming++;
    if (message is HeadersStreamMessage) {
      stdout.writeln('HEADERS end=${message.endStream}');
      for (final h in message.headers) {
        stdout.writeln('  ${utf8.decode(h.name)}: ${utf8.decode(h.value)}');
      }
    } else if (message is DataStreamMessage) {
      dataBytes += message.bytes.length;
      stdout.writeln('DATA ${message.bytes.length} end=${message.endStream}');
      buf.add(message.bytes);
      _drain(buf);
    }
  }, onDone: () {
    stdout.writeln('incoming done messages=$incoming dataBytes=$dataBytes');
    if (!readDone.isCompleted) readDone.complete();
  }, onError: (e) {
    stdout.writeln('incoming error $e');
    if (!readDone.isCompleted) readDone.complete();
  });

  final t0 = DateTime.now();
  int elapsed() => DateTime.now().difference(t0).inMilliseconds;
  final header = s3Header(S3Request(language: language), elapsed());
  stdout.writeln('s3 header ${header.length} bytes ${header.take(24).toList()}');
  stream.sendData(grpcFrame(header));

  final encoder = OggOpusEncoder();
  var sent = 0;
  void sendOgg(List<int> ogg) {
    final chunker = S3Chunker(GoogleSpeechIdentity.chunk);
    for (final c in chunker.add(ogg)) {
      stream.sendData(grpcFrame(s3Audio(c, elapsed())));
      sent++;
    }
    for (final c in chunker.drain()) {
      stream.sendData(grpcFrame(s3Audio(c, elapsed())));
      sent++;
    }
  }

  sendOgg(encoder.encode(Uint8List(0)));
  const frame = 2048;
  var offset = 0;
  while (offset < pcm.length) {
    final end = offset + frame > pcm.length ? pcm.length : offset + frame;
    sendOgg(encoder.encode(pcm.sublist(offset, end)));
    offset = end;
    await Future<void>.delayed(const Duration(milliseconds: 64));
  }
  final silence = Uint8List(frame);
  for (var i = 0; i < 15; i++) {
    sendOgg(encoder.encode(silence));
    await Future<void>.delayed(const Duration(milliseconds: 64));
  }
  sendOgg(encoder.flush());
  stream.sendData(grpcFrame(s3End), endStream: true);
  stdout.writeln('sent audio messages=$sent, waiting...');
  await readDone.future.timeout(const Duration(seconds: 15), onTimeout: () {
    stdout.writeln('timeout waiting for response');
  });
  transport.finish();
  socket.destroy();
}

void _drain(BytesBuilder buf) {
  final data = buf.takeBytes();
  var offset = 0;
  while (offset + 5 <= data.length) {
    final compressed = data[offset];
    final len = (data[offset + 1] << 24) |
        (data[offset + 2] << 16) |
        (data[offset + 3] << 8) |
        data[offset + 4];
    stdout.writeln('  frame compressed=$compressed len=$len');
    if (offset + 5 + len > data.length) {
      stdout.writeln('  incomplete frame');
      break;
    }
    final payload = data.sublist(offset + 5, offset + 5 + len);
    stdout.writeln('  fields=${S3Transcript.fieldNums(payload)} parse=${S3Transcript.parse(payload)}');
    stdout.writeln('  hex=${payload.map((b) => b.toRadixString(16).padLeft(2, '0')).join()}');
    final aawe = S3Pb.first(payload, 1253625);
    if (aawe != null) {
      stdout.writeln('  aawe fields=${S3Transcript.fieldNums(aawe)} hex=${aawe.map((b) => b.toRadixString(16).padLeft(2, '0')).join()}');
      final rec = S3Pb.first(aawe, 1) ?? S3Pb.first(aawe, 2);
      if (rec != null) {
        stdout.writeln('  inner fields=${S3Transcript.fieldNums(rec)}');
      }
    }
    offset += 5 + len;
  }
  if (offset < data.length) buf.add(data.sublist(offset));
}
