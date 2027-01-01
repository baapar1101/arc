import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/pages/profile/account_settings_page.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  Future<void> pumpPage(WidgetTester tester, {required Size size}) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final router = GoRouter(
      initialLocation: '/user/profile/account-settings',
      routes: [
        GoRoute(
          path: '/user/profile/account-settings',
          builder: (context, state) => AccountSettingsPage(
            calendarController: CalendarController.forTest(),
            authStore: AuthStore(),
          ),
        ),
        GoRoute(
          path: '/user/profile/appearance-settings',
          builder: (context, state) => const Scaffold(
            body: Text('appearance-destination'),
          ),
        ),
        GoRoute(
          path: '/user/profile/avatar',
          builder: (context, state) => const Scaffold(
            body: Text('avatar-destination'),
          ),
        ),
      ],
    );

    await tester.pumpWidget(
      MaterialApp.router(
        locale: const Locale('en'),
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        routerConfig: router,
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('desktop account settings shows compact grouped rows', (tester) async {
    await pumpPage(tester, size: const Size(1280, 900));

    expect(find.text('Account Settings'), findsOneWidget);
    expect(find.text('Account and appearance'), findsOneWidget);
    expect(find.text('Notifications'), findsWidgets);
    expect(find.text('Security and access'), findsOneWidget);
    expect(find.text('Appearance'), findsOneWidget);
    expect(find.text('Profile photo'), findsOneWidget);
    expect(find.text('Signature'), findsOneWidget);
    expect(find.text('Change password'), findsOneWidget);

    await tester.tap(find.text('Profile photo'));
    await tester.pumpAndSettle();
    expect(find.text('avatar-destination'), findsOneWidget);
  });

  testWidgets('narrow account settings keeps the same destinations', (tester) async {
    await pumpPage(tester, size: const Size(390, 844));

    expect(find.text('Account and appearance'), findsOneWidget);
    expect(find.text('API Keys'), findsOneWidget);
    expect(find.text('Login Sessions'), findsOneWidget);
  });
}
