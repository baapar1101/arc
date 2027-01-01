import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import 'package:hesabix_ui/theme/tokens/extensions.dart';

class StorageConfigCard extends StatelessWidget {
  final Map<String, dynamic> config;
  final VoidCallback? onEdit;
  final VoidCallback? onSetDefault;
  final VoidCallback? onTestConnection;
  final VoidCallback? onDelete;
  final bool testing;

  const StorageConfigCard({
    super.key,
    required this.config,
    this.onEdit,
    this.onSetDefault,
    this.onTestConnection,
    this.onDelete,
    this.testing = false,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = appL10n();
    final theme = Theme.of(context);
    final hub = context.settingsHub;
    final colorScheme = theme.colorScheme;
    final isDefault = config['is_default'] == true;
    final isActive = config['is_active'] == true;
    final storageType = (config['storage_type'] ?? 'unknown').toString();
    final accent = _accent(context, storageType);

    return Card(
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(hub.cardRadius),
        side: BorderSide(
          color: isDefault ? colorScheme.primary : colorScheme.outline.withValues(alpha: 0.18),
          width: isDefault ? 1.5 : 1,
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  padding: hub.cardIconPadding,
                  decoration: BoxDecoration(
                    color: accent.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(hub.cardIconRadius),
                  ),
                  child: Icon(_icon(storageType), color: accent, size: hub.cardIconSize),
                ),
                SizedBox(width: hub.cardIconGap),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        (config['name'] ?? '').toString(),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: hub.cardTitleStyle(theme.textTheme, color: colorScheme.onSurface),
                      ),
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 6,
                        runSpacing: 6,
                        children: [
                          _chip(context, _typeName(storageType), accent),
                          if (isDefault) _chip(context, l10n.reportTemplateDefaultBadge, colorScheme.primary),
                          _chip(
                            context,
                            isActive ? l10n.isActive : l10n.inactive,
                            isActive ? SemanticColorResolver.positive(context) : colorScheme.error,
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            _details(context),
            const SizedBox(height: 8),
            Wrap(
              spacing: 4,
              runSpacing: 4,
              children: [
                if (onTestConnection != null)
                  _action(
                    context,
                    icon: testing ? null : Icons.link,
                    label: testing ? l10n.adminStorageTestingConnection : l10n.adminStorageTestConnection,
                    onPressed: testing ? null : onTestConnection,
                    busy: testing,
                  ),
                if (onEdit != null)
                  _action(context, icon: Icons.edit_outlined, label: l10n.edit, onPressed: onEdit),
                if (onSetDefault != null)
                  _action(context, icon: Icons.star_outline, label: l10n.setAsDefault, onPressed: onSetDefault),
                if (onDelete != null)
                  _action(
                    context,
                    icon: Icons.delete_outline,
                    label: l10n.delete,
                    onPressed: onDelete,
                    destructive: true,
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _details(BuildContext context) {
    final data = (config['config_data'] as Map?)?.cast<String, dynamic>() ?? const <String, dynamic>{};
    final type = (config['storage_type'] ?? '').toString();
    final l10n = appL10n();
    final rows = <(IconData, String, String)>[];
    if (type == 'local') {
      rows.add((Icons.folder_outlined, l10n.adminStorageLocalBasePath, (data['base_path'] ?? '').toString()));
    } else if (type == 'ftp') {
      rows.add((Icons.dns_outlined, l10n.adminStorageFtpHostLabel, '${data['host'] ?? ''}:${data['port'] ?? 21}'));
      rows.add((Icons.person_outline, l10n.username, (data['username'] ?? '').toString()));
      rows.add((Icons.folder_outlined, l10n.adminStorageFtpDirectoryLabel, (data['directory'] ?? '/').toString()));
      rows.add((
        Icons.security_outlined,
        l10n.adminStorageFtpUseTlsTitle,
        data['use_tls'] == true ? l10n.storCardTlsEnabled : l10n.storCardTlsDisabled,
      ));
    } else if (type == 's3') {
      rows.add((Icons.link, l10n.adminStorageS3EndpointLabel, (data['endpoint_url'] ?? data['endpoint'] ?? '').toString()));
      rows.add((Icons.inventory_2_outlined, l10n.adminStorageS3BucketLabel, (data['bucket'] ?? '').toString()));
      rows.add((Icons.folder_outlined, l10n.adminStorageS3PrefixLabel, (data['prefix'] ?? '').toString()));
    } else {
      return Text(l10n.storCardUnknownStorageType);
    }

    return Wrap(
      spacing: 12,
      runSpacing: 8,
      children: [
        for (final row in rows)
          ConstrainedBox(
            constraints: const BoxConstraints(minWidth: 160, maxWidth: 320),
            child: Row(
              children: [
                Icon(row.$1, size: 16, color: Theme.of(context).colorScheme.onSurfaceVariant),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    '${row.$2}: ${row.$3}',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }

  Widget _chip(BuildContext context, String label, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        label,
        style: Theme.of(context).textTheme.labelSmall?.copyWith(
              color: color,
              fontWeight: FontWeight.w700,
            ),
      ),
    );
  }

  Widget _action(
    BuildContext context, {
    required String label,
    required VoidCallback? onPressed,
    IconData? icon,
    bool destructive = false,
    bool busy = false,
  }) {
    final color = destructive ? Theme.of(context).colorScheme.error : null;
    return TextButton.icon(
      onPressed: onPressed,
      icon: busy
          ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
          : Icon(icon, size: 18),
      label: Text(label),
      style: TextButton.styleFrom(foregroundColor: color, visualDensity: VisualDensity.compact),
    );
  }

  IconData _icon(String storageType) {
    switch (storageType) {
      case 'local':
        return Icons.folder_outlined;
      case 'ftp':
        return Icons.cloud_upload_outlined;
      case 's3':
        return Icons.cloud_outlined;
      default:
        return Icons.help_outline;
    }
  }

  Color _accent(BuildContext context, String storageType) {
    switch (storageType) {
      case 'local':
        return SemanticColorResolver.info(context);
      case 'ftp':
        return SemanticColorResolver.positive(context);
      case 's3':
        return Theme.of(context).colorScheme.primary;
      default:
        return Theme.of(context).colorScheme.outline;
    }
  }

  String _typeName(String storageType) {
    final l10n = appL10n();
    switch (storageType) {
      case 'local':
        return l10n.storCardLocalType;
      case 'ftp':
        return l10n.storCardFtpType;
      case 's3':
        return l10n.adminStorageS3Title;
      default:
        return l10n.storCardUnknownStorageType;
    }
  }
}
