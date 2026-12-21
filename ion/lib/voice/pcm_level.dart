import 'dart:math' as math;
import 'dart:typed_data';

/// AC RMS of PCM16 mono, 0..1. Mean is removed so a hot mic with DC offset
/// still tracks speech instead of sitting at full scale.
double pcmRms(List<int> chunk) {
  if (chunk.length < 2) return 0;
  final bytes = chunk is Uint8List ? chunk : Uint8List.fromList(chunk);
  final samples = bytes.length ~/ 2;
  if (samples == 0) return 0;
  final data = ByteData.sublistView(bytes, 0, samples * 2);
  var sum = 0.0;
  var sumSq = 0.0;
  for (var i = 0; i < samples; i++) {
    final sample = data.getInt16(i * 2, Endian.little).toDouble();
    sum += sample;
    sumSq += sample * sample;
  }
  final mean = sum / samples;
  final variance = math.max(0.0, sumSq / samples - mean * mean);
  return math.sqrt(variance) / 32768.0;
}

/// Turns successive PCM frames into a 0..1 meter value.
///
/// Laptop mics often sit well above the old linear `rms * 8` ceiling, so the
/// bars never moved. This follower tracks the recent noise floor and peak and
/// maps speech relative to that range.
class PcmLevelMeter {
  double _noiseDb = -36;
  double _peakDb = -18;
  var _primed = false;
  double value = 0;

  void reset() {
    _noiseDb = -36;
    _peakDb = -18;
    _primed = false;
    value = 0;
  }

  double add(List<int> chunk) => addRms(pcmRms(chunk));

  double addRms(double rms) {
    final db = 20 * math.log(rms.clamp(1e-6, 1.0)) / math.ln10;
    if (!_primed) {
      _noiseDb = db;
      _peakDb = db + _minSpanDb;
      _primed = true;
      value = 0;
      return value;
    }
    if (db < _noiseDb) {
      _noiseDb = db;
    } else {
      _noiseDb += (db - _noiseDb) * 0.02;
    }
    if (db > _peakDb) {
      _peakDb = db;
    } else {
      _peakDb -= 0.45;
    }
    if (_peakDb < _noiseDb + _minSpanDb) {
      _peakDb = _noiseDb + _minSpanDb;
    }
    final span = math.max(_peakDb - _noiseDb, _minSpanDb);
    final raw = ((db - _noiseDb) / span).clamp(0.0, 1.0);
    final mix = raw > value ? 0.7 : 0.32;
    value += (raw - value) * mix;
    return value;
  }

  static const _minSpanDb = 8.0;
}
