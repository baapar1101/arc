import 'dart:io';
import 'dart:typed_data';

import 'package:ion/voice/s3/ogg_opus_encoder.dart';

Future<void> main(List<String> args) async {
  final pcm = await File(args[0]).readAsBytes();
  final encoder = OggOpusEncoder();
  final out = BytesBuilder(copy: false);
  out.add(encoder.encode(Uint8List(0)));
  const frame = 2048;
  var offset = 0;
  var pages = 0;
  while (offset < pcm.length) {
    final end = offset + frame > pcm.length ? pcm.length : offset + frame;
    final page = encoder.encode(pcm.sublist(offset, end));
    if (page.isNotEmpty) {
      pages++;
      out.add(page);
    }
    offset = end;
  }
  out.add(encoder.flush());
  final bytes = out.takeBytes();
  await File('/tmp/hello.ogg').writeAsBytes(bytes);
  stdout.writeln('ogg ${bytes.length} bytes pages~$pages magic=${String.fromCharCodes(bytes.take(4))}');
}
