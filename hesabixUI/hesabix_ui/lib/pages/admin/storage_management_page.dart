import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/widgets/admin/file_storage/storage_config_list_widget.dart';
import 'package:hesabix_ui/widgets/admin/file_storage/storage_config_form_dialog.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'admin_compact_scaffold.dart';

class AdminStorageManagementPage extends StatefulWidget {
  const AdminStorageManagementPage({super.key});

  @override
  State<AdminStorageManagementPage> createState() => _AdminStorageManagementPageState();
}

class _AdminStorageManagementPageState extends State<AdminStorageManagementPage> {
  final GlobalKey<StorageConfigListWidgetState> _listKey = GlobalKey<StorageConfigListWidgetState>();

  @override
  Widget build(BuildContext context) {
    final t = appL10n();

    return AdminCompactScaffold(
      title: t.storageManagement,
      subtitle: t.aStorageManagementPageFileLocationsAndShareLinks,
      actions: [
        IconButton(
          tooltip: t.reload,
          onPressed: () => _listKey.currentState?.loadStorageConfigs(),
          icon: const Icon(Icons.refresh, size: 20),
        ),
        IconButton(
          tooltip: t.addStorageConfig,
          onPressed: () => _showCreateDialog(context),
          icon: const Icon(Icons.add, size: 20),
        ),
      ],
      body: StorageConfigListWidget(
        key: _listKey,
        onCreate: () => _showCreateDialog(context),
      ),
    );
  }

  void _showCreateDialog(BuildContext context) {
    showDialog(
      context: context,
      builder: (dialogContext) => StorageConfigFormDialog(
        onSaved: () {
          _listKey.currentState?.loadStorageConfigs();
          if (context.mounted) {
            SnackBarHelper.showSuccess(context, message: appL10n().storageConfigCreated);
          }
        },
      ),
    );
  }
}
