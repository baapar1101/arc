import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:go_router/go_router.dart';

import '../../../core/api_client.dart';
import '../../../services/system_settings_service.dart';
import '../../../utils/error_extractor.dart';
import '../../../utils/snackbar_helper.dart';
import '../../../theme/tokens/extensions.dart';

/// همان کلید `share_link_public_app_url` در تنظیمات سیستم؛ برای لینک اشتراک فایل و کارت حساب.
class StorageShareLinkSettingsCard extends StatefulWidget {
  const StorageShareLinkSettingsCard({super.key});

  @override
  State<StorageShareLinkSettingsCard> createState() => _StorageShareLinkSettingsCardState();
}

class _StorageShareLinkSettingsCardState extends State<StorageShareLinkSettingsCard> {
  final _formKey = GlobalKey<FormState>();
  final _urlController = TextEditingController();
  late final SystemSettingsService _service;

  bool _loading = true;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _service = SystemSettingsService(ApiClient());
    _load();
  }

  @override
  void dispose() {
    _urlController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await _service.getShareLinkSettings();
      _urlController.text = (data['public_app_url'] ?? '').toString();
    } catch (e) {
      _error = ErrorExtractor.userMessage(e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _save() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _saving = true);
    try {
      await _service.updateShareLinkSettings(_urlController.text.trim());
      if (mounted) {
        SnackBarHelper.showSuccess(context, message: appL10n().storLinkPublicLinkUrlSaved);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: appL10n().docDlgErrorSavingP0(ErrorExtractor.forContext(e, context)));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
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
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 12),
        child: _loading
            ? const Padding(
                padding: EdgeInsets.symmetric(vertical: 16),
                child: Center(child: CircularProgressIndicator()),
              )
            : _error != null
                ? Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(_error!, style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error)),
                      const SizedBox(height: 8),
                      FilledButton.tonal(onPressed: _load, child: Text(appL10n().loanFacilityRetry)),
                    ],
                  )
                : Form(
                    key: _formKey,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Icon(Icons.public, size: 18, color: theme.colorScheme.primary),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                appL10n().storLinkAppUrlForPublicLinks,
                                style: hub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${appL10n().storLinkUsedForStorageFileSharesAnd}${appL10n().storLinkTheValueIsStoredInSystem}',
                          style: hub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _urlController,
                          decoration: InputDecoration(
                            labelText: appL10n().storLinkUrlLabel,
                            hintText: 'https://app.example.com',
                            prefixIcon: const Icon(Icons.link),
                            border: const OutlineInputBorder(),
                            isDense: true,
                          ),
                          validator: (value) {
                            final text = (value ?? '').trim();
                            if (text.isEmpty) return appL10n().aShareLinkSettingsPageUrlIsRequired;
                            final lower = text.toLowerCase();
                            if (!lower.startsWith('http://') && !lower.startsWith('https://')) {
                              return appL10n().storLinkUrlSchemeError;
                            }
                            if (lower.endsWith('/public')) {
                              return appL10n().storLinkDoNotWriteThePublicSuffix;
                            }
                            return null;
                          },
                        ),
                        const SizedBox(height: 12),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            FilledButton.icon(
                              onPressed: _saving ? null : _save,
                              icon: _saving
                                  ? const SizedBox(
                                      width: 16,
                                      height: 16,
                                      child: CircularProgressIndicator(strokeWidth: 2),
                                    )
                                  : const Icon(Icons.save_outlined, size: 18),
                              label: Text(_saving ? appL10n().saving : appL10n().save),
                            ),
                            OutlinedButton.icon(
                              onPressed: () => context.go('/user/profile/system-settings/share-links'),
                              icon: const Icon(Icons.open_in_new, size: 18),
                              label: Text(appL10n().storLinkFullLinkSettingsPage),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
      ),
    );
  }
}
