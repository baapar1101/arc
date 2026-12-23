import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_sound/flutter_sound.dart';
import 'package:ion/auth/arc_config.dart';
import 'package:permission_handler/permission_handler.dart';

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

  void sendLiveSettings({String? voiceId, double? speed, String? language});

  Future<void> startCapture();

  Future<List<int>> stopCapture();

  /// Live PCM16 mono 16 kHz chunks for streaming dictation.
  Future<void> startCaptureStream(void Function(List<int> chunk) onChunk);

  Future<void> stopCaptureStream();
}

class DeviceVoiceHost implements VoiceHost {
  static int _sampleRate = 16000;
  static const int _channels = 1;
  static const int _bufferSize = 8192;

  WebSocket? _socket;
  Process? _capture;
  Process? _playback;
  StreamSubscription<List<int>>? _captureSub;
  final BytesBuilder _captured = BytesBuilder(copy: false);
  bool _closing = false;

  final FlutterSoundRecorder _recorder = FlutterSoundRecorder();
  final FlutterSoundPlayer _player = FlutterSoundPlayer();
  StreamController<Uint8List>? _pcmIn;
  bool _soundRecorder = false;
  bool _soundPlayer = false;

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
    await _ensureMicrophone();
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
          if (type == 'started' || type == 'ready') {
            final input = event['input_audio'];
            if (input is Map && input['sample_rate'] is num) {
              _sampleRate = (input['sample_rate'] as num).toInt();
            }
          }
          if (type == 'playback_clear') {
            unawaited(_restartPlayback());
          }
          if (type == 'started' && !ready.isCompleted) {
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
          _playPcm(data);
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
      await ready.future.timeout(const Duration(seconds: 12));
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
      throw VoiceFailure('MIC_OPEN_FAILED');
    }
  }

  @override
  void sendLiveSettings({String? voiceId, double? speed, String? language}) {
    final socket = _socket;
    if (socket == null || _closing) return;
    socket.add(
      jsonEncode({
        'type': 'voice_settings',
        if (voiceId != null && voiceId.isNotEmpty) 'voice_id': voiceId,
        if (speed != null) 'speed': speed,
        if (language != null && language.isNotEmpty) 'language': language,
      }),
    );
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
    _sampleRate = 16000;
  }

  @override
  Future<void> startCapture() async {
    await stopLive();
    _closing = false;
    _captured.clear();
    await _ensureMicrophone();
    await _startRecorder(_captured.add);
  }

  @override
  Future<List<int>> stopCapture() async {
    await _stopRecorder();
    return _captured.takeBytes();
  }

  @override
  Future<void> startCaptureStream(void Function(List<int> chunk) onChunk) async {
    await stopLive();
    _closing = false;
    await _ensureMicrophone();
    await _startRecorder(onChunk);
  }

  @override
  Future<void> stopCaptureStream() => _stopRecorder();

  Future<void> _ensureMicrophone() async {
    PermissionStatus status;
    try {
      status = await Permission.microphone.status;
      if (!status.isGranted) {
        status = await Permission.microphone.request();
      }
    } catch (_) {
      if (Platform.isAndroid || Platform.isIOS) {
        throw VoiceFailure('MIC_DENIED');
      }
      return;
    }
    if (status.isGranted || status.isLimited) return;
    if (status.isPermanentlyDenied) {
      try {
        await openAppSettings();
      } catch (_) {}
    }
    throw VoiceFailure('MIC_DENIED');
  }

  void _playPcm(List<int> pcm) {
    if (pcm.isEmpty) return;
    try {
      if (_soundPlayer) {
        _player.uint8ListSink?.add(Uint8List.fromList(pcm));
        return;
      }
      _playback?.stdin.add(pcm);
    } catch (_) {}
  }

  Future<void> _openPlayer() async {
    try {
      await _player.openPlayer();
      await _player.startPlayerFromStream(
        codec: Codec.pcm16,
        interleaved: true,
        numChannels: _channels,
        sampleRate: _sampleRate,
        bufferSize: _bufferSize,
      );
      _soundPlayer = true;
      return;
    } catch (_) {
      await _closeSoundPlayer();
    }
    try {
      _playback = await Process.start('pw-cat', [
        '--playback',
        '--raw',
        '--format',
        's16',
        '--rate',
        '$_sampleRate',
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
    // Linux flutter_sound 9.30 is a stub (getPlatformVersion only). Capture
    // goes through pw-record/arecord so dictation can stream on desktop.
    if (!Platform.isLinux) {
      try {
        await _recorder.openRecorder();
        await _pcmIn?.close();
        _pcmIn = StreamController<Uint8List>();
        _pcmIn!.stream.listen((chunk) {
          if (chunk.isNotEmpty) onChunk(chunk);
        });
        await _recorder.startRecorder(
          toStream: _pcmIn!.sink,
          codec: Codec.pcm16,
          numChannels: _channels,
          sampleRate: _sampleRate,
          bufferSize: _bufferSize,
          enableEchoCancellation: true,
          enableNoiseSuppression: true,
        );
        _soundRecorder = true;
        return;
      } catch (_) {
        await _closeSoundRecorder();
        if (Platform.isAndroid || Platform.isIOS) {
          throw VoiceFailure('MIC_OPEN_FAILED');
        }
      }
    }
    await _startEchoCancel();
    final process = await _openCapture();
    _capture = process;
    unawaited(process.stderr.drain<void>());
    _captureSub = process.stdout.listen(onChunk, onError: (Object _) {});
  }

  Process? _echoCancel;

  Future<void> _startEchoCancel() async {
    if (!Platform.isLinux || _echoCancel != null) return;
    try {
      final process = await Process.start('pw-cli', [
        '-m',
        'load-module',
        'libpipewire-module-echo-cancel',
        '{ node.name = "ion-echo-cancel" aec.method = webrtc }',
      ]);
      _echoCancel = process;
      unawaited(process.stdout.drain<void>());
      unawaited(process.stderr.drain<void>());
      await Future<void>.delayed(const Duration(milliseconds: 250));
    } catch (_) {
      _echoCancel = null;
    }
  }

  Future<void> _stopEchoCancel() async {
    final process = _echoCancel;
    _echoCancel = null;
    if (process == null) return;
    process.kill(ProcessSignal.sigint);
    try {
      await process.exitCode.timeout(const Duration(milliseconds: 400));
    } catch (_) {
      process.kill();
    }
  }

  Future<Process> _openCapture() async {
    final attempts = <List<String>>[
      if (_echoCancel != null)
        [
          'pw-record',
          '--target',
          'echo-cancel-source',
          '--raw',
          '--format',
          's16',
          '--rate',
          '$_sampleRate',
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
        'pw-record',
        '--raw',
        '--format',
        's16',
        '--rate',
        '$_sampleRate',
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
        '$_sampleRate',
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
    throw VoiceFailure('MIC_OPEN_FAILED');
  }

  Future<void> _stopRecorder() async {
    await _closeSoundRecorder();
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
    await _stopEchoCancel();
  }

  Future<void> _restartPlayback() async {
    if (_closing) return;
    await _stopPlayer();
    if (_closing) return;
    await _openPlayer();
  }

  Future<void> _stopPlayer() async {
    await _closeSoundPlayer();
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

  Future<void> _closeSoundRecorder() async {
    final opened = _soundRecorder;
    _soundRecorder = false;
    if (!opened && _pcmIn == null) return;
    try {
      await _recorder.stopRecorder();
    } catch (_) {}
    try {
      await _recorder.closeRecorder();
    } catch (_) {}
    try {
      await _pcmIn?.close();
    } catch (_) {}
    _pcmIn = null;
  }

  Future<void> _closeSoundPlayer() async {
    _soundPlayer = false;
    try {
      await _player.stopPlayer();
    } catch (_) {}
    try {
      await _player.closePlayer();
    } catch (_) {}
  }
}
