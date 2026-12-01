import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/widgets/admin/file_storage/storage_config_form_dialog.dart';
import 'package:hesabix_ui/widgets/admin/file_storage/storage_config_card.dart';
import '../../../core/api_client.dart';
import '../../../l10n/app_localizations.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import '../../../utils/snackbar_helper.dart';

class StorageConfigListWidget extends StatefulWidget {
  final VoidCallback? onRefresh;
  
  const StorageConfigListWidget({
    super.key,
    this.onRefresh,
  });

  @override
  State<StorageConfigListWidget> createState() => StorageConfigListWidgetState();
}

class StorageConfigListWidgetState extends State<StorageConfigListWidget> {
  List<Map<String, dynamic>> _storageConfigs = [];
  bool _isLoading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    loadStorageConfigs();
  }

  Future<void> loadStorageConfigs() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final api = ApiClient();
      final response = await api.get('/api/v1/admin/files/storage-configs/');
      
      if (response.data != null && response.data['success'] == true) {
        setState(() {
          _storageConfigs = (response.data['data']['configs'] as List<dynamic>)
              .cast<Map<String, dynamic>>();
          _isLoading = false;
        });
      } else {
        throw Exception(response.data?['message'] ?? AppLocalizations.of(context).storCfgErrorLoadingStorageSettings);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _isLoading = false;
      });
    }
  }

  Future<void> _testConnection(String configId) async {
    try {
      final api = ApiClient();
      final response = await api.post('/api/v1/admin/files/storage-configs/$configId/test');
      
      if (!mounted) return;
      if (response.data != null && response.data['success'] == true) {
        final testResult = response.data['data']['test_result'];
        if (testResult['success'] == true) {
          SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).storCfgConnectionSucceeded);
        } else {
          SnackBarHelper.showError(context, message: AppLocalizations.of(context).storCfgConnectionFailedP0('${testResult['error']}'));
        }
      } else {
        throw Exception(response.data?['message'] ?? AppLocalizations.of(context).aAiSettingsPageConnectionTestFailed);
      }
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).storCfgConnectionFailedP0('${ErrorExtractor.forContext(e, context)}'),
      );
    }
  }

  Future<void> _deleteConfig(String configId) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(AppLocalizations.of(context).deleteConfirmTitle),
        content: Text(AppLocalizations.of(context).storCfgDeleteThisConfiguration),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(AppLocalizations.of(context).aiVoiceAdminCancel),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(AppLocalizations.of(context).reportTemplateDelete),
          ),
        ],
      ),
    );

    if (confirmed == true) {
      try {
        final api = ApiClient();
        final response = await api.delete('/api/v1/admin/files/storage-configs/$configId');
        
        if (!mounted) return;
        if (response.data != null && response.data['success'] == true) {
          SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).fileDeleted);
          
          // Refresh the list
          loadStorageConfigs();
        } else {
          final errorMessage = response.data?['error']?['message'] ?? 
                              response.data?['message'] ?? 
                              AppLocalizations.of(context).storCfgErrorDeletingSettings;
          throw Exception(errorMessage);
        }
      } catch (e) {
        if (!context.mounted) return;
        final ctx = context;
        String errorMessage = AppLocalizations.of(ctx).error;
        
        // بررسی نوع خطا
        if (e.toString().contains('STORAGE_CONFIG_HAS_FILES')) {
          errorMessage = AppLocalizations.of(ctx).cannotDeleteDefault;
        } else if (e.toString().contains('STORAGE_CONFIG_NOT_FOUND')) {
          errorMessage = AppLocalizations.of(ctx).noEmailConfigurations;
        } else if (e.toString().contains('FORBIDDEN')) {
          errorMessage = AppLocalizations.of(ctx).accessDenied;
        } else {
          errorMessage = ErrorExtractor.forContext(e, ctx);
        }
        
        SnackBarHelper.showError(ctx, message: errorMessage);
      }
    }
  }

  Future<void> _setAsDefault(String configId) async {
    try {
      final api = ApiClient();
      final response = await api.put('/api/v1/admin/files/storage-configs/$configId/set-default');
      
      if (!context.mounted) return;
      final ctx = context;
      if (response.data != null && response.data['success'] == true) {
          final t = AppLocalizations.of(ctx);
          SnackBarHelper.showSuccess(ctx, message: t.defaultSetSuccessfully);
        
        // Refresh the list
        loadStorageConfigs();
      } else {
        throw Exception(response.data?['message'] ?? AppLocalizations.of(ctx).defaultSetFailed);
      }
    } catch (e) {
      if (!context.mounted) return;
      final ctx2 = context;
      final t2 = AppLocalizations.of(ctx2);
      SnackBarHelper.showError(
        ctx2,
        message:
            '${t2.defaultSetFailed}: ${ErrorExtractor.forContext(e, ctx2)}',
      );
    }
  }

  void _editStorageConfig(Map<String, dynamic> config) {
    showDialog(
      context: context,
      builder: (context) => StorageConfigFormDialog(
        config: config,
        onSaved: () {
          loadStorageConfigs();
          // Show success message
          SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).storageConfigUpdated);
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (_isLoading) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            CircularProgressIndicator(
              color: theme.colorScheme.primary,
            ),
            const SizedBox(height: 16),
            Text(
              AppLocalizations.of(context).loading,
              style: theme.textTheme.bodyLarge,
            ),
          ],
        ),
      );
    }

    if (_error != null) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              Icons.error_outline,
              size: 64,
              color: theme.colorScheme.error,
            ),
            const SizedBox(height: 16),
            Text(
              AppLocalizations.of(context).error,
              style: theme.textTheme.headlineSmall?.copyWith(
                color: theme.colorScheme.error,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              _error!,
              style: theme.textTheme.bodyMedium,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            ElevatedButton.icon(
              onPressed: loadStorageConfigs,
              icon: const Icon(Icons.refresh),
              label: Text(AppLocalizations.of(context).loanFacilityRetry),
            ),
          ],
        ),
      );
    }

    if (_storageConfigs.isEmpty) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              Icons.storage_outlined,
              size: 64,
              color: theme.colorScheme.primary.withValues(alpha: 0.5),
            ),
            const SizedBox(height: 16),
            Text(
              AppLocalizations.of(context).storCfgThereIsNoStorageConfiguration,
              style: theme.textTheme.headlineSmall?.copyWith(
                color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
              ),
            ),
            const SizedBox(height: 8),
            Text(
              AppLocalizations.of(context).storCfgCreateTheFirstStorageConfiguration,
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
              ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 24),
            Text(
              AppLocalizations.of(context).storCfgUseTheButtonAtTheBottom,
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.onSurface.withValues(alpha: 0.5),
                fontStyle: FontStyle.italic,
              ),
            ),
          ],
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: loadStorageConfigs,
      child: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Header
            Row(
              children: [
                Icon(
                  Icons.storage,
                  color: theme.colorScheme.primary,
                  size: 28,
                ),
                const SizedBox(width: 12),
                Text(
                  AppLocalizations.of(context).storageConfigurations,
                  style: theme.textTheme.headlineSmall?.copyWith(
                    fontWeight: FontWeight.bold,
                    color: theme.colorScheme.onSurface,
                  ),
                ),
                const Spacer(),
                Text(
                  AppLocalizations.of(context).storCfgP0Configurations('${_storageConfigs.length}'),
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 24),
            
            // Storage Configs List
            Expanded(
              child: ListView.builder(
                itemCount: _storageConfigs.length,
                itemBuilder: (context, index) {
                  final config = _storageConfigs[index];
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 16.0),
                    child: StorageConfigCard(
                      config: config,
                      onEdit: () => _editStorageConfig(config),
                      onSetDefault: config['is_default'] == false
                          ? () => _setAsDefault(config['id'])
                          : null,
                      onTestConnection: () => _testConnection(config['id']),
                      onDelete: () => _deleteConfig(config['id']),
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}