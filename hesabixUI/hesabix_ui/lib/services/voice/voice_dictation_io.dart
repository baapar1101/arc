import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/widgets.dart';
import 'package:flutter_sound/flutter_sound.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:permission_handler/permission_handler.dart';

AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class VoiceDictationController {
  final FlutterSoundRecorder _recorder = FlutterSoundRecorder();
  StreamController<Uint8List>? _controller;
  final BytesBuilder _buffer = BytesBuilder(copy: false);
  bool _open = false;

  Future<void> start({required void Function(List<int> pcmChunk) onPcm}) async {
    final mic = await Permission.microphone.request();
    if (!mic.isGranted) {
      throw Exception(_svcL10n().voiceMicDenied);
    }
    if (!_open) {
      await _recorder.openRecorder();
      _open = true;
    }
    _buffer.clear();
    _controller = StreamController<Uint8List>();
    _controller!.stream.listen((chunk) {
      if (chunk.isEmpty) return;
      _buffer.add(chunk);
      onPcm(chunk);
    });
    await _recorder.startRecorder(
      toStream: _controller!.sink,
      codec: Codec.pcm16,
      numChannels: 1,
      sampleRate: 16000,
      bufferSize: 8192,
    );
  }

  Future<List<int>> stop() async {
    try {
      await _recorder.stopRecorder();
    } catch (_) {}
    try {
      await _controller?.close();
    } catch (_) {}
    _controller = null;
    return _buffer.takeBytes();
  }

  Future<void> dispose() async {
    await stop();
    if (_open) {
      try {
        await _recorder.closeRecorder();
      } catch (_) {}
      _open = false;
    }
  }
}
