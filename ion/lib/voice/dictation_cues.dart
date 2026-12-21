import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/services.dart';
import 'package:flutter_sound/flutter_sound.dart';

/// Short cues for dictation, the way Gboard beeps when the mic opens.
abstract class DictationCues {
  Future<void> playStart();

  Future<void> playError();
}

class SilentDictationCues implements DictationCues {
  @override
  Future<void> playStart() async {}

  @override
  Future<void> playError() async {}
}

/// Gboard's start click is `assets/voice/dictation_start.wav` (Ihd.wav).
/// The error tone is generated; Gboard did not ship a separate error file.
class AssetDictationCues implements DictationCues {
  static const startAsset = 'assets/voice/dictation_start.wav';
  static const errorAsset = 'assets/voice/dictation_error.wav';

  FlutterSoundPlayer? _player;

  @override
  Future<void> playStart() => _play(startAsset);

  @override
  Future<void> playError() => _play(errorAsset);

  Future<void> _play(String asset) async {
    if (Platform.environment.containsKey('FLUTTER_TEST')) return;
    try {
      final bytes = (await rootBundle.load(asset)).buffer.asUint8List();
      if (Platform.isLinux || Platform.isWindows) {
        await _playWithSystem(asset, bytes);
        return;
      }
      final player = _player ??= FlutterSoundPlayer();
      if (!player.isOpen()) await player.openPlayer();
      await player.startPlayer(
        fromDataBuffer: bytes,
        codec: Codec.pcm16WAV,
        sampleRate: 16000,
        numChannels: 1,
      );
    } catch (_) {
      // A missing player must not stop dictation.
    }
  }

  Future<void> _playWithSystem(String asset, Uint8List bytes) async {
    final name = asset.split('/').last;
    final file = File('${Directory.systemTemp.path}/ion-$name');
    await file.writeAsBytes(bytes, flush: true);
    final commands = Platform.isWindows
        ? <List<String>>[
            [
              'powershell',
              '-NoProfile',
              '-Command',
              'Add-Type -AssemblyName System.Media; (New-Object System.Media.SoundPlayer "${file.path}").PlaySync()',
            ],
          ]
        : <List<String>>[
            ['pw-play', file.path],
            ['aplay', '-q', file.path],
          ];
    for (final command in commands) {
      try {
        await Process.start(
          command.first,
          command.sublist(1),
          mode: ProcessStartMode.detached,
        );
        return;
      } catch (_) {}
    }
  }
}
