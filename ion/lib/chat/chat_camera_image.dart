import 'dart:typed_data';

import 'package:image/image.dart' as img;
import 'package:ion/chat/chat_camera_support.dart';

Uint8List? prepareChatCameraJpeg(List<int> bytes) {
  if (bytes.isEmpty) return null;
  final decoded = img.decodeImage(Uint8List.fromList(bytes));
  if (decoded == null) {
    if (bytes.length <= chatCameraMaxBytes) {
      return Uint8List.fromList(bytes);
    }
    return null;
  }

  var image = img.bakeOrientation(decoded);
  final edge = image.width > image.height ? image.width : image.height;
  if (edge > chatCameraMaxEdge) {
    image = image.width >= image.height
        ? img.copyResize(
            image,
            width: chatCameraMaxEdge,
            interpolation: img.Interpolation.linear,
          )
        : img.copyResize(
            image,
            height: chatCameraMaxEdge,
            interpolation: img.Interpolation.linear,
          );
  }

  var quality = 86;
  var out = img.encodeJpg(image, quality: quality);
  while (out.length > chatCameraMaxBytes && quality > 48) {
    quality -= 10;
    out = img.encodeJpg(image, quality: quality);
  }

  var current = image;
  while (out.length > chatCameraMaxBytes &&
      (current.width > 800 || current.height > 800)) {
    current = img.copyResize(
      current,
      width: (current.width * 0.8).round(),
      interpolation: img.Interpolation.linear,
    );
    out = img.encodeJpg(current, quality: 72);
  }
  if (out.isEmpty || out.length > chatCameraMaxBytes) return null;
  return out;
}

String chatCameraFilename([DateTime? now]) {
  final stamp = (now ?? DateTime.now()).millisecondsSinceEpoch;
  return 'chat-photo-$stamp.jpg';
}
