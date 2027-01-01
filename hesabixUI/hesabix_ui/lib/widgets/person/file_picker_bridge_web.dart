import 'package:hesabix_ui/core/file_pick.dart';

class PickedFileData {
  final String name;
  final List<int> bytes;
  PickedFileData(this.name, this.bytes);
}

class FilePickerBridge {
  static Future<PickedFileData?> pickExcel() {
    return _pickFile(extensions: const ['xlsx']);
  }

  static Future<PickedFileData?> pickXml() {
    return _pickFile(extensions: const ['xml', 'zip']);
  }

  static Future<PickedFileData?> _pickFile({required List<String> extensions}) async {
    final picked = await pickSingleLocalFile(
      type: FileType.custom,
      allowedExtensions: extensions,
    );
    final bytes = picked?.bytes;
    if (picked == null || bytes == null || bytes.isEmpty) return null;
    return PickedFileData(picked.name, bytes);
  }
}
