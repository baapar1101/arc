import 'dart:math' as math;

import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/widgets/ion_segmented.dart';
import 'package:material_ui/material_ui.dart';

class LanguageSwitch extends StatelessWidget {
  const LanguageSwitch({required this.locales, super.key});

  final LocaleController locales;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final available = constraints.maxWidth.isFinite
            ? constraints.maxWidth
            : 280.0;
        return SizedBox(
          width: math.min(280, available),
          child: IonSegmented(
        segments: [
          for (final locale in AppLocalizations.supportedLocales)
            IonSegment(
              label: lookupAppLocalizations(locale).languageName,
              selected: locales.locale == locale,
              onPressed: () => locales.setLocale(locale),
            ),
        ],
          ),
        );
      },
    );
  }
}
