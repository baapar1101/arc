import 'dart:math';
import 'dart:typed_data';

import 'package:ion/voice/s3/google_speech_identity.dart';
import 'package:ion/voice/s3/opus_ffi.dart';

/// PCM16 mono 16 kHz in, one Ogg Opus stream out. Matches Gboard: 24 kbps,
/// OpusHead preskip 312, one page per [encode] call.
class OggOpusEncoder {
  OggOpusEncoder({OpusFfiEncoder? opus}) : _opus = opus ?? OpusFfiEncoder.open() {
    final head = _headerPacket();
    _pages.add(_oggPage(head, _lacingFor(head.length), 0x02, 0));
    final tags = _tagsPacket();
    _pages.add(_oggPage(tags, _lacingFor(tags.length), 0x00, 0));
  }

  final OpusFfiEncoder _opus;
  final _pages = BytesBuilder(copy: false);
  final _pending = <Uint8List>[];
  var _pendingLacing = 0;
  var _pageSeq = 0;
  var _granule = 0;
  final _serial = Random().nextInt(0x7fffffff);
  final _pcm = BytesBuilder(copy: false);
  var _closed = false;

  static const samplesPerPacket = 960; // 20 ms at the Opus 48 kHz clock
  static const frameBytes = 640; // 320 PCM16 samples

  Uint8List encode(List<int> pcm) {
    if (_closed) return Uint8List(0);
    if (pcm.isNotEmpty) _pcm.add(pcm);
    _drainFrames(flushPad: false);
    return _takePages(force: false);
  }

  Uint8List flush() {
    if (_closed) return Uint8List(0);
    _closed = true;
    _drainFrames(flushPad: true);
    final out = _takePages(force: true);
    _opus.close();
    return out;
  }

  void _drainFrames({required bool flushPad}) {
    var buf = _pcm.takeBytes();
    var offset = 0;
    while (offset + frameBytes <= buf.length) {
      final packet = _opus.encodeFrame(
        Uint8List.fromList(buf.sublist(offset, offset + frameBytes)),
      );
      if (packet.isNotEmpty) _addPacket(packet);
      offset += frameBytes;
    }
    if (flushPad && offset < buf.length) {
      final padded = Uint8List(frameBytes);
      padded.setAll(0, buf.sublist(offset));
      final packet = _opus.encodeFrame(padded);
      if (packet.isNotEmpty) _addPacket(packet);
      offset = buf.length;
    }
    if (offset < buf.length) {
      _pcm.add(buf.sublist(offset));
    }
  }

  void _addPacket(Uint8List packet) {
    final lacing = _lacingCount(packet.length);
    if (_pending.isNotEmpty && _pendingLacing + lacing > 255) {
      _emitPage(0x00);
    }
    _pending.add(packet);
    _pendingLacing += lacing;
    _granule += samplesPerPacket;
  }

  Uint8List _takePages({required bool force}) {
    if (_pending.isNotEmpty) _emitPage(force ? 0x04 : 0x00);
    return _pages.takeBytes();
  }

  void _emitPage(int flags) {
    final body = BytesBuilder(copy: false);
    final lac = BytesBuilder(copy: false);
    for (final p in _pending) {
      body.add(p);
      lac.add(_lacingFor(p.length));
    }
    _pages.add(_oggPage(body.takeBytes(), lac.takeBytes(), flags, _granule));
    _pending.clear();
    _pendingLacing = 0;
  }

  int _lacingCount(int size) => size ~/ 255 + 1;

  Uint8List _lacingFor(int size) {
    final out = <int>[];
    var n = size;
    while (n >= 255) {
      out.add(255);
      n -= 255;
    }
    out.add(n);
    return Uint8List.fromList(out);
  }

  Uint8List _headerPacket() {
    final b = BytesBuilder(copy: false);
    b.add('OpusHead'.codeUnits);
    b.addByte(1);
    b.addByte(1);
    b.addByte(312 & 0xFF);
    b.addByte(312 >> 8);
    _writeIntLE(b, 16000);
    _writeShortLE(b, 0);
    b.addByte(0);
    return b.takeBytes();
  }

  Uint8List _tagsPacket() {
    final vendor = GoogleSpeechIdentity.oggVendor.codeUnits;
    final b = BytesBuilder(copy: false);
    b.add('OpusTags'.codeUnits);
    _writeIntLE(b, vendor.length);
    b.add(vendor);
    _writeIntLE(b, 0);
    return b.takeBytes();
  }

  Uint8List _oggPage(List<int> body, List<int> lacing, int flags, int gpos) {
    final out = BytesBuilder(copy: false);
    out.add('OggS'.codeUnits);
    out.addByte(0);
    out.addByte(flags);
    _writeLongLE(out, gpos);
    _writeIntLE(out, _serial);
    _writeIntLE(out, _pageSeq++);
    _writeIntLE(out, 0);
    out.addByte(lacing.length);
    out.add(lacing);
    out.add(body);
    final page = Uint8List.fromList(out.takeBytes());
    final crc = crc32Mpeg(page);
    page[22] = crc & 0xFF;
    page[23] = (crc >> 8) & 0xFF;
    page[24] = (crc >> 16) & 0xFF;
    page[25] = (crc >> 24) & 0xFF;
    return page;
  }

  void _writeIntLE(BytesBuilder b, int v) {
    b.addByte(v & 0xFF);
    b.addByte((v >> 8) & 0xFF);
    b.addByte((v >> 16) & 0xFF);
    b.addByte((v >> 24) & 0xFF);
  }

  void _writeShortLE(BytesBuilder b, int v) {
    b.addByte(v & 0xFF);
    b.addByte((v >> 8) & 0xFF);
  }

  void _writeLongLE(BytesBuilder b, int v) {
    for (var i = 0; i < 8; i++) {
      b.addByte((v >> (8 * i)) & 0xFF);
    }
  }

  /// CRC-32/MPEG-2 as Ogg requires.
  static int crc32Mpeg(List<int> buf) {
    var crc = 0;
    for (final byte in buf) {
      crc ^= (byte & 0xFF) << 24;
      for (var i = 0; i < 8; i++) {
        if (crc & 0x80000000 != 0) {
          crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF;
        } else {
          crc = (crc << 1) & 0xFFFFFFFF;
        }
      }
    }
    return crc;
  }
}
