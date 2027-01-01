import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../core/auth_store.dart';
import '../../core/calendar_controller.dart';
import '../../theme/tokens/extensions.dart';
import 'android_update_settings_page.dart';
import 'biometric_lock_settings_page.dart';
import 'windows_update_settings_page.dart';

class AccountSettingsPage extends StatelessWidget {
  final CalendarController calendarController;
  final AuthStore authStore;

  const AccountSettingsPage({
    super.key,
    required this.calendarController,
    required this.authStore,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final hub = context.settingsHub;
    final t = appL10n();
    final width = MediaQuery.sizeOf(context).width;
    final narrow = width < hub.twoColumnMinWidth;
    final pagePadding = narrow
        ? hub.pagePaddingNarrow
        : const EdgeInsets.fromLTRB(20, 16, 20, 24);

    final sections = <_AccountSettingsSection>[
      _AccountSettingsSection(
        title: t.accountSettingsSectionGeneral,
        items: [
          _AccountSettingsItem(
            title: t.accountSettingsAppearanceTitle,
            description: t.accountSettingsAppearanceDescription,
            icon: Icons.palette_outlined,
            route: '/user/profile/appearance-settings',
          ),
          _AccountSettingsItem(
            title: t.accountSettingsAvatarTitle,
            description: t.accountSettingsAvatarDescription,
            icon: Icons.account_circle_outlined,
            route: '/user/profile/avatar',
          ),
          _AccountSettingsItem(
            title: t.accountSettingsSignatureTitle,
            description: t.accountSettingsSignatureDescription,
            icon: Icons.draw_outlined,
            route: '/user/profile/signature',
          ),
          _AccountSettingsItem(
            title: t.marketing,
            description: t.accountSettingsMarketingDescription,
            icon: Icons.campaign_outlined,
            route: '/user/profile/marketing',
          ),
        ],
      ),
      _AccountSettingsSection(
        title: t.accountSettingsSectionNotifications,
        items: [
          _AccountSettingsItem(
            title: t.accountSettingsNotificationsTitle,
            description: t.accountSettingsNotificationsDescription,
            icon: Icons.notifications_outlined,
            route: '/user/profile/notifications',
          ),
          _AccountSettingsItem(
            title: t.accountSettingsNotificationHistoryTitle,
            description: t.accountSettingsNotificationHistoryDescription,
            icon: Icons.history,
            route: '/user/profile/notification-history',
          ),
        ],
      ),
      _AccountSettingsSection(
        title: t.accountSettingsSectionSecurity,
        items: [
          _AccountSettingsItem(
            title: t.changePassword,
            description: t.accountSettingsChangePasswordDescription,
            icon: Icons.lock_outline,
            route: '/user/profile/change-password',
          ),
          _AccountSettingsItem(
            title: t.accountSettingsVerificationTitle,
            description: t.accountSettingsVerificationDescription,
            icon: Icons.verified_user_outlined,
            route: '/user/profile/verification',
          ),
          _AccountSettingsItem(
            title: t.accountSettingsLoginSessionsTitle,
            description: t.accountSettingsLoginSessionsDescription,
            icon: Icons.devices_outlined,
            route: '/user/profile/sessions',
          ),
          _AccountSettingsItem(
            title: t.accountSettingsApiKeysTitle,
            description: t.accountSettingsApiKeysDescription,
            icon: Icons.key_outlined,
            route: '/user/profile/api-keys',
          ),
          if (showBiometricLockSettingsEntry())
            _AccountSettingsItem(
              title: t.accountSettingsBiometricLockTitle,
              description: t.accountSettingsBiometricLockDescription,
              icon: Icons.fingerprint,
              route: '/user/profile/biometric-lock-settings',
            ),
        ],
      ),
      if (showAndroidUpdateSettingsEntry() || showWindowsUpdateSettingsEntry())
        _AccountSettingsSection(
          title: t.accountSettingsSectionApplication,
          items: [
            if (showAndroidUpdateSettingsEntry())
              _AccountSettingsItem(
                title: t.accountSettingsAndroidUpdateTitle,
                description: t.accountSettingsAndroidUpdateDescription,
                icon: Icons.system_update_alt,
                route: '/user/profile/android-update-settings',
              ),
            if (showWindowsUpdateSettingsEntry())
              _AccountSettingsItem(
                title: t.accountSettingsWindowsUpdateTitle,
                description: t.accountSettingsWindowsUpdateDescription,
                icon: Icons.system_update_alt,
                route: '/user/profile/windows-update-settings',
              ),
          ],
        ),
    ];

    return Scaffold(
      body: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1040),
          child: ListView(
            padding: pagePadding,
            children: [
              Text(
                t.accountSettingsTitle,
                style: hub.pageTitleStyle(
                  theme.textTheme,
                  color: colorScheme.onSurface,
                ),
              ),
              SizedBox(height: hub.headerTitleGap),
              Text(
                t.accountSettingsSubtitle,
                style: hub.pageSubtitleStyle(
                  theme.textTheme,
                  color: colorScheme.onSurfaceVariant,
                ),
              ),
              SizedBox(height: narrow ? 16 : 20),
              for (var i = 0; i < sections.length; i++) ...[
                _AccountSettingsSectionView(section: sections[i]),
                if (i != sections.length - 1) SizedBox(height: narrow ? 12 : 16),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _AccountSettingsSection {
  final String title;
  final List<_AccountSettingsItem> items;

  const _AccountSettingsSection({
    required this.title,
    required this.items,
  });
}

class _AccountSettingsItem {
  final String title;
  final String description;
  final IconData icon;
  final String route;

  const _AccountSettingsItem({
    required this.title,
    required this.description,
    required this.icon,
    required this.route,
  });
}

class _AccountSettingsSectionView extends StatelessWidget {
  final _AccountSettingsSection section;

  const _AccountSettingsSectionView({required this.section});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final hub = context.settingsHub;
    final width = MediaQuery.sizeOf(context).width;
    final columns = width >= hub.twoColumnMinWidth ? 2 : 1;

    return DecoratedBox(
      decoration: BoxDecoration(
        color: colorScheme.surface,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: colorScheme.outline.withValues(alpha: 0.14)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 12, 14, 8),
            child: Text(
              section.title,
              style: theme.textTheme.titleSmall?.copyWith(
                fontWeight: FontWeight.w700,
                fontSize: hub.listTitleFontSize,
                color: colorScheme.onSurface,
              ),
            ),
          ),
          Divider(height: 1, color: colorScheme.outline.withValues(alpha: 0.12)),
          Padding(
            padding: const EdgeInsets.fromLTRB(8, 8, 8, 8),
            child: columns == 1
                ? Column(
                    children: [
                      for (var i = 0; i < section.items.length; i++) ...[
                        _AccountSettingsRow(item: section.items[i]),
                        if (i != section.items.length - 1)
                          const SizedBox(height: 4),
                      ],
                    ],
                  )
                : LayoutBuilder(
                    builder: (context, constraints) {
                      const gap = 8.0;
                      final itemWidth = (constraints.maxWidth - gap) / 2;
                      return Wrap(
                        spacing: gap,
                        runSpacing: 4,
                        children: [
                          for (final item in section.items)
                            SizedBox(
                              width: itemWidth,
                              child: _AccountSettingsRow(item: item),
                            ),
                        ],
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}

class _AccountSettingsRow extends StatelessWidget {
  final _AccountSettingsItem item;

  const _AccountSettingsRow({required this.item});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final hub = context.settingsHub;
    final radius = BorderRadius.circular(8);

    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: () => context.go(item.route),
        borderRadius: radius,
        hoverColor: colorScheme.primary.withValues(alpha: 0.05),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
          child: Row(
            children: [
              Container(
                width: 32,
                height: 32,
                decoration: BoxDecoration(
                  color: colorScheme.primary.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Icon(item.icon, size: 18, color: colorScheme.primary),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      item.title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: hub.cardTitleStyle(
                        theme.textTheme,
                        color: colorScheme.onSurface,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      item.description,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: hub.cardSubtitleStyle(
                        theme.textTheme,
                        color: colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              Icon(
                Directionality.of(context) == TextDirection.rtl
                    ? Icons.chevron_left
                    : Icons.chevron_right,
                size: hub.chevronSize,
                color: colorScheme.onSurface.withValues(alpha: 0.38),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
