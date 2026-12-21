import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:dio/dio.dart';
import '../config/brand_config.dart';
import '../core/api_client.dart';
import '../models/email_models.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class EmailService {
  static final EmailService _instance = EmailService._internal();
  factory EmailService() => _instance;
  EmailService._internal();

  late final ApiClient _apiClient;

  void _initializeApiClient() {
    _apiClient = ApiClient();
  }

  void _ensureApiClientInitialized() {
    try {
      _apiClient;
    } catch (e) {
      _initializeApiClient();
    }
  }

  /// Send email using configured SMTP
  Future<SendEmailResponse> sendEmail(SendEmailRequest request) async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.post<Map<String, dynamic>>(
        '/api/v1/admin/email/send',
        data: request.toJson(),
      );

      return SendEmailResponse.fromJson(response.data!);
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Send welcome email to new user
  Future<SendEmailResponse> sendWelcomeEmail(String userEmail, String userName) async {
    _ensureApiClientInitialized();
    return sendEmail(SendEmailRequest(
      to: userEmail,
      subject: BrandConfig.rebrand(_svcL10n().emailSvcWelcomeToHesabix),
      body: BrandConfig.rebrand(
        _svcL10n().emailSvcHelloP0WelcomeToHesabixWe('${userName}'),
      ),
      htmlBody: BrandConfig.rebrand('''
        <h2>${_svcL10n().emailWelcomeHtmlTitle}</h2>
        <p>${_svcL10n().emailWelcomeHtmlHelloP0(userName)}</p>
        <p>${_svcL10n().emailWelcomeHtmlBody}</p>
        <p>${_svcL10n().emailWelcomeHtmlSignoff}<br>${_svcL10n().emailWelcomeHtmlTeam}</p>
      '''),
    ));
  }

  /// Send password reset email
  Future<SendEmailResponse> sendPasswordResetEmail(String userEmail, String resetLink) async {
    _ensureApiClientInitialized();
    return sendEmail(SendEmailRequest(
      to: userEmail,
      subject: _svcL10n().emailSvcPasswordRecovery,
      body: _svcL10n().emailSvcClickTheLinkBelowToReset('${resetLink}'),
      htmlBody: '''
        <h2>${_svcL10n().emailResetHtmlTitle}</h2>
        <p>${_svcL10n().emailResetHtmlBody}</p>
        <p><a href="$resetLink" style="background-color: #007bff; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">${_svcL10n().emailResetHtmlButton}</a></p>
        <p>${_svcL10n().emailResetHtmlExpiry}</p>
      ''',
    ));
  }

  /// Send notification email
  Future<SendEmailResponse> sendNotificationEmail(String userEmail, String title, String message) async {
    _ensureApiClientInitialized();
    return sendEmail(SendEmailRequest(
      to: userEmail,
      subject: title,
      body: message,
      htmlBody: '''
        <h2>$title</h2>
        <p>$message</p>
      ''',
    ));
  }

  /// Send custom email
  Future<SendEmailResponse> sendCustomEmail({
    required String to,
    required String subject,
    required String body,
    String? htmlBody,
    int? configId,
  }) async {
    _ensureApiClientInitialized();
    return sendEmail(SendEmailRequest(
      to: to,
      subject: subject,
      body: body,
      htmlBody: htmlBody,
      configId: configId,
    ));
  }

  /// Get all email configurations
  Future<EmailConfigListResponse> getEmailConfigs() async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.get<Map<String, dynamic>>(
        '/api/v1/admin/email/configs',
      );

      final data = response.data!;
      return EmailConfigListResponse(
        success: data['success'] as bool? ?? true,
        data: (data['data'] as List? ?? [])
            .map((item) => EmailConfig.fromJson(item as Map<String, dynamic>))
            .toList(),
        message: data['message'] as String? ?? '',
      );
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Get specific email configuration
  Future<EmailConfigResponse> getEmailConfig(int configId) async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.get<Map<String, dynamic>>(
        '/api/v1/admin/email/configs/$configId',
      );

      final data = response.data!;
      return EmailConfigResponse(
        success: data['success'] as bool? ?? true,
        data: EmailConfig.fromJson(data['data'] as Map<String, dynamic>),
        message: data['message'] as String? ?? '',
      );
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Create new email configuration
  Future<EmailConfigResponse> createEmailConfig(CreateEmailConfigRequest request) async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.post<Map<String, dynamic>>(
        '/api/v1/admin/email/configs',
        data: request.toJson(),
      );

      final data = response.data!;
      return EmailConfigResponse(
        success: data['success'] as bool? ?? true,
        data: EmailConfig.fromJson(data['data'] as Map<String, dynamic>),
        message: data['message'] as String? ?? '',
      );
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Update email configuration
  Future<EmailConfigResponse> updateEmailConfig(int configId, UpdateEmailConfigRequest request) async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.put<Map<String, dynamic>>(
        '/api/v1/admin/email/configs/$configId',
        data: request.toJson(),
      );

      final data = response.data!;
      return EmailConfigResponse(
        success: data['success'] as bool? ?? true,
        data: EmailConfig.fromJson(data['data'] as Map<String, dynamic>),
        message: data['message'] as String? ?? '',
      );
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Delete email configuration
  Future<void> deleteEmailConfig(int configId) async {
    _ensureApiClientInitialized();
    try {
      await _apiClient.delete('/api/v1/admin/email/configs/$configId');
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Test email configuration connection
  Future<TestConnectionResponse> testEmailConfig(int configId) async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.post<Map<String, dynamic>>(
        '/api/v1/admin/email/configs/$configId/test',
      );

      final data = response.data!;
      return TestConnectionResponse.fromJson(data);
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  Future<TestConnectionResponse> testImapEmailConfig(int configId) async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.post<Map<String, dynamic>>(
        '/api/v1/admin/email/configs/$configId/test-imap',
      );
      return TestConnectionResponse.fromJson(response.data!);
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  Future<Map<String, dynamic>> pollSupportMailbox() async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.post<Map<String, dynamic>>(
        '/api/v1/admin/email/support/poll',
      );
      return (response.data?['data'] as Map<String, dynamic>?) ?? {};
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  Future<List<SupportEmailActivityItem>> getSupportEmailActivity() async {
    _ensureApiClientInitialized();
    try {
      final response = await _apiClient.get<Map<String, dynamic>>(
        '/api/v1/admin/email/support/activity',
      );
      final data = response.data?['data'];
      if (data is! List) return [];
      return data
          .whereType<Map>()
          .map((item) => SupportEmailActivityItem.fromJson(Map<String, dynamic>.from(item)))
          .toList();
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Activate email configuration
  Future<void> activateEmailConfig(int configId) async {
    _ensureApiClientInitialized();
    try {
      await _apiClient.post('/api/v1/admin/email/configs/$configId/activate');
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Set email configuration as default
  Future<void> setDefaultEmailConfig(int configId) async {
    _ensureApiClientInitialized();
    try {
      await _apiClient.post('/api/v1/admin/email/configs/$configId/set-default');
    } on DioException catch (e) {
      throw _handleError(e);
    }
  }

  /// Handle API errors
  String _handleError(DioException e) {
    if (e.response != null) {
      final data = e.response!.data;
      if (data is Map<String, dynamic>) {
        // پاسخ‌های ساختارمند شامل success/error/details
        final structuredError = data['error'];
        if (structuredError is Map<String, dynamic>) {
          final detailsMsg = _formatErrorDetails(structuredError['details']);
          final message = structuredError['message']?.toString();
          if (detailsMsg != null && detailsMsg.isNotEmpty) {
            return message != null && message.isNotEmpty ? '$message\n$detailsMsg' : detailsMsg;
          }
          if (message != null && message.isNotEmpty) {
            return message;
          }
        }
        if (data.containsKey('detail')) {
          return data['detail'].toString();
        }
        if (data.containsKey('message')) {
          return data['message'].toString();
        }
      }
      return _svcL10n().emailSvcServerCommunicationErrorP0('${e.response!.statusCode}');
    } else if (e.type == DioExceptionType.connectionTimeout) {
      return _svcL10n().emailSvcCouldNotConnectToTheServer;
    } else if (e.type == DioExceptionType.receiveTimeout) {
      return _svcL10n().emailSvcTheServerResponseTimedOut;
    } else {
      return _svcL10n().emailSvcUnknownErrorP0('${e.message}');
    }
  }

  String? _formatErrorDetails(dynamic rawDetails) {
    if (rawDetails is! List) {
      return null;
    }
    final messages = <String>[];
    for (final item in rawDetails) {
      if (item is! Map<String, dynamic>) {
        continue;
      }
      final loc = _localizeFieldPath(item['loc']);
      final msg = item['msg']?.toString();
      if ((loc?.isNotEmpty ?? false) && (msg?.isNotEmpty ?? false)) {
        messages.add('$loc: $msg');
      } else if (msg?.isNotEmpty ?? false) {
        messages.add(msg!);
      }
    }
    if (messages.isEmpty) {
      return null;
    }
    return messages.join('\n');
  }

  String? _localizeFieldPath(dynamic loc) {
    if (loc is! List) {
      return loc?.toString();
    }
    final labels = <String>[];
    for (final part in loc) {
      if (part is! String) {
        continue;
      }
      labels.add(_mapFieldLabel(part));
    }
    if (labels.isEmpty) {
      return null;
    }
    return labels.join(' › ');
  }

  String _mapFieldLabel(String key) {
    switch (key) {
      case 'body':
        return _svcL10n().emailSvcRequestBody;
      case 'name':
        return _svcL10n().emailSvcConfigName;
      case 'smtp_host':
        return _svcL10n().emailSvcSmtpHost;
      case 'smtp_port':
        return _svcL10n().emailSvcSmtpPort;
      case 'smtp_username':
        return _svcL10n().emailSvcSmtpUsername;
      case 'smtp_password':
        return _svcL10n().emailSvcSmtpPassword;
      case 'use_tls':
        return 'TLS';
      case 'use_ssl':
        return 'SSL';
      case 'from_email':
        return _svcL10n().emailSvcSenderEmail;
      case 'from_name':
        return _svcL10n().emailSvcSenderName;
      case 'is_active':
        return _svcL10n().emailSvcEnabled;
      default:
        return key;
    }
  }
}
