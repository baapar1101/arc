import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/models/email_models.dart';
import 'package:hesabix_ui/services/email_service.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart';
import '../../utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

class EmailSettingsPage extends StatefulWidget {
  const EmailSettingsPage({super.key});

  @override
  State<EmailSettingsPage> createState() => _EmailSettingsPageState();
}

class _EmailSettingsPageState extends State<EmailSettingsPage> {
  final EmailService _emailService = EmailService();
  final _formKey = GlobalKey<FormState>();
  bool _isLoading = false;
  bool _isTesting = false;
  bool _isTestingImap = false;
  bool _isPolling = false;
  List<EmailConfig> _configs = [];
  EmailConfig? _selectedConfig;
  List<SupportEmailActivityItem> _activity = [];

  // Form controllers
  final _nameController = TextEditingController();
  final _smtpHostController = TextEditingController();
  final _smtpPortController = TextEditingController();
  final _smtpUsernameController = TextEditingController();
  final _smtpPasswordController = TextEditingController();
  final _fromEmailController = TextEditingController();
  final _fromNameController = TextEditingController();
  final _imapHostController = TextEditingController();
  final _imapPortController = TextEditingController();
  final _imapUsernameController = TextEditingController();
  final _imapPasswordController = TextEditingController();
  final _imapFolderController = TextEditingController(text: 'INBOX');
  final _skipLocalpartsController = TextEditingController();
  final _skipAddressesController = TextEditingController();
  final _pollSecondsController = TextEditingController(text: '60');
  final _maxAutoRepliesController = TextEditingController(text: '3');
  final _maxInboundController = TextEditingController(text: '10');
  bool _useTls = true;
  bool _useSsl = false;
  bool _isActive = true;
  bool _isEditing = false;
  bool _imapUseSsl = true;
  bool _verifyTls = true;
  bool _supportEnabled = false;
  String _purpose = 'transactional';

  @override
  void initState() {
    super.initState();
    _initializeApiClient();
    _loadConfigs();
  }

  void _initializeApiClient() {
    // Initialize ApiClient - it will get AuthStore from global state
    // AuthStore should be bound in main.dart or app initialization
  }

  @override
  void dispose() {
    _nameController.dispose();
    _smtpHostController.dispose();
    _smtpPortController.dispose();
    _smtpUsernameController.dispose();
    _smtpPasswordController.dispose();
    _fromEmailController.dispose();
    _fromNameController.dispose();
    _imapHostController.dispose();
    _imapPortController.dispose();
    _imapUsernameController.dispose();
    _imapPasswordController.dispose();
    _imapFolderController.dispose();
    _skipLocalpartsController.dispose();
    _skipAddressesController.dispose();
    _pollSecondsController.dispose();
    _maxAutoRepliesController.dispose();
    _maxInboundController.dispose();
    super.dispose();
  }

  Future<void> _loadConfigs() async {
    setState(() => _isLoading = true);
    try {
      final results = await Future.wait([
        _emailService.getEmailConfigs(),
        _emailService.getSupportEmailActivity(),
      ]);
      final response = results[0] as EmailConfigListResponse;
      setState(() {
        _configs = response.data;
        _activity = results[1] as List<SupportEmailActivityItem>;
        _selectedConfig = _configs.where((config) => config.isDefault).isNotEmpty 
            ? _configs.where((config) => config.isDefault).first
            : (_configs.isNotEmpty ? _configs.first : null);
      });
    } catch (e) {
      if (mounted) {
        _showErrorSnackBar(ErrorExtractor.forContext(e, context));
      }
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  Future<void> _saveConfig() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() => _isLoading = true);
    try {
      final t = appL10n();
      
      if (_isEditing && _selectedConfig != null) {
        // Update existing config
        final request = UpdateEmailConfigRequest(
          name: _nameController.text,
          smtpHost: _smtpHostController.text,
          smtpPort: int.parse(_smtpPortController.text),
          smtpUsername: _smtpUsernameController.text,
          smtpPassword: _smtpPasswordController.text,
          useTls: _useTls,
          useSsl: _useSsl,
          fromEmail: _fromEmailController.text,
          fromName: _fromNameController.text,
          isActive: _isActive,
          purpose: _purpose,
          imapHost: _imapHostController.text.trim().isEmpty ? null : _imapHostController.text.trim(),
          imapPort: int.tryParse(_imapPortController.text),
          imapUsername: _imapUsernameController.text.trim().isEmpty ? null : _imapUsernameController.text.trim(),
          imapPassword: _imapPasswordController.text,
          imapUseSsl: _imapUseSsl,
          imapFolder: _imapFolderController.text.trim().isEmpty ? 'INBOX' : _imapFolderController.text.trim(),
          verifyTls: _verifyTls,
          supportEnabled: _supportEnabled,
          skipLocalparts: _skipLocalpartsController.text.trim().isEmpty ? null : _skipLocalpartsController.text.trim(),
          skipAddresses: _skipAddressesController.text.trim().isEmpty ? null : _skipAddressesController.text.trim(),
          maxAutoRepliesPerThread: int.tryParse(_maxAutoRepliesController.text) ?? 3,
          maxInboundPerSenderDay: int.tryParse(_maxInboundController.text) ?? 10,
          pollSeconds: int.tryParse(_pollSecondsController.text) ?? 60,
        );

        await _emailService.updateEmailConfig(_selectedConfig!.id, request);
        _showSuccessSnackBar(t.emailConfigUpdatedSuccessfully);
      } else {
        // Create new config
        final request = CreateEmailConfigRequest(
          name: _nameController.text,
          smtpHost: _smtpHostController.text,
          smtpPort: int.parse(_smtpPortController.text),
          smtpUsername: _smtpUsernameController.text,
          smtpPassword: _smtpPasswordController.text,
          useTls: _useTls,
          useSsl: _useSsl,
          fromEmail: _fromEmailController.text,
          fromName: _fromNameController.text,
          isActive: _isActive,
          purpose: _purpose,
          imapHost: _imapHostController.text.trim().isEmpty ? null : _imapHostController.text.trim(),
          imapPort: int.tryParse(_imapPortController.text),
          imapUsername: _imapUsernameController.text.trim().isEmpty ? null : _imapUsernameController.text.trim(),
          imapPassword: _imapPasswordController.text.trim().isEmpty ? null : _imapPasswordController.text,
          imapUseSsl: _imapUseSsl,
          imapFolder: _imapFolderController.text.trim().isEmpty ? 'INBOX' : _imapFolderController.text.trim(),
          verifyTls: _verifyTls,
          supportEnabled: _supportEnabled,
          skipLocalparts: _skipLocalpartsController.text.trim().isEmpty ? null : _skipLocalpartsController.text.trim(),
          skipAddresses: _skipAddressesController.text.trim().isEmpty ? null : _skipAddressesController.text.trim(),
          maxAutoRepliesPerThread: int.tryParse(_maxAutoRepliesController.text) ?? 3,
          maxInboundPerSenderDay: int.tryParse(_maxInboundController.text) ?? 10,
          pollSeconds: int.tryParse(_pollSecondsController.text) ?? 60,
        );

        await _emailService.createEmailConfig(request);
        _showSuccessSnackBar(t.emailConfigSavedSuccessfully);
      }
      
      if (!mounted) return;
      _loadConfigs();
      _clearForm();
    } catch (e) {
      if (mounted) {
        _showErrorSnackBar(ErrorExtractor.forContext(e, context));
      }
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  Future<void> _testImap() async {
    if (_selectedConfig == null) return;
    setState(() => _isTestingImap = true);
    try {
      final response = await _emailService.testImapEmailConfig(_selectedConfig!.id);
      if (!mounted) return;
      final t = appL10n();
      if (response.connected) {
        _showSuccessSnackBar(t.connectionSuccessful);
      } else {
        _showConnectionErrorDialog(
          response.errorMessage ?? t.connectionFailed,
          errorDetails: response.errorDetails,
        );
      }
    } catch (e) {
      if (!mounted) return;
      _showConnectionErrorDialog(ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) {
        setState(() => _isTestingImap = false);
      }
    }
  }

  Future<void> _pollNow() async {
    setState(() => _isPolling = true);
    try {
      await _emailService.pollSupportMailbox();
      if (!mounted) return;
      _showSuccessSnackBar(appL10n().aEmailSettingsPagePollNow);
      await _loadConfigs();
    } catch (e) {
      if (mounted) {
        _showErrorSnackBar(ErrorExtractor.forContext(e, context));
      }
    } finally {
      if (mounted) {
        setState(() => _isPolling = false);
      }
    }
  }

  Future<void> _testConnection() async {
    if (_selectedConfig == null) return;
    final config = _selectedConfig!;

    setState(() => _isTesting = true);
    try {
      final response = await _emailService.testEmailConfig(config.id);
      if (!mounted) return;
      final t = appL10n();
      if (response.connected) {
        _showSuccessSnackBar(t.connectionSuccessful);
      } else {
        // نمایش Dialog با جزئیات خطا
        _showConnectionErrorDialog(
          response.errorMessage ?? t.connectionFailed,
          errorDetails: response.errorDetails,
        );
      }
    } catch (e) {
      if (!mounted) return;
      // نمایش Dialog با جزئیات خطا
      _showConnectionErrorDialog(ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) {
        setState(() => _isTesting = false);
      }
    }
  }

  Future<void> _showConnectionErrorDialog(
    String errorMessage, {
    Map<String, dynamic>? errorDetails,
  }) async {
    if (!mounted) return;
    final t = appL10n();
    
    // ساخت متن کامل برای کپی
    String fullErrorText = errorMessage;
    if (errorDetails != null) {
      fullErrorText += '\n\n=== ${appL10n().aEmailSettingsPageTechnicalDetails} ===\n';
      if (errorDetails['error_type'] != null) {
        fullErrorText += '${appL10n().aEmailSettingsPageErrorType}: ${errorDetails['error_type']}\n';
      }
      if (errorDetails['host'] != null) {
        fullErrorText += '${appL10n().ftpHost}: ${errorDetails['host']}\n';
      }
      if (errorDetails['port'] != null) {
        fullErrorText += '${appL10n().ftpPort}: ${errorDetails['port']}\n';
      }
      if (errorDetails['use_ssl'] != null) {
        fullErrorText += 'SSL: ${errorDetails['use_ssl']}\n';
      }
      if (errorDetails['use_tls'] != null) {
        fullErrorText += 'TLS: ${errorDetails['use_tls']}\n';
      }
      if (errorDetails['raw_error'] != null) {
        fullErrorText += '\n${appL10n().aEmailSettingsPageRawError}:\n${errorDetails['raw_error']}\n';
      }
    }
    
    await showGlassDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: Row(
          children: [
            Icon(
              Icons.error_outline,
              color: Theme.of(context).colorScheme.error,
              size: 28,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                t.connectionFailed,
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
            ),
          ],
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                appL10n().aEmailSettingsPageErrorDetails,
                style: const TextStyle(
                  fontWeight: FontWeight.w600,
                  fontSize: 13,
                ),
              ),
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.errorContainer,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: Theme.of(context).colorScheme.error.withOpacity(0.3),
                  ),
                ),
                child: SelectableText(
                  errorMessage,
                  style: TextStyle(
                    color: Theme.of(context).colorScheme.onErrorContainer,
                    fontFamily: 'monospace',
                    fontSize: 13,
                  ),
                ),
              ),
              if (errorDetails != null) ...[
                const SizedBox(height: 16),
                Text(
                  appL10n().aEmailSettingsPageTechnicalDetails2,
                  style: const TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                  ),
                ),
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surfaceVariant,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(
                      color: Theme.of(context).colorScheme.outline.withOpacity(0.3),
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (errorDetails['error_type'] != null)
                        _buildDetailRow(appL10n().aEmailSettingsPageErrorType, errorDetails['error_type'].toString()),
                      if (errorDetails['host'] != null)
                        _buildDetailRow(appL10n().ftpHost, errorDetails['host'].toString()),
                      if (errorDetails['port'] != null)
                        _buildDetailRow(appL10n().ftpPort, errorDetails['port'].toString()),
                      if (errorDetails['use_ssl'] != null)
                        _buildDetailRow('SSL', errorDetails['use_ssl'].toString()),
                      if (errorDetails['use_tls'] != null)
                        _buildDetailRow('TLS', errorDetails['use_tls'].toString()),
                    ],
                  ),
                ),
                if (errorDetails['raw_error'] != null) ...[
                  const SizedBox(height: 12),
                  ExpansionTile(
                    title: Text(
                      appL10n().aEmailSettingsPageRawError,
                      style: const TextStyle(fontSize: 13),
                    ),
                    children: [
                      Container(
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: Theme.of(context).colorScheme.surface,
                          borderRadius: BorderRadius.circular(4),
                        ),
                        child: SelectableText(
                          errorDetails['raw_error'].toString(),
                          style: TextStyle(
                            fontFamily: 'monospace',
                            fontSize: 11,
                            color: Theme.of(context).colorScheme.onSurface,
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
              ],
              const SizedBox(height: 16),
              Text(
                appL10n().aEmailSettingsPageSuggestions,
                style: const TextStyle(
                  fontWeight: FontWeight.w600,
                  fontSize: 13,
                ),
              ),
              const SizedBox(height: 8),
              _buildSuggestionItem(appL10n().aEmailSettingsPageCheckTheSmtpHost),
              _buildSuggestionItem(appL10n().aEmailSettingsPageCheckThePortUsually25587),
              _buildSuggestionItem(appL10n().aEmailSettingsPageCheckTheUsernameAndPassword),
              _buildSuggestionItem(appL10n().aEmailSettingsPageCheckTlsSsl),
              _buildSuggestionItem(appL10n().aEmailSettingsPageCheckTheFirewallAndNetwork),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: Text(appL10n().close),
          ),
          TextButton(
            onPressed: () {
              Navigator.of(context).pop();
              Clipboard.setData(ClipboardData(text: fullErrorText));
              _showSuccessSnackBar(appL10n().aEmailSettingsPageDetailsCopied);
            },
            child: Text(appL10n().aEmailSettingsPageCopyError),
          ),
        ],
      ),
    );
  }

  Widget _buildDetailRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 80,
            child: Text(
              '$label:',
              style: const TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: 12,
              ),
            ),
          ),
          Expanded(
            child: Text(
              value,
              style: const TextStyle(
                fontSize: 12,
                fontFamily: 'monospace',
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSuggestionItem(String text) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            Icons.check_circle_outline,
            size: 16,
            color: Theme.of(context).colorScheme.primary,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              text,
              style: const TextStyle(fontSize: 13),
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _setAsDefault(EmailConfig config) async {
    final t = appL10n();
    final confirmed = await showGlassDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t.setDefaultConfirm),
        content: Text(t.setDefaultConfirm),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(t.cancel),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(t.confirm),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    setState(() => _isLoading = true);
    try {
      await _emailService.setDefaultEmailConfig(config.id);
      _showSuccessSnackBar(t.defaultSetSuccessfully);
      // Force refresh the configs and update selected config
      await _loadConfigs();
      // Update selected config to the one that was just set as default
      _selectedConfig = _configs.firstWhere((c) => c.id == config.id);
    } catch (e) {
      _showErrorSnackBar(t.defaultSetFailed);
    } finally {
      setState(() => _isLoading = false);
    }
  }

  Future<void> _sendTestEmail() async {
    if (_selectedConfig == null) return;

    try {
      final t = appL10n();
      await _emailService.sendCustomEmail(
        to: _fromEmailController.text,
        subject: t.testEmailSubject,
        body: t.testEmailBody,
        configId: _selectedConfig!.id,
      );
      _showSuccessSnackBar(t.testEmailSentSuccessfully);
    } catch (e) {
      if (mounted) {
        _showErrorSnackBar(ErrorExtractor.forContext(e, context));
      }
    }
  }

  void _clearForm() {
    _nameController.clear();
    _smtpHostController.clear();
    _smtpPortController.clear();
    _smtpUsernameController.clear();
    _smtpPasswordController.clear();
    _fromEmailController.clear();
    _fromNameController.clear();
    _imapHostController.clear();
    _imapPortController.clear();
    _imapUsernameController.clear();
    _imapPasswordController.clear();
    _imapFolderController.text = 'INBOX';
    _skipLocalpartsController.clear();
    _skipAddressesController.clear();
    _pollSecondsController.text = '60';
    _maxAutoRepliesController.text = '3';
    _maxInboundController.text = '10';
    _useTls = true;
    _useSsl = false;
    _isActive = true;
    _isEditing = false;
    _imapUseSsl = true;
    _verifyTls = true;
    _supportEnabled = false;
    _purpose = 'transactional';
    _selectedConfig = null;
  }

  void _showErrorSnackBar(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: SemanticColorResolver.negative(context),
      ),
    );
  }

  void _showSuccessSnackBar(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: SemanticColorResolver.positive(context),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final t = appL10n();

    return AdminCompactScaffold(
      title: t.emailSettings,
      subtitle: appL10n().aEmailSettingsPageSystemEmailDelivery,
      actions: [
        IconButton(
          tooltip: appL10n().workflowRefresh,
          onPressed: _loadConfigs,
          icon: const Icon(Icons.refresh, size: 20),
        ),
      ],
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: context.settingsHub.pagePadding,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _buildConfigList(theme, colorScheme, t),
                  const SizedBox(height: 24),
                  _buildConfigForm(theme, colorScheme, t),
                  const SizedBox(height: 24),
                  _buildActivity(theme, colorScheme, t),
                ],
              ),
            ),
    );
  }

  Widget _buildConfigList(ThemeData theme, ColorScheme colorScheme, AppLocalizations t) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              t.emailConfigurations,
              style: context.settingsHub.cardTitleStyle(theme.textTheme, color: colorScheme.onSurface),
            ),
            const SizedBox(height: 16),
            if (_configs.isEmpty)
              Text(
                t.noEmailConfigurations,
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: colorScheme.onSurface.withValues(alpha: 0.6),
                ),
              )
            else
              ..._configs.map((config) => _buildConfigItem(config, theme, colorScheme, t)),
          ],
        ),
      ),
    );
  }

  Widget _buildConfigItem(EmailConfig config, ThemeData theme, ColorScheme colorScheme, AppLocalizations t) {
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: Icon(
          config.isActive ? Icons.email : Icons.email_outlined,
          color: config.isActive ? SemanticColorResolver.positive(context) : colorScheme.onSurface.withValues(alpha: 0.6),
        ),
        title: Row(
          children: [
            Text(config.name),
            if (config.isDefault) ...[
              SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: SemanticColorResolver.info(context).withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  t.currentDefault,
                  style: TextStyle(
                    color: SemanticColorResolver.info(context),
                    fontSize: 10,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
            ],
          ],
        ),
        subtitle: Text(
          config.purpose == 'support'
              ? '${config.fromEmail} · ${t.aEmailSettingsPagePurposeSupport}'
              : '${config.smtpHost}:${config.smtpPort}',
        ),
        trailing: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (config.isActive)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: SemanticColorResolver.positive(context).withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  t.active,
                  style: TextStyle(
                    color: SemanticColorResolver.positive(context),
                    fontSize: 12,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
            const SizedBox(width: 8),
            IconButton(
              icon: const Icon(Icons.edit),
              onPressed: () => _editConfig(config),
              tooltip: t.edit,
            ),
            if (!config.isDefault)
              IconButton(
                icon: const Icon(Icons.star_outline),
                onPressed: () => _setAsDefault(config),
                tooltip: t.makeDefault,
              ),
            IconButton(
              icon: const Icon(Icons.delete),
              onPressed: config.isDefault ? null : () => _deleteConfig(config.id),
              tooltip: config.isDefault ? t.cannotDeleteDefault : t.delete,
            ),
          ],
        ),
        onTap: () => _selectConfig(config),
      ),
    );
  }

  Widget _buildConfigForm(ThemeData theme, ColorScheme colorScheme, AppLocalizations t) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                _isEditing ? t.editEmailConfiguration : t.addEmailConfiguration,
                style: context.settingsHub.cardTitleStyle(theme.textTheme, color: colorScheme.onSurface),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: _nameController,
                      decoration: InputDecoration(
                        labelText: t.configurationName,
                        border: const OutlineInputBorder(),
                      ),
                      validator: (value) {
                        if (value == null || value.isEmpty) {
                          return t.requiredField;
                        }
                        return null;
                      },
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: TextFormField(
                      controller: _smtpHostController,
                      decoration: InputDecoration(
                        labelText: t.smtpHost,
                        border: const OutlineInputBorder(),
                      ),
                      validator: (value) {
                        if (value == null || value.isEmpty) {
                          return t.requiredField;
                        }
                        return null;
                      },
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: _smtpPortController,
                      decoration: InputDecoration(
                        labelText: t.smtpPort,
                        border: const OutlineInputBorder(),
                      ),
                      keyboardType: TextInputType.number,
                      inputFormatters: [
                        EnglishDigitsFormatter(),
                        FilteringTextInputFormatter.digitsOnly,
                      ],
                      validator: (value) {
                        if (value == null || value.isEmpty) {
                          return t.requiredField;
                        }
                        if (int.tryParse(value) == null) {
                          return t.invalidPort;
                        }
                        return null;
                      },
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: TextFormField(
                      controller: _smtpUsernameController,
                      decoration: InputDecoration(
                        labelText: t.smtpUsername,
                        border: const OutlineInputBorder(),
                      ),
                      validator: (value) {
                        if (value == null || value.isEmpty) {
                          return t.requiredField;
                        }
                        return null;
                      },
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              TextFormField(
                controller: _smtpPasswordController,
                obscureText: true,
                decoration: InputDecoration(
                  labelText: t.smtpPassword,
                  border: const OutlineInputBorder(),
                  helperText: _isEditing ? t.aEmailSettingsPagePasswordOptionalOnEdit : null,
                ),
                validator: (value) {
                  if (!_isEditing && (value == null || value.isEmpty)) {
                    return t.requiredField;
                  }
                  return null;
                },
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: _fromEmailController,
                      decoration: InputDecoration(
                        labelText: t.fromEmail,
                        border: const OutlineInputBorder(),
                      ),
                      keyboardType: TextInputType.emailAddress,
                      validator: (value) {
                        if (value == null || value.isEmpty) {
                          return t.requiredField;
                        }
                        if (!value.contains('@')) {
                          return t.invalidEmail;
                        }
                        return null;
                      },
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: TextFormField(
                      controller: _fromNameController,
                      decoration: InputDecoration(
                        labelText: t.fromName,
                        border: const OutlineInputBorder(),
                      ),
                      validator: (value) {
                        if (value == null || value.isEmpty) {
                          return t.requiredField;
                        }
                        return null;
                      },
                    ),
                  ),
                ],
              ),
              SizedBox(height: 16),
              Row(
                children: [
                  Checkbox(
                    value: _useTls,
                    onChanged: (value) => setState(() => _useTls = value ?? false),
                  ),
                  Text(t.useTls),
                  const SizedBox(width: 24),
                  Checkbox(
                    value: _useSsl,
                    onChanged: (value) => setState(() => _useSsl = value ?? false),
                  ),
                  Text(t.useSsl),
                  const SizedBox(width: 24),
                  Checkbox(
                    value: _isActive,
                    onChanged: (value) => setState(() => _isActive = value ?? false),
                  ),
                  Text(t.isActive),
                ],
              ),
              const SizedBox(height: 16),
              DropdownButtonFormField<String>(
                value: _purpose,
                decoration: InputDecoration(
                  labelText: t.aEmailSettingsPagePurpose,
                  border: const OutlineInputBorder(),
                ),
                items: [
                  DropdownMenuItem(
                    value: 'transactional',
                    child: Text(t.aEmailSettingsPagePurposeTransactional),
                  ),
                  DropdownMenuItem(
                    value: 'support',
                    child: Text(t.aEmailSettingsPagePurposeSupport),
                  ),
                ],
                onChanged: (value) => setState(() => _purpose = value ?? 'transactional'),
              ),
              if (_purpose == 'support') ...[
                const SizedBox(height: 16),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t.aEmailSettingsPageSupportMailbox),
                  value: _supportEnabled,
                  onChanged: (value) => setState(() => _supportEnabled = value),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t.aEmailSettingsPageImapUseSsl),
                  value: _imapUseSsl,
                  onChanged: (value) => setState(() => _imapUseSsl = value),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t.aEmailSettingsPageVerifyTls),
                  value: _verifyTls,
                  onChanged: (value) => setState(() => _verifyTls = value),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _imapHostController,
                        decoration: InputDecoration(
                          labelText: t.aEmailSettingsPageImapHost,
                          border: const OutlineInputBorder(),
                        ),
                        validator: (value) {
                          if (_purpose == 'support' && _supportEnabled && (value == null || value.isEmpty)) {
                            return t.requiredField;
                          }
                          return null;
                        },
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: TextFormField(
                        controller: _imapPortController,
                        decoration: InputDecoration(
                          labelText: t.aEmailSettingsPageImapPort,
                          border: const OutlineInputBorder(),
                        ),
                        keyboardType: TextInputType.number,
                        inputFormatters: [
                          EnglishDigitsFormatter(),
                          FilteringTextInputFormatter.digitsOnly,
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _imapUsernameController,
                        decoration: InputDecoration(
                          labelText: t.aEmailSettingsPageImapUsername,
                          border: const OutlineInputBorder(),
                        ),
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: TextFormField(
                        controller: _imapPasswordController,
                        obscureText: true,
                        decoration: InputDecoration(
                          labelText: t.aEmailSettingsPageImapPassword,
                          border: const OutlineInputBorder(),
                          helperText: _isEditing ? t.aEmailSettingsPagePasswordOptionalOnEdit : null,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: _imapFolderController,
                  decoration: InputDecoration(
                    labelText: t.aEmailSettingsPageImapFolder,
                    border: const OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _pollSecondsController,
                        decoration: InputDecoration(
                          labelText: t.aEmailSettingsPagePollSeconds,
                          border: const OutlineInputBorder(),
                        ),
                        keyboardType: TextInputType.number,
                        inputFormatters: [
                          EnglishDigitsFormatter(),
                          FilteringTextInputFormatter.digitsOnly,
                        ],
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: TextFormField(
                        controller: _maxAutoRepliesController,
                        decoration: InputDecoration(
                          labelText: t.aEmailSettingsPageMaxAutoReplies,
                          border: const OutlineInputBorder(),
                        ),
                        keyboardType: TextInputType.number,
                        inputFormatters: [
                          EnglishDigitsFormatter(),
                          FilteringTextInputFormatter.digitsOnly,
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: _maxInboundController,
                  decoration: InputDecoration(
                    labelText: t.aEmailSettingsPageMaxInboundDay,
                    border: const OutlineInputBorder(),
                  ),
                  keyboardType: TextInputType.number,
                  inputFormatters: [
                    EnglishDigitsFormatter(),
                    FilteringTextInputFormatter.digitsOnly,
                  ],
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: _skipLocalpartsController,
                  decoration: InputDecoration(
                    labelText: t.aEmailSettingsPageSkipLocalparts,
                    border: const OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: _skipAddressesController,
                  decoration: InputDecoration(
                    labelText: t.aEmailSettingsPageSkipAddresses,
                    border: const OutlineInputBorder(),
                  ),
                ),
                if (_selectedConfig?.lastPollAt != null || (_selectedConfig?.lastPollError?.isNotEmpty ?? false))
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(
                      '${t.aEmailSettingsPageLastPoll}: ${_selectedConfig?.lastPollError ?? _selectedConfig?.lastPollAt?.toIso8601String() ?? ''}',
                      style: theme.textTheme.bodySmall,
                    ),
                  ),
              ],
              const SizedBox(height: 24),
              Row(
                children: [
                  Expanded(
                    child: ElevatedButton(
                      onPressed: _isLoading ? null : _saveConfig,
                      child: _isLoading
                          ? const SizedBox(
                              width: 20,
                              height: 20,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : Text(_isEditing ? t.updateConfiguration : t.saveConfiguration),
                    ),
                  ),
                  const SizedBox(width: 16),
                  if (_selectedConfig != null) ...[
                    Expanded(
                      child: ElevatedButton(
                        onPressed: _isTesting ? null : _testConnection,
                        style: ElevatedButton.styleFrom(
                          backgroundColor: SemanticColorResolver.info(context),
                        ),
                        child: _isTesting
                            ? SizedBox(
                                width: 20,
                                height: 20,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : Text(t.testConnection),
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: ElevatedButton(
                        onPressed: _sendTestEmail,
                        style: ElevatedButton.styleFrom(
                          backgroundColor: SemanticColorResolver.positive(context),
                        ),
                        child: Text(t.sendTestEmail),
                      ),
                    ),
                    if (_purpose == 'support') ...[
                      const SizedBox(width: 16),
                      Expanded(
                        child: ElevatedButton(
                          onPressed: _isTestingImap ? null : _testImap,
                          child: _isTestingImap
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : Text(t.aEmailSettingsPageTestImap),
                        ),
                      ),
                      const SizedBox(width: 16),
                      Expanded(
                        child: ElevatedButton(
                          onPressed: _isPolling ? null : _pollNow,
                          child: _isPolling
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : Text(t.aEmailSettingsPagePollNow),
                        ),
                      ),
                    ],
                  ],
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _selectConfig(EmailConfig config) async {
    setState(() => _selectedConfig = config);
  }

  Future<void> _editConfig(EmailConfig config) async {
    setState(() {
      _selectedConfig = config;
      _isEditing = true;
      _nameController.text = config.name;
      _smtpHostController.text = config.smtpHost;
      _smtpPortController.text = config.smtpPort.toString();
      _smtpUsernameController.text = config.smtpUsername;
      _smtpPasswordController.clear(); // Password is not returned for security
      _fromEmailController.text = config.fromEmail;
      _fromNameController.text = config.fromName;
      _useTls = config.useTls;
      _useSsl = config.useSsl;
      _isActive = config.isActive;
      _purpose = config.purpose;
      _supportEnabled = config.supportEnabled;
      _imapUseSsl = config.imapUseSsl;
      _verifyTls = config.verifyTls;
      _imapHostController.text = config.imapHost ?? '';
      _imapPortController.text = config.imapPort?.toString() ?? '';
      _imapUsernameController.text = config.imapUsername ?? '';
      _imapPasswordController.clear();
      _imapFolderController.text = config.imapFolder;
      _skipLocalpartsController.text = config.skipLocalparts ?? '';
      _skipAddressesController.text = config.skipAddresses ?? '';
      _pollSecondsController.text = config.pollSeconds.toString();
      _maxAutoRepliesController.text = config.maxAutoRepliesPerThread.toString();
      _maxInboundController.text = config.maxInboundPerSenderDay.toString();
    });
  }

  Widget _buildActivity(ThemeData theme, ColorScheme colorScheme, AppLocalizations t) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              t.aEmailSettingsPageSupportActivity,
              style: context.settingsHub.cardTitleStyle(theme.textTheme, color: colorScheme.onSurface),
            ),
            const SizedBox(height: 12),
            if (_activity.isEmpty)
              Text(
                t.opEmailNoThreads,
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: colorScheme.onSurface.withValues(alpha: 0.6),
                ),
              )
            else
              ..._activity.take(20).map(
                (item) => ListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text(item.subject.isEmpty ? item.fromEmail : item.subject),
                  subtitle: Text(
                    '${item.direction} · ${item.fromEmail} · ${item.processStatus}${item.skipReason != null ? ' · ${item.skipReason}' : ''}',
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Future<void> _deleteConfig(int configId) async {
    final t = appL10n();
    final confirmed = await showGlassDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t.deleteConfiguration),
        content: Text(t.deleteConfigurationConfirm),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(t.cancel),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(t.delete),
          ),
        ],
      ),
    );

    if (confirmed == true) {
      try {
      await _emailService.deleteEmailConfig(configId);
      if (!mounted) return;
      final t = appL10n();
      _showSuccessSnackBar(t.emailConfigDeletedSuccessfully);
      _loadConfigs();
      } catch (e) {
        if (mounted) {
          _showErrorSnackBar(ErrorExtractor.forContext(e, context));
        }
      }
    }
  }
}
