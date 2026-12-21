import 'dart:ffi';
import 'dart:io';
import 'dart:typed_data';

import 'package:ffi/ffi.dart';

const _opusOk = 0;
const _opusApplicationVoip = 2048;
const _opusSetBitrateRequest = 4002;
const _frameSamples = 320; // 20 ms at 16 kHz
const _maxPacket = 4000;

/// libopus encoder: PCM16 mono 16 kHz → 20 ms packets, 24 kbps like Gboard.
class OpusFfiEncoder {
  OpusFfiEncoder._(this._lib, this._enc, this._pcm, this._packet);

  final _OpusLib _lib;
  final Pointer<Void> _enc;
  final Pointer<Int16> _pcm;
  final Pointer<Uint8> _packet;
  var _closed = false;

  static OpusFfiEncoder open() {
    final lib = _OpusLib.load();
    final err = calloc<Int32>();
    try {
      final enc = lib.create(16000, 1, _opusApplicationVoip, err);
      if (enc == nullptr || err.value != _opusOk) {
        throw StateError('opus_encoder_create failed (${err.value})');
      }
      lib.ctl(enc, _opusSetBitrateRequest, 24000);
      return OpusFfiEncoder._(
        lib,
        enc,
        calloc<Int16>(_frameSamples),
        calloc<Uint8>(_maxPacket),
      );
    } finally {
      calloc.free(err);
    }
  }

  /// Encodes one 20 ms frame (320 little-endian PCM16 samples).
  Uint8List encodeFrame(Uint8List pcm640) {
    if (_closed) return Uint8List(0);
    if (pcm640.length < _frameSamples * 2) {
      throw ArgumentError('need 640 bytes of PCM16');
    }
    final samples = _pcm.asTypedList(_frameSamples);
    final view = ByteData.sublistView(pcm640);
    for (var i = 0; i < _frameSamples; i++) {
      samples[i] = view.getInt16(i * 2, Endian.little);
    }
    final n = _lib.encode(_enc, _pcm, _frameSamples, _packet, _maxPacket);
    if (n < 0) {
      throw StateError('opus_encode failed ($n)');
    }
    return Uint8List.fromList(_packet.asTypedList(n));
  }

  void close() {
    if (_closed) return;
    _closed = true;
    _lib.destroy(_enc);
    calloc.free(_pcm);
    calloc.free(_packet);
  }
}

class _OpusLib {
  _OpusLib(DynamicLibrary lib)
      : create = lib.lookupFunction<
            Pointer<Void> Function(Int32, Int32, Int32, Pointer<Int32>),
            Pointer<Void> Function(
                int, int, int, Pointer<Int32>)>('opus_encoder_create'),
        encode = lib.lookupFunction<
            Int32 Function(
                Pointer<Void>, Pointer<Int16>, Int32, Pointer<Uint8>, Int32),
            int Function(Pointer<Void>, Pointer<Int16>, int, Pointer<Uint8>,
                int)>('opus_encode'),
        destroy = lib.lookupFunction<Void Function(Pointer<Void>),
            void Function(Pointer<Void>)>('opus_encoder_destroy'),
        ctl = lib.lookupFunction<Int32 Function(Pointer<Void>, Int32, Int32),
            int Function(Pointer<Void>, int, int)>('opus_encoder_ctl');

  final Pointer<Void> Function(int, int, int, Pointer<Int32>) create;
  final int Function(
      Pointer<Void>, Pointer<Int16>, int, Pointer<Uint8>, int) encode;
  final void Function(Pointer<Void>) destroy;
  final int Function(Pointer<Void>, int, int) ctl;

  static _OpusLib load() {
    final names = <String>[
      if (Platform.isWindows) ...['opus.dll', 'libopus-0.dll', 'libopus.dll'],
      if (Platform.isLinux) ...['libopus.so.0', 'libopus.so'],
      if (Platform.isMacOS) ...['libopus.dylib', 'libopus.0.dylib'],
    ];
    Object? last;
    for (final name in names) {
      try {
        return _OpusLib(DynamicLibrary.open(name));
      } catch (e) {
        last = e;
      }
    }
    throw StateError('libopus not found: $last');
  }
}
