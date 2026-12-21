import 'dart:async';

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import '../../core/api_client.dart';
import '../../services/support_tickets_public_config.dart';
import '../../core/auth_store.dart';
import '../../core/locale_controller.dart';
import '../../core/calendar_controller.dart';
import '../../theme/theme_controller.dart';
import '../../widgets/language_switcher.dart';
import '../../widgets/calendar_switcher.dart';
import '../../widgets/theme_mode_switcher.dart';
import '../../widgets/theme_palette_switcher.dart';
import '../../widgets/logout_button.dart';
import '../../widgets/notification/notification_bell_button.dart';
import 'package:hesabix_ui/config/brand_config.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../theme/brand_logo.dart';
import '../../theme/tokens/extensions.dart';
import '../../utils/responsive_helper.dart';
import '../../widgets/unverified_contact_reminder_banner.dart';

class ProfileShell extends StatefulWidget {
  final Widget child;
  final AuthStore authStore;
  final LocaleController? localeController;
  final CalendarController? calendarController;
  final ThemeController? themeController;
  const ProfileShell({super.key, required this.child, required this.authStore, this.localeController, this.calendarController, this.themeController});

  @override
  State<ProfileShell> createState() => _ProfileShellState();
}

class _ProfileShellState extends State<ProfileShell> with WidgetsBindingObserver {
  /// هم‌تراز با [BusinessShell] — نوار بالای پنل کاربر.
  static const double _kProfileAppBarToolbarHeight = 44;

  int _hoverIndex = -1;
  bool _supportTicketsEnabledForUsers = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    BrandConfig.changes.addListener(_brandChanged);
    widget.authStore.addListener(() {
      if (mounted) {
        setState(() {});
      }
      unawaited(_refreshSupportTicketsAvailability());
    });
    unawaited(_refreshSupportTicketsAvailability());
  }

  @override
  void dispose() {
    BrandConfig.changes.removeListener(_brandChanged);
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  void _brandChanged() { if (mounted) setState(() {}); }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(_refreshSupportTicketsAvailability());
    }
    super.didChangeAppLifecycleState(state);
  }

  Future<void> _refreshSupportTicketsAvailability() async {
    try {
      final cfg = await SupportTicketsPublicConfig.fetch(ApiClient());
      if (!mounted) return;
      setState(() => _supportTicketsEnabledForUsers = cfg.enabledForUsers);
    } catch (_) {
      if (mounted) {
        setState(() => _supportTicketsEnabledForUsers = true);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final bool useRail = ResponsiveHelper.useShellPersistentNavigation(context);
    final bool railExtended = ResponsiveHelper.shellNavigationRailExtended(context);
    final ColorScheme scheme = Theme.of(context).colorScheme;
    String location = '/user/profile/dashboard'; // default location
    try {
      location = GoRouterState.of(context).uri.toString();
    } catch (e) {
      // اگر GoRouterState در دسترس نیست، از default استفاده کن
    }
    final t = appL10n();
    final destinations = <_Dest>[
      _Dest(t.dashboard, Icons.dashboard_outlined, Icons.dashboard, '/user/profile/dashboard'),
      _Dest(t.newBusiness, Icons.add_business, Icons.add_business, '/user/profile/new-business'),
      _Dest(t.businesses, Icons.business, Icons.business, '/user/profile/businesses'),
      if (_supportTicketsEnabledForUsers)
        _Dest(t.support, Icons.support_agent, Icons.support_agent, '/user/profile/support'),
      _Dest(t.accountSettingsTitle, Icons.settings_outlined, Icons.settings, '/user/profile/account-settings'),
    ];

    // اضافه کردن منوی اپراتور پشتیبانی
    final operatorDestinations = <_Dest>[
      _Dest(appL10n().opDashSupportDashboard, Icons.dashboard_outlined, Icons.dashboard, '/user/profile/operator/dashboard'),
      _Dest(appL10n().aSupportMcpConnectionsPageSupportMcp, Icons.smart_toy_outlined, Icons.smart_toy, '/user/profile/operator/mcp-connections'),
      _Dest(appL10n().opEmailGuestInbox, Icons.mark_email_unread_outlined, Icons.mark_email_unread, '/user/profile/operator/email'),
      _Dest(appL10n().opDashInbox, Icons.inbox_outlined, Icons.inbox, '/user/profile/operator'),
    ];

    // اضافه کردن منوی تنظیمات سیستم برای ادمین‌ها
    final adminDestinations = <_Dest>[
      _Dest(t.systemSettings, Icons.admin_panel_settings, Icons.admin_panel_settings, '/user/profile/system-settings'),
    ];

    // ترکیب منوهای عادی، اپراتور و ادمین
    final allDestinations = <_Dest>[
      ...destinations,
      if (widget.authStore.canAccessSupportOperator) ...operatorDestinations,
      if (widget.authStore.isSuperAdmin || widget.authStore.hasAppPermission('system_settings')) ...adminDestinations,
      if (widget.authStore.isSuperAdmin)
        _Dest('مدیریت پلتفرم', Icons.hub_outlined, Icons.hub, '/user/profile/platform-management'),
    ];

    int selectedIndex = 0;
    for (int i = 0; i < allDestinations.length; i++) {
      if (location.startsWith(allDestinations[i].path)) {
        selectedIndex = i;
        break;
      }
    }

    Future<void> onSelect(int index) async {
      final path = allDestinations[index].path;
      try {
        if (GoRouterState.of(context).uri.toString() != path) {
          context.go(path);
        }
      } catch (e) {
        // اگر GoRouterState در دسترس نیست، مستقیماً به مسیر برود
        context.go(path);
      }
    }

    Future<void> onLogout() async {
      await widget.authStore.saveApiKey(null);
      if (!context.mounted) return;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(t.logoutDone)));
      context.go('/login');
    }

    final shellColors = context.shellColors;
    final Color appBarBg = shellColors.topBarBackground;
    final Color appBarFg = shellColors.topBarForeground;

    final appBar = AppBar(
      toolbarHeight: _kProfileAppBarToolbarHeight,
      elevation: 0,
      scrolledUnderElevation: 0,
      surfaceTintColor: Colors.transparent,
      backgroundColor: appBarBg,
      foregroundColor: appBarFg,
      iconTheme: IconThemeData(color: appBarFg, size: 21),
      actionsIconTheme: IconThemeData(color: appBarFg, size: 21),
      automaticallyImplyLeading: !useRail,
      titleSpacing: 0,
      title: Row(
        children: [
          SizedBox(width: useRail ? 12 : 8),
          const BrandLogo(height: 22),
          const SizedBox(width: 10),
          Text(
            BrandConfig.appTitle(t),
            style: Theme.of(context).textTheme.titleSmall?.copyWith(
              color: appBarFg,
              fontWeight: FontWeight.w700,
              height: 1.1,
            ),
          ),
        ],
      ),
      leading: useRail
          ? null
          : Builder(
              builder: (ctx) => IconButton(
                visualDensity: VisualDensity.compact,
                style: IconButton.styleFrom(
                  minimumSize: const Size(40, 40),
                  tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                ),
                icon: Icon(Icons.menu_rounded, color: appBarFg, size: 21),
                onPressed: () => Scaffold.of(ctx).openDrawer(),
                tooltip: t.menu,
              ),
            ),
      actions: [
        if (widget.calendarController != null) ...[
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 2.0),
            child: CalendarSwitcher(controller: widget.calendarController!, toolbarCompact: true),
          ),
        ],
        if (widget.localeController != null) ...[
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 2.0),
            child: LanguageSwitcher(controller: widget.localeController!, toolbarCompact: true),
          ),
        ],
        if (widget.themeController != null) ...[
          ThemePaletteSwitcher(controller: widget.themeController!, toolbarCompact: true),
          const SizedBox(width: 4),
          ThemeModeSwitcher(controller: widget.themeController!, toolbarCompact: true),
          const SizedBox(width: 6),
        ],
        NotificationBellButton(authStore: widget.authStore, iconColor: appBarFg, denseToolbar: true),
        LogoutButton(authStore: widget.authStore, toolbarCompact: true),
        const SizedBox(width: 2),
      ],
    );

    final content = Container(
      color: scheme.surface,
      child: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const UnverifiedContactReminderBanner(),
            Expanded(child: widget.child),
          ],
        ),
      ),
    );

    // Side colors and styles
    final nav = context.shellNav;
    final textTheme = Theme.of(context).textTheme;
    final Color sideBg = Theme.of(context).brightness == Brightness.dark
        ? scheme.surfaceContainerHighest
        : scheme.surfaceContainerLow;
    final Color sideFg = scheme.onSurfaceVariant;
    final Color activeBg = scheme.primaryContainer;
    final Color activeFg = scheme.onPrimaryContainer;

    if (useRail) {
      return Scaffold(
        appBar: appBar,
        body: Row(
          children: [
            Container(
              width: nav.widthFor(extended: railExtended),
              height: double.infinity,
              color: sideBg,
              child: ListView.builder(
                padding: nav.listPadding,
                itemCount: allDestinations.length,
                itemBuilder: (ctx, i) {
                  final d = allDestinations[i];
                  final bool isHovered = i == _hoverIndex;
                  final bool isSelected = i == selectedIndex;
                  final bool active = isSelected || isHovered;
                  final BorderRadius br = nav.itemBorderRadius(flush: isSelected || isHovered);
                  final Color bgColor = active
                      ? (isHovered && !isSelected ? activeBg.withValues(alpha: 0.85) : activeBg)
                      : Colors.transparent;
                  return MouseRegion(
                    onEnter: (_) => setState(() => _hoverIndex = i),
                    onExit: (_) => setState(() => _hoverIndex = -1),
                    child: InkWell(
                      borderRadius: br,
                      onTap: () => onSelect(i),
                      child: Container(
                        margin: EdgeInsets.zero,
                        padding: nav.parentPaddingFor(extended: railExtended),
                        decoration: BoxDecoration(
                          color: bgColor,
                          borderRadius: br,
                        ),
                        child: Row(
                          mainAxisAlignment: railExtended ? MainAxisAlignment.start : MainAxisAlignment.center,
                          children: [
                            Icon(
                              d.icon,
                              color: active ? activeFg : sideFg,
                              size: nav.iconSizeFor(extended: railExtended, child: false),
                            ),
                            if (railExtended) ...[
                              SizedBox(width: nav.iconLabelGap),
                              Expanded(
                                child: Text(
                                  d.label,
                                  style: nav.parentLabelStyle(
                                    textTheme,
                                    color: active ? activeFg : sideFg,
                                    active: active,
                                  ),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
            const VerticalDivider(width: 1),
            Expanded(child: content),
          ],
        ),
      );
    }

    return Scaffold(
      appBar: appBar,
      drawer: Drawer(
        backgroundColor: sideBg,
        child: SafeArea(
          child: ListView(
            padding: nav.listPadding,
            children: [
              for (int i = 0; i < allDestinations.length; i++) ...[
                Builder(builder: (ctx) {
                  final d = allDestinations[i];
                  final bool active = i == selectedIndex;
                  return ListTile(
                    leading: Icon(
                      d.selectedIcon,
                      color: active ? activeFg : sideFg,
                      size: nav.iconSizeFor(extended: true, child: false),
                    ),
                    title: Text(
                      d.label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: nav.parentLabelStyle(
                        textTheme,
                        color: active ? activeFg : sideFg,
                        active: active,
                      ),
                    ),
                    selected: active,
                    selectedTileColor: activeBg,
                    onTap: () {
                      context.pop();
                      onSelect(i);
                    },
                  );
                }),
              ],
              const Divider(),
              ListTile(
                leading: const Icon(Icons.logout),
                title: Text(t.logout),
                onTap: onLogout,
              ),
            ],
          ),
        ),
      ),
      body: content,
    );
  }
}

class _Dest {
  final String label;
  final IconData icon;
  final IconData selectedIcon;
  final String path;
  const _Dest(this.label, this.icon, this.selectedIcon, this.path);
}


