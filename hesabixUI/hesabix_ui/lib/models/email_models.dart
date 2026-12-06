import 'package:shamsi_date/shamsi_date.dart';

class EmailConfig {
  final int id;
  final String name;
  final String smtpHost;
  final int smtpPort;
  final String smtpUsername;
  final bool useTls;
  final bool useSsl;
  final String fromEmail;
  final String fromName;
  final bool isActive;
  final bool isDefault;
  final String purpose;
  final String? imapHost;
  final int? imapPort;
  final String? imapUsername;
  final bool imapPasswordSet;
  final bool imapUseSsl;
  final String imapFolder;
  final String imapSentFolder;
  final bool verifyTls;
  final bool supportEnabled;
  final int? supportCategoryId;
  final int? supportPriorityId;
  final String? skipLocalparts;
  final String? skipAddresses;
  final int maxAutoRepliesPerThread;
  final int maxInboundPerSenderDay;
  final int pollSeconds;
  final DateTime? lastPollAt;
  final String? lastPollError;
  final DateTime createdAt;
  final DateTime updatedAt;

  EmailConfig({
    required this.id,
    required this.name,
    required this.smtpHost,
    required this.smtpPort,
    required this.smtpUsername,
    required this.useTls,
    required this.useSsl,
    required this.fromEmail,
    required this.fromName,
    required this.isActive,
    required this.isDefault,
    this.purpose = 'transactional',
    this.imapHost,
    this.imapPort,
    this.imapUsername,
    this.imapPasswordSet = false,
    this.imapUseSsl = true,
    this.imapFolder = 'INBOX',
    this.imapSentFolder = 'Sent',
    this.verifyTls = true,
    this.supportEnabled = false,
    this.supportCategoryId,
    this.supportPriorityId,
    this.skipLocalparts,
    this.skipAddresses,
    this.maxAutoRepliesPerThread = 3,
    this.maxInboundPerSenderDay = 10,
    this.pollSeconds = 60,
    this.lastPollAt,
    this.lastPollError,
    required this.createdAt,
    required this.updatedAt,
  });

  factory EmailConfig.fromJson(Map<String, dynamic> json) {
    return EmailConfig(
      id: json['id'] as int,
      name: json['name'] as String,
      smtpHost: json['smtp_host'] as String,
      smtpPort: json['smtp_port'] as int,
      smtpUsername: json['smtp_username'] as String,
      useTls: json['use_tls'] as bool,
      useSsl: json['use_ssl'] as bool,
      fromEmail: json['from_email'] as String,
      fromName: json['from_name'] as String,
      isActive: json['is_active'] as bool,
      isDefault: json['is_default'] as bool? ?? false,
      purpose: (json['purpose'] as String?)?.trim().isNotEmpty == true
          ? json['purpose'] as String
          : 'transactional',
      imapHost: json['imap_host'] as String?,
      imapPort: json['imap_port'] is int ? json['imap_port'] as int : int.tryParse('${json['imap_port'] ?? ''}'),
      imapUsername: json['imap_username'] as String?,
      imapPasswordSet: json['imap_password_set'] == true,
      imapUseSsl: json['imap_use_ssl'] as bool? ?? true,
      imapFolder: (json['imap_folder'] as String?)?.trim().isNotEmpty == true
          ? json['imap_folder'] as String
          : 'INBOX',
      imapSentFolder: (json['imap_sent_folder'] as String?)?.trim().isNotEmpty == true
          ? json['imap_sent_folder'] as String
          : 'Sent',
      verifyTls: json['verify_tls'] as bool? ?? true,
      supportEnabled: json['support_enabled'] == true,
      supportCategoryId: json['support_category_id'] is int ? json['support_category_id'] as int : int.tryParse('${json['support_category_id'] ?? ''}'),
      supportPriorityId: json['support_priority_id'] is int ? json['support_priority_id'] as int : int.tryParse('${json['support_priority_id'] ?? ''}'),
      skipLocalparts: json['skip_localparts'] as String?,
      skipAddresses: json['skip_addresses'] as String?,
      maxAutoRepliesPerThread: json['max_auto_replies_per_thread'] is int
          ? json['max_auto_replies_per_thread'] as int
          : int.tryParse('${json['max_auto_replies_per_thread'] ?? ''}') ?? 3,
      maxInboundPerSenderDay: json['max_inbound_per_sender_day'] is int
          ? json['max_inbound_per_sender_day'] as int
          : int.tryParse('${json['max_inbound_per_sender_day'] ?? ''}') ?? 10,
      pollSeconds: json['poll_seconds'] is int
          ? json['poll_seconds'] as int
          : int.tryParse('${json['poll_seconds'] ?? ''}') ?? 60,
      lastPollAt: json['last_poll_at'] != null || json['last_poll_at_raw'] != null
          ? _parseDateTime(json['last_poll_at'] ?? json['last_poll_at_raw'])
          : null,
      lastPollError: json['last_poll_error'] as String?,
      createdAt: _parseDateTime(json['created_at'] ?? json['created_at_raw']),
      updatedAt: _parseDateTime(json['updated_at'] ?? json['updated_at_raw']),
    );
  }

  static DateTime _parseDateTime(dynamic dateValue) {
    if (dateValue == null) {
      return DateTime.now();
    }
    
    if (dateValue is DateTime) {
      return dateValue;
    }
    
    if (dateValue is String) {
      // Jalali format: YYYY/MM/DD [HH:MM:SS]
      if (dateValue.contains('/') && !dateValue.contains('-')) {
        try {
          final parts = dateValue.split(' ');
          final dateParts = parts[0].split('/');
          if (dateParts.length == 3) {
            final year = int.parse(dateParts[0]);
            final month = int.parse(dateParts[1]);
            final day = int.parse(dateParts[2]);
            int hour = 0, minute = 0, second = 0;
            if (parts.length > 1) {
              final timeParts = parts[1].split(':');
              if (timeParts.length >= 2) {
                hour = int.parse(timeParts[0]);
                minute = int.parse(timeParts[1]);
                if (timeParts.length >= 3) {
                  second = int.parse(timeParts[2]);
                }
              }
            }
            // اگر سال بزرگتر از 1500 است، Jalali است
            if (year > 1500) {
              final j = Jalali(year, month, day);
              final dt = j.toDateTime();
              return DateTime(dt.year, dt.month, dt.day, hour, minute, second);
            } else {
              // سال میلادی است
              return DateTime(year, month, day, hour, minute, second);
            }
          }
        } catch (_) {
          // fallthrough to try ISO parsing
        }
      }
      // ISO or other parseable formats
      try {
        return DateTime.parse(dateValue);
      } catch (_) {
        return DateTime.now();
      }
    }
    
    if (dateValue is Map<String, dynamic>) {
      // Handle formatted date object
      // First try to get raw date string
      final raw = dateValue['formatted'] as String? ?? dateValue['date_time'] as String?;
      if (raw != null) {
        return _parseDateTime(raw);
      }
      // Try to construct from components
      final year = dateValue['year'] as int?;
      final month = dateValue['month'] as int?;
      final day = dateValue['day'] as int?;
      final hour = dateValue['hour'] as int? ?? 0;
      final minute = dateValue['minute'] as int? ?? 0;
      final second = dateValue['second'] as int? ?? 0;
      if (year != null && month != null && day != null) {
        // اگر سال بزرگتر از 1500 است، Jalali است
        if (year > 1500) {
          try {
            final j = Jalali(year, month, day);
            final dt = j.toDateTime();
            return DateTime(dt.year, dt.month, dt.day, hour, minute, second);
          } catch (_) {
            return DateTime.now();
          }
        } else {
          return DateTime(year, month, day, hour, minute, second);
        }
      }
    }
    
    return DateTime.now();
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'name': name,
      'smtp_host': smtpHost,
      'smtp_port': smtpPort,
      'smtp_username': smtpUsername,
      'use_tls': useTls,
      'use_ssl': useSsl,
      'from_email': fromEmail,
      'from_name': fromName,
      'is_active': isActive,
      'is_default': isDefault,
      'purpose': purpose,
      'imap_host': imapHost,
      'imap_port': imapPort,
      'imap_username': imapUsername,
      'imap_use_ssl': imapUseSsl,
      'imap_folder': imapFolder,
      'support_enabled': supportEnabled,
      'poll_seconds': pollSeconds,
      'created_at': createdAt.toIso8601String(),
      'updated_at': updatedAt.toIso8601String(),
    };
  }
}

class CreateEmailConfigRequest {
  final String name;
  final String smtpHost;
  final int smtpPort;
  final String smtpUsername;
  final String smtpPassword;
  final bool useTls;
  final bool useSsl;
  final String fromEmail;
  final String fromName;
  final bool isActive;
  final String purpose;
  final String? imapHost;
  final int? imapPort;
  final String? imapUsername;
  final String? imapPassword;
  final bool imapUseSsl;
  final String imapFolder;
  final bool verifyTls;
  final bool supportEnabled;
  final String? skipLocalparts;
  final String? skipAddresses;
  final int maxAutoRepliesPerThread;
  final int maxInboundPerSenderDay;
  final int pollSeconds;

  CreateEmailConfigRequest({
    required this.name,
    required this.smtpHost,
    required this.smtpPort,
    required this.smtpUsername,
    required this.smtpPassword,
    required this.useTls,
    required this.useSsl,
    required this.fromEmail,
    required this.fromName,
    this.isActive = true,
    this.purpose = 'transactional',
    this.imapHost,
    this.imapPort,
    this.imapUsername,
    this.imapPassword,
    this.imapUseSsl = true,
    this.imapFolder = 'INBOX',
    this.verifyTls = true,
    this.supportEnabled = false,
    this.skipLocalparts,
    this.skipAddresses,
    this.maxAutoRepliesPerThread = 3,
    this.maxInboundPerSenderDay = 10,
    this.pollSeconds = 60,
  });

  Map<String, dynamic> toJson() {
    return {
      'name': name,
      'smtp_host': smtpHost,
      'smtp_port': smtpPort,
      'smtp_username': smtpUsername,
      'smtp_password': smtpPassword,
      'use_tls': useTls,
      'use_ssl': useSsl,
      'from_email': fromEmail,
      'from_name': fromName,
      'is_active': isActive,
      'purpose': purpose,
      'imap_host': imapHost,
      'imap_port': imapPort,
      'imap_username': imapUsername,
      'imap_password': imapPassword,
      'imap_use_ssl': imapUseSsl,
      'imap_folder': imapFolder,
      'verify_tls': verifyTls,
      'support_enabled': supportEnabled,
      'skip_localparts': skipLocalparts,
      'skip_addresses': skipAddresses,
      'max_auto_replies_per_thread': maxAutoRepliesPerThread,
      'max_inbound_per_sender_day': maxInboundPerSenderDay,
      'poll_seconds': pollSeconds,
    };
  }
}

class UpdateEmailConfigRequest {
  final String? name;
  final String? smtpHost;
  final int? smtpPort;
  final String? smtpUsername;
  final String? smtpPassword;
  final bool? useTls;
  final bool? useSsl;
  final String? fromEmail;
  final String? fromName;
  final bool? isActive;
  final String? purpose;
  final String? imapHost;
  final int? imapPort;
  final String? imapUsername;
  final String? imapPassword;
  final bool? imapUseSsl;
  final String? imapFolder;
  final bool? verifyTls;
  final bool? supportEnabled;
  final String? skipLocalparts;
  final String? skipAddresses;
  final int? maxAutoRepliesPerThread;
  final int? maxInboundPerSenderDay;
  final int? pollSeconds;

  UpdateEmailConfigRequest({
    this.name,
    this.smtpHost,
    this.smtpPort,
    this.smtpUsername,
    this.smtpPassword,
    this.useTls,
    this.useSsl,
    this.fromEmail,
    this.fromName,
    this.isActive,
    this.purpose,
    this.imapHost,
    this.imapPort,
    this.imapUsername,
    this.imapPassword,
    this.imapUseSsl,
    this.imapFolder,
    this.verifyTls,
    this.supportEnabled,
    this.skipLocalparts,
    this.skipAddresses,
    this.maxAutoRepliesPerThread,
    this.maxInboundPerSenderDay,
    this.pollSeconds,
  });

  Map<String, dynamic> toJson() {
    final Map<String, dynamic> json = {};
    if (name != null) json['name'] = name;
    if (smtpHost != null) json['smtp_host'] = smtpHost;
    if (smtpPort != null) json['smtp_port'] = smtpPort;
    if (smtpUsername != null) json['smtp_username'] = smtpUsername;
    if (smtpPassword != null && smtpPassword!.isNotEmpty) json['smtp_password'] = smtpPassword;
    if (useTls != null) json['use_tls'] = useTls;
    if (useSsl != null) json['use_ssl'] = useSsl;
    if (fromEmail != null) json['from_email'] = fromEmail;
    if (fromName != null) json['from_name'] = fromName;
    if (isActive != null) json['is_active'] = isActive;
    if (purpose != null) json['purpose'] = purpose;
    if (imapHost != null) json['imap_host'] = imapHost;
    if (imapPort != null) json['imap_port'] = imapPort;
    if (imapUsername != null) json['imap_username'] = imapUsername;
    if (imapPassword != null && imapPassword!.isNotEmpty) json['imap_password'] = imapPassword;
    if (imapUseSsl != null) json['imap_use_ssl'] = imapUseSsl;
    if (imapFolder != null) json['imap_folder'] = imapFolder;
    if (verifyTls != null) json['verify_tls'] = verifyTls;
    if (supportEnabled != null) json['support_enabled'] = supportEnabled;
    if (skipLocalparts != null) json['skip_localparts'] = skipLocalparts;
    if (skipAddresses != null) json['skip_addresses'] = skipAddresses;
    if (maxAutoRepliesPerThread != null) json['max_auto_replies_per_thread'] = maxAutoRepliesPerThread;
    if (maxInboundPerSenderDay != null) json['max_inbound_per_sender_day'] = maxInboundPerSenderDay;
    if (pollSeconds != null) json['poll_seconds'] = pollSeconds;
    return json;
  }
}

class SendEmailRequest {
  final String to;
  final String subject;
  final String body;
  final String? htmlBody;
  final int? configId;

  SendEmailRequest({
    required this.to,
    required this.subject,
    required this.body,
    this.htmlBody,
    this.configId,
  });

  Map<String, dynamic> toJson() {
    return {
      'to': to,
      'subject': subject,
      'body': body,
      if (htmlBody != null) 'html_body': htmlBody,
      if (configId != null) 'config_id': configId,
    };
  }
}

class EmailConfigListResponse {
  final bool success;
  final List<EmailConfig> data;
  final String message;

  EmailConfigListResponse({
    required this.success,
    required this.data,
    required this.message,
  });

  factory EmailConfigListResponse.fromJson(Map<String, dynamic> json) {
    return EmailConfigListResponse(
      success: json['success'] as bool? ?? true,
      data: (json['data'] as List? ?? [])
          .map((item) => EmailConfig.fromJson(item as Map<String, dynamic>))
          .toList(),
      message: json['message'] as String? ?? '',
    );
  }
}

class EmailConfigResponse {
  final bool success;
  final EmailConfig data;
  final String message;

  EmailConfigResponse({
    required this.success,
    required this.data,
    required this.message,
  });

  factory EmailConfigResponse.fromJson(Map<String, dynamic> json) {
    return EmailConfigResponse(
      success: json['success'] as bool? ?? true,
      data: EmailConfig.fromJson(json['data'] as Map<String, dynamic>),
      message: json['message'] as String? ?? '',
    );
  }
}

class SendEmailResponse {
  final bool success;
  final String message;

  SendEmailResponse({
    required this.success,
    required this.message,
  });

  factory SendEmailResponse.fromJson(Map<String, dynamic> json) {
    return SendEmailResponse(
      success: json['success'] as bool? ?? true,
      message: json['message'] as String? ?? '',
    );
  }
}

class SupportEmailActivityItem {
  final int id;
  final int? threadId;
  final String direction;
  final String fromEmail;
  final String toEmail;
  final String subject;
  final String processStatus;
  final String? skipReason;
  final DateTime? createdAt;

  SupportEmailActivityItem({
    required this.id,
    this.threadId,
    required this.direction,
    required this.fromEmail,
    required this.toEmail,
    required this.subject,
    required this.processStatus,
    this.skipReason,
    this.createdAt,
  });

  factory SupportEmailActivityItem.fromJson(Map<String, dynamic> json) {
    return SupportEmailActivityItem(
      id: json['id'] as int,
      threadId: json['thread_id'] is int ? json['thread_id'] as int : int.tryParse('${json['thread_id'] ?? ''}'),
      direction: (json['direction'] as String?) ?? '',
      fromEmail: (json['from_email'] as String?) ?? '',
      toEmail: (json['to_email'] as String?) ?? '',
      subject: (json['subject'] as String?) ?? '',
      processStatus: (json['process_status'] as String?) ?? '',
      skipReason: json['skip_reason'] as String?,
      createdAt: json['created_at'] != null || json['created_at_raw'] != null
          ? EmailConfig._parseDateTime(json['created_at'] ?? json['created_at_raw'])
          : null,
    );
  }
}

class TestConnectionResponse {
  final bool success;
  final String message;
  final bool connected;
  final String? errorMessage;
  final Map<String, dynamic>? errorDetails;

  TestConnectionResponse({
    required this.success,
    required this.message,
    required this.connected,
    this.errorMessage,
    this.errorDetails,
  });

  factory TestConnectionResponse.fromJson(Map<String, dynamic> json) {
    final data = json['data'] as Map<String, dynamic>? ?? json;
    return TestConnectionResponse(
      success: json['success'] as bool? ?? true,
      message: json['message'] as String? ?? '',
      connected: data['connected'] as bool? ?? false,
      errorMessage: data['error_message'] as String?,
      errorDetails: data['error_details'] as Map<String, dynamic>?,
    );
  }
}
