import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/ai_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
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

    await showDialog<void>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: Text(AppLocalizations.of(context).aAiProviderCredentialsAdminP0Credential('${label}')),
          content: SizedBox(
            width: 480,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: baseUrlCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: AppLocalizations.of(context).aiVoiceAdminApiBaseUrl,
                    helperText: AppLocalizations.of(context).aAiProviderCredentialsAdminOptionalForACustomGateway,
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: apiKeyCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: AppLocalizations.of(context).notificationsFieldSmsApiKey,
                    helperText: existing?['api_key'] != null
                        ? AppLocalizations.of(context).aAiProviderCredentialsAdminLeaveEmptyToKeepTheCurrent
                        : null,
                  ),
                  obscureText: true,
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: testModelCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: AppLocalizations.of(context).aAiProviderCredentialsAdminTestModelOptional,
                  ),
                ),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text(AppLocalizations.of(context).isActive),
                  value: isActive,
                  onChanged: (v) => setDialogState(() => isActive = v),
                ),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text(AppLocalizations.of(context).aAiModelsAdminPageToolSupport),
                  value: fce,
                  onChanged: (v) => setDialogState(() => fce = v),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(AppLocalizations.of(context).aiVoiceAdminCancel),
            ),
            OutlinedButton(
              onPressed: () async {
                try {
                  await _aiService.testAIProviderConnection(
                    provider,
                    model: testModelCtrl.text.trim().isEmpty ? null : testModelCtrl.text.trim(),
                  );
                  if (!context.mounted) return;
                  SnackBarHelper.show(context, message: AppLocalizations.of(context).aAiProviderCredentialsAdminConnected);
                } catch (e) {
                  if (!context.mounted) return;
                  SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
                }
              },
              child: Text(AppLocalizations.of(context).testConnection),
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
              child: Text(AppLocalizations.of(context).save),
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
      SnackBarHelper.show(context, message: AppLocalizations.of(context).aAiProviderCredentialsAdminSyncedFromAiSettings);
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
        title: Text(AppLocalizations.of(context).aAiProviderCredentialsAdminProviderCredentials),
        actions: [
          IconButton(
            tooltip: AppLocalizations.of(context).aAiProviderCredentialsAdminFillsACredentialOnlyWhenIt,
            icon: const Icon(Icons.sync, size: 20),
            onPressed: _syncFromConfig,
          ),
          IconButton(
            tooltip: AppLocalizations.of(context).workflowRefresh,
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
                      AppLocalizations.of(context).aAiProviderCredentialsAdminEachProviderKeepsItsOwnKey,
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
                                ? '${AppLocalizations.of(context).aAiProviderCredentialsAdminConfigured} · ${active ? AppLocalizations.of(context).isActive : AppLocalizations.of(context).authChannelUnavailable}'
                                : AppLocalizations.of(context).ftpNotConfigured,
                          ),
                          trailing: Icon(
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
