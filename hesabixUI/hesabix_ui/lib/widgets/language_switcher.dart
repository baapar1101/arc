import 'package:material_ui/material_ui.dart';

import '../core/locale_controller.dart';
import '../core/locale_support.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

class LanguageSwitcher extends StatelessWidget {
  final LocaleController controller;
  /// وقتی در نوار [AppBar] فشرده استفاده می‌شود (هم‌عرض CombinedUserMenuButton.denseToolbar).
  final bool toolbarCompact;
  const LanguageSwitcher({super.key, required this.controller, this.toolbarCompact = false});

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final String label = AppLocale.shortBadge(controller.locale);
    final double r = toolbarCompact ? 12 : 14;
    final double fz = toolbarCompact ? 11 : 12;

    return PopupMenuButton<Locale>(
      tooltip: t.language,
      itemBuilder: (context) => <PopupMenuEntry<Locale>>[
        for (final locale in AppLocale.supportedLocales)
          PopupMenuItem(
            value: locale,
            child: Text(AppLocale.displayName(t, locale)),
          ),
      ],
      onSelected: (loc) => controller.setLocale(loc),
      child: CircleAvatar(
        radius: r,
        backgroundColor: Theme.of(context).colorScheme.surfaceContainerHighest,
        foregroundColor: Theme.of(context).colorScheme.onSurface,
        child: Text(label, style: TextStyle(fontSize: fz, fontWeight: FontWeight.w600)),
      ),
    );
  }
}
