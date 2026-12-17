import 'package:flutter_test/flutter_test.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/main.dart';
import 'package:ion/theme/app_fonts.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_auth_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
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
      IonApp(
        locales: locales,
        session: session,
        authApi: fakeArcAuthApi(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('آیون'), findsOneWidget);
    final title = tester.element(find.text('آیون'));
    expect(Directionality.of(title), TextDirection.rtl);
    expect(Theme.of(title).textTheme.bodyMedium?.fontFamily, appFontFamily);

    await tester.tap(find.byKey(const Key('open-settings')));
    await tester.pumpAndSettle();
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
