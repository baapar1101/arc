import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/business_storage_service.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/services/bytes_export/bytes_export_service.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

/// کلید برای دسترسی به state از خارج (برای refresh)
class AttachedFilesWidgetKey {
  VoidCallback? _refreshCallback;

  void attach(VoidCallback refreshCallback) {
    _refreshCallback = refreshCallback;
  }

  void detach() {
    _refreshCallback = null;
  }

  void refresh() {
    _refreshCallback?.call();
  }
}

/// ویجت ماژولار برای نمایش و دانلود فایل‌های الصاق شده
class AttachedFilesWidget extends StatefulWidget {
  /// کلید برای دسترسی به state از خارج (برای refresh)
  final AttachedFilesWidgetKey? refreshKey;
  /// شناسه کسب‌وکار
  final int businessId;
  
  /// نوع ماژول (مثلاً 'accounting', 'tickets', ...)
  final String moduleContext;
  
  /// شناسه context (مثلاً ID سند)
  final String contextId;
  
  /// عنوان بخش (اختیاری)
  final String? title;
  
  /// آیا باید فایل‌ها را به صورت خودکار بارگذاری کند؟
  final bool autoLoad;
  
  /// Callback برای زمانی که فایل‌ها بارگذاری شدند
  final void Function(List<Map<String, dynamic>>)? onFilesLoaded;
  
  /// Callback برای زمانی که فایلی حذف شد
  final void Function(String fileId)? onFileDeleted;
  
  /// آیا امکان حذف فایل وجود دارد؟
  final bool allowDelete;

  const AttachedFilesWidget({
    super.key,
    required this.businessId,
    required this.moduleContext,
    required this.contextId,
    this.title,
    this.autoLoad = true,
    this.onFilesLoaded,
    this.onFileDeleted,
    this.allowDelete = false,
    this.refreshKey,
  });

  @override
  State<AttachedFilesWidget> createState() => _AttachedFilesWidgetState();
}

class _AttachedFilesWidgetState extends State<AttachedFilesWidget> {
  late final BusinessStorageService _storageService;
  List<Map<String, dynamic>> _files = [];
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _storageService = BusinessStorageService(ApiClient());
    widget.refreshKey?.attach(refresh);
    if (widget.autoLoad) {
      _loadFiles();
    }
  }
  
  @override
  void dispose() {
    widget.refreshKey?.detach();
    super.dispose();
  }

  /// متد عمومی برای refresh کردن فایل‌ها از خارج
  void refresh() {
    _loadFiles();
  }

  Future<void> _loadFiles() async {
    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      final files = await _storageService.listFilesByContext(
        businessId: widget.businessId,
        moduleContext: widget.moduleContext,
        contextId: widget.contextId,
      );

      if (mounted) {
        setState(() {
          _files = files;
          _loading = false;
        });
        
        widget.onFilesLoaded?.call(files);
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error =
              AppLocalizations.of(context).attFilErrorLoadingFilesP0('${ErrorExtractor.forContext(e, context)}');
          _loading = false;
        });
      }
    }
  }

  Future<void> _downloadFile(Map<String, dynamic> file) async {
    try {
      final fileId = file['id'] as String;
      final filename = file['original_name'] as String? ?? 'file';
      
      final bytes = await _storageService.downloadFile(
        businessId: widget.businessId,
        fileId: fileId,
      );

      if (bytes.isNotEmpty) {
        final result = await BytesExportService.export(
          bytes: bytes,
          filename: filename,
          mimeType: 'application/octet-stream',
        );
        if (mounted) BytesExportService.showFeedback(context, result);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
        context,
        message:
            AppLocalizations.of(context).storageFilesErrorDownloadingFileP0('${ErrorExtractor.forContext(e, context)}'),
      );
      }
    }
  }

  Future<void> _deleteFile(Map<String, dynamic> file) async {
    final confirmed = await _showDeleteConfirmation(file);
    if (confirmed != true) return;

    try {
      final fileId = file['id'] as String;
      await _storageService.deleteFile(
        businessId: widget.businessId,
        fileId: fileId,
      );
      
      if (mounted) {
        setState(() {
          _files.removeWhere((f) => f['id'] == fileId);
        });
        
        widget.onFileDeleted?.call(fileId);
        
        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).storageFilesFileDeletedSuccessfully);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).attFilErrorDeletingFileP0('${ErrorExtractor.forContext(e, context)}'),
      );
      }
    }
  }

  Future<bool?> _showDeleteConfirmation(Map<String, dynamic> file) async {
    List<Map<String, dynamic>> dependencies = <Map<String, dynamic>>[];
    String? usageError;
    try {
      final usage = await _storageService.getFileUsage(
        businessId: widget.businessId,
        fileId: file['id'] as String,
      );
      dependencies = (usage['dependencies'] as List?)
              ?.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map))
              .toList() ??
          <Map<String, dynamic>>[];
    } catch (e) {
      usageError = ErrorExtractor.forContext(e, context);
    }

    if (!mounted) return false;

    final theme = Theme.of(context);

    return showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(AppLocalizations.of(context).storageFilesDeleteFile),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).attFilDeleteFileP0('${file['original_name']}'),
              style: theme.textTheme.bodyMedium,
            ),
            SizedBox(height: 16),
            if (usageError != null)
              Text(
                AppLocalizations.of(context).storageFilesErrorLoadingDependenciesP0('${usageError}'),
                style: theme.textTheme.bodySmall?.copyWith(color: SemanticColorResolver.negative(context)),
              )
            else if (dependencies.isEmpty)
              Text(
                AppLocalizations.of(context).attFilThisFileIsNotUsedIn,
                style: theme.textTheme.bodySmall,
              )
            else ...[
              Text(
                AppLocalizations.of(context).storageFilesThisFileIsUsedInThe,
                style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              SizedBox(
                height: 120,
                child: ListView.builder(
                  itemCount: dependencies.length,
                  itemBuilder: (context, index) {
                    final dep = dependencies[index];
                    return ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      leading: Icon(Icons.link, color: theme.colorScheme.primary, size: 20),
                      title: Text(dep['description'] as String? ?? '-', style: theme.textTheme.bodyMedium),
                      subtitle: Text(
                        '${dep['module'] ?? ''} • ${dep['entity_type'] ?? ''} • ${dep['entity_id'] ?? ''}',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    );
                  },
                ),
              ),
              SizedBox(height: 8),
              Text(
                AppLocalizations.of(context).attFilDeletingTheFileAlsoRemovesRelated,
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            child: Text(AppLocalizations.of(context).reportTemplateDelete),
          ),
        ],
      ),
    );
  }

  String _formatFileSize(int bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    if (bytes < 1024 * 1024 * 1024) return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
    return '${(bytes / (1024 * 1024 * 1024)).toStringAsFixed(1)} GB';
  }

  IconData _getFileIcon(String? mimeType) {
    if (mimeType == null) return Icons.insert_drive_file;
    
    if (mimeType.startsWith('image/')) return Icons.image;
    if (mimeType.startsWith('video/')) return Icons.video_file;
    if (mimeType.startsWith('audio/')) return Icons.audio_file;
    if (mimeType.contains('pdf')) return Icons.picture_as_pdf;
    if (mimeType.contains('word') || mimeType.contains('document')) return Icons.description;
    if (mimeType.contains('excel') || mimeType.contains('spreadsheet')) return Icons.table_chart;
    if (mimeType.contains('zip') || mimeType.contains('archive')) return Icons.folder_zip;
    
    return Icons.insert_drive_file;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        if (widget.title != null) ...[
          Row(
            children: [
              Icon(Icons.attach_file, size: 20, color: theme.colorScheme.primary),
              SizedBox(width: 8),
              Text(
                widget.title!,
                style: theme.textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
              ),
              const Spacer(),
              if (!widget.autoLoad)
                IconButton(
                  icon: Icon(Icons.refresh),
                  onPressed: _loadFiles,
                  tooltip: AppLocalizations.of(context).pluginMarketplaceRefresh,
                ),
            ],
          ),
          const SizedBox(height: 12),
        ],
        
        if (_loading)
          const Center(
            child: Padding(
              padding: EdgeInsets.all(16.0),
              child: CircularProgressIndicator(),
            ),
          )
        else if (_error != null)
          Card(
            color: SemanticColorResolver.negative(context).withValues(alpha: 0.12),
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Row(
                children: [
                  Icon(Icons.error_outline, color: SemanticColorResolver.negative(context)),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      _error!,
                      style: TextStyle(color: SemanticColorResolver.negative(context)),
                    ),
                  ),
                  TextButton(
                    onPressed: _loadFiles,
                    child: Text(AppLocalizations.of(context).loanFacilityRetry),
                  ),
                ],
              ),
            ),
          )
        else if (_files.isEmpty)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Center(
                child: Text(
                  AppLocalizations.of(context).attFilNoFilesAreAttached,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: Colors.grey,
                  ),
                ),
              ),
            ),
          )
        else
          Card(
            child: ListView.separated(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              padding: const EdgeInsets.all(8),
              itemCount: _files.length,
              separatorBuilder: (context, index) => const Divider(height: 1),
              itemBuilder: (context, index) {
                final file = _files[index];
                final filename = file['original_name'] as String? ?? AppLocalizations.of(context).taxVatUnknown;
                final fileSize = file['file_size'] as int? ?? 0;
                final mimeType = file['mime_type'] as String?;

                return ListTile(
                  dense: true,
                  leading: Icon(
                    _getFileIcon(mimeType),
                    color: theme.colorScheme.primary,
                  ),
                  title: Text(
                    filename,
                    style: TextStyle(fontWeight: FontWeight.w500),
                    overflow: TextOverflow.ellipsis,
                  ),
                  subtitle: Text(
                    _formatFileSize(fileSize),
                    style: theme.textTheme.bodySmall,
                  ),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      IconButton(
                        icon: Icon(Icons.download),
                        onPressed: () => _downloadFile(file),
                        tooltip: AppLocalizations.of(context).reportTemplateDownload,
                        color: theme.colorScheme.primary,
                      ),
                      if (widget.allowDelete)
                        IconButton(
                          icon: const Icon(Icons.delete_outline),
                          onPressed: () => _deleteFile(file),
                          tooltip: AppLocalizations.of(context).reportTemplateDelete,
                          color: SemanticColorResolver.negative(context),
                        ),
                    ],
                  ),
                );
              },
            ),
          ),
      ],
    );
  }
}

