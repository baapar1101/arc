import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../core/api_client.dart';
import '../../services/zohal_service.dart';
import '../../services/system_settings_service.dart';
import '../../services/currency_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

class ZohalSettingsPage extends StatefulWidget {
  const ZohalSettingsPage({super.key});

  @override
  State<ZohalSettingsPage> createState() => _ZohalSettingsPageState();
}

class _ZohalSettingsPageState extends State<ZohalSettingsPage> {
  final _formKey = GlobalKey<FormState>();
  late final ZohalService _zohalService;
  late final SystemSettingsService _systemSettingsService;
  late final CurrencyService _currencyService;

  bool _loading = true;
  bool _saving = false;
  String? _error;
  String? _walletCurrencyCode;
  String? _walletCurrencyTitle;

  final _apiKeyController = TextEditingController();
  final _baseUrlController = TextEditingController();
  final _lowBalanceThresholdController = TextEditingController();

  @override
  void initState() {
    super.initState();
    final api = ApiClient();
    _zohalService = ZohalService(api);
    _systemSettingsService = SystemSettingsService(api);
    _currencyService = CurrencyService(api);
    _load();
  }

  @override
  void dispose() {
    _apiKeyController.dispose();
    _baseUrlController.dispose();
    _lowBalanceThresholdController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final settings = await _zohalService.getSettings();
      final walletSettings = await _systemSettingsService.getWalletSettings();
      final currencies = await _currencyService.listCurrencies();
      
      final walletCurrencyCode = (walletSettings['wallet_base_currency_code'] ?? 'IRR').toString();
      final walletCurrency = currencies.firstWhere(
        (c) => (c['code'] ?? '').toString() == walletCurrencyCode,
        orElse: () => {'code': 'IRR', 'title': appL10n().currencyToman},
      );
      
      setState(() {
        _apiKeyController.text = (settings['api_key'] ?? '').toString();
        _baseUrlController.text = (settings['base_url'] ?? 'https://service.zohal.io/api/v0').toString();
        _lowBalanceThresholdController.text = (settings['low_balance_threshold'] ?? 10000).toString();
        _walletCurrencyCode = walletCurrencyCode;
        _walletCurrencyTitle = (walletCurrency['title'] ?? appL10n().currencyToman).toString();
      });
    } catch (e) {
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      setState(() => _loading = false);
    }
  }

  Future<void> _save() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;

    setState(() => _saving = true);
    try {
      await _zohalService.setSettings(
        apiKey: _apiKeyController.text.trim().isEmpty ? null : _apiKeyController.text.trim(),
        baseUrl: _baseUrlController.text.trim().isEmpty ? null : _baseUrlController.text.trim(),
        lowBalanceThreshold: double.tryParse(_lowBalanceThresholdController.text.trim()),
      );
      if (mounted) {
        SnackBarHelper.show(context, message: appL10n().saved);
        _load(); // Reload to get updated values
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: '${appL10n().aShareLinkSettingsPageCouldNotSave}: ${ErrorExtractor.forContext(e, context)}',
        );
      }
    } finally {
      if (mounted) {
        setState(() => _saving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return AdminCompactScaffold(
      title: appL10n().settingsZohalSettings,
      subtitle: appL10n().aZohalSettingsPageZohalConnectionAndKey,
      actions: [
        if (!_loading)
          IconButton(
            tooltip: appL10n().save,
            onPressed: _saving ? null : _save,
            icon: _saving
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.save_outlined, size: 20),
          ),
        if (!_loading)
          IconButton(
            icon: const Icon(Icons.refresh, size: 20),
            onPressed: _load,
            tooltip: appL10n().reload,
          ),
      ],
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(Icons.error_outline, size: 64, color: theme.colorScheme.error),
                      const SizedBox(height: 16),
                      Text(_error!, style: TextStyle(color: theme.colorScheme.error)),
                      const SizedBox(height: 16),
                      ElevatedButton.icon(
                        onPressed: _load,
                        icon: const Icon(Icons.refresh),
                        label: Text(appL10n().loanFacilityRetry),
                      ),
                    ],
                  ),
                )
              : SingleChildScrollView(
                  padding: context.settingsHub.pagePadding,
                  child: Form(
                    key: _formKey,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(16),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    Icon(Icons.key, color: theme.colorScheme.primary),
                                    const SizedBox(width: 8),
                                    Text(
                                      appL10n().notificationsFieldSmsApiKey,
                                      style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 16),
                                TextFormField(
                                  controller: _apiKeyController,
                                  decoration: InputDecoration(
                                    labelText: appL10n().aZohalSettingsPageZohalApiKey,
                                    border: const OutlineInputBorder(),
                                    isDense: true,
                                    prefixIcon: const Icon(Icons.vpn_key),
                                  ),
                                  obscureText: true,
                                  validator: (value) {
                                    if (value == null || value.trim().isEmpty) {
                                      return appL10n().aZohalSettingsPageApiKeyIsRequired;
                                    }
                                    return null;
                                  },
                                ),
                                const SizedBox(height: 8),
                                Text(
                                  appL10n().aZohalSettingsPageCopyTheKeyFromTheZohal,
                                  style: theme.textTheme.bodySmall?.copyWith(
                                    color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(height: 16),
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(16),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    Icon(Icons.link, color: theme.colorScheme.primary),
                                    const SizedBox(width: 8),
                                    Text(
                                      appL10n().aShareLinkSettingsPageBaseUrl,
                                      style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 16),
                                TextFormField(
                                  controller: _baseUrlController,
                                  decoration: InputDecoration(
                                    labelText: appL10n().aiVoiceAdminApiBaseUrl,
                                    hintText: 'https://service.zohal.io/api/v0',
                                    border: const OutlineInputBorder(),
                                    isDense: true,
                                    prefixIcon: const Icon(Icons.http),
                                  ),
                                  validator: (value) {
                                    if (value == null || value.trim().isEmpty) {
                                      return appL10n().aZohalSettingsPageBaseUrlIsRequired;
                                    }
                                    final uri = Uri.tryParse(value.trim());
                                    if (uri == null || !uri.hasAbsolutePath) {
                                      return appL10n().aZohalSettingsPageInvalidUrl;
                                    }
                                    return null;
                                  },
                                ),
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(height: 16),
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(16),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    Icon(Icons.warning_amber, color: theme.colorScheme.primary),
                                    const SizedBox(width: 8),
                                    Text(
                                      appL10n().aZohalSettingsPageLowBalanceThreshold,
                                      style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 16),
                                TextFormField(
                                  controller: _lowBalanceThresholdController,
                                  decoration: InputDecoration(
                                    labelText: appL10n().aZohalSettingsPageThreshold + ' (${_walletCurrencyTitle ?? appL10n().currencyToman})',
                                    hintText: '10000',
                                    border: const OutlineInputBorder(),
                                    prefixIcon: const Icon(Icons.account_balance_wallet),
                                  ),
                                  keyboardType: TextInputType.number,
                                  validator: (value) {
                                    if (value == null || value.trim().isEmpty) {
                                      return appL10n().aZohalSettingsPageThresholdIsRequired;
                                    }
                                    final num = double.tryParse(value.trim());
                                    if (num == null || num < 0) {
                                      return appL10n().aZohalSettingsPageInvalidValue;
                                    }
                                    return null;
                                  },
                                ),
                                const SizedBox(height: 8),
                                Text(
                                  appL10n().aZohalSettingsPageUsersAreWarnedWhenTheWallet,
                                  style: theme.textTheme.bodySmall?.copyWith(
                                    color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(height: 24),
                        FilledButton.icon(
                          onPressed: _saving ? null : _save,
                          icon: _saving
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : const Icon(Icons.save),
                          label: Text(_saving ? appL10n().aShareLinkSettingsPageSaving : appL10n().save),
                          style: FilledButton.styleFrom(
                            padding: const EdgeInsets.symmetric(vertical: 16),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
    );
  }
}

