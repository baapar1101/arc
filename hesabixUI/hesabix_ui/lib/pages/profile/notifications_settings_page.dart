import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/config/brand_config.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../core/api_client.dart';
import '../../services/in_app_notification_preferences_controller.dart';
import '../../services/notifications_service.dart';
import '../../services/admin_system_settings_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/in_app_notification_behavior_section.dart';
import '../admin/admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

enum NotificationsSettingsScope { personal, systemChannels }

class NotificationsSettingsPage extends StatefulWidget {
  final NotificationsSettingsScope scope;

  const NotificationsSettingsPage({
    super.key,
    this.scope = NotificationsSettingsScope.personal,
  });

  @override
  State<NotificationsSettingsPage> createState() =>
      _NotificationsSettingsPageState();
}

class _NotificationsSettingsPageState extends State<NotificationsSettingsPage> {
  final _svc = NotificationsService(ApiClient());
  final _adminSvc = AdminSystemSettingsService(ApiClient());
  bool _loading = true;
  String? _error;
  bool _telegram = true;
  bool _bale = true;
  bool _email = true;
  bool _sms = true;
  bool _inapp = true;
  InAppAlertMode _inappAlertMode = InAppAlertMode.normal;
  bool _inappSoundEnabled = true;
  String _inappSoundAssetId = 'default';
  bool _saving = false;
  // Admin advanced config
  final _tgTokenCtrl = TextEditingController();
  final _tgUsernameCtrl = TextEditingController();
  final _tgWebhookSecretCtrl = TextEditingController();
  final _tgSecretHeaderCtrl = TextEditingController();
  final _tgProxyBaseUrlCtrl = TextEditingController();
  final _tgProxyApiKeyCtrl = TextEditingController();
  final _tgLocalProxyCtrl = TextEditingController(text: 'http://127.0.0.1:10809');
  final _baleTokenCtrl = TextEditingController();
  final _baleUsernameCtrl = TextEditingController();
  final _baleWebhookSecretCtrl = TextEditingController();
  final _smsProviderCtrl = TextEditingController();
  final _smsApiKeyCtrl = TextEditingController();
  final _payamKeyCtrl = TextEditingController();
  final _payamSenderCtrl = TextEditingController();
  final _smsSenderCtrl = TextEditingController();
  final _smsUsernameCtrl = TextEditingController();
  final _smsPasswordCtrl = TextEditingController();
  bool _smsIsFlash = false;
  String? _selectedSmsProvider;
  bool _smsProviderIsCustom = false;

  // لیست provider های از پیش تعریف شده
  static const List<String> _predefinedSmsProviders = [
    'behinsms',
    'sunwaysms',
    'payamresan',
  ];

  /// نام‌های قدیمی که به همان provider نگاشت می‌شوند (سازگاری با تنظیمات ذخیره‌شده)
  static const Map<String, String> _smsProviderAliases = {
    'behin_sms': 'behinsms',
    'sunway_sms': 'sunwaysms',
  };

  static String _normalizeSmsProviderName(String name) =>
      _smsProviderAliases[name] ?? name;
  static const String _customProviderValue = '__custom__';
  bool _adminLoading = true;
  bool _adminSaving = false;
  bool _webhookRegistering = false;
  bool? _webhookLastOk;
  String? _webhookLastMessage;
  String? _webhookLastUrl;
  bool _baleWebhookRegistering = false;
  bool? _baleWebhookLastOk;
  String? _baleWebhookLastMessage;
  String? _baleWebhookLastUrl;
  static const _outboundIntermediary = 'intermediary';
  static const _outboundLocalProxy = 'local_proxy';
  static const _outboundDirect = 'direct';
  String _tgOutboundMode = _outboundIntermediary;
  bool _isAdmin = false;
  bool _inappRetentionEnabled = false;
  final _inappRetentionDaysCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _checkAdminAccess();
    _load();
  }

  void _checkAdminAccess() {
    final authStore = ApiClient.getAuthStore();
    if (authStore != null) {
      _isAdmin =
          authStore.isSuperAdmin ||
          authStore.hasAppPermission('system_settings');
    }
  }

  @override
  void dispose() {
    _tgTokenCtrl.dispose();
    _tgUsernameCtrl.dispose();
    _tgWebhookSecretCtrl.dispose();
    _tgSecretHeaderCtrl.dispose();
    _tgProxyBaseUrlCtrl.dispose();
    _tgProxyApiKeyCtrl.dispose();
    _tgLocalProxyCtrl.dispose();
    _baleTokenCtrl.dispose();
    _baleUsernameCtrl.dispose();
    _baleWebhookSecretCtrl.dispose();
    _smsProviderCtrl.dispose();
    _smsApiKeyCtrl.dispose();
    _payamKeyCtrl.dispose();
    _payamSenderCtrl.dispose();
    _smsSenderCtrl.dispose();
    _smsUsernameCtrl.dispose();
    _smsPasswordCtrl.dispose();
    _inappRetentionDaysCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      setState(() {
        _loading = true;
        _error = null;
      });
      final s = await _svc.getSettings();
      bool proxyEnabled = false;
      if (widget.scope == NotificationsSettingsScope.systemChannels && _isAdmin) {
      try {
        final admin = await _adminSvc.getNotificationsConfig();
        _tgTokenCtrl.text = '${admin['telegram_bot_token'] ?? ''}';
        _tgUsernameCtrl.text = '${admin['telegram_bot_username'] ?? ''}';
        _tgWebhookSecretCtrl.text = '${admin['telegram_webhook_secret'] ?? ''}';
        _tgSecretHeaderCtrl.text = '${admin['telegram_secret_header'] ?? ''}';
        _tgProxyBaseUrlCtrl.text = '${admin['telegram_proxy_base_url'] ?? ''}';
        _tgProxyApiKeyCtrl.text = '${admin['telegram_proxy_api_key'] ?? ''}';
        proxyEnabled = (admin['telegram_proxy_enabled'] ?? false) == true;
        final rawMode = '${admin['telegram_outbound_mode'] ?? ''}'.trim();
        if (rawMode == _outboundLocalProxy || rawMode == _outboundDirect || rawMode == _outboundIntermediary) {
          _tgOutboundMode = rawMode;
        } else {
          _tgOutboundMode = proxyEnabled ? _outboundIntermediary : _outboundDirect;
        }
        final localUrl = '${admin['telegram_local_proxy_url'] ?? ''}'.trim();
        _tgLocalProxyCtrl.text = localUrl.isEmpty ? 'http://127.0.0.1:10809' : localUrl;
        _baleTokenCtrl.text = '${admin['bale_bot_token'] ?? ''}';
        _baleUsernameCtrl.text = '${admin['bale_bot_username'] ?? ''}';
        _baleWebhookSecretCtrl.text = '${admin['bale_webhook_secret'] ?? ''}';
        final providerName = _normalizeSmsProviderName(
          '${admin['sms_provider_name'] ?? ''}'.trim(),
        );
        _smsApiKeyCtrl.text = '${admin['sms_api_key'] ?? ''}';
        _payamKeyCtrl.text = '${admin['sms_payamresan_api_key'] ?? ''}';
        _payamSenderCtrl.text = '${admin['sms_payamresan_sender'] ?? ''}';
        _smsSenderCtrl.text = '${admin['sms_sender'] ?? ''}';
        _smsUsernameCtrl.text = '${admin['sms_provider_username'] ?? ''}';
        _smsPasswordCtrl.text = '${admin['sms_provider_password'] ?? ''}';
        _smsIsFlash = (admin['sms_is_flash'] ?? false) == true;

        // بررسی اینکه provider در لیست از پیش تعریف شده است یا نه
        if (providerName.isNotEmpty &&
            _predefinedSmsProviders.contains(providerName)) {
          _selectedSmsProvider = providerName;
          _smsProviderIsCustom = false;
          _smsProviderCtrl.text = '';
        } else if (providerName.isNotEmpty) {
          _selectedSmsProvider = _customProviderValue;
          _smsProviderIsCustom = true;
          _smsProviderCtrl.text = providerName;
        } else {
          _selectedSmsProvider = null;
          _smsProviderIsCustom = false;
          _smsProviderCtrl.text = '';
        }
        _inappRetentionEnabled =
            (admin['inapp_read_retention_enabled'] ?? false) == true;
        final rd = admin['inapp_read_retention_days'];
        _inappRetentionDaysCtrl.text =
            '${rd is int ? rd : int.tryParse('$rd') ?? 0}';
      } catch (_) {}
      }
      if (!mounted) return;
      setState(() {
        _telegram = (s['telegram_enabled'] ?? true) == true;
        _bale = (s['bale_enabled'] ?? true) == true;
        _email = (s['email_enabled'] ?? true) == true;
        _sms = (s['sms_enabled'] ?? true) == true;
        _inapp = (s['inapp_enabled'] ?? true) == true;
        _inappAlertMode = inAppAlertModeFromApi(
          s['inapp_alert_mode']?.toString(),
        );
        _inappSoundEnabled = (s['inapp_sound_enabled'] ?? true) == true;
        _inappSoundAssetId = '${s['inapp_sound_asset_id'] ?? 'default'}';
        _loading = false;
        _adminLoading = false;
      });
      InAppNotificationPreferencesController.instance.applyFromSettingsMap(s);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
        _adminLoading = false;
      });
    }
  }

  static const String _defaultRealtimeEndpoint =
      'wss://api.hesabix.com/ws/notifications';

  Future<void> _save(AppLocalizations t) async {
    setState(() => _saving = true);
    try {
      await _svc.updateSettings(
        telegramEnabled: _telegram,
        baleEnabled: _bale,
        emailEnabled: _email,
        smsEnabled: _sms,
        inappEnabled: _inapp,
        inappAlertMode: inAppAlertModeToApi(_inappAlertMode),
        inappSoundEnabled: _inappSoundEnabled,
        inappSoundAssetId: _inappSoundAssetId,
      );
      if (!mounted) return;
      InAppNotificationPreferencesController.instance.applyFromSettingsMap({
        'inapp_alert_mode': inAppAlertModeToApi(_inappAlertMode),
        'inapp_sound_enabled': _inappSoundEnabled,
        'inapp_sound_asset_id': _inappSoundAssetId,
      });
      SnackBarHelper.show(context, message: t.notificationsSaveSuccess);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message:
            '${t.notificationsSaveError}\n${ErrorExtractor.forContext(e, context)}',
      );
    } finally {
      if (!mounted) return;
      setState(() => _saving = false);
    }
  }

  Future<void> _testChannel(
    String channel,
    String channelLabel,
    AppLocalizations t,
  ) async {
    try {
      await _svc.sendTest(channel);
      if (!mounted) return;
      SnackBarHelper.show(
        context,
        message: t.notificationsTestSuccess(channelLabel),
      );
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: '${t.notificationsTestError(channelLabel)}',
      );
    }
  }

  Future<void> _saveAdvanced(AppLocalizations t) async {
    setState(() => _adminSaving = true);
    try {
      await _adminSvc.putNotificationsConfig(_collectAdvancedPayload());
      if (!mounted) return;
      SnackBarHelper.show(context, message: t.notificationsAdvancedSaveSuccess);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message:
            '${t.notificationsAdvancedSaveError}\n${ErrorExtractor.forContext(e, context)}',
      );
    } finally {
      if (!mounted) return;
      setState(() => _adminSaving = false);
    }
  }

  Future<void> _registerTelegramWebhook(AppLocalizations t) async {
    setState(() => _webhookRegistering = true);
    try {
      final res = await _adminSvc.registerTelegramWebhook();
      final ok = (res['ok'] ?? false) == true;
      final description = res['description']?.toString();
      final webhookUrl = res['webhook_url']?.toString();
      if (!mounted) return;
      setState(() {
        _webhookLastOk = ok;
        _webhookLastMessage = description?.isNotEmpty == true
            ? description
            : null;
        _webhookLastUrl = webhookUrl;
      });
      if (ok) {
        SnackBarHelper.show(
          context,
          message: t.notificationsTelegramConnectionSuccess,
        );
      } else {
        final msg = description?.isNotEmpty == true
            ? description!
            : t.notificationsTelegramConnectionError;
        SnackBarHelper.showError(context, message: msg);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _webhookLastOk = false;
        _webhookLastMessage = ErrorExtractor.userMessage(e);
      });
      SnackBarHelper.showError(
        context,
        message:
            '${t.notificationsTelegramConnectionError}\n${ErrorExtractor.forContext(e, context)}',
      );
    } finally {
      if (!mounted) return;
      setState(() => _webhookRegistering = false);
    }
  }

  Future<void> _registerBaleWebhook(AppLocalizations t) async {
    setState(() => _baleWebhookRegistering = true);
    try {
      final res = await _adminSvc.registerBaleWebhook();
      final ok = (res['ok'] ?? false) == true;
      final description = res['description']?.toString();
      final webhookUrl = res['webhook_url']?.toString();
      if (!mounted) return;
      setState(() {
        _baleWebhookLastOk = ok;
        _baleWebhookLastMessage = description?.isNotEmpty == true
            ? description
            : null;
        _baleWebhookLastUrl = webhookUrl;
      });
      if (ok) {
        SnackBarHelper.show(
          context,
          message: t.notificationsBaleConnectionSuccess,
        );
      } else {
        final msg = description?.isNotEmpty == true
            ? description!
            : t.notificationsBaleConnectionError;
        SnackBarHelper.showError(context, message: msg);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _baleWebhookLastOk = false;
        _baleWebhookLastMessage = ErrorExtractor.userMessage(e);
      });
      SnackBarHelper.showError(
        context,
        message:
            '${t.notificationsBaleConnectionError}\n${ErrorExtractor.forContext(e, context)}',
      );
    } finally {
      if (!mounted) return;
      setState(() => _baleWebhookRegistering = false);
    }
  }

  Map<String, dynamic> _collectAdvancedPayload() {
    // تعیین نام provider: اگر custom است از TextField، وگرنه از dropdown
    String providerName = '';
    if (_selectedSmsProvider == _customProviderValue) {
      providerName = _smsProviderCtrl.text.trim();
    } else if (_selectedSmsProvider != null) {
      providerName = _selectedSmsProvider!;
    }

    return {
      'telegram_bot_token': _tgTokenCtrl.text.trim(),
      'telegram_bot_username': _tgUsernameCtrl.text.trim(),
      'telegram_webhook_secret': _tgWebhookSecretCtrl.text.trim(),
      'telegram_secret_header': _tgSecretHeaderCtrl.text.trim(),
      'telegram_outbound_mode': _tgOutboundMode,
      'telegram_proxy_enabled': _tgOutboundMode == _outboundIntermediary,
      'telegram_proxy_base_url': _tgProxyBaseUrlCtrl.text.trim(),
      'telegram_proxy_api_key': _tgProxyApiKeyCtrl.text.trim(),
      'telegram_local_proxy_url': _tgLocalProxyCtrl.text.trim(),
      'bale_bot_token': _baleTokenCtrl.text.trim(),
      'bale_bot_username': _baleUsernameCtrl.text.trim(),
      'bale_webhook_secret': _baleWebhookSecretCtrl.text.trim(),
      'sms_provider_name': providerName,
      'sms_payamresan_api_key': _payamKeyCtrl.text.trim(),
      'sms_payamresan_sender': _payamSenderCtrl.text.trim(),
      'sms_api_key': _smsApiKeyCtrl.text.trim(),
      'sms_sender': _smsSenderCtrl.text.trim(),
      'sms_provider_username': _smsUsernameCtrl.text.trim(),
      'sms_provider_password': _smsPasswordCtrl.text.trim(),
      'sms_is_flash': _smsIsFlash,
      'inapp_read_retention_enabled': _inappRetentionEnabled,
      'inapp_read_retention_days':
          int.tryParse(_inappRetentionDaysCtrl.text.trim()) ?? 0,
    };
  }

  Future<void> _copyToClipboard(
    String value,
    String confirmationMessage,
  ) async {
    await Clipboard.setData(ClipboardData(text: value));
    if (!mounted) return;
    SnackBarHelper.show(context, message: confirmationMessage);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final t = appL10n();

    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.error_outline, size: 56),
            const SizedBox(height: 8),
            Text('${t.dataLoadingError}\n$_error', textAlign: TextAlign.center),
            const SizedBox(height: 8),
            OutlinedButton(onPressed: _load, child: Text(t.retry)),
          ],
        ),
      );
    }


    final page = SingleChildScrollView(
      padding: widget.scope == NotificationsSettingsScope.systemChannels
          ? context.settingsHub.pagePadding
          : const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: widget.scope == NotificationsSettingsScope.systemChannels
            ? [
                _buildTelegramAdvancedSection(t, theme, colorScheme),
                _buildBaleAdvancedSection(t, theme, colorScheme),
                _buildSmsAdvancedSection(t, theme, colorScheme),
                _buildInappRetentionSection(t, theme, colorScheme),
              ]
            : [
          _buildHeader(t, theme, colorScheme),
          const SizedBox(height: 16),
          _buildTelegramCard(t, theme, colorScheme),
          const SizedBox(height: 16),
          _buildBaleCard(t, theme, colorScheme),
          const SizedBox(height: 16),
          _buildEmailCard(t, theme, colorScheme),
          const SizedBox(height: 16),
          _buildSmsCard(t, theme, colorScheme),
          const SizedBox(height: 16),
          _buildInAppCard(t, theme, colorScheme),
          const SizedBox(height: 16),
          _buildRealtimeCard(t, theme, colorScheme, _defaultRealtimeEndpoint),
          const SizedBox(height: 24),
        ],
      ),
    );
    if (widget.scope == NotificationsSettingsScope.systemChannels) {
      return AdminCompactScaffold(
        title: appL10n().systemAdminNotificationChannelsTitle,
        subtitle: appL10n().aNotificationsSettingsPageBotTokensWebhooksAndSmsPersonal,
        body: page,
      );
    }
    return page;
  }

  Widget _buildHeader(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                t.notificationsSettingsTitle,
                style: theme.textTheme.headlineSmall?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                t.notificationsSettingsSubtitle,
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(width: 16),
        FilledButton.icon(
          onPressed: _saving ? null : () => _save(t),
          icon: _saving
              ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.save_outlined),
          label: Text(t.save),
        ),
      ],
    );
  }

  Widget _buildTelegramCard(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Card(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SwitchListTile.adaptive(
            value: _telegram,
            onChanged: (v) => setState(() => _telegram = v),
            title: Text(t.notificationsChannelTelegram),
            subtitle: Text(t.notificationsChannelTelegramDescription),
            secondary: Icon(
              Icons.telegram,
              color: _telegram
                  ? colorScheme.primary
                  : colorScheme.onSurfaceVariant,
            ),
            activeColor: colorScheme.primary,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 8,
            ),
          ),
          if (_telegram) ...[
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // دکمه تست
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      onPressed: () => _testChannel(
                        'telegram',
                        t.notificationsChannelTelegram,
                        t,
                      ),
                      icon: const Icon(Icons.send_outlined, size: 20),
                      label: Text(
                        t.notificationsTestButton(
                          t.notificationsChannelTelegram,
                        ),
                      ),
                    ),
                  ),
                  // تنظیمات پیشرفته ادمین
                  if (widget.scope == NotificationsSettingsScope.systemChannels && _isAdmin) ...[
                    const SizedBox(height: 24),
                    _buildTelegramAdvancedSection(t, theme, colorScheme),
                  ],
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildBaleCard(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Card(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SwitchListTile.adaptive(
            value: _bale,
            onChanged: (v) => setState(() => _bale = v),
            title: Text(t.notificationsChannelBale),
            subtitle: Text(t.notificationsChannelBaleDescription),
            secondary: Icon(
              Icons.chat_bubble_outline,
              color: _bale ? colorScheme.primary : colorScheme.onSurfaceVariant,
            ),
            activeColor: colorScheme.primary,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 8,
            ),
          ),
          if (_bale) ...[
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      onPressed: () =>
                          _testChannel('bale', t.notificationsChannelBale, t),
                      icon: const Icon(Icons.send_outlined, size: 20),
                      label: Text(
                        t.notificationsTestButton(t.notificationsChannelBale),
                      ),
                    ),
                  ),
                  if (widget.scope == NotificationsSettingsScope.systemChannels && _isAdmin) ...[
                    const SizedBox(height: 24),
                    _buildBaleAdvancedSection(t, theme, colorScheme),
                  ],
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildEmailCard(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Card(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SwitchListTile.adaptive(
            value: _email,
            onChanged: (v) => setState(() => _email = v),
            title: Text(t.notificationsChannelEmail),
            subtitle: Text(t.notificationsChannelEmailDescription),
            secondary: Icon(
              Icons.email_outlined,
              color: _email
                  ? colorScheme.primary
                  : colorScheme.onSurfaceVariant,
            ),
            activeColor: colorScheme.primary,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 8,
            ),
          ),
          if (_email) ...[
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.all(16),
              child: SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: () =>
                      _testChannel('email', t.notificationsChannelEmail, t),
                  icon: const Icon(Icons.send_outlined, size: 20),
                  label: Text(
                    t.notificationsTestButton(t.notificationsChannelEmail),
                  ),
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildSmsCard(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Card(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SwitchListTile.adaptive(
            value: _sms,
            onChanged: (v) => setState(() => _sms = v),
            title: Text(t.notificationsChannelSms),
            subtitle: Text(t.notificationsChannelSmsDescription),
            secondary: Icon(
              Icons.sms_outlined,
              color: _sms ? colorScheme.primary : colorScheme.onSurfaceVariant,
            ),
            activeColor: colorScheme.primary,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 8,
            ),
          ),
          if (_sms) ...[
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // دکمه تست
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      onPressed: () =>
                          _testChannel('sms', t.notificationsChannelSms, t),
                      icon: const Icon(Icons.send_outlined, size: 20),
                      label: Text(
                        t.notificationsTestButton(t.notificationsChannelSms),
                      ),
                    ),
                  ),
                  // تنظیمات پیشرفته ادمین
                  if (widget.scope == NotificationsSettingsScope.systemChannels && _isAdmin) ...[
                    const SizedBox(height: 24),
                    _buildSmsAdvancedSection(t, theme, colorScheme),
                  ],
                ],
              ),
            ),
          ],
          // Platform provider configuration is independent of the operator's
          // personal SMS notification preference.
          if (_isAdmin) ...[
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.all(16),
              child: _buildSmsAdvancedSection(t, theme, colorScheme),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildInAppCard(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Card(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SwitchListTile.adaptive(
            value: _inapp,
            onChanged: (v) => setState(() => _inapp = v),
            title: Text(t.notificationsChannelInApp),
            subtitle: Text(t.branded(t.notificationsChannelInAppDescription)),
            secondary: Icon(
              Icons.notifications_active_outlined,
              color: _inapp
                  ? colorScheme.primary
                  : colorScheme.onSurfaceVariant,
            ),
            activeColor: colorScheme.primary,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 8,
            ),
          ),
          if (_inapp) ...[
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      onPressed: () =>
                          _testChannel('inapp', t.notificationsChannelInApp, t),
                      icon: const Icon(Icons.send_outlined, size: 20),
                      label: Text(
                        t.notificationsTestButton(t.notificationsChannelInApp),
                      ),
                    ),
                  ),
                  InAppNotificationBehaviorSection(
                    enabled: _inapp,
                    alertMode: _inappAlertMode,
                    soundEnabled: _inappSoundEnabled,
                    soundAssetId: _inappSoundAssetId,
                    onAlertModeChanged: (m) =>
                        setState(() => _inappAlertMode = m),
                    onSoundEnabledChanged: (v) =>
                        setState(() => _inappSoundEnabled = v),
                    onSoundAssetChanged: (id) =>
                        setState(() => _inappSoundAssetId = id),
                  ),
                  if (widget.scope == NotificationsSettingsScope.systemChannels && _isAdmin) ...[
                    const SizedBox(height: 24),
                    _buildInappRetentionSection(t, theme, colorScheme),
                  ],
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildInappRetentionSection(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Theme(
      data: theme.copyWith(dividerColor: Colors.transparent),
      child: ExpansionTile(
        leading: Icon(
          Icons.admin_panel_settings_outlined,
          color: colorScheme.primary,
        ),
        title: Text(
          t.notificationsInappRetentionTitle,
          style: theme.textTheme.titleSmall?.copyWith(
            fontWeight: FontWeight.w600,
          ),
        ),
        subtitle: Text(
          t.notificationsInappRetentionSubtitle,
          style: theme.textTheme.bodySmall?.copyWith(
            color: colorScheme.onSurfaceVariant,
          ),
        ),
        childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        children: [
          if (_adminLoading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Center(child: CircularProgressIndicator()),
            )
          else ...[
            SwitchListTile.adaptive(
              contentPadding: EdgeInsets.zero,
              value: _inappRetentionEnabled,
              onChanged: (v) => setState(() => _inappRetentionEnabled = v),
              title: Text(t.notificationsInappRetentionEnabled),
            ),
            TextField(
              controller: _inappRetentionDaysCtrl,
              keyboardType: TextInputType.number,
              decoration: InputDecoration(
                labelText: t.notificationsInappRetentionDays,
                border: const OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 16),
            Text(
              t.notificationsAdvancedRestartHint,
              style: theme.textTheme.bodySmall?.copyWith(
                color: colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 16),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: FilledButton.icon(
                onPressed: _adminSaving ? null : () => _saveAdvanced(t),
                icon: _adminSaving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.save_outlined),
                label: Text(t.notificationsAdvancedSave),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildTelegramAdvancedSection(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Theme(
      data: theme.copyWith(dividerColor: Colors.transparent),
      child: ExpansionTile(
        leading: Icon(
          Icons.admin_panel_settings_outlined,
          color: colorScheme.primary,
        ),
        title: Text(
          appL10n().aNotificationsSettingsPageAdvancedTelegram,
          style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
        ),
        subtitle: Text(
          appL10n().aNotificationsSettingsPageBotTokenUsernameAndWebhook,
          style: theme.textTheme.bodySmall?.copyWith(color: colorScheme.onSurfaceVariant),
        ),
        childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        children: [
          if (_adminLoading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Center(child: CircularProgressIndicator()),
            )
          else ...[
            Column(
              children: [
                _buildCredentialField(_tgTokenCtrl, t.notificationsFieldTelegramToken, helper: t.notificationsFieldTelegramTokenHint, secret: true),
                const SizedBox(height: 12),
                _buildCredentialField(
                  _tgUsernameCtrl,
                  t.notificationsFieldTelegramUsername,
                ),
                const SizedBox(height: 12),
                _buildCredentialField(_tgWebhookSecretCtrl, t.notificationsFieldTelegramWebhookSecret, helper: t.notificationsFieldTelegramWebhookSecretHint, secret: true),
                const SizedBox(height: 12),
                _buildCredentialField(_tgSecretHeaderCtrl, t.notificationsFieldTelegramSecretHeader, secret: true),
              ],
            ),
            const SizedBox(height: 12),
            _buildWebhookControls(t, theme, colorScheme),
            const SizedBox(height: 24),
            _buildProxySection(t, theme, colorScheme),
            const SizedBox(height: 16),
            Text(
              t.notificationsAdvancedRestartHint,
              style: theme.textTheme.bodySmall?.copyWith(
                color: colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 16),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: FilledButton.icon(
                onPressed: _adminSaving ? null : () => _saveAdvanced(t),
                icon: _adminSaving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.save_outlined),
                label: Text(t.notificationsAdvancedSave),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildBaleAdvancedSection(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Theme(
      data: theme.copyWith(dividerColor: Colors.transparent),
      child: ExpansionTile(
        leading: Icon(
          Icons.admin_panel_settings_outlined,
          color: colorScheme.primary,
        ),
        title: Text(
          t.notificationsBaleAdvancedTitle,
          style: theme.textTheme.titleSmall?.copyWith(
            fontWeight: FontWeight.w600,
          ),
        ),
        subtitle: Text(
          t.notificationsBaleAdvancedSubtitle,
          style: theme.textTheme.bodySmall?.copyWith(
            color: colorScheme.onSurfaceVariant,
          ),
        ),
        childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        children: [
          if (_adminLoading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Center(child: CircularProgressIndicator()),
            )
          else ...[
            Column(
              children: [
                _buildCredentialField(_baleTokenCtrl, t.notificationsFieldBaleToken, helper: t.notificationsFieldBaleTokenHint, secret: true),
                const SizedBox(height: 12),
                _buildCredentialField(
                  _baleUsernameCtrl,
                  t.notificationsFieldBaleUsername,
                ),
                const SizedBox(height: 12),
                _buildCredentialField(_baleWebhookSecretCtrl, t.notificationsFieldBaleWebhookSecret, secret: true),
              ],
            ),
            const SizedBox(height: 16),
            _buildBaleWebhookControls(t, theme, colorScheme),
            const SizedBox(height: 16),
            Text(
              t.notificationsAdvancedRestartHint,
              style: theme.textTheme.bodySmall?.copyWith(
                color: colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 16),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: FilledButton.icon(
                onPressed: _adminSaving ? null : () => _saveAdvanced(t),
                icon: _adminSaving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.save_outlined),
                label: Text(t.notificationsAdvancedSave),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildSmsAdvancedSection(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    return Theme(
      data: theme.copyWith(dividerColor: Colors.transparent),
      child: ExpansionTile(
        leading: Icon(
          Icons.admin_panel_settings_outlined,
          color: colorScheme.primary,
        ),
        title: Text(
          appL10n().aNotificationsSettingsPageAdvancedSms,
          style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
        ),
        subtitle: Text(
          appL10n().aNotificationsSettingsPageProviderKeyAndSender,
          style: theme.textTheme.bodySmall?.copyWith(color: colorScheme.onSurfaceVariant),
        ),
        childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        children: [
          if (_adminLoading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Center(child: CircularProgressIndicator()),
            )
          else ...[
            Column(
              children: [
                // Dropdown برای انتخاب Provider
                DropdownButtonFormField<String>(
                  value: _selectedSmsProvider,
                  decoration: InputDecoration(
                    labelText: t.notificationsFieldSmsProvider,
                    helperText: appL10n().aNotificationsSettingsPagePickFromTheListOrType,
                    border: const OutlineInputBorder(),
                  ),
                  items: [
                    ..._predefinedSmsProviders.map((provider) => DropdownMenuItem(
                      value: provider,
                      child: Text(provider),
                    )),
                    DropdownMenuItem(
                      value: _customProviderValue,
                      child: Text(appL10n().other),
                    ),
                  ],
                  onChanged: (value) {
                    setState(() {
                      _selectedSmsProvider = value;
                      _smsProviderIsCustom = (value == _customProviderValue);
                      if (!_smsProviderIsCustom) {
                        _smsProviderCtrl.text = '';
                      }
                    });
                  },
                ),
                // TextField برای Custom Provider
                if (_smsProviderIsCustom) ...[
                  const SizedBox(height: 12),
                  _buildCredentialField(
                    _smsProviderCtrl,
                    'نام Provider (Custom)',
                    helper: 'نام provider دلخواه را وارد کنید',
                  ),
                ],
                const SizedBox(height: 12),
                if (_selectedSmsProvider == 'payamresan') ...[
                  const Text(
                    'پیام‌رسان UAPI v4 — ارسال عادی و پیام‌های احراز هویت از مسیر مشترک؛ بدون تغییر پنل‌های دیگر. در خطای مهلت پاسخ، ارسال دوباره خودکار نمی‌شود.',
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _payamKeyCtrl,
                    obscureText: true,
                    enableSuggestions: false,
                    autocorrect: false,
                    decoration: const InputDecoration(
                      labelText: 'کلید API پیام‌رسان',
                      helperText:
                          'سمت سرور رمزنگاری می‌شود؛ مقدار ماسک‌شده یعنی بدون تغییر.',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 12),
                  _buildCredentialField(
                    _payamSenderCtrl,
                    'شماره فرستنده پیام‌رسان',
                  ),
                  const SizedBox(height: 12),
                ],
                if (_selectedSmsProvider != 'payamresan')
                  _buildCredentialField(
                    _smsApiKeyCtrl,
                    t.notificationsFieldSmsApiKey,
                    helper: t.notificationsFieldSmsApiKeyHint, secret: true,
                  ),
                const SizedBox(height: 12),
                if (_selectedSmsProvider != 'payamresan') ...[
                  _buildCredentialField(
                    _smsSenderCtrl,
                    t.notificationsFieldSmsSender,
                    helper: t.notificationsFieldSmsSenderHint,
                  ),
                  const SizedBox(height: 12),
                  _buildCredentialField(
                    _smsUsernameCtrl,
                    'نام کاربری SMS Provider',
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _smsPasswordCtrl,
                    decoration: InputDecoration(
                      labelText: 'کلمه عبور SMS Provider',
                      helperText:
                          'رمز وب‌سرویس پنل پیامک (بهین اس‌ام‌اس / سان‌وی و ...)',
                      border: const OutlineInputBorder(),
                    ),
                    textDirection: TextDirection.ltr,
                    textInputAction: TextInputAction.next,
                    enableSuggestions: false,
                    autocorrect: false,
                    obscureText: true,
                  ),
                  const SizedBox(height: 12),
                  SwitchListTile.adaptive(
                    value: _smsIsFlash,
                    onChanged: (val) => setState(() {
                      _smsIsFlash = val;
                    }),
                    title: const Text('ارسال Flash Message'),
                    subtitle: const Text(
                      'پیامک بدون ذخیره در حافظه نمایش داده می‌شود',
                    ),
                    contentPadding: EdgeInsets.zero,
                  ),
                ],
              ],
            ),
            const SizedBox(height: 16),
            Text(
              t.notificationsAdvancedRestartHint,
              style: theme.textTheme.bodySmall?.copyWith(
                color: colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 16),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: FilledButton.icon(
                onPressed: _adminSaving ? null : () => _saveAdvanced(t),
                icon: _adminSaving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.save_outlined),
                label: Text(t.notificationsAdvancedSave),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildRealtimeCard(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
    String endpoint,
  ) {
    return Card(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              t.notificationsWebsocketInfoTitle,
              style: theme.textTheme.titleMedium,
            ),
            const SizedBox(height: 4),
            Text(
              t.notificationsWebsocketInfoDescription(endpoint),
              style: theme.textTheme.bodySmall?.copyWith(
                color: colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              decoration: BoxDecoration(
                color: colorScheme.surfaceContainerHighest.withValues(
                  alpha: 0.4,
                ),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(
                children: [
                  Icon(Icons.code, color: colorScheme.primary),
                  const SizedBox(width: 8),
                  Expanded(
                    child: SelectableText(
                      endpoint,
                      style: theme.textTheme.bodyMedium?.copyWith(
                        fontFamily: 'monospace',
                      ),
                    ),
                  ),
                  IconButton(
                    tooltip: t.copyLink,
                    onPressed: () => _copyToClipboard(endpoint, t.copied),
                    icon: const Icon(Icons.copy_all_outlined),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }


  Widget _buildCredentialField(TextEditingController controller, String label, {String? helper, bool secret = false}) {
    final clearHint = secret
        ? appL10n().aNotificationsSettingsPageClearAndSaveToRemoveThe
        : null;
    final helperText = [helper, clearHint].whereType<String>().where((part) => part.isNotEmpty).join(' ');
    return TextField(
      controller: controller,
      decoration: InputDecoration(
        labelText: label,
        helperText: helperText.isEmpty ? null : helperText,
        helperMaxLines: 4,
        border: const OutlineInputBorder(),
        isDense: true,
      ),
      textDirection: TextDirection.ltr,
      textInputAction: TextInputAction.next,
      enableSuggestions: false,
      autocorrect: false,
    );
  }

  Widget _buildBaleWebhookControls(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    final statusColor = _baleWebhookLastOk == true
        ? colorScheme.primary
        : colorScheme.error;
    final backgroundColor =
        (_baleWebhookLastOk == true
                ? colorScheme.primaryContainer
                : colorScheme.errorContainer)
            .withValues(alpha: 0.3);
    final statusText = _baleWebhookLastOk == true
        ? t.notificationsBaleConnected
        : t.notificationsBaleConnectionError;
    final displayMessage = _baleWebhookLastMessage?.isNotEmpty == true
        ? _baleWebhookLastMessage!
        : statusText;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        FilledButton.icon(
          onPressed: _baleWebhookRegistering
              ? null
              : () => _registerBaleWebhook(t),
          icon: _baleWebhookRegistering
              ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.link_outlined),
          label: Text(t.notificationsBaleConnectButton),
        ),
        if (_baleWebhookLastOk != null)
          Container(
            margin: const EdgeInsets.only(top: 12),
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: backgroundColor,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      _baleWebhookLastOk == true
                          ? Icons.check_circle_outline
                          : Icons.error_outline,
                      color: statusColor,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        displayMessage,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: statusColor,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ],
                ),
                if (_baleWebhookLastUrl?.isNotEmpty == true)
                  Container(
                    margin: const EdgeInsets.only(top: 8),
                    padding: const EdgeInsets.symmetric(
                      horizontal: 12,
                      vertical: 10,
                    ),
                    decoration: BoxDecoration(
                      color: colorScheme.surfaceContainerHighest.withValues(
                        alpha: 0.4,
                      ),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.link, color: colorScheme.primary),
                        const SizedBox(width: 8),
                        Expanded(
                          child: SelectableText(
                            _baleWebhookLastUrl!,
                            style: theme.textTheme.bodySmall?.copyWith(
                              fontFamily: 'monospace',
                            ),
                          ),
                        ),
                        IconButton(
                          tooltip: t.copyLink,
                          onPressed: () =>
                              _copyToClipboard(_baleWebhookLastUrl!, t.copied),
                          icon: const Icon(Icons.copy_all_outlined),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
      ],
    );
  }

  Widget _buildWebhookControls(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme,
  ) {
    final statusColor = _webhookLastOk == true
        ? colorScheme.primary
        : colorScheme.error;
    final backgroundColor =
        (_webhookLastOk == true
                ? colorScheme.primaryContainer
                : colorScheme.errorContainer)
            .withValues(alpha: 0.3);
    final statusText = _webhookLastOk == true
        ? t.notificationsTelegramConnected
        : t.notificationsTelegramConnectionError;
    final displayMessage = _webhookLastMessage?.isNotEmpty == true
        ? _webhookLastMessage!
        : statusText;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        FilledButton.icon(
          onPressed: _webhookRegistering
              ? null
              : () => _registerTelegramWebhook(t),
          icon: _webhookRegistering
              ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.link_outlined),
          label: Text(t.notificationsTelegramConnectButton),
        ),
        if (_webhookLastOk != null)
          Container(
            margin: const EdgeInsets.only(top: 12),
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: backgroundColor,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      _webhookLastOk == true
                          ? Icons.check_circle_outline
                          : Icons.error_outline,
                      color: statusColor,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        displayMessage,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: statusColor,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ],
                ),
                if (_webhookLastUrl?.isNotEmpty == true)
                  Container(
                    margin: const EdgeInsets.only(top: 8),
                    padding: const EdgeInsets.symmetric(
                      horizontal: 12,
                      vertical: 10,
                    ),
                    decoration: BoxDecoration(
                      color: colorScheme.surfaceContainerHighest.withValues(
                        alpha: 0.4,
                      ),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.link, color: colorScheme.primary),
                        const SizedBox(width: 8),
                        Expanded(
                          child: SelectableText(
                            _webhookLastUrl!,
                            style: theme.textTheme.bodySmall?.copyWith(
                              fontFamily: 'monospace',
                            ),
                          ),
                        ),
                        IconButton(
                          tooltip: t.copyLink,
                          onPressed: () =>
                              _copyToClipboard(_webhookLastUrl!, t.copied),
                          icon: const Icon(Icons.copy_all_outlined),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
      ],
    );
  }

  Widget _buildOutboundChoice(
    AppLocalizations t,
    ThemeData theme,
    ColorScheme colorScheme, {
    required String value,
    required String title,
    required String hint,
  }) {
    final selected = _tgOutboundMode == value;
    return RadioListTile<String>(
      value: value,
      groupValue: _tgOutboundMode,
      onChanged: (next) {
        if (next == null) return;
        setState(() => _tgOutboundMode = next);
      },
      contentPadding: EdgeInsets.zero,
      title: Text(title),
      subtitle: Text(
        hint,
        style: theme.textTheme.bodySmall?.copyWith(color: colorScheme.onSurfaceVariant),
      ),
      selected: selected,
    );
  }

  Widget _buildProxySection(AppLocalizations t, ThemeData theme, ColorScheme colorScheme) {
    final showIntermediaryFields = _tgOutboundMode != _outboundDirect;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          t.notificationsProxySectionTitle,
          style: theme.textTheme.titleSmall?.copyWith(
            fontWeight: FontWeight.w600,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          t.notificationsProxySectionSubtitle,
          style: theme.textTheme.bodySmall?.copyWith(
            color: colorScheme.onSurfaceVariant,
          ),
        ),
        const SizedBox(height: 8),
        Text(
          t.notificationsTelegramOutboundLabel,
          style: theme.textTheme.labelLarge,
        ),
        _buildOutboundChoice(
          t,
          theme,
          colorScheme,
          value: _outboundIntermediary,
          title: t.notificationsTelegramOutboundIntermediary,
          hint: t.notificationsTelegramOutboundIntermediaryHint,
        ),
        _buildOutboundChoice(
          t,
          theme,
          colorScheme,
          value: _outboundLocalProxy,
          title: t.notificationsTelegramOutboundLocalProxy,
          hint: t.notificationsTelegramOutboundLocalProxyHint,
        ),
        _buildOutboundChoice(
          t,
          theme,
          colorScheme,
          value: _outboundDirect,
          title: t.notificationsTelegramOutboundDirect,
          hint: t.notificationsTelegramOutboundDirectHint,
        ),
        if (_tgOutboundMode == _outboundLocalProxy) ...[
          const SizedBox(height: 8),
          _buildCredentialField(_tgLocalProxyCtrl, t.notificationsFieldTelegramLocalProxyUrl),
          const SizedBox(height: 8),
          Text(
            t.notificationsTelegramLocalProxyWebhookNote,
            style: theme.textTheme.bodySmall?.copyWith(color: colorScheme.onSurfaceVariant),
          ),
        ],
        if (_tgOutboundMode == _outboundDirect) ...[
          const SizedBox(height: 8),
          Text(
            t.notificationsTelegramDirectWebhookNote,
            style: theme.textTheme.bodySmall?.copyWith(color: colorScheme.onSurfaceVariant),
          ),
        ],
        if (showIntermediaryFields) ...[
          const SizedBox(height: 12),
          _buildCredentialField(
            _tgProxyBaseUrlCtrl,
            t.notificationsFieldTelegramProxyBaseUrl,
          ),
          const SizedBox(height: 12),
          _buildCredentialField(_tgProxyApiKeyCtrl, t.notificationsFieldTelegramProxyApiKey, secret: true),
        ],
      ],
    );
  }
}
