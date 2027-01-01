import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

import 'system_report_widgets.dart';

enum SystemReportGroup { users, operations, security, revenue }

enum SystemReportAccess { users, ops }

/// تعریف یک گزارش در پنل «گزارشات» مدیریت سیستم.
@immutable
class SystemReportDefinition {
  const SystemReportDefinition({
    required this.id,
    required this.subPath,
    required this.titleBuilder,
    required this.descriptionBuilder,
    required this.icon,
    required this.iconColor,
    required this.group,
    required this.access,
  });

  final String id;
  final String subPath;
  final String Function(AppLocalizations t) titleBuilder;
  final String Function(AppLocalizations t) descriptionBuilder;
  final IconData icon;
  final Color iconColor;
  final SystemReportGroup group;
  final SystemReportAccess access;

  String get fullPath => '/user/profile/system-settings/$subPath';

  bool get isVisible {
    return access == SystemReportAccess.ops
        ? systemReportsCanViewOps()
        : systemReportsCanViewUsers();
  }
}

class SystemReportRegistry {
  SystemReportRegistry._();

  static final List<SystemReportDefinition> items = <SystemReportDefinition>[
    SystemReportDefinition(
      id: 'active_users',
      subPath: 'reports-active-users',
      titleBuilder: (AppLocalizations t) => t.systemReportActiveUsersTitle,
      descriptionBuilder: (AppLocalizations t) =>
          t.systemReportActiveUsersDescription,
      icon: Icons.sensors_rounded,
      iconColor: const Color(0xFF00796B),
      group: SystemReportGroup.users,
      access: SystemReportAccess.users,
    ),
    SystemReportDefinition(
      id: 'signups_timeline',
      subPath: 'reports-signups-timeline',
      titleBuilder: (AppLocalizations t) => t.systemReportSignupsTitle,
      descriptionBuilder: (AppLocalizations t) =>
          t.systemReportSignupsDescription,
      icon: Icons.timeline_outlined,
      iconColor: const Color(0xFF6A1B9A),
      group: SystemReportGroup.users,
      access: SystemReportAccess.users,
    ),
    SystemReportDefinition(
      id: 'storage_usage',
      subPath: 'reports-storage',
      titleBuilder: (AppLocalizations t) => t.systemReportStorageUsageTitle,
      descriptionBuilder: (AppLocalizations t) =>
          t.systemReportStorageUsageDescription,
      icon: Icons.cloud_outlined,
      iconColor: const Color(0xFF0277BD),
      group: SystemReportGroup.operations,
      access: SystemReportAccess.ops,
    ),
    SystemReportDefinition(
      id: 'inactive_businesses',
      subPath: 'reports-inactive-businesses',
      titleBuilder: (AppLocalizations t) =>
          t.systemReportInactiveBusinessesTitle,
      descriptionBuilder: (AppLocalizations t) =>
          t.systemReportInactiveBusinessesDescription,
      icon: Icons.business_outlined,
      iconColor: const Color(0xFF6D4C41),
      group: SystemReportGroup.operations,
      access: SystemReportAccess.ops,
    ),
    SystemReportDefinition(
      id: 'failed_logins',
      subPath: 'reports-failed-logins',
      titleBuilder: (AppLocalizations t) => t.systemReportFailedLoginsTitle,
      descriptionBuilder: (AppLocalizations t) =>
          t.systemReportFailedLoginsDescription,
      icon: Icons.lock_outline,
      iconColor: const Color(0xFFC62828),
      group: SystemReportGroup.security,
      access: SystemReportAccess.ops,
    ),
    SystemReportDefinition(
      id: 'support_revenue',
      subPath: 'reports-support-revenue',
      titleBuilder: (AppLocalizations t) => t.systemReportSupportRevenueTitle,
      descriptionBuilder: (AppLocalizations t) =>
          t.systemReportSupportRevenueDescription,
      icon: Icons.payments_outlined,
      iconColor: const Color(0xFF2E7D32),
      group: SystemReportGroup.revenue,
      access: SystemReportAccess.ops,
    ),
  ];
}
