import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/business_storage_service.dart';
import 'package:file_picker/file_picker.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/utils/date_formatters.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/services/bytes_export/bytes_export_service.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

/// صفحه فایل منیجر برای مدیریت فایل‌های کسب‌وکار
class StorageFileManagerPage extends StatefulWidget {
  final int businessId;

  const StorageFileManagerPage({
    super.key,
    required this.businessId,
  });

  @override
  State<StorageFileManagerPage> createState() => _StorageFileManagerPageState();
}

class _StorageFileManagerPageState extends State<StorageFileManagerPage> {
  late final BusinessStorageService _storageService;
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _allFiles = const <Map<String, dynamic>>[];
  String? _currentModuleContext; // null = ریشه، مقدار = پوشه فعلی
  bool _uploading = false;

  CalendarController? _calendarController;

  void _onCalendarChanged() {
    if (mounted) setState(() {});
  }

  @override
  void initState() {
    super.initState();
    _calendarController = ApiClient.getCalendarController();
    _calendarController?.addListener(_onCalendarChanged);
    _storageService = BusinessStorageService(ApiClient());
    _load();
    _checkAndShowHelp();
  }

  @override
  void dispose() {
    _calendarController?.removeListener(_onCalendarChanged);
    super.dispose();
  }

  Future<void> _checkAndShowHelp() async {
    final prefs = await SharedPreferences.getInstance();
    final key = 'file_manager_help_shown_${widget.businessId}';
    final helpShown = prefs.getBool(key) ?? false;
    
    if (!helpShown && mounted) {
      // کمی تاخیر برای اینکه صفحه کاملاً لود شود
      await Future.delayed(const Duration(milliseconds: 500));
      if (mounted) {
        _showHelpDialog();
      }
    }
  }

  Future<void> _showHelpDialog() async {
    final theme = Theme.of(context);
    bool dontShowAgain = false;

    await showGlassDialog(
      context: context,
      barrierDismissible: true,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: Row(
            children: [
              Icon(Icons.help_outline, color: theme.colorScheme.primary),
              const SizedBox(width: 12),
              Expanded(
                child: Text(appL10n().storFileManagerGuide),
              ),
            ],
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _buildHelpItem(
                  icon: Icons.folder,
                  title: appL10n().storOpenFolder,
                  description: appL10n().storClickAFolderToSeeIts,
                  theme: theme,
                ),
                const SizedBox(height: 16),
                _buildHelpItem(
                  icon: Icons.edit,
                  title: appL10n().storRenameFile,
                  description: appL10n().storToRenameAFileRightClick,
                  theme: theme,
                ),
                const SizedBox(height: 16),
                _buildHelpItem(
                  icon: Icons.download,
                  title: appL10n().storDownloadFile,
                  description: appL10n().storToDownloadAFileRightClick,
                  theme: theme,
                ),
                const SizedBox(height: 16),
                _buildHelpItem(
                  icon: Icons.delete,
                  title: appL10n().storageFilesDeleteFile,
                  description: appL10n().storToDeleteAFileRightClick,
                  theme: theme,
                ),
                const SizedBox(height: 16),
                _buildHelpItem(
                  icon: Icons.image,
                  title: appL10n().storPhotoPreview,
                  description: appL10n().storClickAnImageFileToPreview,
                  theme: theme,
                ),
                const SizedBox(height: 16),
                CheckboxListTile(
                  value: dontShowAgain,
                  onChanged: (value) {
                    setDialogState(() {
                      dontShowAgain = value ?? false;
                    });
                  },
                  title: Text(appL10n().storDonTShowAgain),
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () async {
                if (dontShowAgain) {
                  final prefs = await SharedPreferences.getInstance();
                  final key = 'file_manager_help_shown_${widget.businessId}';
                  await prefs.setBool(key, true);
                }
                Navigator.pop(context);
              },
              child: Text(appL10n().gotIt),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHelpItem({
    required IconData icon,
    required String title,
    required String description,
    required ThemeData theme,
  }) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          padding: const EdgeInsets.all(8),
          decoration: BoxDecoration(
            color: theme.colorScheme.primaryContainer,
            borderRadius: BorderRadius.circular(8),
          ),
          child: Icon(
            icon,
            color: theme.colorScheme.primary,
            size: 24,
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: theme.textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                description,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      // دریافت همه فایل‌ها با pagination
      final allFiles = <Map<String, dynamic>>[];
      int page = 1;
      const limit = 100; // حداکثر مقدار مجاز توسط API
      bool hasMore = true;

      while (hasMore) {
        final files = await _storageService.listFiles(
          businessId: widget.businessId,
          page: page,
          limit: limit,
        );
        
        allFiles.addAll(files);
        
        // اگر تعداد فایل‌های دریافت شده کمتر از limit باشد، یعنی آخرین صفحه است
        if (files.length < limit) {
          hasMore = false;
        } else {
          page++;
        }
      }

      setState(() {
        _allFiles = allFiles;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  Future<void> _uploadFile() async {
    try {
      final result = await FilePicker.platform.pickFiles(
        type: FileType.any,
        withData: true,
      );

      if (result == null || result.files.isEmpty) return;

      final file = result.files.first;
      if (file.bytes == null) return;

      setState(() => _uploading = true);

      try {
        await _storageService.uploadFile(
          businessId: widget.businessId,
          fileBytes: file.bytes!,
          filename: file.name,
          moduleContext: _currentModuleContext ?? 'accounting',
        );

        if (mounted) {
          SnackBarHelper.showSuccess(context, message: appL10n().storageFilesFileUploadedSuccessfully);
          _load();
        }
      } catch (e) {
        if (mounted) {
          SnackBarHelper.showError(
            context,
            message:
                appL10n().docDlgErrorUploadingFileP0('${ErrorExtractor.forContext(e, context)}'),
          );
        }
      } finally {
        if (mounted) {
          setState(() => _uploading = false);
        }
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
        setState(() => _uploading = false);
      }
    }
  }

  Future<void> _deleteFile(Map<String, dynamic> file) async {
    final confirmed = await _showDeleteConfirmation(file);
    if (confirmed != true) return;

    final fileId = file['id'] as String;

    try {
      await _storageService.deleteFile(
        businessId: widget.businessId,
        fileId: fileId,
      );
      if (mounted) {
        _load();
        SnackBarHelper.showSuccess(context, message: appL10n().storageFilesFileDeletedSuccessfully);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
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
      usageError = ErrorExtractor.userMessage(e);
    }

    if (!mounted) return false;

    final theme = Theme.of(context);

    return showGlassDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(appL10n().storageFilesDeleteFile),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              appL10n().monDeleteP0('${file['original_name'] ?? ''}'),
              style: theme.textTheme.bodyMedium,
            ),
            SizedBox(height: 16),
            if (usageError != null)
              Text(
                appL10n().storageFilesErrorLoadingDependenciesP0('${usageError}'),
                style: theme.textTheme.bodySmall?.copyWith(color: SemanticColorResolver.negative(context)),
              )
            else if (dependencies.isEmpty)
              Text(
                appL10n().storageFilesThisFileIsNotUsedIn,
                style: theme.textTheme.bodySmall,
              )
            else ...[
              Text(
                appL10n().storageFilesThisFileIsUsedInThe,
                style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              SizedBox(
                height: 150,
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
                appL10n().storageFilesDeletingTheFileWillRemoveThe,
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(appL10n().aiVoiceAdminCancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            child: Text(appL10n().reportTemplateDelete),
          ),
        ],
      ),
    );
  }

  Future<void> _renameFile(Map<String, dynamic> file) async {
    final currentName = file['original_name'] as String? ?? '';
    final fileId = file['id'] as String;

    // استخراج extension از نام فعلی
    final extension = _getFileExtension(currentName);
    final nameWithoutExtension = _removeFileExtension(currentName);

    final newNameController = TextEditingController(text: nameWithoutExtension);
    
    final result = await showGlassDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(appL10n().storRenameFile),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            TextField(
              controller: newNameController,
              decoration: InputDecoration(
                labelText: appL10n().storNewName,
                hintText: appL10n().storFileNameWithoutExtension,
                border: const OutlineInputBorder(),
                suffixText: extension.isNotEmpty ? extension : null,
              ),
              autofocus: true,
            ),
            if (extension.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(
                appL10n().storFileTypeP0('${extension}'),
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurface.withValues(alpha: 0.7),
                ),
              ),
            ],
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(appL10n().aiVoiceAdminCancel),
          ),
          FilledButton(
            onPressed: () {
              final newName = newNameController.text.trim();
              if (newName.isNotEmpty) {
                // اضافه کردن extension به نام جدید
                final finalName = extension.isNotEmpty 
                    ? '$newName$extension'
                    : newName;
                Navigator.pop(context, finalName);
              }
            },
            child: Text(appL10n().save),
          ),
        ],
      ),
    );

    if (result == null || result.isEmpty || result == currentName) return;

    // اطمینان از اینکه extension تغییر نکرده است
    final finalName = _ensureCorrectExtension(result, extension);

    try {
      await _storageService.renameFile(
        businessId: widget.businessId,
        fileId: fileId,
        newName: finalName,
      );
      if (mounted) {
        _load();
        SnackBarHelper.showSuccess(context, message: appL10n().storTheFileWasRenamed);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: appL10n().storRenameErrorP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }

  String _getFileExtension(String filename) {
    final lastDot = filename.lastIndexOf('.');
    if (lastDot == -1 || lastDot == filename.length - 1) {
      return '';
    }
    return filename.substring(lastDot);
  }

  String _removeFileExtension(String filename) {
    final lastDot = filename.lastIndexOf('.');
    if (lastDot == -1) {
      return filename;
    }
    return filename.substring(0, lastDot);
  }

  String _ensureCorrectExtension(String filename, String originalExtension) {
    if (originalExtension.isEmpty) {
      return filename;
    }
    
    final currentExtension = _getFileExtension(filename);
    if (currentExtension.toLowerCase() != originalExtension.toLowerCase()) {
      // اگر extension تغییر کرده، آن را با extension اصلی جایگزین می‌کنیم
      final nameWithoutExtension = _removeFileExtension(filename);
      return '$nameWithoutExtension$originalExtension';
    }
    
    return filename;
  }

  Future<void> _downloadFile(Map<String, dynamic> file) async {
    final fileId = file['id'] as String;
    final fileName = file['original_name'] as String? ?? 'file';
    final mimeType = file['mime_type'] as String? ?? 'application/octet-stream';
    
    try {
      final bytes = await _storageService.downloadFile(
        businessId: widget.businessId,
        fileId: fileId,
      );

      if (bytes.isEmpty) {
        throw Exception(appL10n().storTheFileIsEmpty);
      }

      final result = await BytesExportService.export(
        bytes: bytes,
        filename: fileName,
        mimeType: mimeType,
      );
      if (mounted) BytesExportService.showFeedback(context, result);
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message:
              appL10n().storageFilesErrorDownloadingFileP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }

  void _enterFolder(String? moduleContext) {
    setState(() {
      _currentModuleContext = moduleContext;
    });
  }

  void _goBack() {
    setState(() {
      _currentModuleContext = null;
    });
  }

  List<Map<String, dynamic>> _getFolders() {
    final folders = <String, Map<String, dynamic>>{};
    for (final file in _allFiles) {
      final context = file['module_context'] as String?;
      if (context != null && context.isNotEmpty) {
        if (!folders.containsKey(context)) {
          folders[context] = {
            'module_context': context,
            'name': _getFolderName(context),
            'count': 0,
          };
        }
        folders[context]!['count'] = (folders[context]!['count'] as int) + 1;
      }
    }
    return folders.values.toList();
  }

  String _getFolderName(String moduleContext) {
    switch (moduleContext) {
      case 'accounting':
        return appL10n().accounting;
      case 'tickets':
        return appL10n().storageFilesTickets;
      case 'business_logo':
        return appL10n().storageFilesBusinessLogo;
      default:
        return moduleContext;
    }
  }

  List<Map<String, dynamic>> _getCurrentFiles() {
    if (_currentModuleContext == null) {
      // در ریشه: فقط فایل‌های بدون module_context
      return _allFiles.where((f) => 
        f['module_context'] == null || 
        (f['module_context'] as String?)?.isEmpty == true
      ).toList();
    } else {
      // در پوشه: فایل‌های با module_context مشخص
      return _allFiles.where((f) => 
        f['module_context'] == _currentModuleContext
      ).toList();
    }
  }

  bool _isImage(String? mimeType) {
    return mimeType != null && mimeType.startsWith('image/');
  }

  IconData _getFileIconData(String? mimeType) {
    if (mimeType == null) return Icons.insert_drive_file;
    if (mimeType.startsWith('image/')) return Icons.image;
    if (mimeType.startsWith('video/')) return Icons.video_file;
    if (mimeType.contains('pdf')) return Icons.picture_as_pdf;
    if (mimeType.contains('word') || mimeType.contains('document')) return Icons.description;
    if (mimeType.contains('excel') || mimeType.contains('spreadsheet')) return Icons.table_chart;
    return Icons.insert_drive_file;
  }

  String _formatFileSize(int bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    if (bytes < 1024 * 1024 * 1024) return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
    return '${(bytes / (1024 * 1024 * 1024)).toStringAsFixed(2)} GB';
  }

  String _getBreadcrumbText() {
    if (_currentModuleContext == null) {
      return appL10n().storAllFiles;
    } else {
      return appL10n().storAllFilesP0('${_getFolderName(_currentModuleContext!)}');
    }
  }

  void _showImagePreview(String fileId, String fileName) {
    showGlassDialog(
      context: context,
      builder: (context) => Dialog(
        backgroundColor: Colors.transparent,
        insetPadding: const EdgeInsets.all(20),
        child: Stack(
          children: [
            Center(
              child: FutureBuilder<List<int>>(
                future: _storageService.downloadFile(
                  businessId: widget.businessId,
                  fileId: fileId,
                ),
                builder: (context, snapshot) {
                  if (snapshot.connectionState == ConnectionState.waiting) {
                    return const CircularProgressIndicator(color: Colors.white);
                  }
                  if (snapshot.hasError || !snapshot.hasData) {
                    return const Icon(Icons.error, color: Colors.white, size: 64);
                  }
                  // برای وب، باید از URL استفاده کنیم
                  return Image.memory(
                    Uint8List.fromList(snapshot.data!),
                    fit: BoxFit.contain,
                    errorBuilder: (context, error, stackTrace) {
                      return const Icon(Icons.error, color: Colors.white, size: 64);
                    },
                  );
                },
              ),
            ),
            Positioned(
              top: 10,
              right: 10,
              child: IconButton(
                icon: const Icon(Icons.close, color: Colors.white),
                onPressed: () => Navigator.pop(context),
                style: IconButton.styleFrom(
                  backgroundColor: Colors.black54,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Scaffold(
      appBar: AppBar(
        title: Text(appL10n().storageFilesFileManager),
        backgroundColor: theme.colorScheme.primary,
        foregroundColor: theme.colorScheme.onPrimary,
        elevation: 0,
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          IconButton(
            onPressed: _showBusinessSharesSheet,
            icon: Icon(Icons.link),
            tooltip: appL10n().storManageShareLinks,
          ),
          IconButton(
            onPressed: _showHelpDialog,
            icon: const Icon(Icons.help_outline),
            tooltip: appL10n().taxSettingsTabGuide,
          ),
          IconButton(
            onPressed: _load,
            icon: const Icon(Icons.refresh),
            tooltip: appL10n().pluginMarketplaceRefresh,
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(Icons.error_outline, size: 64, color: SemanticColorResolver.negative(context)),
                      const SizedBox(height: 16),
                      Text(_error!, textAlign: TextAlign.center),
                      const SizedBox(height: 16),
                      FilledButton(
                        onPressed: _load,
                        child: Text(appL10n().loanFacilityRetry),
                      ),
                    ],
                  ),
                )
              : Column(
                  children: [
                    // نوار آدرس و دکمه بازگشت
                    _buildToolbar(theme),
                    // محتوای فایل‌ها و پوشه‌ها
                    Expanded(
                      child: _buildContent(theme),
                    ),
                  ],
                ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _uploading ? null : _uploadFile,
        icon: _uploading
            ? const SizedBox(
                width: 20,
                height: 20,
                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
              )
            : const Icon(Icons.upload_file),
        label: Text(_uploading ? appL10n().docDlgUploading : appL10n().jobUploadingFile),
        backgroundColor: theme.colorScheme.primary,
        foregroundColor: theme.colorScheme.onPrimary,
      ),
    );
  }

  Widget _buildToolbar(ThemeData theme) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest,
        border: Border(
          bottom: BorderSide(
            color: theme.colorScheme.outline.withValues(alpha: 0.2),
          ),
        ),
      ),
      child: Row(
        children: [
          if (_currentModuleContext != null)
            IconButton(
              icon: const Icon(Icons.arrow_back),
              onPressed: _goBack,
              tooltip: appL10n().undo,
            ),
          Expanded(
            child: Text(
              _getBreadcrumbText(),
              style: theme.textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildContent(ThemeData theme) {
    final folders = _currentModuleContext == null ? _getFolders() : <Map<String, dynamic>>[];
    final files = _getCurrentFiles();

    if (folders.isEmpty && files.isEmpty) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              Icons.folder_outlined,
              size: 64,
              color: theme.colorScheme.outline,
            ),
            const SizedBox(height: 16),
            Text(
              appL10n().noFilesFound,
              style: theme.textTheme.titleLarge,
            ),
            const SizedBox(height: 8),
            Text(
              appL10n().storClickToUploadAFile,
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
              ),
            ),
          ],
        ),
      );
    }

    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Wrap(
        spacing: 16,
        runSpacing: 16,
        children: [
          // نمایش پوشه‌ها
          ...folders.map((folder) => _buildFolderCard(folder, theme)),
          // نمایش فایل‌ها
          ...files.map((file) => _buildFileCard(file, theme)),
        ],
      ),
    );
  }

  Widget _buildFolderCard(Map<String, dynamic> folder, ThemeData theme) {
    final name = folder['name'] as String;
    final count = folder['count'] as int;
    final moduleContext = folder['module_context'] as String;

    return InkWell(
      onTap: () => _enterFolder(moduleContext),
      borderRadius: BorderRadius.circular(12),
      child: Container(
        width: 150,
        height: 150,
        decoration: BoxDecoration(
          color: theme.colorScheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.2),
          ),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              Icons.folder,
              size: 64,
              color: Colors.amber[700],
            ),
            const SizedBox(height: 8),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 8),
              child: Text(
                name,
                textAlign: TextAlign.center,
                style: theme.textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.w600,
                ),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              appL10n().storP0Files('${count}'),
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildFileCard(Map<String, dynamic> file, ThemeData theme) {
    final fileName = file['original_name'] as String? ?? '-';
    final fileSize = file['file_size'] as int? ?? 0;
    final mimeType = file['mime_type'] as String?;
    final fileId = file['id'] as String;
    final createdAt = file['created_at'] as String?;
    final isImage = _isImage(mimeType);

    return InkWell(
      onTap: isImage ? () => _showImagePreview(fileId, fileName) : null,
      onLongPress: () => _showFileMenu(file, theme),
      borderRadius: BorderRadius.circular(12),
      child: Container(
        width: 150,
        height: 150,
        decoration: BoxDecoration(
          color: theme.colorScheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.2),
          ),
        ),
        child: Column(
          children: [
            Expanded(
              child: Container(
                width: double.infinity,
                decoration: BoxDecoration(
                  color: theme.colorScheme.surface,
                  borderRadius: const BorderRadius.vertical(
                    top: Radius.circular(12),
                  ),
                ),
                child: isImage
                    ? _buildImageThumbnail(fileId, theme)
                    : Center(
                        child: Icon(
                          _getFileIconData(mimeType),
                          size: 48,
                          color: theme.colorScheme.primary,
                        ),
                      ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(8),
              child: Column(
                children: [
                  Text(
                    fileName,
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodySmall?.copyWith(
                      fontWeight: FontWeight.w500,
                    ),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    _formatFileSize(fileSize),
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
                      fontSize: 10,
                    ),
                  ),
                  if (createdAt != null && createdAt.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text(
                      DateFormatters.formatRelativeOrAbsoluteDateTime(createdAt),
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurface.withValues(alpha: 0.65),
                        fontSize: 9,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      textAlign: TextAlign.center,
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildImageThumbnail(String fileId, ThemeData theme) {
    return FutureBuilder<List<int>>(
      future: _storageService.downloadFile(
        businessId: widget.businessId,
        fileId: fileId,
      ),
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return Center(
            child: CircularProgressIndicator(
              strokeWidth: 2,
              color: theme.colorScheme.primary,
            ),
          );
        }
        if (snapshot.hasError || !snapshot.hasData) {
          return Center(
            child: Icon(
              Icons.broken_image,
              color: theme.colorScheme.outline,
              size: 32,
            ),
          );
        }
        return ClipRRect(
          borderRadius: const BorderRadius.vertical(
            top: Radius.circular(12),
          ),
          child: Image.memory(
            Uint8List.fromList(snapshot.data!),
            fit: BoxFit.cover,
            width: double.infinity,
            height: double.infinity,
            errorBuilder: (context, error, stackTrace) {
              return Center(
                child: Icon(
                  Icons.broken_image,
                  color: theme.colorScheme.outline,
                  size: 32,
                ),
              );
            },
          ),
        );
      },
    );
  }

  String _publicFileSharePageUrl(String token) {
    final origin = Uri.base.origin;
    return '$origin/public/storage-file/${Uri.encodeComponent(token)}';
  }

  Future<void> _showCreateShareDialog(Map<String, dynamic> file) async {
    final fileId = file['id'] as String;
    final pwdController = TextEditingController();
    var expiryDays = 30;

    final created = await showGlassDialog<Map<String, dynamic>?>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: Text(appL10n().storFileShareLink),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  file['original_name'] as String? ?? '',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
                const SizedBox(height: 16),
                TextField(
                  controller: pwdController,
                  obscureText: true,
                  decoration: InputDecoration(
                    labelText: appL10n().storLinkPasswordOptional,
                    border: OutlineInputBorder(),
                    helperText: appL10n().storIfEmptyAnyoneWithTheLink,
                  ),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  key: ValueKey(expiryDays),
                  initialValue: expiryDays,
                  decoration: InputDecoration(
                    labelText: appL10n().quickSalesSettingsShareExpiryLabel,
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    DropdownMenuItem(value: 7, child: Text(appL10n().quickSalesSettingsShareExpiry7Days)),
                    DropdownMenuItem(value: 30, child: Text(appL10n().productCommercialInsightsPreset30Days)),
                    DropdownMenuItem(value: 90, child: Text(appL10n().productCommercialInsightsPreset90Days)),
                    DropdownMenuItem(value: 365, child: Text(appL10n().productCommercialInsightsPreset1Year)),
                    DropdownMenuItem(value: 0, child: Text(appL10n().personShareExpiryNone)),
                  ],
                  onChanged: (v) {
                    if (v != null) setDialogState(() => expiryDays = v);
                  },
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: Text(appL10n().aiVoiceAdminCancel)),
            FilledButton(
              onPressed: () async {
                try {
                  final data = await _storageService.createFileShare(
                    businessId: widget.businessId,
                    fileId: fileId,
                    password: pwdController.text.trim().isEmpty ? null : pwdController.text.trim(),
                    expiresInDays: expiryDays == 0 ? null : expiryDays,
                    unlimitedExpiry: expiryDays == 0,
                  );
                  if (context.mounted) Navigator.pop(context, data);
                } catch (e) {
                  if (context.mounted) {
                    SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
                  }
                }
              },
              child: Text(appL10n().personShareCreateButton),
            ),
          ],
        ),
      ),
    );

    pwdController.dispose();

    if (!mounted || created == null) return;

    final token = created['token'] as String?;
    final publicUrl = (created['public_url'] as String?)?.trim();
    final pageUrl = token != null ? _publicFileSharePageUrl(token) : '';

    await showGlassDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(appL10n().storTheLinkIsReady),
        content: SelectableText(
          (publicUrl != null && publicUrl.isNotEmpty) ? publicUrl : pageUrl,
          style: const TextStyle(fontSize: 13),
        ),
        actions: [
          TextButton(
            onPressed: () async {
              final text = (publicUrl != null && publicUrl.isNotEmpty) ? publicUrl : pageUrl;
              await Clipboard.setData(ClipboardData(text: text));
              if (context.mounted) {
                Navigator.pop(context);
                SnackBarHelper.showSuccess(context, message: appL10n().aAdminUserPasswordDialogCopied);
              }
            },
            child: Text(appL10n().copyLink),
          ),
          FilledButton(onPressed: () => Navigator.pop(context), child: Text(appL10n().close)),
        ],
      ),
    );
  }

  Future<void> _showBusinessSharesSheet() async {
    await showGlassModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.55,
        minChildSize: 0.35,
        maxChildSize: 0.92,
        builder: (ctx, scrollCtrl) {
          return _BusinessSharesSheet(
            businessId: widget.businessId,
            storageService: _storageService,
            scrollController: scrollCtrl,
          );
        },
      ),
    );
  }

  void _showFileMenu(Map<String, dynamic> file, ThemeData theme) {
    showGlassModalBottomSheet(
      context: context,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: const Icon(Icons.edit),
              title: Text(appL10n().renameCategory),
              onTap: () {
                Navigator.pop(context);
                _renameFile(file);
              },
            ),
            ListTile(
              leading: const Icon(Icons.download),
              title: Text(appL10n().reportTemplateDownload),
              onTap: () {
                Navigator.pop(context);
                _downloadFile(file);
              },
            ),
            ListTile(
              leading: const Icon(Icons.share),
              title: Text(appL10n().storSharePublicLink),
              onTap: () {
                Navigator.pop(context);
                _showCreateShareDialog(file);
              },
            ),
            const Divider(),
            ListTile(
              leading: Icon(Icons.delete, color: SemanticColorResolver.negative(context)),
              title: Text(appL10n().reportTemplateDelete, style: TextStyle(color: SemanticColorResolver.negative(context))),
              onTap: () {
                Navigator.pop(context);
                _deleteFile(file);
              },
            ),
          ],
        ),
      ),
    );
  }
}

class _BusinessSharesSheet extends StatefulWidget {
  final int businessId;
  final BusinessStorageService storageService;
  final ScrollController scrollController;

  const _BusinessSharesSheet({
    required this.businessId,
    required this.storageService,
    required this.scrollController,
  });

  @override
  State<_BusinessSharesSheet> createState() => _BusinessSharesSheetState();
}

class _BusinessSharesSheetState extends State<_BusinessSharesSheet> {
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _items = [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await widget.storageService.listBusinessShares(
        businessId: widget.businessId,
        page: 1,
        limit: 100,
        onlyActive: false,
      );
      final raw = data['items'];
      final items = raw is List
          ? raw.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map)).toList()
          : <Map<String, dynamic>>[];
      setState(() {
        _items = items;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Material(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 8, 4),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    appL10n().storFileShareLinks,
                    style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
                  ),
                ),
                IconButton(onPressed: _load, icon: const Icon(Icons.refresh), tooltip: appL10n().storRefresh),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: FilledButton.tonal(
              onPressed: () async {
                final ok = await showGlassDialog<bool>(
                  context: context,
                  builder: (c) => AlertDialog(
                    title: Text(appL10n().storRevokeAllLinks),
                    content: Text(
                      appL10n().storAllActiveShareLinksForThis,
                    ),
                    actions: [
                      TextButton(onPressed: () => Navigator.pop(c, false), child: Text(appL10n().no)),
                      FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(appL10n().yes)),
                    ],
                  ),
                );
                if (!context.mounted) return;
                if (ok != true) return;
                try {
                  final n = await widget.storageService.revokeAllFileShares(businessId: widget.businessId);
                  if (!context.mounted) return;
                  SnackBarHelper.showSuccess(context, message: appL10n().storP0LinksWereRevoked('${n}'));
                  _load();
                } catch (e) {
                  if (!context.mounted) return;
                  SnackBarHelper.showError(
                    context,
                    message: ErrorExtractor.forContext(e, context),
                  );
                }
              },
              child: Text(appL10n().storRevokeAllSharedAccess),
            ),
          ),
          const Divider(height: 1),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? Center(child: Padding(padding: const EdgeInsets.all(16), child: Text(_error!)))
                    : _items.isEmpty
                        ? Center(child: Text(appL10n().storNoShareLinkIsRecorded))
                        : ListView.builder(
                            controller: widget.scrollController,
                            itemCount: _items.length,
                            itemBuilder: (context, i) {
                              final row = _items[i];
                              final active = row['is_active'] == true;
                              final sid = (row['id'] as num?)?.toInt();
                              return ListTile(
                                title: Text(row['file_name'] as String? ?? '-'),
                                subtitle: Text(
                                  appL10n().storLinkIdP0P1('${sid}', '${active ? appL10n().active : appL10n().inactive}'),
                                  style: theme.textTheme.bodySmall,
                                ),
                                trailing: active && sid != null
                                    ? IconButton(
                                        icon: const Icon(Icons.link_off),
                                        tooltip: appL10n().storRevokeThisLink,
                                        onPressed: () async {
                                          try {
                                            await widget.storageService.revokeFileShare(
                                              businessId: widget.businessId,
                                              shareId: sid,
                                            );
                                            if (!context.mounted) return;
                                            SnackBarHelper.showSuccess(context, message: appL10n().docDlgLinkCancelled);
                                            _load();
                                          } catch (e) {
                                            if (!context.mounted) return;
                                            SnackBarHelper.showError(
                                              context,
                                              message:
                                                  ErrorExtractor.forContext(
                                                e,
                                                context,
                                              ),
                                            );
                                          }
                                        },
                                      )
                                    : null,
                              );
                            },
                          ),
          ),
        ],
      ),
    );
  }
}
