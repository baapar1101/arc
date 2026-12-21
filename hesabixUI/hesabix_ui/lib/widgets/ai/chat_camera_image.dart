import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:hesabix_ui/widgets/ai/chat_camera_support.dart';

Future<Uint8List?> prepareChatCameraJpeg(List<int> bytes) async {
  if (bytes.isEmpty) return null;
  final raw = Uint8List.fromList(bytes);
  ui.Image? decoded;
  try {
    final codec = await ui.instantiateImageCodec(raw);
    try {
      final frame = await codec.getNextFrame();
      decoded = frame.image;
    } finally {
      codec.dispose();
    }

    final width = decoded.width;
    final height = decoded.height;
    final edge = width > height ? width : height;
    final isJpeg = raw.length >= 2 && raw[0] == 0xFF && raw[1] == 0xD8;
    if (isJpeg && raw.length <= chatCameraMaxBytes && edge <= chatCameraMaxEdge) {
      return raw;
    }

    var targetWidth = width;
    var targetHeight = height;
    if (edge > chatCameraMaxEdge) {
      if (width >= height) {
        targetWidth = chatCameraMaxEdge;
        targetHeight = (height * chatCameraMaxEdge / width).round();
      } else {
        targetHeight = chatCameraMaxEdge;
        targetWidth = (width * chatCameraMaxEdge / height).round();
      }
    }

    for (var attempt = 0; attempt < 5; attempt++) {
      final resizedCodec = await ui.instantiateImageCodec(
        raw,
        targetWidth: targetWidth,
        targetHeight: targetHeight,
      );
      ui.Image? resized;
      try {
        final frame = await resizedCodec.getNextFrame();
        resized = frame.image;
        final encoded = await resized.toByteData(format: ui.ImageByteFormat.png);
        if (encoded == null) return null;
        final out = encoded.buffer.asUint8List();
        if (out.length <= chatCameraMaxBytes) return out;
      } finally {
        resized?.dispose();
        resizedCodec.dispose();
      }
      targetWidth = (targetWidth * 0.8).round().clamp(1, targetWidth);
      targetHeight = (targetHeight * 0.8).round().clamp(1, targetHeight);
    }
    return null;
  } catch (_) {
    if (raw.length <= chatCameraMaxBytes) return raw;
    return null;
  } finally {
    decoded?.dispose();
  }
}

String chatCameraFilename(List<int> bytes, [DateTime? now]) {
  final stamp = (now ?? DateTime.now()).millisecondsSinceEpoch;
  final jpeg = bytes.length >= 2 && bytes[0] == 0xFF && bytes[1] == 0xD8;
  return 'chat-photo-$stamp.${jpeg ? 'jpg' : 'png'}';
}
