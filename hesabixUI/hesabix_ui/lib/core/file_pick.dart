import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';

export 'package:file_picker/file_picker.dart';

/// Result of a single-file pick.
///
/// [bytes] is null when the platform returned a file that could not be read.
class PickedLocalFile {
  const PickedLocalFile({
    required this.file,
    required this.bytes,
  });

  final PlatformFile file;
  final Uint8List? bytes;

  String get name => file.name;
  String? get path => file.path;
  String? get extension => file.extension;
}

/// Opens the platform picker for one file.
///
/// Returns null when the user cancels. A selected file whose contents cannot
/// be read is returned with [PickedLocalFile.bytes] set to null.
Future<PickedLocalFile?> pickSingleLocalFile({
  FileType type = FileType.any,
  List<String>? allowedExtensions,
}) async {
  final file = await FilePicker.pickFile(
    type: type,
    allowedExtensions: allowedExtensions,
  );
  if (file == null) return null;
  try {
    return PickedLocalFile(file: file, bytes: await file.readAsBytes());
  } catch (_) {
    return PickedLocalFile(file: file, bytes: null);
  }
}

/// Opens the platform picker for one or more files.
///
/// Returns an empty list when the user cancels.
Future<List<PickedLocalFile>> pickMultipleLocalFiles({
  FileType type = FileType.any,
  List<String>? allowedExtensions,
}) async {
  final files = await FilePicker.pickFiles(
    type: type,
    allowedExtensions: allowedExtensions,
  );
  final picked = <PickedLocalFile>[];
  for (final file in files) {
    try {
      picked.add(PickedLocalFile(file: file, bytes: await file.readAsBytes()));
    } catch (_) {
      picked.add(PickedLocalFile(file: file, bytes: null));
    }
  }
  return picked;
}
