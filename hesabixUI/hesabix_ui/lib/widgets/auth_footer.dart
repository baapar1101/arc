import 'package:material_ui/material_ui.dart';

import '../core/locale_controller.dart';
import '../core/calendar_controller.dart';
import '../theme/theme_controller.dart';
import 'language_switcher.dart';
import 'calendar_switcher.dart';
import 'theme_mode_switcher.dart';
import 'theme_palette_switcher.dart';

class AuthFooter extends StatelessWidget {
  final LocaleController localeController;
  final CalendarController calendarController;
  final ThemeController? themeController;
  const AuthFooter({super.key, required this.localeController, required this.calendarController, this.themeController});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.end,
        children: [
          CalendarSwitcher(controller: calendarController),
          const SizedBox(width: 8),
          if (themeController != null) ...[
            ThemePaletteSwitcher(controller: themeController!),
            const SizedBox(width: 8),
            ThemeModeSwitcher(controller: themeController!),
            const SizedBox(width: 8),
          ],
          LanguageSwitcher(controller: localeController),
        ],
      ),
    );
  }
}


