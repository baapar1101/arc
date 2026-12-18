import 'package:flutter_test/flutter_test.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/main.dart';
import 'package:ion/messenger/messenger_api.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:material_ui/material_ui.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_messenger_api.dart';
import 'support/fake_workspace_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  Future<FakeMessengerApi> open(
    WidgetTester tester, {
    required MessengerLinkPromptStatus prompt,
  }) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final messenger = FakeMessengerApi(prompt: prompt);
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: FakeWorkspaceApi(
          businessesResult: const [
            IonBusiness(id: 3, name: 'فروشگاه نمونه'),
          ],
        ),
        messengerApi: messenger,
      ),
    );
    await tester.pumpAndSettle();
    return messenger;
  }

  testWidgets('prompts when neither messenger is linked', (tester) async {
    await open(
      tester,
      prompt: const MessengerLinkPromptStatus(
        telegramConfigured: true,
        baleConfigured: true,
        shouldPrompt: true,
      ),
    );
    expect(find.text('اتصال به تلگرام یا بله'), findsOneWidget);
    expect(find.text('اتصال به تلگرام'), findsOneWidget);
    expect(find.text('اتصال به بله'), findsOneWidget);
  });

  testWidgets('does not prompt when a messenger is already linked', (tester) async {
    await open(
      tester,
      prompt: const MessengerLinkPromptStatus(
        telegramConfigured: true,
        telegramLinked: true,
        shouldPrompt: false,
      ),
    );
    expect(find.text('اتصال به تلگرام یا بله'), findsNothing);
  });

  testWidgets('connect shows a QR code for the bot link', (tester) async {
    await open(
      tester,
      prompt: const MessengerLinkPromptStatus(
        telegramConfigured: true,
        shouldPrompt: true,
      ),
    );
    await tester.tap(find.text('اتصال به تلگرام'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    expect(find.byType(QrImageView), findsOneWidget);
    expect(find.text('https://t.me/ionbot?start=token-telegram'), findsOneWidget);
  });

  testWidgets('dont show again stores the user preference', (tester) async {
    final messenger = await open(
      tester,
      prompt: const MessengerLinkPromptStatus(
        telegramConfigured: true,
        shouldPrompt: true,
      ),
    );
    await tester.tap(find.text('دیگر نشان نده').last);
    await tester.pumpAndSettle();
    expect(messenger.dismissedWrites, [true]);
    expect(find.text('اتصال به تلگرام یا بله'), findsNothing);
  });

  testWidgets('account settings can connect and disconnect messengers', (
    tester,
  ) async {
    final messenger = await open(
      tester,
      prompt: const MessengerLinkPromptStatus(
        telegramConfigured: true,
        baleConfigured: true,
        telegramLinked: true,
        shouldPrompt: false,
      ),
    );
    messenger.telegramLinked = true;
    await tester.tap(find.byKey(const Key('open-settings')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('حساب'));
    await tester.pumpAndSettle();

    expect(find.text('اتصال به تلگرام و بله'), findsOneWidget);
    expect(find.text('تلگرام'), findsOneWidget);
    expect(find.text('بله'), findsOneWidget);
    expect(find.text('قطع اتصال'), findsOneWidget);
    expect(find.text('اتصال به بله'), findsOneWidget);

    await tester.tap(find.text('اتصال به بله'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    expect(find.byType(QrImageView), findsOneWidget);
    expect(find.text('https://ble.ir/ionbot?start=token-bale'), findsOneWidget);

    await tester.tap(find.text('بازگشت'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('قطع اتصال'));
    await tester.pumpAndSettle();
    expect(messenger.unlinked, ['telegram']);
    expect(find.text('اتصال به تلگرام'), findsOneWidget);
  });
}
