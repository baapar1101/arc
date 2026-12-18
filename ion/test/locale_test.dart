import 'package:flutter_test/flutter_test.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/main.dart';
import 'package:ion/theme/app_fonts.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_auth_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  test('light theme uses the off-white canvas and gray sidebar', () {
    final light = ionTheme(Brightness.light).colorScheme;
    expect(light.surface, const Color(0xFFFCFCFC));
    expect(light.surfaceContainerLow, const Color(0xFFF5F5F5));
    expect(light.surfaceBright, const Color(0xFFFFFFFF));
  });

  test('dark theme keeps the same steps as light', () {
    final dark = ionTheme(Brightness.dark).colorScheme;
    expect(dark.surface, const Color(0xFF1A1A1A));
    expect(dark.surfaceContainerLow, const Color(0xFF141414));
    expect(dark.surfaceBright, const Color(0xFF2C2C2C));
    expect(ionRaised(dark), dark.surfaceBright);
  });

  test('unknown language code falls back to Persian', () {
    expect(localeFromCode(null), defaultAppLocale);
    expect(localeFromCode('de'), defaultAppLocale);
    expect(localeFromCode('en').languageCode, 'en');
  });

  testWidgets('app opens in Persian and can switch to English', (tester) async {
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await tester.pumpWidget(
      IonApp(locales: locales, session: session, authApi: fakeArcAuthApi()),
    );
    await tester.pumpAndSettle();

    expect(find.text('آیون'), findsOneWidget);
    final title = tester.element(find.text('آیون'));
    expect(Directionality.of(title), TextDirection.rtl);
    expect(Theme.of(title).textTheme.bodyMedium?.fontFamily, appFontFamily);

    await tester.tap(find.byKey(const Key('open-settings')));
    await tester.pumpAndSettle();
    final back = tester.widget<Icon>(
      find.descendant(
        of: find.byTooltip('بازگشت'),
        matching: find.byType(Icon),
      ),
    );
    expect(back.icon, Icons.arrow_back_rounded);
    await tester.tap(find.text('English'));
    await tester.pumpAndSettle();
    expect(find.text('Settings'), findsOneWidget);

    await tester.tap(find.byTooltip('Back'));
    await tester.pumpAndSettle();

    expect(find.text('Ion'), findsOneWidget);
    expect(
      Directionality.of(tester.element(find.text('Ion'))),
      TextDirection.ltr,
    );
    expect(find.text('Welcome back'), findsOneWidget);
    expect(AppLocalizations.supportedLocales.first, const Locale('fa'));
  });
}
