import 'dart:convert';
import 'dart:typed_data';

import 'package:ion/voice/s3/s3_pb.dart';

sealed class S3Update {
  const S3Update();
}

class S3TranscriptUpdate extends S3Update {
  const S3TranscriptUpdate(this.text, this.isFinal);
  final String text;
  final bool isFinal;
}

class S3FailureUpdate extends S3Update {
  const S3FailureUpdate(this.code, this.message);
  final int code;
  final String message;
}

/// Gboard news3 RecognitionEvent: field 3 final, field 7/4 partial.
class S3Transcript {
  static const extResults = 1253625;
  static const extVoiceAction = 74956224;
  static const intentDictation = 0;

  static S3Update? parse(List<int> payload) {
    final status = S3Pb.firstVarint(payload, 1);
    if (status != null && status != 0 && status != 1) {
      final code = S3Pb.firstVarint(payload, 2) ?? -1;
      final msgBytes = S3Pb.first(payload, 3);
      final msg = msgBytes == null ? '' : utf8.decode(msgBytes);
      return S3FailureUpdate(code, msg);
    }
    final aawe = S3Pb.first(payload, extResults);
    if (aawe == null) return null;
    final recognition = S3Pb.first(aawe, 1);
    if (recognition == null) return null;
    final fin = recognitionFinal(recognition);
    if (fin != null) return S3TranscriptUpdate(fin, true);
    final partial = recognitionPartial(recognition);
    if (partial != null) return S3TranscriptUpdate(partial, false);
    return null;
  }

  static List<int> fieldNums(List<int> payload) =>
      S3Pb.decode(payload)?.map((f) => f.num).toList() ?? const [];

  static String? recognitionFinal(List<int> recognition) {
    final abiw = S3Pb.first(recognition, 3);
    if (abiw == null) return null;
    return hypothesis(abiw);
  }

  static String? recognitionPartial(List<int> recognition) {
    final field7 = S3Pb.first(recognition, 7);
    if (field7 != null) {
      final text = hypothesis(field7);
      if (text != null) return text;
    }
    final parts = S3Pb.first(recognition, 4);
    if (parts != null) {
      final joined = S3Pb.fields(parts, 1)
          .map((p) => S3Pb.first(p, 1))
          .whereType<Uint8List>()
          .map(utf8.decode)
          .join();
      if (joined.isNotEmpty) return joined;
    }
    final field5 = S3Pb.first(recognition, 5);
    if (field5 == null) return null;
    return hypothesis(field5);
  }

  static String? hypothesis(List<int> abiw) {
    for (final abin in S3Pb.fields(abiw, 3)) {
      final bytes = S3Pb.first(abin, 1);
      if (bytes == null) continue;
      final text = utf8.decode(bytes);
      if (text.isNotEmpty) return spokenText(abin, text);
    }
    final abiv = S3Pb.first(abiw, 5);
    if (abiv == null) return null;
    final inner = S3Pb.first(abiv, 1);
    if (inner == null) return null;
    final bytes = S3Pb.first(inner, 1);
    if (bytes == null) return null;
    return spokenText(inner, utf8.decode(bytes));
  }

  static String spokenText(List<int> span, String fallback) {
    final voiceAction = S3Pb.first(span, extVoiceAction);
    if (voiceAction == null) return fallback;
    final intent = S3Pb.firstVarint(voiceAction, 4) ?? 0;
    final transcriptBytes = S3Pb.first(voiceAction, 1);
    final transcript =
        transcriptBytes == null ? null : utf8.decode(transcriptBytes);
    if (intent != intentDictation &&
        transcript != null &&
        transcript.isNotEmpty) {
      return transcript;
    }
    return fallback;
  }
}
