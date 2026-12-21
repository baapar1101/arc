import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:ion/voice/pcm_level.dart';

Uint8List _tone(int amplitude, {int samples = 512, int hz = 440}) {
  final data = ByteData(samples * 2);
  for (var i = 0; i < samples; i++) {
    final sample = (amplitude * math.sin(2 * math.pi * hz * i / 16000)).round();
    data.setInt16(i * 2, sample, Endian.little);
  }
  return data.buffer.asUint8List();
}

void main() {
  test('silence stays near zero and a loud tone rises', () {
    expect(pcmRms(Uint8List(64)), 0);
    expect(pcmRms(_tone(12000)), greaterThan(0.2));
  });

  test('meter rises on speech after a hot noise floor', () {
    final meter = PcmLevelMeter();
    var quiet = 0.0;
    for (var i = 0; i < 12; i++) {
      quiet = meter.add(_tone(7000));
    }
    var loud = quiet;
    for (var i = 0; i < 8; i++) {
      loud = meter.add(_tone(18000));
    }
    expect(quiet, lessThan(0.55));
    expect(loud, greaterThan(quiet + 0.15));
  });
}
