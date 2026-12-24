import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/widgets/combined_user_menu_button.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  Future<GoRouter> pumpMenu(WidgetTester tester) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final router = GoRouter(
      initialLocation: '/',
      routes: [
        GoRoute(
          path: '/',
          builder: (context, state) => Scaffold(
            appBar: AppBar(
              actions: [
                CombinedUserMenuButton(
                  authStore: AuthStore(),
                  denseToolbar: true,
                ),
              ],
            ),
          ),
        ),
        GoRoute(
          path: '/user/profile/dashboard',
          builder: (context, state) => const Scaffold(
            body: Text('profile-destination'),
          ),
        ),
        GoRoute(
          path: '/user/profile/account-settings',
          builder: (context, state) => const Scaffold(
            body: Text('account-settings-destination'),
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
    return router;
  }

  testWidgets('avatar opens a compact account menu', (tester) async {
    await pumpMenu(tester);

    await tester.tap(find.byIcon(Icons.person));
    await tester.pumpAndSettle();

    expect(find.text('Profile'), findsWidgets);
    expect(find.text('Account Settings'), findsOneWidget);
    expect(find.text('Logout'), findsOneWidget);

    await tester.tap(find.text('Account Settings'));
    await tester.pumpAndSettle();
    expect(find.text('account-settings-destination'), findsOneWidget);
  });

  testWidgets('profile row opens the profile dashboard', (tester) async {
    await pumpMenu(tester);

    await tester.tap(find.byIcon(Icons.person));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Account Management'));
    await tester.pumpAndSettle();
    expect(find.text('profile-destination'), findsOneWidget);
  });
}
