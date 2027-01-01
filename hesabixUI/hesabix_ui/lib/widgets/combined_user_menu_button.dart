import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../core/auth_store.dart';
import '../core/calendar_controller.dart';
import '../core/locale_controller.dart';
import '../theme/theme_controller.dart';
import '../utils/snackbar_helper.dart';
import 'calendar_switcher.dart';
import 'language_switcher.dart';
import 'theme_mode_switcher.dart';
import 'theme_palette_switcher.dart';
import 'user_avatar.dart';

class CombinedUserMenuButton extends StatelessWidget {
  final AuthStore authStore;
  final LocaleController? localeController;
  final CalendarController? calendarController;
  final ThemeController? themeController;

  /// نوار ابزار فشرده (مثلاً پنل کسب‌وکار): آواتار کوچک‌تر.
  final bool denseToolbar;

  const CombinedUserMenuButton({
    super.key,
    required this.authStore,
    this.localeController,
    this.calendarController,
    this.themeController,
    this.denseToolbar = false,
  });

  void _showUserMenu(BuildContext context) {
    showDialog<void>(
      context: context,
      barrierDismissible: true,
      builder: (dialogContext) => _UserAccountDialog(
        authStore: authStore,
        localeController: localeController,
        calendarController: calendarController,
        themeController: themeController,
        onLogout: () {
          Navigator.of(dialogContext).pop();
          _confirmLogout(context);
        },
      ),
    );
  }

  void _confirmLogout(BuildContext context) {
    final t = appL10n();
    final cs = Theme.of(context).colorScheme;

    showDialog<void>(
      context: context,
      barrierDismissible: true,
      builder: (dialogContext) => AlertDialog(
        title: Text(t.logoutConfirmTitle),
        content: Text(t.logoutConfirmMessage),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: Text(t.cancel),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: cs.error,
              foregroundColor: cs.onError,
            ),
            onPressed: () async {
              Navigator.of(dialogContext).pop();
              await authStore.saveApiKey(null);
              if (!context.mounted) return;
              SnackBarHelper.show(context, message: t.logoutDone);
              context.go('/login');
            },
            child: Text(t.logout),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final double avatarR = denseToolbar ? 12 : 16;
    final double iconSz = denseToolbar ? 14 : 18;
    return ListenableBuilder(
      listenable: authStore,
      builder: (context, _) {
        return IconButton(
          visualDensity:
              denseToolbar ? VisualDensity.compact : VisualDensity.standard,
          style: denseToolbar
              ? IconButton.styleFrom(
                  minimumSize: const Size(34, 34),
                  padding: const EdgeInsets.all(4),
                  tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                )
              : null,
          icon: UserAvatar(
            radius: avatarR,
            bytes: authStore.avatarBytes,
            backgroundColor: cs.surfaceContainerHighest,
            foregroundColor: cs.onSurface,
            fallback: Icon(Icons.person, size: iconSz),
          ),
          onPressed: () => _showUserMenu(context),
          tooltip: appL10n().profile,
        );
      },
    );
  }
}

class _UserAccountDialog extends StatelessWidget {
  final AuthStore authStore;
  final LocaleController? localeController;
  final CalendarController? calendarController;
  final ThemeController? themeController;
  final VoidCallback onLogout;

  const _UserAccountDialog({
    required this.authStore,
    required this.localeController,
    required this.calendarController,
    required this.themeController,
    required this.onLogout,
  });

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final theme = Theme.of(context);
    final cs = theme.colorScheme;
    final userName = authStore.currentUserName;
    final maskedMobile = _maskMobile(authStore.currentUserMobile);
    final displayName =
        userName?.isNotEmpty == true ? userName! : t.profile;

    return ListenableBuilder(
      listenable: authStore,
      builder: (context, _) {
        return Dialog(
      insetPadding: const EdgeInsets.symmetric(horizontal: 24, vertical: 24),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 360),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(8, 8, 8, 8),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(8, 8, 8, 10),
                child: Row(
                  children: [
                    GestureDetector(
                      onTap: () {
                        Navigator.of(context).pop();
                        context.go('/user/profile/avatar');
                      },
                      child: UserAvatar(
                        radius: 20,
                        bytes: authStore.avatarBytes,
                        backgroundColor: cs.primary.withValues(alpha: 0.12),
                        foregroundColor: cs.primary,
                        fallback: const Icon(Icons.person_outline, size: 22),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            displayName,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: theme.textTheme.titleSmall?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          if (maskedMobile != null &&
                              maskedMobile.isNotEmpty) ...[
                            const SizedBox(height: 2),
                            Text(
                              maskedMobile,
                              style: theme.textTheme.bodySmall?.copyWith(
                                color: cs.onSurfaceVariant,
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                    IconButton(
                      tooltip: t.dialogClose,
                      visualDensity: VisualDensity.compact,
                      onPressed: () => Navigator.of(context).pop(),
                      icon: const Icon(Icons.close, size: 18),
                    ),
                  ],
                ),
              ),
              Divider(height: 1, color: cs.outline.withValues(alpha: 0.12)),
              _AccountNavTile(
                icon: Icons.person_outline,
                title: t.profile,
                subtitle: t.accountManagement,
                onTap: () {
                  Navigator.of(context).pop();
                  context.go('/user/profile/dashboard');
                },
              ),
              _AccountNavTile(
                icon: Icons.settings_outlined,
                title: t.accountSettingsTitle,
                subtitle: t.accountSettingsSubtitle,
                onTap: () {
                  Navigator.of(context).pop();
                  context.go('/user/profile/account-settings');
                },
              ),
              if (calendarController != null ||
                  localeController != null ||
                  themeController != null) ...[
                Divider(height: 1, color: cs.outline.withValues(alpha: 0.12)),
                Padding(
                  padding: const EdgeInsets.fromLTRB(12, 10, 12, 4),
                  child: Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: Text(
                      t.settings,
                      style: theme.textTheme.labelMedium?.copyWith(
                        color: cs.onSurfaceVariant,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ),
                if (calendarController != null)
                  _PreferenceRow(
                    icon: Icons.calendar_today_outlined,
                    title: t.calendar,
                    trailing: CalendarSwitcher(
                      controller: calendarController!,
                      toolbarCompact: true,
                    ),
                  ),
                if (localeController != null)
                  _PreferenceRow(
                    icon: Icons.language,
                    title: t.language,
                    trailing: LanguageSwitcher(
                      controller: localeController!,
                      toolbarCompact: true,
                    ),
                  ),
                if (themeController != null) ...[
                  _PreferenceRow(
                    icon: Icons.color_lens_outlined,
                    title: t.colorTheme,
                    trailing: ThemePaletteSwitcher(
                      controller: themeController!,
                      toolbarCompact: true,
                    ),
                  ),
                  _PreferenceRow(
                    icon: Icons.brightness_6_outlined,
                    title: t.theme,
                    trailing: ThemeModeSwitcher(
                      controller: themeController!,
                      toolbarCompact: true,
                    ),
                  ),
                ],
              ],
              Divider(height: 1, color: cs.outline.withValues(alpha: 0.12)),
              _AccountNavTile(
                icon: Icons.logout,
                title: t.logout,
                foreground: cs.error,
                onTap: onLogout,
              ),
            ],
          ),
        ),
      ),
        );
      },
    );
  }

  String? _maskMobile(String? mobile) {
    if (mobile == null) return null;
    final raw = mobile.replaceAll(RegExp(r'\s+'), '');
    if (raw.length <= 6) return raw;
    final start = raw.substring(0, 3);
    final end = raw.substring(raw.length - 3);
    return '$start${'*' * (raw.length - 6)}$end';
  }
}

class _AccountNavTile extends StatelessWidget {
  final IconData icon;
  final String title;
  final String? subtitle;
  final Color? foreground;
  final VoidCallback onTap;

  const _AccountNavTile({
    required this.icon,
    required this.title,
    required this.onTap,
    this.subtitle,
    this.foreground,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final cs = theme.colorScheme;
    final color = foreground ?? cs.onSurface;

    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(8),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          child: Row(
            children: [
              Icon(icon, size: 20, color: color),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: theme.textTheme.bodyMedium?.copyWith(
                        fontWeight: FontWeight.w600,
                        color: color,
                      ),
                    ),
                    if (subtitle != null) ...[
                      const SizedBox(height: 1),
                      Text(
                        subtitle!,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: cs.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              if (foreground == null)
                Icon(
                  Directionality.of(context) == TextDirection.rtl
                      ? Icons.chevron_left
                      : Icons.chevron_right,
                  size: 18,
                  color: cs.onSurface.withValues(alpha: 0.38),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _PreferenceRow extends StatelessWidget {
  final IconData icon;
  final String title;
  final Widget trailing;

  const _PreferenceRow({
    required this.icon,
    required this.title,
    required this.trailing,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final cs = theme.colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      child: Row(
        children: [
          Icon(icon, size: 18, color: cs.onSurfaceVariant),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              title,
              style: theme.textTheme.bodyMedium,
            ),
          ),
          trailing,
        ],
      ),
    );
  }
}
