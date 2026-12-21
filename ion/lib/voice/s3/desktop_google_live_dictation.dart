import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:ion/voice/dictation_locale.dart';
import 'package:ion/voice/dictation_stt.dart';
import 'package:ion/voice/pcm_level.dart';
import 'package:ion/voice/s3/dictation_log.dart';
import 'package:ion/voice/s3/ogg_opus_encoder.dart';
import 'package:ion/voice/s3/s3_speech_stream.dart';
import 'package:ion/voice/voice_host.dart';
import 'package:permission_handler/permission_handler.dart';

/// Linux/Windows dictation: same Google S3Bidi stream as Android/Gboard.
class DesktopGoogleLiveDictation implements LiveDictation {
  DesktopGoogleLiveDictation(this.voiceHost);

  final VoiceHost voiceHost;
  OggOpusEncoder? _encoder;
  S3SpeechStream? _stream;
  void Function(DictationEvent event)? _onEvent;
  final _pcm = BytesBuilder(copy: false);
  final _levelPcm = BytesBuilder(copy: false);
  final _meter = PcmLevelMeter();
  Completer<S3Result>? _done;
  var _open = false;
  var _epoch = 0;
  var _levelFrames = 0;

  static const _levelBytes = 1024; // 32 ms, same cadence Gboard uses

  static const _encodeBytes = 2048; // 64 ms, one Ogg page as Gboard does

  @override
  Future<void> start({
    required String languageCode,
    required int businessId,
    required String apiKey,
    required void Function(DictationEvent event) onEvent,
  }) async {
    await cancel();
    final epoch = _epoch;
    dictationLog('start lang=$languageCode epoch=$epoch');
    await _ensureMicrophone();
    if (epoch != _epoch) return;
    _onEvent = onEvent;
    _pcmBytes = 0;
    _levelFrames = 0;
    _levelPcm.clear();
    _meter.reset();
    try {
      _encoder = OggOpusEncoder();
    } catch (e) {
      throw DictationException('CODEC', e.toString());
    }
    final done = Completer<S3Result>();
    _done = done;
    final stream = S3SpeechStream(
      request: S3Request(language: dictationBcp47(languageCode)),
      onText: (text, isFinal) {
        dictationLog('${isFinal ? 'final' : 'partial'} "$text"');
        if (epoch != _epoch) return;
        _onEvent?.call(isFinal ? DictationFinal(text) : DictationPartial(text));
      },
      onDone: (result) {
        dictationLog(
          result.isOk ? 's3 done "${result.text}"' : 's3 error ${result.error}',
        );
        if (!done.isCompleted) done.complete(result);
        if (epoch != _epoch || !_open) return;
        _open = false;
        unawaited(voiceHost.stopCaptureStream());
        if (!result.isOk) {
          _onEvent?.call(DictationFailure('STT', '${result.error}'));
        } else if ((result.text ?? '').trim().isNotEmpty) {
          _onEvent?.call(DictationFinal(result.text!.trim()));
        }
        _onEvent?.call(const DictationEnded());
      },
    );
    _stream = stream;
    try {
      await stream.start();
      final header = _encoder?.encode(Uint8List(0)) ?? Uint8List(0);
      if (header.isNotEmpty) stream.feed(header);
      dictationLog('s3 started header=${header.length}');
    } catch (e) {
      dictationLog('s3 start failed $e');
      await cancel();
      throw DictationException('NETWORK', e.toString());
    }
    if (epoch != _epoch) {
      await stream.cancel();
      return;
    }
    _open = true;
    try {
      await voiceHost.startCaptureStream(_onPcm);
      dictationLog('mic started');
    } catch (e) {
      dictationLog('mic failed $e');
      await cancel();
      throw DictationException('MIC', e.toString());
    }
  }

  var _pcmBytes = 0;

  void _emitLevels(List<int> chunk) {
    _levelPcm.add(chunk);
    if (_levelPcm.length < _levelBytes) return;
    final all = _levelPcm.takeBytes();
    var offset = 0;
    while (offset + _levelBytes <= all.length) {
      final frame = all.sublist(offset, offset + _levelBytes);
      final level = _meter.add(frame);
      _onEvent?.call(DictationLevel(level));
      _levelFrames++;
      if (_levelFrames == 1 || _levelFrames % 10 == 0) {
        dictationLog('level ${level.toStringAsFixed(2)}');
      }
      offset += _levelBytes;
    }
    if (offset < all.length) _levelPcm.add(all.sublist(offset));
  }

  void _onPcm(List<int> chunk) {
    if (!_open) return;
    _pcmBytes += chunk.length;
    if (_pcmBytes == chunk.length || _pcmBytes % 32000 < chunk.length) {
      dictationLog('pcm $_pcmBytes');
    }
    _emitLevels(chunk);
    _pcm.add(chunk);
    while (_pcm.length >= _encodeBytes) {
      final all = _pcm.takeBytes();
      final frame = all.sublist(0, _encodeBytes);
      if (all.length > _encodeBytes) _pcm.add(all.sublist(_encodeBytes));
      try {
        final encoded = _encoder?.encode(frame) ?? Uint8List(0);
        if (encoded.isNotEmpty) _stream?.feed(encoded);
      } catch (e) {
        dictationLog('encode failed $e');
        _onEvent?.call(DictationFailure('CODEC', e.toString()));
        unawaited(cancel());
        return;
      }
    }
  }

  @override
  Future<void> stop() async {
    if (!_open) {
      _onEvent?.call(const DictationEnded());
      _onEvent = null;
      return;
    }
    _open = false;
    dictationLog('stop pcm=$_pcmBytes');
    try {
      await voiceHost.stopCaptureStream();
    } catch (_) {}
    final leftover = _pcm.takeBytes();
    try {
      if (leftover.isNotEmpty) {
        final encoded = _encoder?.encode(leftover) ?? Uint8List(0);
        if (encoded.isNotEmpty) _stream?.feed(encoded);
      }
      final tail = _encoder?.flush() ?? Uint8List(0);
      if (tail.isNotEmpty) _stream?.feed(tail);
    } catch (e) {
      _onEvent?.call(DictationFailure('CODEC', e.toString()));
    }
    _encoder = null;
    _stream?.finish();
    final done = _done;
    if (done != null) {
      try {
        final result = await done.future.timeout(const Duration(seconds: 15));
        dictationLog(
          result.isOk
              ? 'stop result "${result.text}"'
              : 'stop error ${result.error}',
        );
        if (!result.isOk) {
          _onEvent?.call(DictationFailure('STT', '${result.error}'));
        } else if ((result.text ?? '').trim().isNotEmpty) {
          _onEvent?.call(DictationFinal(result.text!.trim()));
        }
      } on TimeoutException {
        await _stream?.cancel();
        _onEvent?.call(const DictationFailure('STT', 'dictation timed out'));
      }
    }
    _onEvent?.call(const DictationEnded());
    _onEvent = null;
    _stream = null;
    _done = null;
  }

  @override
  Future<void> cancel() async {
    _epoch++;
    _open = false;
    dictationLog('cancel epoch=$_epoch');
    _onEvent = null;
    _pcm.clear();
    _levelPcm.clear();
    _meter.reset();
    try {
      await voiceHost.stopCaptureStream();
    } catch (_) {}
    try {
      _encoder?.flush();
    } catch (_) {}
    _encoder = null;
    try {
      await _stream?.cancel();
    } catch (_) {}
    _stream = null;
    final done = _done;
    _done = null;
    if (done != null && !done.isCompleted) {
      done.complete(const S3Result.ok(''));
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
      if (Platform.isAndroid || Platform.isIOS) {
        throw const DictationException('MIC_DENIED', 'MIC_DENIED');
      }
      return;
    }
    if (status.isGranted || status.isLimited) return;
    throw const DictationException('MIC_DENIED', 'MIC_DENIED');
  }
}
