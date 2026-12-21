import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:ion/voice/dictation_locale.dart';
import 'package:ion/voice/s3/desktop_google_live_dictation.dart';
import 'package:ion/voice/voice_host.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:permission_handler/permission_handler.dart';

sealed class DictationEvent {
  const DictationEvent();
}

class DictationPartial extends DictationEvent {
  const DictationPartial(this.text);
  final String text;
}

class DictationFinal extends DictationEvent {
  const DictationFinal(this.text);
  final String text;
}

class DictationFailure extends DictationEvent {
  const DictationFailure(this.code, this.message);
  final String code;
  final String message;
}

class DictationEnded extends DictationEvent {
  const DictationEnded();
}

/// Live microphone loudness, 0..1, for the dictation equalizer.
class DictationLevel extends DictationEvent {
  const DictationLevel(this.level);
  final double level;
}

class DictationException implements Exception {
  const DictationException(this.code, this.message);
  final String code;
  final String message;
}

/// Live dictation session: start listening, receive partial/final text, stop.
abstract class LiveDictation {
  Future<void> start({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required void Function(DictationEvent event) onEvent,
  });

  Future<void> stop();

  Future<void> cancel();
}

/// Turns captured PCM (16 kHz mono) into text for the non-streaming fallback.
abstract class DictationStt {
  Future<String> transcribe({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required List<int> pcm,
  });
}

class HesabixDictationStt implements DictationStt {
  HesabixDictationStt(this.api);

  final WorkspaceApi api;

  @override
  Future<String> transcribe({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required List<int> pcm,
  }) {
    return api.transcribe(
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      pcm: pcm,
    );
  }
}

class DictationSttException implements Exception {
  const DictationSttException(this.message);
  final String message;
}

class AndroidGoogleLiveDictation implements LiveDictation {
  static const MethodChannel _methods = MethodChannel(
    'ir.hesabix.ion/google_dictation',
  );
  static const EventChannel _events = EventChannel(
    'ir.hesabix.ion/google_dictation/events',
  );

  StreamSubscription<dynamic>? _sub;
  void Function(DictationEvent event)? _onEvent;
  int _epoch = 0;

  @override
  Future<void> start({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required void Function(DictationEvent event) onEvent,
  }) async {
    await cancel();
    final epoch = _epoch;
    await _ensureMicrophone();
    if (epoch != _epoch) return;
    _onEvent = onEvent;
    _sub = _events.receiveBroadcastStream().listen(
      _dispatch,
      onError: (Object error) {
        final code = error is PlatformException ? error.code : 'STT';
        final message = error is PlatformException
            ? (error.message ?? error.code)
            : error.toString();
        _onEvent?.call(DictationFailure(code, message));
        _onEvent?.call(const DictationEnded());
      },
    );
    try {
      await _methods.invokeMethod<void>('start', {
        'language': dictationBcp47(languageCode),
      });
    } on PlatformException catch (error) {
      if (epoch == _epoch) await _detach();
      throw DictationException(error.code, error.message ?? error.code);
    }
    if (epoch != _epoch) {
      await _stopNative();
    }
  }

  @override
  Future<void> stop() async {
    try {
      await _methods.invokeMethod<void>('stop');
    } on PlatformException catch (error) {
      _onEvent?.call(DictationFailure(error.code, error.message ?? error.code));
      _onEvent?.call(const DictationEnded());
    } finally {
      await _detach();
    }
  }

  @override
  Future<void> cancel() async {
    _epoch++;
    await _stopNative();
  }

  Future<void> _stopNative() async {
    try {
      await _methods.invokeMethod<void>('cancel');
    } on MissingPluginException {
      // Tests and non-Android engines have no native handler.
    } on PlatformException {
      // Session already gone.
    }
    await _detach();
  }

  void _dispatch(dynamic raw) {
    if (raw is! Map) return;
    final event = Map<Object?, Object?>.from(raw);
    final type = event['type']?.toString();
    final text = event['text']?.toString() ?? '';
    final code = event['code']?.toString() ?? 'STT';
    final onEvent = _onEvent;
    if (onEvent == null) return;
    switch (type) {
      case 'partial':
        onEvent(DictationPartial(text));
      case 'final':
        onEvent(DictationFinal(text));
      case 'level':
        onEvent(DictationLevel(double.tryParse(text) ?? 0));
      case 'error':
        onEvent(DictationFailure(code, text.isNotEmpty ? text : code));
      case 'ended':
        onEvent(const DictationEnded());
    }
  }

  Future<void> _ensureMicrophone() async {
    PermissionStatus status;
    try {
      status = await Permission.microphone.status;
      if (!status.isGranted) {
        status = await Permission.microphone.request();
      }
    } catch (_) {
      throw const DictationException('MIC_DENIED', 'MIC_DENIED');
    }
    if (status.isGranted || status.isLimited) return;
    throw const DictationException('MIC_DENIED', 'MIC_DENIED');
  }

  Future<void> _detach() async {
    final sub = _sub;
    _sub = null;
    _onEvent = null;
    await sub?.cancel();
  }
}

/// Record locally, transcribe as one shot. Used off Android, and if Google
/// dictation cannot start (old API / no Opus encoder).
class CaptureLiveDictation implements LiveDictation {
  CaptureLiveDictation(this.voiceHost, this.stt);

  final VoiceHost voiceHost;
  final DictationStt stt;
  void Function(DictationEvent event)? _onEvent;
  bool _open = false;

  @override
  Future<void> start({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required void Function(DictationEvent event) onEvent,
  }) async {
    await cancel();
    _onEvent = onEvent;
    _languageCode = languageCode;
    _businessId = businessId;
    _apiKey = apiKey;
    await voiceHost.startCapture();
    _open = true;
  }

  late String _languageCode;
  late int _businessId;
  late String _apiKey;

  @override
  Future<void> stop() async {
    if (!_open) {
      _onEvent?.call(const DictationEnded());
      _onEvent = null;
      return;
    }
    _open = false;
    final onEvent = _onEvent;
    try {
      final pcm = await voiceHost.stopCapture();
      if (pcm.isEmpty) {
        onEvent?.call(const DictationFailure('EMPTY', 'صدایی شنیده نشد.'));
        return;
      }
      final text = await stt.transcribe(
        languageCode: _languageCode,
        businessId: _businessId,
        apiKey: _apiKey,
        pcm: pcm,
      );
      final spoken = text.trim();
      if (spoken.isEmpty) {
        onEvent?.call(const DictationFailure('EMPTY', 'صدایی شنیده نشد.'));
        return;
      }
      onEvent?.call(DictationFinal(spoken));
    } on VoiceFailure catch (error) {
      onEvent?.call(DictationFailure(error.message, error.message));
    } on WorkspaceException catch (error) {
      onEvent?.call(
        DictationFailure(
          error.code,
          error.message.trim().isNotEmpty ? error.message : error.code,
        ),
      );
    } catch (_) {
      onEvent?.call(
        const DictationFailure('STT', 'تبدیل صدا به متن انجام نشد.'),
      );
    } finally {
      onEvent?.call(const DictationEnded());
      _onEvent = null;
    }
  }

  @override
  Future<void> cancel() async {
    _open = false;
    _onEvent = null;
    try {
      await voiceHost.stopCapture();
    } catch (_) {}
  }
}

/// Google S3 streaming dictation on Android, Linux and Windows. Hesabix
/// capture is the fallback when Google cannot start (no Opus, old API).
class PlatformLiveDictation implements LiveDictation {
  PlatformLiveDictation({
    required DictationStt stt,
    required VoiceHost voiceHost,
    LiveDictation? android,
    bool? useAndroid,
    LiveDictation? google,
    bool? useGoogle,
  }) : _capture = CaptureLiveDictation(voiceHost, stt),
       _google =
           google ??
           android ??
           (Platform.isAndroid
               ? AndroidGoogleLiveDictation()
               : DesktopGoogleLiveDictation(voiceHost)),
       _useGoogle =
           useGoogle ??
           useAndroid ??
           (Platform.isAndroid || Platform.isLinux || Platform.isWindows);

  final CaptureLiveDictation _capture;
  final LiveDictation _google;
  final bool _useGoogle;
  LiveDictation? _active;

  @override
  Future<void> start({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required void Function(DictationEvent event) onEvent,
  }) async {
    await cancel();
    if (_useGoogle) {
      _active = _google;
      try {
        await _google.start(
          languageCode: languageCode,
          businessId: businessId,
          apiKey: apiKey,
          onEvent: onEvent,
        );
        if (!identical(_active, _google)) {
          await _google.cancel();
          return;
        }
        return;
      } on DictationException catch (error) {
        if (!identical(_active, _google)) return;
        if (error.code == 'MIC' || error.code == 'MIC_DENIED') rethrow;
      }
    }
    if (_active == null && _useGoogle) return;
    _active = _capture;
    await _capture.start(
      languageCode: languageCode,
      businessId: businessId,
      apiKey: apiKey,
      onEvent: onEvent,
    );
    if (!identical(_active, _capture)) {
      await _capture.cancel();
    }
  }

  @override
  Future<void> stop() async {
    final active = _active;
    _active = null;
    await (active ?? _capture).stop();
  }

  @override
  Future<void> cancel() async {
    _active = null;
    await _google.cancel();
    await _capture.cancel();
  }
}
