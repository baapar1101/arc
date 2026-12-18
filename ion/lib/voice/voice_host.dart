import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:ion/auth/arc_config.dart';

class VoiceFailure implements Exception {
  VoiceFailure(this.message);

  final String message;
}

abstract class VoiceHost {
  Future<void> startLive({
    required String apiKey,
    required int sessionId,
    required String languageCode,
    required String executionMode,
    bool webSearchEnabled = true,
    required void Function(Map<String, dynamic> event) onEvent,
    required void Function(String message) onError,
  });

  Future<void> stopLive();

  Future<void> startCapture();

  Future<List<int>> stopCapture();
}

class DeviceVoiceHost implements VoiceHost {
  WebSocket? _socket;
  Process? _capture;
  Process? _playback;
  StreamSubscription<List<int>>? _captureSub;
  final BytesBuilder _captured = BytesBuilder(copy: false);
  bool _closing = false;

  @override
  Future<void> startLive({
    required String apiKey,
    required int sessionId,
    required String languageCode,
    required String executionMode,
    bool webSearchEnabled = true,
    required void Function(Map<String, dynamic> event) onEvent,
    required void Function(String message) onError,
  }) async {
    await stopLive();
    _closing = false;
    final ready = Completer<void>();
    final base = arcApiBaseUrl.startsWith('https://')
        ? arcApiBaseUrl.replaceFirst('https://', 'wss://')
        : arcApiBaseUrl.replaceFirst('http://', 'ws://');
    final WebSocket socket;
    try {
      socket = await WebSocket.connect(
        '$base/ws/ai/voice',
        headers: {'Accept-Language': languageCode},
      );
    } catch (_) {
      throw VoiceFailure('ارتباط صوتی برقرار نشد.');
    }
    _socket = socket;
    socket.add(jsonEncode({'type': 'auth', 'api_key': apiKey}));
    socket.listen(
      (dynamic data) {
        if (data is String) {
          Object? decoded;
          try {
            decoded = jsonDecode(data);
          } catch (_) {
            return;
          }
          if (decoded is! Map) return;
          final event = Map<String, dynamic>.from(decoded);
          final type = event['type']?.toString();
          if ((type == 'started' || type == 'ready') && !ready.isCompleted) {
            ready.complete();
          }
          if (type == 'error') {
            final message = event['message']?.toString().trim() ?? '';
            final code = event['error']?.toString().trim() ?? '';
            onError(message.isNotEmpty ? message : code);
          }
          onEvent(event);
          return;
        }
        if (data is List<int>) {
          try {
            _playback?.stdin.add(data);
          } catch (_) {}
        }
      },
      onError: (Object _) {
        if (!_closing) onError('ارتباط صوتی قطع شد.');
      },
      onDone: () {
        if (!_closing) onError('ارتباط صوتی قطع شد.');
      },
    );
    socket.add(
      jsonEncode({
        'type': 'start',
        'session_id': sessionId,
        'collect_data': false,
        'audio_transport': 'binary',
        'input_codec': 'pcm',
        'language': languageCode,
        'execution_mode': executionMode,
        'web_search_enabled': webSearchEnabled,
      }),
    );
    try {
      await ready.future.timeout(const Duration(seconds: 2));
    } catch (_) {}
    if (_closing || !identical(_socket, socket)) return;
    try {
      await _openPlayer();
      await _startRecorder((chunk) {
        if (_closing || _socket == null) return;
        try {
          _socket?.add(chunk);
        } catch (_) {}
      });
    } catch (error) {
      await stopLive();
      if (error is VoiceFailure) rethrow;
      throw VoiceFailure('میکروفون باز نشد.');
    }
  }

  @override
  Future<void> stopLive() async {
    _closing = true;
    final socket = _socket;
    _socket = null;
    if (socket != null) {
      try {
        socket.add(jsonEncode({'type': 'stop'}));
      } catch (_) {}
      try {
        await socket.close();
      } catch (_) {}
    }
    await _stopRecorder();
    await _stopPlayer();
  }

  @override
  Future<void> startCapture() async {
    await stopLive();
    _closing = false;
    _captured.clear();
    await _startRecorder(_captured.add);
  }

  @override
  Future<List<int>> stopCapture() async {
    await _stopRecorder();
    return _captured.takeBytes();
  }

  Future<void> _openPlayer() async {
    try {
      _playback = await Process.start('pw-cat', const [
        '--playback',
        '--raw',
        '--format',
        's16',
        '--rate',
        '16000',
        '--channels',
        '1',
        '--channel-map',
        'mono',
        '--latency',
        '40ms',
        '-',
      ]);
      unawaited(_playback!.stderr.drain<void>());
    } catch (_) {
      _playback = null;
    }
  }

  Future<void> _startRecorder(void Function(List<int> chunk) onChunk) async {
    final process = await _openCapture();
    _capture = process;
    unawaited(process.stderr.drain<void>());
    _captureSub = process.stdout.listen(onChunk, onError: (Object _) {});
  }

  Future<Process> _openCapture() async {
    const attempts = <List<String>>[
      [
        'pw-record',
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
      ],
      [
        'arecord',
        '-f',
        'S16_LE',
        '-r',
        '16000',
        '-c',
        '1',
        '-t',
        'raw',
        '-',
      ],
    ];
    for (final command in attempts) {
      try {
        final process = await Process.start(command.first, command.sublist(1));
        final exited = await Future.any<int?>([
          process.exitCode,
          Future<int?>.delayed(const Duration(milliseconds: 250), () => null),
        ]);
        if (exited == null) return process;
      } catch (_) {}
    }
    throw VoiceFailure('میکروفون باز نشد.');
  }

  Future<void> _stopRecorder() async {
    final sub = _captureSub;
    final process = _capture;
    _captureSub = null;
    _capture = null;
    if (process != null) {
      process.kill(ProcessSignal.sigint);
      try {
        await process.exitCode.timeout(const Duration(milliseconds: 400));
      } catch (_) {
        process.kill();
      }
    }
    await Future<void>.delayed(const Duration(milliseconds: 40));
    await sub?.cancel();
  }

  Future<void> _stopPlayer() async {
    final process = _playback;
    _playback = null;
    if (process == null) return;
    try {
      await process.stdin.close();
    } catch (_) {}
    process.kill(ProcessSignal.sigint);
    try {
      await process.exitCode.timeout(const Duration(milliseconds: 400));
    } catch (_) {
      process.kill();
    }
  }
}
