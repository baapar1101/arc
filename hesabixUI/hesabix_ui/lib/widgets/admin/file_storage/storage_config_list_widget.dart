import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/widgets/admin/file_storage/storage_config_form_dialog.dart';
import 'package:hesabix_ui/widgets/admin/file_storage/storage_config_card.dart';
import 'package:hesabix_ui/widgets/admin/file_storage/storage_share_link_settings_card.dart';
import '../../../core/api_client.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import '../../../utils/snackbar_helper.dart';
import '../../../theme/tokens/extensions.dart';

class StorageConfigListWidget extends StatefulWidget {
  final VoidCallback? onRefresh;
  final VoidCallback? onCreate;

  const StorageConfigListWidget({
    super.key,
    this.onRefresh,
    this.onCreate,
  });

  @override
  State<StorageConfigListWidget> createState() => StorageConfigListWidgetState();
}

class StorageConfigListWidgetState extends State<StorageConfigListWidget> {
  List<Map<String, dynamic>> _storageConfigs = [];
  bool _isLoading = true;
  String? _error;
  String? _testingId;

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
        throw Exception(response.data?['message'] ?? appL10n().storCfgErrorLoadingStorageSettings);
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
    setState(() => _testingId = configId);
    try {
      final api = ApiClient();
      final response = await api.post('/api/v1/admin/files/storage-configs/$configId/test');

      if (!mounted) return;
      if (response.data != null && response.data['success'] == true) {
        final testResult = response.data['data']['test_result'];
        if (testResult['success'] == true) {
          SnackBarHelper.showSuccess(context, message: appL10n().storCfgConnectionSucceeded);
        } else {
          SnackBarHelper.showError(context, message: appL10n().storCfgConnectionFailedP0('${testResult['error']}'));
        }
      } else {
        throw Exception(response.data?['message'] ?? appL10n().aAiSettingsPageConnectionTestFailed);
      }
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: appL10n().storCfgConnectionFailedP0(ErrorExtractor.forContext(e, context)),
      );
    } finally {
      if (mounted) setState(() => _testingId = null);
    }
  }

  Future<void> _deleteConfig(String configId) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(appL10n().deleteConfirmTitle),
        content: Text(appL10n().storCfgDeleteThisConfiguration),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(appL10n().cancel),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(appL10n().delete),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    try {
      final api = ApiClient();
      final response = await api.delete('/api/v1/admin/files/storage-configs/$configId');

      if (!mounted) return;
      if (response.data != null && response.data['success'] == true) {
        SnackBarHelper.showSuccess(context, message: appL10n().storageConfigDeleted);
        loadStorageConfigs();
      } else {
        final errorMessage = response.data?['error']?['message'] ??
            response.data?['message'] ??
            appL10n().storCfgErrorDeletingSettings;
        throw Exception(errorMessage);
      }
    } catch (e) {
      if (!mounted) return;
      final raw = e.toString();
      final message = raw.contains('STORAGE_CONFIG_HAS_FILES')
          ? appL10n().storCfgCannotDeleteHasFiles
          : raw.contains('STORAGE_CONFIG_NOT_FOUND')
              ? appL10n().storCfgConfigNotFound
              : raw.contains('FORBIDDEN')
                  ? appL10n().accessDenied
                  : ErrorExtractor.forContext(e, context);
      SnackBarHelper.showError(context, message: message);
    }
  }

  Future<void> _setAsDefault(String configId) async {
    try {
      final api = ApiClient();
      final response = await api.put('/api/v1/admin/files/storage-configs/$configId/set-default');

      if (!mounted) return;
      if (response.data != null && response.data['success'] == true) {
        SnackBarHelper.showSuccess(context, message: appL10n().defaultSetSuccessfully);
        loadStorageConfigs();
      } else {
        throw Exception(response.data?['message'] ?? appL10n().defaultSetFailed);
      }
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: '${appL10n().defaultSetFailed}: ${ErrorExtractor.forContext(e, context)}',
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
          SnackBarHelper.showSuccess(context, message: appL10n().storageConfigUpdated);
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final hub = context.settingsHub;
    final width = MediaQuery.sizeOf(context).width;

    return RefreshIndicator(
      onRefresh: loadStorageConfigs,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: hub.pagePaddingFor(width),
        children: [
          const StorageShareLinkSettingsCard(),
          SizedBox(height: hub.sectionGapFor(width)),
          Row(
            children: [
              Expanded(
                child: Text(
                  appL10n().storPageProfilesTitle,
                  style: hub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                ),
              ),
              if (!_isLoading && _error == null)
                Text(
                  appL10n().storCfgP0Configurations('${_storageConfigs.length}'),
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
            ],
          ),
          const SizedBox(height: 10),
          if (_isLoading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 32),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (_error != null)
            _messageCard(
              context,
              icon: Icons.error_outline,
              title: appL10n().storCfgErrorLoadingStorageSettings,
              body: _error!,
              action: FilledButton.tonalIcon(
                onPressed: loadStorageConfigs,
                icon: const Icon(Icons.refresh, size: 18),
                label: Text(appL10n().loanFacilityRetry),
              ),
            )
          else if (_storageConfigs.isEmpty)
            _messageCard(
              context,
              icon: Icons.storage_outlined,
              title: appL10n().storCfgThereIsNoStorageConfiguration,
              body: appL10n().storCfgCreateTheFirstStorageConfiguration,
              action: widget.onCreate == null
                  ? null
                  : FilledButton.icon(
                      onPressed: widget.onCreate,
                      icon: const Icon(Icons.add, size: 18),
                      label: Text(appL10n().storPageEmptyCta),
                    ),
            )
          else
            ...[
              for (final config in _storageConfigs)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: StorageConfigCard(
                    config: config,
                    testing: _testingId == config['id']?.toString(),
                    onEdit: () => _editStorageConfig(config),
                    onSetDefault: config['is_default'] == false
                        ? () => _setAsDefault(config['id'])
                        : null,
                    onTestConnection: () => _testConnection(config['id'].toString()),
                    onDelete: () => _deleteConfig(config['id'].toString()),
                  ),
                ),
            ],
        ],
      ),
    );
  }

  Widget _messageCard(
    BuildContext context, {
    required IconData icon,
    required String title,
    required String body,
    Widget? action,
  }) {
    final theme = Theme.of(context);
    final hub = context.settingsHub;
    return Card(
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(hub.cardRadius),
        side: BorderSide(color: theme.colorScheme.outline.withValues(alpha: 0.18)),
      ),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 20, 16, 20),
        child: Column(
          children: [
            Icon(icon, size: 32, color: theme.colorScheme.primary),
            const SizedBox(height: 10),
            Text(title, textAlign: TextAlign.center, style: theme.textTheme.titleSmall),
            const SizedBox(height: 6),
            Text(
              body,
              textAlign: TextAlign.center,
              style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
            ),
            if (action != null) ...[
              const SizedBox(height: 14),
              action,
            ],
          ],
        ),
      ),
    );
  }
}
