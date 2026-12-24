import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:dio/dio.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/models/product_media_item.dart';
import 'package:hesabix_ui/services/business_storage_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/product/product_photo_capture_dialog.dart';

class ProductMediaEditor extends StatefulWidget {
  final int businessId;
  final List<ProductMediaItem> items;
  final ValueChanged<List<ProductMediaItem>> onChanged;

  const ProductMediaEditor({
    super.key,
    required this.businessId,
    required this.items,
    required this.onChanged,
  });

  @override
  State<ProductMediaEditor> createState() => _ProductMediaEditorState();
}

class _ProductMediaEditorState extends State<ProductMediaEditor> {
  static const int _maxImages = 12;
  final _storage = BusinessStorageService(ApiClient());
  bool _uploading = false;

  Future<Uint8List?> _loadThumb(String fileId) async {
    try {
      final res = await ApiClient().get<List<int>>(
        '/api/v1/business/${widget.businessId}/storage/files/$fileId/thumbnail',
        query: {'size': 'small'},
        responseType: ResponseType.bytes,
      );
      final data = res.data;
      if (data == null || data.isEmpty) return null;
      return Uint8List.fromList(data);
    } catch (_) {
      return null;
    }
  }

  Future<void> _addBytes(Uint8List bytes, String filename) async {
    if (widget.items.length >= _maxImages) {
      SnackBarHelper.showError(context, message: appL10n().catGalAtMostP0ImagesAreAllowed('$_maxImages'));
      return;
    }
    setState(() => _uploading = true);
    try {
      final uploaded = await _storage.uploadFile(
        businessId: widget.businessId,
        fileBytes: bytes,
        filename: filename,
        moduleContext: 'products',
      );
      final fileId = (uploaded['file_id'] ?? uploaded['id'] ?? '').toString();
      if (fileId.isEmpty) {
        throw StateError('missing file id');
      }
      final next = List<ProductMediaItem>.from(widget.items)
        ..add(ProductMediaItem(fileId: fileId, isPrimary: widget.items.isEmpty));
      widget.onChanged(next);
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
      }
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _pick() async {
    final result = await FilePicker.platform.pickFiles(type: FileType.image, withData: true);
    if (result == null || result.files.isEmpty) return;
    final file = result.files.first;
    final bytes = file.bytes;
    if (bytes == null || bytes.isEmpty) return;
    await _addBytes(bytes, file.name);
  }

  Future<void> _capture() async {
    final photo = await showDialog<CapturedProductPhoto>(
      context: context,
      builder: (_) => const ProductPhotoCaptureDialog(),
    );
    if (photo == null) return;
    await _addBytes(photo.bytes, photo.filename);
  }

  void _setPrimary(String fileId) {
    widget.onChanged([
      for (final item in widget.items) item.copyWith(isPrimary: item.fileId == fileId),
    ]);
  }

  void _toggleChannel(String fileId, String channel) {
    widget.onChanged([
      for (final item in widget.items)
        if (item.fileId != fileId)
          item
        else
          item.copyWith(
            channels: item.channels.contains(channel)
                ? item.channels.where((c) => c != channel).toList()
                : [...item.channels, channel],
          ),
    ]);
  }

  void _remove(String fileId) {
    final next = widget.items.where((e) => e.fileId != fileId).toList();
    if (next.isNotEmpty && !next.any((e) => e.isPrimary)) {
      next[0] = next[0].copyWith(isPrimary: true);
    }
    widget.onChanged(next);
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Text(t.productPhoto, style: Theme.of(context).textTheme.titleSmall),
            const Spacer(),
            Text('${widget.items.length}/$_maxImages', style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
        const SizedBox(height: 4),
        Text(t.productMediaHint, style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(height: 8),
        ...widget.items.map((item) {
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: Padding(
              padding: const EdgeInsets.all(8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  ClipRRect(
                    borderRadius: BorderRadius.circular(8),
                    child: FutureBuilder<Uint8List?>(
                      future: _loadThumb(item.fileId),
                      builder: (context, snapshot) {
                        final bytes = snapshot.data;
                        if (bytes == null) {
                          return const SizedBox(
                            width: 72,
                            height: 72,
                            child: Icon(Icons.image_outlined),
                          );
                        }
                        return Image.memory(bytes, width: 72, height: 72, fit: BoxFit.cover);
                      },
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Wrap(
                          spacing: 4,
                          children: [
                            FilterChip(
                              label: Text(t.productMediaPrimary),
                              selected: item.isPrimary,
                              onSelected: (_) => _setPrimary(item.fileId),
                            ),
                            FilterChip(
                              label: Text(t.productMediaCatalog),
                              selected: item.channels.contains('catalog'),
                              onSelected: (_) => _toggleChannel(item.fileId, 'catalog'),
                            ),
                            FilterChip(
                              label: Text(t.productMediaWoo),
                              selected: item.channels.contains('woocommerce'),
                              onSelected: (_) => _toggleChannel(item.fileId, 'woocommerce'),
                            ),
                            FilterChip(
                              label: Text(t.productMediaBasalam),
                              selected: item.channels.contains('basalam'),
                              onSelected: (_) => _toggleChannel(item.fileId, 'basalam'),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    onPressed: () => _remove(item.fileId),
                    icon: const Icon(Icons.close),
                  ),
                ],
              ),
            ),
          );
        }),
        Wrap(
          spacing: 8,
          children: [
            OutlinedButton.icon(
              onPressed: _uploading ? null : _pick,
              icon: _uploading
                  ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.add_photo_alternate_outlined),
              label: Text(t.addImage),
            ),
            OutlinedButton.icon(
              onPressed: _uploading ? null : _capture,
              icon: const Icon(Icons.photo_camera_outlined),
              label: Text(t.productPhotoTake),
            ),
          ],
        ),
      ],
    );
  }
}
