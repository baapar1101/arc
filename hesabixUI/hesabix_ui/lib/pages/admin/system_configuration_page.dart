import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/config/brand_config.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart';
import '../../core/api_client.dart';
import '../../services/admin_system_settings_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/admin/grok_build_login_dialog.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import '../../core/locale_support.dart';

class SystemConfigurationPage extends StatefulWidget {
  const SystemConfigurationPage({super.key});

  @override
  State<SystemConfigurationPage> createState() => _SystemConfigurationPageState();
}

class _SystemConfigurationPageState extends State<SystemConfigurationPage> {
  final _formKey = GlobalKey<FormState>();
  final _service = AdminSystemSettingsService(ApiClient());
  bool _isLoading = false;
  bool _isLoadingData = true;
  String? _error;

  // Configuration values
  String _appName = '';
  String _appVersion = '';
  String _defaultLanguage = 'fa';
  String _defaultTheme = 'system';
  String _defaultThemeId = 'classic_blue';
  String _defaultDisplayTimezone = 'Asia/Tehran';
  bool _enableRegistration = true;
  bool _enableEmailVerification = true;
  bool _showUnverifiedContactReminder = true;
  bool _showMessengerLinkPrompt = true;
  bool _enableMaintenanceMode = false;
  bool _supportTicketsEnabled = true;
  bool _supportTicketAutoReply = false;
  String _supportTicketReplySource = 'active';
  final TextEditingController _supportTicketReplyModelCtrl = TextEditingController();
  bool _testingTicketReply = false;
  final TextEditingController _supportTicketsDisabledMessageCtrl = TextEditingController();
  bool _legacyApiImportEnabled = true;
  final TextEditingController _legacyApiImportDisabledMessageCtrl = TextEditingController();
  String _supportBillingMode = 'free';
  int _supportFreeQuotaPerMonth = 2;
  int _supportGracePeriodDays = 3;
  bool _supportAllowReadWithoutSub = true;
  bool _supportRequireSubToReply = true;
  bool _supportPaidPriorityBoost = true;
  final TextEditingController _supportInvoicePrefixCtrl = TextEditingController(text: 'SUP');
  int _sessionTimeout = 30;
  int _mcpOauthSessionDays = 30;
  int _maxFileSize = 10;
  int _maxUsers = 0;
  String _businessCreationRequirement = 'none';
  bool _smsDestinationRateEnabled = true;
  int _smsDestinationRateMaxSends = 40;
  int _smsDestinationRateWindowMinutes = 60;

  // امنیت کپچا و نرخ احراز هویت
  int _captchaMaxAttempts = 5;
  int _captchaLength = 5;
  int _captchaTtlSeconds = 180;
  String _captchaMode = 'numeric';
  bool _captchaBindIp = true;
  bool _captchaStrongImage = true;
  int _captchaRateMax = 20;
  int _captchaRateWindowSec = 60;
  int _loginRateMaxShort = 10;
  int _loginRateWindowShortSec = 60;
  int _loginRateMaxLong = 10;
  int _loginRateWindowLongSec = 300;
  int _registerRateMax = 5;
  int _registerRateWindowSec = 3600;
  int _forgotPasswordRateMax = 5;
  int _forgotPasswordRateWindowSec = 3600;
  int _resetPasswordRateMax = 10;
  int _resetPasswordRateWindowSec = 3600;
  int _passwordResetOtpRateMax = 5;
  int _passwordResetOtpRateWindowSec = 300;
  int _loginBackoffMaxFails = 5;
  int _loginBackoffWindowMinutes = 15;
  int _loginBackoffSeconds = 90;
  bool _firewallAutoBanOnLoginFail = false;
  int _firewallAutoBanDurationSec = 3600;

  int _configSection = 0;

  bool _authReportLoading = false;
  Map<String, dynamic>? _authReport;

  @override
  void initState() {
    super.initState();
    _loadConfiguration();
  }

  static int _asConfigInt(Object? v, int defaultValue) {
    if (v == null) {
      return defaultValue;
    }
    if (v is int) {
      return v;
    }
    if (v is num) {
      return v.round();
    }
    return int.tryParse(v.toString()) ?? defaultValue;
  }

  static bool _asConfigBool(Object? v, bool defaultValue) {
    if (v == null) {
      return defaultValue;
    }
    if (v is bool) {
      return v;
    }
    final s = v.toString().trim().toLowerCase();
    if (s == 'true' || s == '1') {
      return true;
    }
    if (s == 'false' || s == '0') {
      return false;
    }
    return defaultValue;
  }

  Future<void> _loadAuthReport() async {
    if (!mounted) return;
    setState(() => _authReportLoading = true);
    try {
      final r = await _service.getAuthSecurityReport(hours: 24, limit: 80);
      if (mounted) {
        setState(() => _authReport = r);
      }
    } catch (_) {
      if (mounted) {
        setState(() => _authReport = null);
      }
    } finally {
      if (mounted) {
        setState(() => _authReportLoading = false);
      }
    }
  }

  @override
  void dispose() {
    _supportTicketReplyModelCtrl.dispose();
    _supportTicketsDisabledMessageCtrl.dispose();
    _legacyApiImportDisabledMessageCtrl.dispose();
    _supportInvoicePrefixCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadConfiguration() async {
    setState(() {
      _isLoadingData = true;
      _error = null;
    });

    try {
      final data = await _service.getSystemConfiguration();
      if (mounted) {
        setState(() {
          _appName = data['app_name']?.toString() ?? BrandConfig.materialTitle;
          _appVersion = data['app_version']?.toString() ?? '1.0.23';
          _defaultLanguage = AppLocale.toApiCode(
            AppLocale.parse(data['default_language']?.toString() ?? 'fa'),
          );
          _defaultTheme = data['default_theme']?.toString() ?? 'system';
          final themeIdRaw = data['default_theme_id']?.toString().trim().toLowerCase();
          _defaultThemeId = (themeIdRaw != null &&
                  const {
                    'classic_blue',
                    'turquoise_sea',
                    'emerald_forest',
                    'warm_copper',
                  }.contains(themeIdRaw))
              ? themeIdRaw
              : 'classic_blue';
          final tzRaw = data['default_timezone']?.toString().trim();
          _defaultDisplayTimezone = (tzRaw != null && tzRaw.isNotEmpty) ? tzRaw : 'Asia/Tehran';
          _enableRegistration = data['enable_registration'] as bool? ?? true;
          _enableEmailVerification = data['enable_email_verification'] as bool? ?? true;
          _showUnverifiedContactReminder =
              _asConfigBool(data['show_unverified_contact_reminder'], true);
          _showMessengerLinkPrompt =
              _asConfigBool(data['show_messenger_link_prompt'], true);
          _enableMaintenanceMode = data['enable_maintenance_mode'] as bool? ?? false;
          _supportTicketsEnabled = data['support_tickets_enabled'] as bool? ?? true;
          _supportTicketAutoReply = data['support_ticket_auto_reply_enabled'] as bool? ?? false;
          final replySource = data['support_ticket_reply_source']?.toString() ?? 'active';
          _supportTicketReplySource = const {
            'active',
            'openai',
            'anthropic',
            'local',
            'custom',
            'grok_build',
          }.contains(replySource)
              ? replySource
              : 'active';
          _supportTicketReplyModelCtrl.text = data['support_ticket_reply_model']?.toString() ?? '';
          _supportTicketsDisabledMessageCtrl.text =
              data['support_tickets_disabled_message']?.toString() ?? '';
          _legacyApiImportEnabled =
              data['legacy_api_import_enabled'] as bool? ?? true;
          _legacyApiImportDisabledMessageCtrl.text =
              data['legacy_api_import_disabled_message']?.toString() ?? '';
          final billingMode = data['support_billing_mode']?.toString() ?? 'free';
          _supportBillingMode =
              const ['free', 'paid', 'hybrid'].contains(billingMode) ? billingMode : 'free';
          _supportFreeQuotaPerMonth = _asConfigInt(data['support_free_quota_per_month'], 2);
          _supportGracePeriodDays = _asConfigInt(data['support_grace_period_days'], 3);
          _supportAllowReadWithoutSub =
              data['support_allow_read_without_subscription'] as bool? ?? true;
          _supportRequireSubToReply =
              data['support_require_subscription_to_reply'] as bool? ?? true;
          _supportPaidPriorityBoost = data['support_paid_priority_boost'] as bool? ?? true;
          _supportInvoicePrefixCtrl.text =
              data['support_invoice_prefix']?.toString().trim().isNotEmpty == true
                  ? data['support_invoice_prefix'].toString().trim()
                  : 'SUP';
          _sessionTimeout = data['session_timeout'] as int? ?? 30;
          _mcpOauthSessionDays = _asConfigInt(data['mcp_oauth_session_days'], 30);
          _maxFileSize = data['max_file_size'] as int? ?? 10;
          _maxUsers = data['max_users'] as int? ?? 0;
          final reqValueRaw = data['business_creation_verification_requirement'];
          String? reqValue;
          if (reqValueRaw != null) {
            reqValue = reqValueRaw.toString().trim();
          }
          _businessCreationRequirement = (reqValue != null && reqValue.isNotEmpty && 
              const ['none', 'email_only', 'mobile_only', 'both', 'either'].contains(reqValue))
              ? reqValue
              : 'none';
          _smsDestinationRateEnabled = data['sms_destination_rate_enabled'] as bool? ?? true;
          _smsDestinationRateMaxSends = _asConfigInt(
            data['sms_destination_rate_max_sends'],
            40,
          );
          _smsDestinationRateWindowMinutes = _asConfigInt(
            data['sms_destination_rate_window_minutes'],
            60,
          );
          if (_smsDestinationRateWindowMinutes < 1) {
            _smsDestinationRateWindowMinutes = 1;
          }
          _captchaMaxAttempts = _asConfigInt(data['captcha_max_attempts'], 5);
          _captchaLength = _asConfigInt(data['captcha_length'], 5);
          _captchaTtlSeconds = _asConfigInt(data['captcha_ttl_seconds'], 180);
          final cm = data['captcha_mode']?.toString().trim() ?? 'numeric';
          _captchaMode = (cm == 'alphanumeric' || cm == 'numeric') ? cm : 'numeric';
          _captchaBindIp = _asConfigBool(data['captcha_bind_ip'], true);
          _captchaStrongImage = _asConfigBool(data['captcha_strong_image'], true);
          _captchaRateMax = _asConfigInt(data['captcha_rate_max'], 20);
          _captchaRateWindowSec = _asConfigInt(data['captcha_rate_window_sec'], 60);
          _loginRateMaxShort = _asConfigInt(data['login_rate_max_short'], 10);
          _loginRateWindowShortSec = _asConfigInt(data['login_rate_window_short_sec'], 60);
          _loginRateMaxLong = _asConfigInt(data['login_rate_max_long'], 10);
          _loginRateWindowLongSec = _asConfigInt(data['login_rate_window_long_sec'], 300);
          _registerRateMax = _asConfigInt(data['register_rate_max'], 5);
          _registerRateWindowSec = _asConfigInt(data['register_rate_window_sec'], 3600);
          _forgotPasswordRateMax = _asConfigInt(data['forgot_password_rate_max'], 5);
          _forgotPasswordRateWindowSec = _asConfigInt(data['forgot_password_rate_window_sec'], 3600);
          _resetPasswordRateMax = _asConfigInt(data['reset_password_rate_max'], 10);
          _resetPasswordRateWindowSec = _asConfigInt(data['reset_password_rate_window_sec'], 3600);
          _passwordResetOtpRateMax = _asConfigInt(data['password_reset_otp_rate_max'], 5);
          _passwordResetOtpRateWindowSec = _asConfigInt(data['password_reset_otp_rate_window_sec'], 300);
          _loginBackoffMaxFails = _asConfigInt(data['login_backoff_max_fails'], 5);
          _loginBackoffWindowMinutes = _asConfigInt(data['login_backoff_window_minutes'], 15);
          _loginBackoffSeconds = _asConfigInt(data['login_backoff_seconds'], 90);
          _firewallAutoBanOnLoginFail = _asConfigBool(data['firewall_auto_ban_on_login_fail'], false);
          _firewallAutoBanDurationSec = _asConfigInt(data['firewall_auto_ban_duration_sec'], 3600);
        });
        await _loadAuthReport();
      }
    } catch (e) {
      if (mounted) {
        final t = appL10n();
        final err = ErrorExtractor.forContext(e, context);
        setState(() {
          _error = '${t.errorLoadingSettings}: $err';
        });
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('${t.errorLoadingSettings}: $err'),
            backgroundColor: SemanticColorResolver.negative(context),
          ),
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoadingData = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final t = appL10n();

    if (_isLoadingData) {
      return AdminCompactScaffold(
        title: t.systemConfiguration,
        body: const Center(child: CircularProgressIndicator()),
      );
    }

    if (_error != null && _appName.isEmpty) {
      return AdminCompactScaffold(
        title: t.systemConfiguration,
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(
                _error!,
                style: TextStyle(color: SemanticColorResolver.negative(context)),
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: _loadConfiguration,
                child: Text(t.retry),
              ),
            ],
          ),
        ),
      );
    }

    return AdminCompactScaffold(
      title: t.systemConfiguration,
      subtitle: appL10n().aSystemConfigurationPageEachSectionSavesOnItsOwn,
      actions: [
        IconButton(
          tooltip: _isLoading ? t.saving : appL10n().aSystemConfigurationPageSaveThisSection,
          onPressed: _isLoading ? null : _saveConfiguration,
          icon: _isLoading
              ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : const Icon(Icons.save_outlined, size: 20),
        ),
      ],
      body: SingleChildScrollView(
          padding: context.settingsHub.pagePadding,
          child: Form(
            key: _formKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 6,
                  children: [
                    for (final entry in [
                      (0, appL10n().aSystemConfigurationPageGeneral),
                      (1, appL10n().aSystemConfigurationPageRegistration),
                      (2, appL10n().support),
                      (3, appL10n().authStepSecurity),
                    ])
                      ChoiceChip(
                        label: Text(entry.$2, style: const TextStyle(fontSize: 12)),
                        selected: _configSection == entry.$1,
                        visualDensity: VisualDensity.compact,
                        onSelected: (_) => setState(() => _configSection = entry.$1),
                      ),
                  ],
                ),
                const SizedBox(height: 12),
                if (_configSection == 0) ...[
                _buildSectionCard(
                  theme,
                  t.generalSettings,
                  Icons.settings_outlined,
                  [
                    _buildTextField(
                      label: t.applicationName,
                      value: _appName,
                      onChanged: (value) => setState(() => _appName = value),
                    ),
                    _buildTextField(
                      label: t.applicationVersion,
                      value: _appVersion,
                      onChanged: (value) => setState(() => _appVersion = value),
                    ),
                    _buildDropdownField(
                      label: t.defaultLanguage,
                      value: _defaultLanguage,
                      items: [
                        for (final locale in AppLocale.supportedLocales)
                          DropdownMenuItem(
                            value: AppLocale.toApiCode(locale),
                            child: Text(AppLocale.displayName(t, locale)),
                          ),
                      ],
                      onChanged: (value) => setState(() => _defaultLanguage = value!),
                    ),
                    _buildDropdownField(
                      label: t.defaultTheme,
                      value: _defaultTheme,
                      items: [
                        DropdownMenuItem(value: 'system', child: Text(t.system)),
                        DropdownMenuItem(value: 'light', child: Text(t.light)),
                        DropdownMenuItem(value: 'dark', child: Text(t.dark)),
                      ],
                      onChanged: (value) => setState(() => _defaultTheme = value!),
                    ),
                    _buildDropdownField(
                      label: t.defaultColorTheme,
                      value: _defaultThemeId,
                      items: [
                        DropdownMenuItem(value: 'classic_blue', child: Text(t.themeClassicBlue)),
                        DropdownMenuItem(value: 'turquoise_sea', child: Text(t.themeTurquoiseSea)),
                        DropdownMenuItem(value: 'emerald_forest', child: Text(t.themeEmeraldForest)),
                        DropdownMenuItem(value: 'warm_copper', child: Text(t.themeWarmCopper)),
                      ],
                      onChanged: (value) => setState(() => _defaultThemeId = value!),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        t.defaultColorThemeHint,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    _buildTextField(
                      label: appL10n().aSystemConfigurationPageDisplayTimezoneIana,
                      value: _defaultDisplayTimezone,
                      onChanged: (value) => setState(() => _defaultDisplayTimezone = value),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        appL10n().aSystemConfigurationPageExampleAsiaTehranUtcEuropeBerlin,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                ],
                if (_configSection == 1) ...[
                _buildSectionCard(
                  theme,
                  t.securitySettings,
                  Icons.security_outlined,
                  [
                    _buildSwitchField(
                      label: t.enableUserRegistration,
                      value: _enableRegistration,
                      onChanged: (value) => setState(() => _enableRegistration = value),
                    ),
                    _buildSwitchField(
                      label: t.enableEmailVerification,
                      value: _enableEmailVerification,
                      onChanged: (value) => setState(() => _enableEmailVerification = value),
                    ),
                    _buildSwitchField(
                      label: t.aSystemConfigurationPageShowUnverifiedContactReminder,
                      value: _showUnverifiedContactReminder,
                      onChanged: (value) =>
                          setState(() => _showUnverifiedContactReminder = value),
                      subtitle: t.aSystemConfigurationPageShowUnverifiedContactReminderHint,
                    ),
                    _buildSwitchField(
                      label: t.aSystemConfigurationPageShowMessengerLinkPrompt,
                      value: _showMessengerLinkPrompt,
                      onChanged: (value) =>
                          setState(() => _showMessengerLinkPrompt = value),
                      subtitle: t.aSystemConfigurationPageShowMessengerLinkPromptHint,
                    ),
                    _buildNumberField(
                      label: t.sessionTimeoutMinutes,
                      value: _sessionTimeout,
                      onChanged: (value) => setState(() => _sessionTimeout = value),
                      min: 0,
                      max: 1440,
                      allowUnlimited: true,
                      unlimitedLabel: t.unlimited,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageChatgptAndAiToolSessionDays,
                      value: _mcpOauthSessionDays,
                      onChanged: (value) => setState(() => _mcpOauthSessionDays = value),
                      min: 1,
                      max: 365,
                    ),
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        appL10n().aSystemConfigurationPageAfterThisTheUserMustApprove,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    _buildDropdownField(
                      label: appL10n().aSystemConfigurationPageWhoCanCreateABusiness,
                      value: _businessCreationRequirement,
                      items: [
                        DropdownMenuItem(
                          value: 'none',
                          child: Text(appL10n().aSystemConfigurationPageNoRestriction),
                        ),
                        DropdownMenuItem(
                          value: 'email_only',
                          child: Text(appL10n().aSystemConfigurationPageVerifiedEmailOnly),
                        ),
                        DropdownMenuItem(
                          value: 'mobile_only',
                          child: Text(appL10n().aSystemConfigurationPageVerifiedMobileOnly),
                        ),
                        DropdownMenuItem(
                          value: 'both',
                          child: Text(appL10n().aSystemConfigurationPageBothEmailAndMobile),
                        ),
                        DropdownMenuItem(
                          value: 'either',
                          child: Text(appL10n().aSystemConfigurationPageEitherEmailOrMobile),
                        ),
                      ],
                      onChanged: (value) => setState(() => _businessCreationRequirement = value!),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        appL10n().aSystemConfigurationPageThisControlsWhichUsersCanCreate,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                _buildSectionCard(
                  theme,
                  t.legacyApiImportSectionTitle,
                  Icons.cloud_sync_outlined,
                  [
                    _buildSwitchField(
                      label: t.legacyApiImportAllowUsersLabel,
                      value: _legacyApiImportEnabled,
                      onChanged: (value) =>
                          setState(() => _legacyApiImportEnabled = value),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        t.legacyApiImportAllowUsersDescription,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    TextFormField(
                      controller: _legacyApiImportDisabledMessageCtrl,
                      minLines: 2,
                      maxLines: 6,
                      maxLength: 8192,
                      decoration: InputDecoration(
                        labelText: t.legacyApiImportDisabledNoticeLabel,
                        hintText: t.legacyApiImportDisabledNoticeHint,
                        border: const OutlineInputBorder(),
                        alignLabelWithHint: true,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                ],
                if (_configSection == 0) ...[
                _buildSectionCard(
                  theme,
                  t.maintenanceSettings,
                  Icons.build_outlined,
                  [
                    _buildSwitchField(
                      label: t.maintenanceMode,
                      value: _enableMaintenanceMode,
                      onChanged: (value) => setState(() => _enableMaintenanceMode = value),
                    ),
                    _buildNumberField(
                      label: t.maxFileSizeMB,
                      value: _maxFileSize,
                      onChanged: (value) => setState(() => _maxFileSize = value),
                      min: 1,
                      max: 1000,
                    ),
                    _buildNumberField(
                      label: t.maxUsers,
                      value: _maxUsers,
                      onChanged: (value) => setState(() => _maxUsers = value),
                      min: 0,
                      max: 10000,
                      allowUnlimited: true,
                      unlimitedLabel: t.unlimited,
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                ],
                if (_configSection == 2) ...[
                _buildSectionCard(
                  theme,
                  t.supportTicketsUserSectionTitle,
                  Icons.support_agent_outlined,
                  [
                    _buildSwitchField(
                      label: t.supportTicketsAllowUsersLabel,
                      value: _supportTicketsEnabled,
                      onChanged: (value) => setState(() => _supportTicketsEnabled = value),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        t.supportTicketsAllowUsersDescription,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                    _buildSwitchField(
                      label: t.supportTicketAutoReplyLabel,
                      value: _supportTicketAutoReply,
                      onChanged: (value) => setState(() => _supportTicketAutoReply = value),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        t.supportTicketAutoReplyDescription,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    DropdownButtonFormField<String>(
                      value: _supportTicketReplySource,
                      decoration: InputDecoration(
                        labelText: t.supportTicketReplySourceLabel,
                        border: const OutlineInputBorder(),
                      ),
                      items: [
                        DropdownMenuItem(value: 'active', child: Text(t.supportTicketReplySourceActive)),
                        const DropdownMenuItem(value: 'openai', child: Text('OpenAI')),
                        const DropdownMenuItem(value: 'anthropic', child: Text('Anthropic')),
                        const DropdownMenuItem(value: 'local', child: Text('Local / Ollama')),
                        const DropdownMenuItem(value: 'custom', child: Text('Custom Gateway')),
                        const DropdownMenuItem(value: 'grok_build', child: Text('Grok Build')),
                      ],
                      onChanged: (value) => setState(() => _supportTicketReplySource = value ?? 'active'),
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _supportTicketReplyModelCtrl,
                      decoration: InputDecoration(
                        labelText: t.supportTicketReplyModelLabel,
                        hintText: t.supportTicketReplyModelHint,
                        border: const OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Align(
                      alignment: AlignmentDirectional.centerStart,
                      child: OutlinedButton.icon(
                        onPressed: _testingTicketReply ? null : _testTicketReply,
                        icon: _testingTicketReply
                            ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                            : const Icon(Icons.science_outlined),
                        label: Text(t.supportTicketReplyTest),
                      ),
                    ),
                    if (_supportTicketReplySource == 'grok_build') ...[
                      const SizedBox(height: 8),
                      Align(
                        alignment: AlignmentDirectional.centerStart,
                        child: FilledButton.tonalIcon(
                          onPressed: () => showGrokBuildLoginDialog(context),
                          icon: const Icon(Icons.login),
                          label: Text(t.grokBuildLoginTitle),
                        ),
                      ),
                    ],
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _supportTicketsDisabledMessageCtrl,
                      minLines: 3,
                      maxLines: 8,
                      maxLength: 8192,
                      decoration: InputDecoration(
                        labelText: t.supportTicketsDisabledNoticeLabel,
                        hintText: t.supportTicketsDisabledNoticeHint,
                        border: const OutlineInputBorder(),
                        alignLabelWithHint: true,
                      ),
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      value: _supportBillingMode,
                      decoration: InputDecoration(
                        labelText: appL10n().aSystemConfigurationPageSupportBillingMode,
                        border: const OutlineInputBorder(),
                      ),
                      items: [
                        DropdownMenuItem(
                          value: 'free',
                          child: Text(appL10n().aSystemConfigurationPageFreeForEveryone),
                        ),
                        DropdownMenuItem(
                          value: 'paid',
                          child: Text(appL10n().aSystemConfigurationPagePaidSupport),
                        ),
                        DropdownMenuItem(
                          value: 'hybrid',
                          child: Text(appL10n().aSystemConfigurationPageHybridQuotaSubscription),
                        ),
                      ],
                      onChanged: (v) => setState(() => _supportBillingMode = v ?? 'free'),
                    ),
                    if (_supportBillingMode == 'hybrid')
                      _buildNumberField(
                        label: appL10n().aSystemConfigurationPageFreeMonthlyTicketQuota,
                        value: _supportFreeQuotaPerMonth,
                        onChanged: (value) => setState(() => _supportFreeQuotaPerMonth = value),
                        min: 0,
                        max: 1000,
                      ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageGracePeriodAfterExpiryDays,
                      value: _supportGracePeriodDays,
                      onChanged: (value) => setState(() => _supportGracePeriodDays = value),
                      min: 0,
                      max: 90,
                    ),
                    TextFormField(
                      controller: _supportInvoicePrefixCtrl,
                      decoration: InputDecoration(
                        labelText: appL10n().aSystemConfigurationPageInvoiceCodePrefix,
                        border: const OutlineInputBorder(),
                      ),
                    ),
                    _buildSwitchField(
                      label: appL10n().aSystemConfigurationPageReadOldTicketsWithoutASubscription,
                      value: _supportAllowReadWithoutSub,
                      onChanged: (value) => setState(() => _supportAllowReadWithoutSub = value),
                    ),
                    _buildSwitchField(
                      label: appL10n().aSystemConfigurationPageRequireASubscriptionToReply,
                      value: _supportRequireSubToReply,
                      onChanged: (value) => setState(() => _supportRequireSubToReply = value),
                    ),
                    _buildSwitchField(
                      label: appL10n().aSystemConfigurationPagePrioritizeSubscriberTicketsInTheOperator,
                      value: _supportPaidPriorityBoost,
                      onChanged: (value) => setState(() => _supportPaidPriorityBoost = value),
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                ],
                if (_configSection == 3) ...[
                _buildSectionCard(
                  theme,
                  t.smsDestinationRateSettings,
                  Icons.sms_outlined,
                  [
                    _buildSwitchField(
                      label: t.smsDestinationRateEnabled,
                      value: _smsDestinationRateEnabled,
                      onChanged: (value) =>
                          setState(() => _smsDestinationRateEnabled = value),
                    ),
                    _buildNumberField(
                      label: t.smsDestinationRateMaxSends,
                      value: _smsDestinationRateMaxSends,
                      onChanged: (value) =>
                          setState(() => _smsDestinationRateMaxSends = value),
                      min: 0,
                      max: 1000000,
                      allowUnlimited: true,
                      unlimitedLabel: t.smsDestinationRateMaxSendsHelper,
                    ),
                    _buildNumberField(
                      label: t.smsDestinationRateWindowMinutes,
                      value: _smsDestinationRateWindowMinutes,
                      onChanged: (value) =>
                          setState(() => _smsDestinationRateWindowMinutes = value),
                      min: 1,
                      max: 10080,
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                _buildSectionCard(
                  theme,
                  appL10n().aSystemConfigurationPageCaptchaAndSignInRateLimits,
                  Icons.shield_outlined,
                  [
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageWrongAttemptsPerCaptcha,
                      value: _captchaMaxAttempts,
                      onChanged: (v) => setState(() => _captchaMaxAttempts = v),
                      min: 1,
                      max: 30,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageCaptchaLength48,
                      value: _captchaLength,
                      onChanged: (v) => setState(() => _captchaLength = v),
                      min: 4,
                      max: 8,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageCaptchaExpirySeconds60600,
                      value: _captchaTtlSeconds,
                      onChanged: (v) => setState(() => _captchaTtlSeconds = v),
                      min: 60,
                      max: 600,
                    ),
                    _buildDropdownField(
                      label: appL10n().aSystemConfigurationPageCaptchaCharacterSet,
                      value: _captchaMode,
                      items: [
                        DropdownMenuItem(
                          value: 'numeric',
                          child: Text(appL10n().aSystemConfigurationPageDigitsOnly),
                        ),
                        DropdownMenuItem(
                          value: 'alphanumeric',
                          child: Text(appL10n().aSystemConfigurationPageLettersAndDigits),
                        ),
                      ],
                      onChanged: (v) => setState(() => _captchaMode = v ?? 'numeric'),
                    ),
                    _buildSwitchField(
                      label: appL10n().aSystemConfigurationPageBindCaptchaToClientIp,
                      value: _captchaBindIp,
                      onChanged: (v) => setState(() => _captchaBindIp = v),
                    ),
                    _buildSwitchField(
                      label: appL10n().aSystemConfigurationPageStrongerCaptchaImage,
                      value: _captchaStrongImage,
                      onChanged: (v) => setState(() => _captchaStrongImage = v),
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageCaptchaRequestsPerIpInThe,
                      value: _captchaRateMax,
                      onChanged: (v) => setState(() => _captchaRateMax = v),
                      min: 1,
                      max: 200,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageCaptchaRateWindowSeconds,
                      value: _captchaRateWindowSec,
                      onChanged: (v) => setState(() => _captchaRateWindowSec = v),
                      min: 10,
                      max: 3600,
                    ),
                    const Divider(height: 32),
                    Text(
                      appL10n().aSystemConfigurationPagePasswordSignInLimitPerIp,
                      style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 12),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageShortWindowMaxRequests,
                      value: _loginRateMaxShort,
                      onChanged: (v) => setState(() => _loginRateMaxShort = v),
                      min: 1,
                      max: 100,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageShortWindowSeconds,
                      value: _loginRateWindowShortSec,
                      onChanged: (v) => setState(() => _loginRateWindowShortSec = v),
                      min: 10,
                      max: 3600,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageLongWindowMaxRequests,
                      value: _loginRateMaxLong,
                      onChanged: (v) => setState(() => _loginRateMaxLong = v),
                      min: 1,
                      max: 500,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageLongWindowSeconds,
                      value: _loginRateWindowLongSec,
                      onChanged: (v) => setState(() => _loginRateWindowLongSec = v),
                      min: 60,
                      max: 86400,
                    ),
                    const Divider(height: 32),
                    Text(
                      appL10n().aSystemConfigurationPageBackoffAfterFailedSignInIp,
                      style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      appL10n().aSystemConfigurationPageSetTheFailureLimitTo0,
                      style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                    ),
                    const SizedBox(height: 8),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPagePasswordFailuresInTheWindow0,
                      value: _loginBackoffMaxFails,
                      onChanged: (v) => setState(() => _loginBackoffMaxFails = v),
                      min: 0,
                      max: 50,
                      allowUnlimited: false,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageFailureCountingWindowMinutes,
                      value: _loginBackoffWindowMinutes,
                      onChanged: (v) => setState(() => _loginBackoffWindowMinutes = v),
                      min: 1,
                      max: 1440,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageLockoutAfterTheLimitSeconds,
                      value: _loginBackoffSeconds,
                      onChanged: (v) => setState(() => _loginBackoffSeconds = v),
                      min: 0,
                      max: 3600,
                      allowUnlimited: true,
                      unlimitedLabel: appL10n().aSystemConfigurationPageNoForcedWait,
                    ),
                    const SizedBox(height: 12),
                    _buildSwitchField(
                      label: appL10n().aSystemConfigurationPageFirewallAutoBanIpAfterThat,
                      value: _firewallAutoBanOnLoginFail,
                      onChanged: (v) => setState(() => _firewallAutoBanOnLoginFail = v),
                    ),
                    Text(
                      appL10n().aSystemConfigurationPageRequiresBackoffFailureLimit0Ban,
                      style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                    ),
                    const SizedBox(height: 8),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageAutoBanDurationSeconds6086400,
                      value: _firewallAutoBanDurationSec,
                      onChanged: (v) => setState(() => _firewallAutoBanDurationSec = v),
                      min: 60,
                      max: 86400,
                    ),
                    const Divider(height: 32),
                    Text(
                      appL10n().aSystemConfigurationPageOtherLimitsPerIp,
                      style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 12),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageSignUpMaxRequestsWindowIs,
                      value: _registerRateMax,
                      onChanged: (v) => setState(() => _registerRateMax = v),
                      min: 1,
                      max: 100,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageSignUpWindowSeconds,
                      value: _registerRateWindowSec,
                      onChanged: (v) => setState(() => _registerRateWindowSec = v),
                      min: 60,
                      max: 86400,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageForgotPasswordMaxRequests,
                      value: _forgotPasswordRateMax,
                      onChanged: (v) => setState(() => _forgotPasswordRateMax = v),
                      min: 1,
                      max: 100,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageForgotPasswordWindowSeconds,
                      value: _forgotPasswordRateWindowSec,
                      onChanged: (v) => setState(() => _forgotPasswordRateWindowSec = v),
                      min: 60,
                      max: 86400,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageTokenResetMaxRequests,
                      value: _resetPasswordRateMax,
                      onChanged: (v) => setState(() => _resetPasswordRateMax = v),
                      min: 1,
                      max: 200,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPageTokenResetWindowSeconds,
                      value: _resetPasswordRateWindowSec,
                      onChanged: (v) => setState(() => _resetPasswordRateWindowSec = v),
                      min: 60,
                      max: 86400,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPagePasswordOtpMaxRequests,
                      value: _passwordResetOtpRateMax,
                      onChanged: (v) => setState(() => _passwordResetOtpRateMax = v),
                      min: 1,
                      max: 100,
                    ),
                    _buildNumberField(
                      label: appL10n().aSystemConfigurationPagePasswordOtpWindowSeconds,
                      value: _passwordResetOtpRateWindowSec,
                      onChanged: (v) => setState(() => _passwordResetOtpRateWindowSec = v),
                      min: 60,
                      max: 86400,
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                _buildSectionCard(
                  theme,
                  appL10n().aSystemConfigurationPageSignInSecurityReportLast24,
                  Icons.analytics_outlined,
                  [
                    Row(
                      children: [
                        FilledButton.tonalIcon(
                          onPressed: _authReportLoading ? null : _loadAuthReport,
                          icon: _authReportLoading
                              ? const SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : const Icon(Icons.refresh, size: 20),
                          label: Text(appL10n().aSystemConfigurationPageRefreshReport),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),
                    if (_authReport == null && !_authReportLoading)
                      Text(
                        appL10n().aSystemConfigurationPageNothingToShowYet,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      )
                    else if (_authReport != null) ...[
                      Text(appL10n().aSystemConfigurationPageTotalEventsP0('${_authReport!['total'] ?? 0}')),
                      const SizedBox(height: 8),
                      if (_authReport!['by_type'] is Map &&
                          (_authReport!['by_type'] as Map).isNotEmpty) ...[
                        Text(
                          appL10n().aSystemConfigurationPageByType,
                          style: theme.textTheme.labelLarge,
                        ),
                        const SizedBox(height: 4),
                        ...((_authReport!['by_type'] as Map).entries.map(
                          (e) => Padding(
                            padding: const EdgeInsets.symmetric(vertical: 2),
                            child: Text('${e.key}: ${e.value}'),
                          ),
                        )),
                        const SizedBox(height: 12),
                      ],
                      Text(
                        appL10n().aSystemConfigurationPageLatestEvents,
                        style: theme.textTheme.labelLarge,
                      ),
                      const SizedBox(height: 4),
                      ConstrainedBox(
                        constraints: const BoxConstraints(maxHeight: 240),
                        child: ListView(
                          shrinkWrap: true,
                          children: [
                            for (final raw in (_authReport!['recent'] as List? ?? const []))
                              if (raw is Map)
                                ListTile(
                                  dense: true,
                                  contentPadding: EdgeInsets.zero,
                                  title: Text(
                                    '${raw['event_type'] ?? ''}  ${raw['client_ip'] != null ? '— ${raw['client_ip']}' : ''}',
                                    style: theme.textTheme.bodySmall,
                                  ),
                                  subtitle: Text(
                                    raw['created_at']?.toString() ?? '',
                                    style: theme.textTheme.labelSmall,
                                  ),
                                ),
                          ],
                        ),
                      ),
                    ],
                  ],
                ),
                ],
                const SizedBox(height: 12),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(
                    onPressed: _isLoading ? null : _saveConfiguration,
                    icon: _isLoading
                        ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Icon(Icons.save, size: 18),
                    label: Text(
                      _isLoading ? t.saving : appL10n().aSystemConfigurationPageSaveThisSection,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
    );
  }

  Widget _buildSectionCard(ThemeData theme, String title, IconData icon, List<Widget> children) {
    final hub = context.settingsHub;
    return Card(
      elevation: 0,
      margin: EdgeInsets.only(bottom: hub.categorySectionBottom),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(hub.categoryRadius),
        side: BorderSide(color: theme.colorScheme.outline.withValues(alpha: 0.1)),
      ),
      child: Padding(
        padding: hub.categoryBodyPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, color: theme.colorScheme.primary, size: hub.categoryIconSize),
                SizedBox(width: hub.categoryIconGap),
                Expanded(
                  child: Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: hub.categoryTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                  ),
                ),
              ],
            ),
            SizedBox(height: hub.listTitleGap),
            ...children,
          ],
        ),
      ),
    );
  }

  Widget _buildTextField({
    required String label,
    required String value,
    required ValueChanged<String> onChanged,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: TextFormField(
        key: ValueKey('$label-$value'),
        initialValue: value,
        decoration: InputDecoration(
          labelText: label,
          border: const OutlineInputBorder(),
        ),
        onChanged: onChanged,
      ),
    );
  }

  Widget _buildDropdownField({
    required String label,
    required String value,
    required List<DropdownMenuItem<String>> items,
    required ValueChanged<String?> onChanged,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: DropdownButtonFormField<String>(
        value: value,
        decoration: InputDecoration(
          labelText: label,
          border: const OutlineInputBorder(),
        ),
        items: items,
        onChanged: onChanged,
      ),
    );
  }

  Widget _buildSwitchField({
    required String label,
    required bool value,
    required ValueChanged<bool> onChanged,
    String? subtitle,
  }) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label,
                  style: theme.textTheme.bodyLarge,
                ),
                if (subtitle != null) ...[
                  const SizedBox(height: 4),
                  Text(
                    subtitle,
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ],
            ),
          ),
          Switch(
            value: value,
            onChanged: onChanged,
          ),
        ],
      ),
    );
  }

  Widget _buildNumberField({
    required String label,
    required int value,
    required ValueChanged<int> onChanged,
    required int min,
    required int max,
    bool allowUnlimited = false,
    String? unlimitedLabel,
  }) {
    final t = appL10n();
    final effectiveMin = allowUnlimited && min == 0 ? 0 : min;
    final displayValue = value.toString();
    final finalUnlimitedLabel = unlimitedLabel ?? t.unlimited;
    final suffixText = value == 0 && allowUnlimited ? ' ($finalUnlimitedLabel)' : '';
    
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        children: [
          Expanded(
            child: TextFormField(
              key: ValueKey('$label-$value'),
              initialValue: displayValue,
              decoration: InputDecoration(
                labelText: label,
                helperText: allowUnlimited ? t.zeroMeansUnlimited : null,
                suffixText: suffixText,
                border: const OutlineInputBorder(),
              ),
              keyboardType: TextInputType.number,
              inputFormatters: [
                EnglishDigitsFormatter(),
                FilteringTextInputFormatter.allow(RegExp(r'[0-9]')),
              ],
              onChanged: (inputValue) {
                final intValue = int.tryParse(inputValue);
                if (intValue != null) {
                  if (intValue == 0 && allowUnlimited) {
                    onChanged(0);
                  } else if (intValue >= effectiveMin && intValue <= max) {
                    onChanged(intValue);
                  }
                }
              },
            ),
          ),
          const SizedBox(width: 16),
          Column(
            children: [
              IconButton(
                onPressed: value < max ? () => onChanged(value + 1) : null,
                icon: const Icon(Icons.add),
              ),
              IconButton(
                onPressed: value > effectiveMin ? () => onChanged(value - 1) : null,
                icon: const Icon(Icons.remove),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Future<void> _testTicketReply() async {
    setState(() => _testingTicketReply = true);
    try {
      final result = await _service.testSupportAutoReply(
        source: _supportTicketReplySource,
        model: _supportTicketReplyModelCtrl.text.trim(),
      );
      if (!mounted) return;
      final preview = result['preview']?.toString() ?? '';
      await showDialog<void>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: Text(appL10n().supportTicketReplyTest),
          content: Text(preview.isEmpty ? appL10n().aAiProviderCredentialsAdminConnected : preview),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: Text(appL10n().close),
            ),
          ],
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(ErrorExtractor.forContext(e, context))),
        );
      }
    } finally {
      if (mounted) setState(() => _testingTicketReply = false);
    }
  }

  Future<void> _saveConfiguration() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() => _isLoading = true);

    try {
      final all = <String, dynamic>{
        'app_name': _appName.trim(),
        'app_version': _appVersion.trim(),
        'default_language': _defaultLanguage,
        'default_theme': _defaultTheme,
        'default_theme_id': _defaultThemeId,
        'default_timezone': _defaultDisplayTimezone.trim(),
        'enable_maintenance_mode': _enableMaintenanceMode,
        'max_file_size': _maxFileSize,
        'max_users': _maxUsers,
        'enable_registration': _enableRegistration,
        'enable_email_verification': _enableEmailVerification,
        'show_unverified_contact_reminder': _showUnverifiedContactReminder,
        'show_messenger_link_prompt': _showMessengerLinkPrompt,
        'session_timeout': _sessionTimeout,
        'mcp_oauth_session_days': _mcpOauthSessionDays,
        'business_creation_verification_requirement': _businessCreationRequirement,
        'legacy_api_import_enabled': _legacyApiImportEnabled,
        'legacy_api_import_disabled_message': _legacyApiImportDisabledMessageCtrl.text.trim(),
        'support_tickets_enabled': _supportTicketsEnabled,
        'support_ticket_auto_reply_enabled': _supportTicketAutoReply,
        'support_ticket_reply_source': _supportTicketReplySource,
        'support_ticket_reply_model': _supportTicketReplyModelCtrl.text.trim(),
        'support_tickets_disabled_message': _supportTicketsDisabledMessageCtrl.text.trim(),
        'support_billing_mode': _supportBillingMode,
        'support_free_quota_per_month': _supportFreeQuotaPerMonth,
        'support_grace_period_days': _supportGracePeriodDays,
        'support_allow_read_without_subscription': _supportAllowReadWithoutSub,
        'support_require_subscription_to_reply': _supportRequireSubToReply,
        'support_invoice_prefix': _supportInvoicePrefixCtrl.text.trim(),
        'support_paid_priority_boost': _supportPaidPriorityBoost,
        'sms_destination_rate_enabled': _smsDestinationRateEnabled,
        'sms_destination_rate_max_sends': _smsDestinationRateMaxSends,
        'sms_destination_rate_window_minutes': _smsDestinationRateWindowMinutes,
        'captcha_max_attempts': _captchaMaxAttempts,
        'captcha_length': _captchaLength,
        'captcha_ttl_seconds': _captchaTtlSeconds,
        'captcha_mode': _captchaMode,
        'captcha_bind_ip': _captchaBindIp,
        'captcha_strong_image': _captchaStrongImage,
        'captcha_rate_max': _captchaRateMax,
        'captcha_rate_window_sec': _captchaRateWindowSec,
        'login_rate_max_short': _loginRateMaxShort,
        'login_rate_window_short_sec': _loginRateWindowShortSec,
        'login_rate_max_long': _loginRateMaxLong,
        'login_rate_window_long_sec': _loginRateWindowLongSec,
        'register_rate_max': _registerRateMax,
        'register_rate_window_sec': _registerRateWindowSec,
        'forgot_password_rate_max': _forgotPasswordRateMax,
        'forgot_password_rate_window_sec': _forgotPasswordRateWindowSec,
        'reset_password_rate_max': _resetPasswordRateMax,
        'reset_password_rate_window_sec': _resetPasswordRateWindowSec,
        'password_reset_otp_rate_max': _passwordResetOtpRateMax,
        'password_reset_otp_rate_window_sec': _passwordResetOtpRateWindowSec,
        'login_backoff_max_fails': _loginBackoffMaxFails,
        'login_backoff_window_minutes': _loginBackoffWindowMinutes,
        'login_backoff_seconds': _loginBackoffSeconds,
        'firewall_auto_ban_on_login_fail': _firewallAutoBanOnLoginFail,
        'firewall_auto_ban_duration_sec': _firewallAutoBanDurationSec,
      };
      const sections = <List<String>>[
        [
          'app_name',
          'app_version',
          'default_language',
          'default_theme',
          'default_theme_id',
          'default_timezone',
          'enable_maintenance_mode',
          'max_file_size',
          'max_users',
        ],
        [
          'enable_registration',
          'enable_email_verification',
          'show_unverified_contact_reminder',
          'show_messenger_link_prompt',
          'session_timeout',
          'mcp_oauth_session_days',
          'business_creation_verification_requirement',
          'legacy_api_import_enabled',
          'legacy_api_import_disabled_message',
        ],
        [
          'support_tickets_enabled',
          'support_ticket_auto_reply_enabled',
          'support_ticket_reply_source',
          'support_ticket_reply_model',
          'support_tickets_disabled_message',
          'support_billing_mode',
          'support_free_quota_per_month',
          'support_grace_period_days',
          'support_allow_read_without_subscription',
          'support_require_subscription_to_reply',
          'support_invoice_prefix',
          'support_paid_priority_boost',
        ],
        [
          'sms_destination_rate_enabled',
          'sms_destination_rate_max_sends',
          'sms_destination_rate_window_minutes',
          'captcha_max_attempts',
          'captcha_length',
          'captcha_ttl_seconds',
          'captcha_mode',
          'captcha_bind_ip',
          'captcha_strong_image',
          'captcha_rate_max',
          'captcha_rate_window_sec',
          'login_rate_max_short',
          'login_rate_window_short_sec',
          'login_rate_max_long',
          'login_rate_window_long_sec',
          'register_rate_max',
          'register_rate_window_sec',
          'forgot_password_rate_max',
          'forgot_password_rate_window_sec',
          'reset_password_rate_max',
          'reset_password_rate_window_sec',
          'password_reset_otp_rate_max',
          'password_reset_otp_rate_window_sec',
          'login_backoff_max_fails',
          'login_backoff_window_minutes',
          'login_backoff_seconds',
          'firewall_auto_ban_on_login_fail',
          'firewall_auto_ban_duration_sec',
        ],
      ];
      final keys = sections[_configSection];
      await _service.updateSystemConfiguration({
        for (final key in keys) key: all[key],
      });

      if (mounted) {
        final t = appL10n();
        SnackBarHelper.showSuccess(context, message: t.settingsSavedSuccessfully);
      }
    } catch (e) {
      if (mounted) {
        final t = appL10n();
        final err = ErrorExtractor.forContext(e, context);
        SnackBarHelper.showError(context, message: '${t.errorSavingSettings}: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }
}
