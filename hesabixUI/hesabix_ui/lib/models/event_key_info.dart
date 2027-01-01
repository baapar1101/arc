import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

/// اطلاعات کلید رویداد برای نمایش در فرم قالب ناتیفیکیشن
class EventKeyInfo {
  final String key;
  final String category; // 'auth', 'support', 'invoice', etc.
  final String title;
  final String description;
  final String when;
  final String recipient;
  final List<String> availableParams;
  final Map<String, String> paramExamples;
  final IconData icon;

  const EventKeyInfo({
    required this.key,
    required this.category,
    required this.title,
    required this.description,
    required this.when,
    required this.recipient,
    required this.availableParams,
    required this.paramExamples,
    required this.icon,
  });
}

/// لیست کلیدهای رویداد از پیش تعریف‌شده
List<EventKeyInfo> eventKeysFor(AppLocalizations l10n) => [
      EventKeyInfo(
        key: 'auth.otp_login',
        category: 'auth',
        title: l10n.evkOtpTitle,
        description: l10n.evkOtpDesc,
        when: l10n.evkOtpWhen,
        recipient: l10n.evkOtpRecipient,
        availableParams: ['code', 'expiry_minutes'],
        paramExamples: {
          'code': '31524',
          'expiry_minutes': '5',
        },
        icon: Icons.lock_outline,
      ),
      EventKeyInfo(
        key: 'auth.password_reset',
        category: 'auth',
        title: l10n.evkPwdTitle,
        description: l10n.evkPwdDesc,
        when: l10n.evkPwdWhen,
        recipient: l10n.evkPwdRecipient,
        availableParams: ['token', 'user_name', 'user_email', 'expiry_hours'],
        paramExamples: {
          'token': 'reset_abc123xyz',
          'user_name': 'Ali Ahmadi',
          'user_email': 'ali@example.com',
          'expiry_hours': '24',
        },
        icon: Icons.lock_reset,
      ),
      EventKeyInfo(
        key: 'support.ticket_created',
        category: 'support',
        title: l10n.evkTktTitle,
        description: l10n.evkTktDesc,
        when: l10n.evkTktWhen,
        recipient: l10n.evkTktRecipient,
        availableParams: [
          'ticket_id',
          'ticket_title',
          'user_name',
          'user_email',
          'category',
          'priority',
          'message',
        ],
        paramExamples: {
          'ticket_id': '123',
          'ticket_title': l10n.evkSamplePaymentProblem,
          'user_name': 'Ali Ahmadi',
          'user_email': 'ali@example.com',
          'category': l10n.evkSampleSupport,
          'priority': l10n.evkSamplePriorityHigh,
          'message': l10n.evkSampleTicketMessage,
        },
        icon: Icons.support_agent,
      ),
      EventKeyInfo(
        key: 'support.user_reply',
        category: 'support',
        title: l10n.evkUsrTitle,
        description: l10n.evkUsrDesc,
        when: l10n.evkUsrWhen,
        recipient: l10n.evkUsrRecipient,
        availableParams: [
          'ticket_id',
          'ticket_title',
          'user_name',
          'user_email',
          'message_preview',
        ],
        paramExamples: {
          'ticket_id': '123',
          'ticket_title': l10n.evkSamplePaymentProblem,
          'user_name': 'Ali Ahmadi',
          'user_email': 'ali@example.com',
          'message_preview': l10n.evkSamplePleaseReview,
        },
        icon: Icons.reply,
      ),
      EventKeyInfo(
        key: 'support.operator_reply',
        category: 'support',
        title: l10n.evkOpTitle,
        description: l10n.evkOpDesc,
        when: l10n.evkOpWhen,
        recipient: l10n.evkOpRecipient,
        availableParams: [
          'ticket_id',
          'ticket_title',
          'operator_name',
          'message_preview',
        ],
        paramExamples: {
          'ticket_id': '123',
          'ticket_title': l10n.evkSamplePaymentProblem,
          'operator_name': 'Mohammad Rezaei',
          'message_preview': l10n.evkSampleIssueReviewed,
        },
        icon: Icons.support,
      ),
    ];

/// حالت ورودی کلید رویداد
enum EventKeyInputMode {
  selection,
  custom,
}

/// تابع کمکی برای ساخت مثال قالب
String buildExampleTemplate(EventKeyInfo info, AppLocalizations l10n) {
  switch (info.key) {
    case 'auth.otp_login':
      return l10n.evkTplOtp;
    case 'auth.password_reset':
      return l10n.evkTplPwd;
    case 'support.ticket_created':
      return l10n.evkTplTkt;
    case 'support.user_reply':
      return l10n.evkTplUsr;
    case 'support.operator_reply':
      return l10n.evkTplOp;
    default:
      return l10n.evkTplDefault;
  }
}
