import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/bytes_export/bytes_export_service.dart';

List<Map<String, dynamic>> chatFilesFromResults(Object? functionResults) {
  if (functionResults is! Map) return const [];
  final raw = functionResults['_chat_files'];
  if (raw is! List) return const [];
  return [
    for (final item in raw)
      if (item is Map) Map<String, dynamic>.from(item),
  ];
}

typedef ChatFileDownload = Future<List<int>> Function(int attachmentId);

class AIChatFileChips extends StatelessWidget {
  const AIChatFileChips({
    super.key,
    required this.files,
    required this.onDownload,
  });

  final List<Map<String, dynamic>> files;
  final ChatFileDownload onDownload;

  @override
  Widget build(BuildContext context) {
    if (files.isEmpty) return const SizedBox.shrink();
    final l10n = appL10n();
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final file in files)
            OutlinedButton.icon(
              onPressed: () => _download(context, file),
              icon: const Icon(Icons.download_outlined, size: 18),
              label: Text(
                '${l10n.aiChatDownloadFile}: ${file['filename'] ?? ''}',
              ),
            ),
        ],
      ),
    );
  }

  Future<void> _download(BuildContext context, Map<String, dynamic> file) async {
    final id = file['id'];
    final filename = file['filename']?.toString() ?? 'file.txt';
    final attachmentId = id is int ? id : int.tryParse('$id');
    if (attachmentId == null) return;
    try {
      final bytes = await onDownload(attachmentId);
      if (!context.mounted) return;
      final result = await BytesExportService.export(
        bytes: bytes,
        filename: filename,
        mimeType: file['mime_type']?.toString(),
      );
      if (!context.mounted) return;
      BytesExportService.showFeedback(context, result);
    } catch (_) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(appL10n().aiChatDownloadFileFailed)),
      );
    }
  }
}
