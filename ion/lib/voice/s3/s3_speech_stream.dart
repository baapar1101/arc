import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http2/http2.dart';
import 'package:ion/voice/s3/dictation_log.dart';
import 'package:ion/voice/s3/google_speech_identity.dart';
import 'package:ion/voice/s3/s3_pb.dart';
import 'package:ion/voice/s3/s3_transcript.dart';

class S3Request {
  const S3Request({
    this.language = 'en-US',
    this.extraLanguages = const [],
    this.triggerApp,
    this.maskOffensiveWords = false,
    this.precedingText = '',
  });

  final String language;
  final List<String> extraLanguages;
  final String? triggerApp;
  final bool maskOffensiveWords;
  /// Text already in the field; Gboard sends this as extension 1203.
  final String precedingText;
}

class S3Exception implements Exception {
  S3Exception(this.grpcStatus, this.message);
  final int grpcStatus;
  final String message;

  @override
  String toString() => 'gRPC $grpcStatus: $message';
}

class S3Result {
  const S3Result.ok(this.text) : error = null;
  const S3Result.fail(this.error) : text = null;
  final String? text;
  final Object? error;
  bool get isOk => error == null;
}

/// Duplex gRPC S3Bidi client. Same protobuf and 224-byte Ogg chunks as Gboard.
class S3SpeechStream {
  S3SpeechStream({
    required this.request,
    required this.onDone,
    this.onText,
  });

  final S3Request request;
  final void Function(S3Result result) onDone;
  final void Function(String text, bool isFinal)? onText;

  ClientTransportConnection? _transport;
  ClientTransportStream? _stream;
  SecureSocket? _socket;
  final _queue = <Uint8List>[];
  Completer<void>? _wake;
  var _finished = false;
  var _ended = false;
  var _audioEnded = false;
  final _committed = StringBuffer();
  var _lastPartial = '';
  final _t0 = DateTime.now();
  Future<void>? _reader;
  Future<void>? _writer;

  int get _elapsedMs => DateTime.now().difference(_t0).inMilliseconds;

  void feed(List<int> chunk) {
    if (_finished || chunk.isEmpty) return;
    _queue.add(Uint8List.fromList(chunk));
    _wake?.complete();
    _wake = null;
  }

  void finish() {
    if (_audioEnded) return;
    _audioEnded = true;
    _wake?.complete();
    _wake = null;
  }

  Future<void> cancel() async {
    _finished = true;
    _audioEnded = true;
    _wake?.complete();
    _wake = null;
    try {
      _stream?.terminate();
    } catch (_) {}
    try {
      _transport?.finish();
    } catch (_) {}
    try {
      _socket?.destroy();
    } catch (_) {}
  }

  Future<void> start() async {
    final socket = await SecureSocket.connect(
      GoogleSpeechIdentity.host,
      443,
      supportedProtocols: const ['h2'],
    );
    _socket = socket;
    final transport = ClientTransportConnection.viaSocket(socket);
    _transport = transport;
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
    _stream = stream;
    _reader = _read(stream);
    _writer = _write(stream);
  }

  Future<void> get done async {
    await _writer;
    await _reader;
  }

  Future<void> _write(ClientTransportStream stream) async {
    try {
      stream.sendData(grpcFrame(s3Header(request, _elapsedMs)));
      final chunks = S3Chunker(GoogleSpeechIdentity.chunk);
      while (!_finished) {
        if (_queue.isEmpty) {
          if (_audioEnded) {
            for (final c in chunks.drain()) {
              stream.sendData(grpcFrame(s3Audio(c, _elapsedMs)));
            }
            _ended = true;
            if (!_finished) {
              stream.sendData(grpcFrame(s3End), endStream: true);
            }
            return;
          }
          final wake = Completer<void>();
          _wake = wake;
          await wake.future.timeout(
            const Duration(seconds: 120),
            onTimeout: () => throw TimeoutException('no audio within 120 s'),
          );
          continue;
        }
        final bytes = _queue.removeAt(0);
        for (final c in chunks.add(bytes)) {
          stream.sendData(grpcFrame(s3Audio(c, _elapsedMs)));
        }
      }
    } catch (e) {
      dictationLog('s3 write failed $e');
      if (!_finished) _complete(S3Result.fail(e));
    }
  }

  Future<void> _read(ClientTransportStream stream) async {
    final buf = BytesBuilder(copy: false);
    var grpcStatus = '0';
    String? grpcMessage;
    try {
      await for (final message in stream.incomingMessages) {
        if (message is HeadersStreamMessage) {
          for (final h in message.headers) {
            final name = utf8.decode(h.name);
            final value = utf8.decode(h.value);
            if (name == 'grpc-status') grpcStatus = value;
            if (name == 'grpc-message') grpcMessage = value;
            if (name == ':status' && value != '200') {
              throw S3Exception(grpcStatusOf(int.tryParse(value) ?? 0), value);
            }
          }
        } else if (message is DataStreamMessage) {
          buf.add(message.bytes);
          _drainFrames(buf);
        }
      }
      if (grpcStatus != '0') {
        throw S3Exception(int.tryParse(grpcStatus) ?? -1, grpcMessage ?? '');
      }
      _complete(S3Result.ok(joinedText()));
    } catch (e) {
      dictationLog('s3 read failed $e');
      _complete(S3Result.fail(e));
    } finally {
      try {
        _socket?.destroy();
      } catch (_) {}
    }
  }

  void _drainFrames(BytesBuilder buf) {
    final data = buf.takeBytes();
    var offset = 0;
    while (offset + 5 <= data.length) {
      if (data[offset] != 0) {
        throw S3Exception(-1, 'compressed frame');
      }
      final len = (data[offset + 1] << 24) |
          (data[offset + 2] << 16) |
          (data[offset + 3] << 8) |
          data[offset + 4];
      if (len > 4000000) throw S3Exception(-1, 'oversized frame $len');
      if (offset + 5 + len > data.length) break;
      _handle(data.sublist(offset + 5, offset + 5 + len));
      offset += 5 + len;
    }
    if (offset < data.length) buf.add(data.sublist(offset));
  }

  void _handle(List<int> payload) {
    final update = S3Transcript.parse(payload);
    if (update is S3FailureUpdate) {
      _complete(S3Result.fail(S3Exception(update.code, update.message)));
      return;
    }
    if (update is! S3TranscriptUpdate) return;
    if (update.isFinal) {
      final spoken = update.text.isNotEmpty
          ? update.text
          : (_lastPartial.isNotEmpty ? _lastPartial : null);
      if (spoken != null) {
        _mergeFinal(spoken);
        _lastPartial = '';
        onText?.call(spoken, true);
      }
      if (_ended) _complete(S3Result.ok(joinedText()));
    } else if (update.text.isNotEmpty) {
      _lastPartial = update.text;
      onText?.call(update.text, false);
    }
  }

  void _mergeFinal(String text) {
    final current = _committed.toString();
    if (current.isNotEmpty && text.startsWith(current)) {
      _committed
        ..clear()
        ..write(text);
      return;
    }
    if (current.isEmpty) {
      _committed.write(text);
      return;
    }
    if (!current.endsWith(' ') && !text.startsWith(' ')) {
      _committed.write(' ');
    }
    _committed.write(text);
  }

  String joinedText() {
    final done = _committed.toString();
    if (done.isNotEmpty) return done;
    return _lastPartial;
  }

  void _complete(S3Result result) {
    if (_finished) return;
    _finished = true;
    _audioEnded = true;
    _wake?.complete();
    _wake = null;
    onDone(result);
  }
}

Uint8List s3Header(S3Request r, int elapsedMs) {
  final primary = switch (r.language) {
    'zh-CN' => 'zh-Hans',
    'zh-TW' => 'zh-Hant',
    'zh-HK' => 'yue',
    _ => r.language,
  };
  Uint8List locale(String tag) =>
      S3Pb.join([S3Pb.str(1, tag), S3Pb.intField(2, 1)]);
  var aatf = S3Pb.msg(2, locale(primary));
  for (final tag in r.extraLanguages.where((t) => t != r.language).toSet()) {
    aatf = S3Pb.join([aatf, S3Pb.msg(4, locale(tag))]);
  }
  aatf = S3Pb.join([aatf, S3Pb.boolField(20, true)]);
  final aasw = S3Pb.join([
    S3Pb.f32(2, 16000),
    S3Pb.intField(3, 10),
    S3Pb.intField(4, 1),
    S3Pb.intField(9, elapsedMs),
  ]);
  var aatb = S3Pb.join([
    S3Pb.str(2, GoogleSpeechIdentity.client),
    S3Pb.str(8, 'Android'),
    S3Pb.str(9, Platform.operatingSystemVersion),
    S3Pb.str(10, GoogleSpeechIdentity.version),
    S3Pb.str(11, Platform.localHostname),
  ]);
  final trigger = r.triggerApp;
  if (trigger != null && trigger.isNotEmpty) {
    aatb = S3Pb.join([aatb, S3Pb.str(16, trigger)]);
  }
  aatb = S3Pb.join([
    aatb,
    S3Pb.msg(22, S3Pb.boolField(1, false)),
    S3Pb.intField(26, 1),
  ]);
  final aawg = S3Pb.join([
    S3Pb.msg(1, S3Pb.boolField(4, false)),
    S3Pb.boolField(5, true),
    S3Pb.intField(7, r.maskOffensiveWords ? 2 : 0),
    S3Pb.boolField(13, true),
    S3Pb.boolField(20, true),
    S3Pb.boolField(40, false),
    S3Pb.boolField(41, true),
    S3Pb.str(50, GoogleSpeechIdentity.routingKey),
    S3Pb.msg(91, S3Pb.boolField(2, true)),
  ]);
  final recognizer = r.extraLanguages.any((tag) => tag != r.language)
      ? GoogleSpeechIdentity.multiRecognizer
      : GoogleSpeechIdentity.recognizer;
  return S3Pb.join([
    S3Pb.str(1, recognizer),
    S3Pb.boolField(2, true),
    // Gboard S3HeaderProducer always attaches extension 1203 (input-box text).
    S3Pb.msg(1203, S3Pb.str(1, r.precedingText)),
    S3Pb.msg(293000, aatf),
    S3Pb.msg(293100, aasw),
    S3Pb.msg(294000, aatb),
    S3Pb.msg(294500, aawg),
    S3Pb.msg(29735924, S3Pb.intField(1, 500)),
  ]);
}

Uint8List s3Audio(List<int> chunk, int elapsedMs) => S3Pb.join([
      S3Pb.msg(293100, S3Pb.intField(9, elapsedMs)),
      S3Pb.msg(293101, S3Pb.bytesField(1, chunk)),
    ]);

final Uint8List s3End =
    S3Pb.join([S3Pb.boolField(2, true), S3Pb.boolField(3, true)]);

Uint8List grpcFrame(List<int> payload) {
  final out = Uint8List(5 + payload.length);
  out[0] = 0;
  out[1] = (payload.length >> 24) & 0xFF;
  out[2] = (payload.length >> 16) & 0xFF;
  out[3] = (payload.length >> 8) & 0xFF;
  out[4] = payload.length & 0xFF;
  out.setAll(5, payload);
  return out;
}

class S3Chunker {
  S3Chunker(this.size);
  final int size;
  final _buf = BytesBuilder(copy: false);

  List<Uint8List> add(List<int> bytes) {
    _buf.add(bytes);
    if (_buf.length < size) return const [];
    final all = _buf.takeBytes();
    final whole = all.length ~/ size * size;
    if (whole < all.length) _buf.add(all.sublist(whole));
    return [
      for (var i = 0; i < whole; i += size)
        Uint8List.fromList(all.sublist(i, i + size)),
    ];
  }

  List<Uint8List> drain() {
    final all = _buf.takeBytes();
    if (all.isEmpty) return const [];
    return [all];
  }
}

int grpcStatusOf(int http) {
  switch (http) {
    case 400:
      return 13;
    case 401:
      return 16;
    case 403:
      return 7;
    case 404:
      return 12;
    case 429:
      return 8;
    case 502:
    case 503:
    case 504:
      return 14;
    default:
      return 2;
  }
}
