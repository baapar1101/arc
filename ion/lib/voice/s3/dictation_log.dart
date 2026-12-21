import 'dart:io';

void dictationLog(String message) {
  final line = '${DateTime.now().toIso8601String()} $message\n';
  try {
    File('/tmp/ion-dictation.log').writeAsStringSync(line, mode: FileMode.append);
  } catch (_) {}
}
