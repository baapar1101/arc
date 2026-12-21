import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/ai_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/admin/grok_build_login_dialog.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

class AIProviderCredentialsAdminPage extends StatefulWidget {
  final bool embedded;
  const AIProviderCredentialsAdminPage({super.key, this.embedded = false});

  @override
  State<AIProviderCredentialsAdminPage> createState() =>
      _AIProviderCredentialsAdminPageState();
}

class _AIProviderCredentialsAdminPageState
    extends State<AIProviderCredentialsAdminPage> {
  late final AIService _aiService;
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _credentials = [];

  static const _providers = [
    ('openai', 'OpenAI'),
    ('anthropic', 'Anthropic'),
    ('local', 'Local / Ollama'),
    ('custom', 'Custom Gateway'),
    ('grok_build', 'Grok Build'),
  ];

  @override
  void initState() {
    super.initState();
    _aiService = AIService(ApiClient());
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final items = await _aiService.listAIProviderCredentials();
      if (!mounted) return;
      setState(() {
        _credentials = items;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.userMessage(e);
        _loading = false;
      });
    }
  }

  Map<String, dynamic>? _credFor(String provider) {
    for (final c in _credentials) {
      if (c['provider'] == provider) return c;
    }
    return null;
  }

  Future<void> _editCredential(String provider, String label) async {
    final existing = _credFor(provider);
    final apiKeyCtrl = TextEditingController();
    final baseUrlCtrl = TextEditingController(
      text: existing?['api_base_url']?.toString() ?? '',
    );
    final testModelCtrl = TextEditingController();
    bool isActive = existing?['is_active'] as bool? ?? true;
    bool fce = existing?['function_calling_enabled'] as bool? ?? true;

    await showGlassDialog<void>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: Text(appL10n().aAiProviderCredentialsAdminP0Credential('${label}')),
          content: SizedBox(
            width: 480,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: baseUrlCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: appL10n().aiVoiceAdminApiBaseUrl,
                    helperText: appL10n().aAiProviderCredentialsAdminOptionalForACustomGateway,
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: apiKeyCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: appL10n().notificationsFieldSmsApiKey,
                    helperText: existing?['api_key'] != null
                        ? appL10n().aAiProviderCredentialsAdminLeaveEmptyToKeepTheCurrent
                        : null,
                  ),
                  obscureText: true,
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: testModelCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: appL10n().aAiProviderCredentialsAdminTestModelOptional,
                  ),
                ),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text(appL10n().isActive),
                  value: isActive,
                  onChanged: (v) => setDialogState(() => isActive = v),
                ),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text(appL10n().aAiModelsAdminPageToolSupport),
                  value: fce,
                  onChanged: (v) => setDialogState(() => fce = v),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(appL10n().aiVoiceAdminCancel),
            ),
            OutlinedButton(
              onPressed: () async {
                try {
                  await _aiService.testAIProviderConnection(
                    provider,
                    model: testModelCtrl.text.trim().isEmpty ? null : testModelCtrl.text.trim(),
                  );
                  if (!context.mounted) return;
                  SnackBarHelper.show(context, message: appL10n().aAiProviderCredentialsAdminConnected);
                } catch (e) {
                  if (!context.mounted) return;
                  SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
                }
              },
              child: Text(appL10n().testConnection),
            ),
            FilledButton(
              onPressed: () async {
                try {
                  final payload = <String, dynamic>{
                    'display_name': label,
                    'api_base_url': baseUrlCtrl.text.trim().isEmpty ? null : baseUrlCtrl.text.trim(),
                    'is_active': isActive,
                    'function_calling_enabled': fce,
                  };
                  if (apiKeyCtrl.text.trim().isNotEmpty) {
                    payload['api_key'] = apiKeyCtrl.text.trim();
                  }
                  await _aiService.upsertAIProviderCredential(provider, payload);
                  if (!context.mounted) return;
                  Navigator.pop(context);
                  _load();
                } catch (e) {
                  if (!context.mounted) return;
                  SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
                }
              },
              child: Text(appL10n().save),
            ),
          ],
        ),
      ),
    );

    apiKeyCtrl.dispose();
    baseUrlCtrl.dispose();
    testModelCtrl.dispose();
  }

  Future<void> _syncFromConfig() async {
    try {
      await _aiService.syncAIProviderCredentialsFromConfig();
      if (!mounted) return;
      SnackBarHelper.show(context, message: appL10n().aAiProviderCredentialsAdminSyncedFromAiSettings);
      _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: aiHubAppBar(
        embedded: widget.embedded,
        title: Text(appL10n().aAiProviderCredentialsAdminProviderCredentials),
        actions: [
          IconButton(
            tooltip: appL10n().aAiProviderCredentialsAdminFillsACredentialOnlyWhenIt,
            icon: const Icon(Icons.sync, size: 20),
            onPressed: _syncFromConfig,
          ),
          IconButton(
            tooltip: appL10n().workflowRefresh,
            icon: const Icon(Icons.refresh, size: 20),
            onPressed: _load,
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : ListView(
                  padding: context.settingsHub.pagePadding,
                  children: [
                    Text(
                      appL10n().aAiProviderCredentialsAdminEachProviderKeepsItsOwnKey,
                      style: context.settingsHub.cardSubtitleStyle(
                        Theme.of(context).textTheme,
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: 8),
                    ..._providers.map((entry) {
                      final provider = entry.$1;
                      final label = entry.$2;
                      final cred = _credFor(provider);
                      final configured = cred != null && cred['api_key'] != null;
                      final active = cred?['is_active'] == true;
                      return Card(
                        margin: const EdgeInsets.only(bottom: 6),
                        child: ListTile(
                          dense: true,
                          leading: Icon(
                            configured ? Icons.vpn_key : Icons.vpn_key_off,
                            size: 18,
                            color: configured
                                ? Theme.of(context).colorScheme.primary
                                : Theme.of(context).colorScheme.outline,
                          ),
                          title: Text(
                            label,
                            style: context.settingsHub.cardTitleStyle(
                              Theme.of(context).textTheme,
                              color: Theme.of(context).colorScheme.onSurface,
                            ),
                          ),
                          subtitle: Text(
                            configured
                                ? '${appL10n().aAiProviderCredentialsAdminConfigured} · ${active ? appL10n().isActive : appL10n().authChannelUnavailable}'
                                : appL10n().ftpNotConfigured,
                          ),
                          trailing: provider == 'grok_build'
                              ? IconButton(
                                  tooltip: appL10n().grokBuildLoginTitle,
                                  icon: const Icon(Icons.login),
                                  onPressed: () async {
                                    final ok = await showGrokBuildLoginDialog(context);
                                    if (ok && mounted) _load();
                                  },
                                )
                              : Icon(
                                  Directionality.of(context) == TextDirection.rtl
                                      ? Icons.chevron_left
                                      : Icons.chevron_right,
                                  size: 18,
                                ),
                          onTap: () => _editCredential(provider, label),
                        ),
                      );
                    }),
                  ],
                ),
    );
  }
}
