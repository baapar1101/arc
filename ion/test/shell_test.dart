import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/main.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_messenger_api.dart';
import 'support/fake_workspace_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  Future<FakeWorkspaceApi> show(WidgetTester tester, Size size) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final workspace = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: [
        IonConversation(
          id: 4,
          title: 'اطلاعیه رونمایی',
          businessId: 3,
          updatedAt: DateTime.now(),
        ),
      ],
      messagesResult: const [
        IonMessage(role: 'user', content: 'لیست تیکت‌ها را بده'),
        IonMessage(role: 'assistant', content: 'سه تیکت باز است.'),
      ],
      events: const [
        IonChatEvent.status('در حال بررسی'),
        IonChatEvent.delta('حاضر است'),
        IonChatEvent.done(),
      ],
    );
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: workspace,
        messengerApi: FakeMessengerApi(),
      ),
    );
    await tester.pumpAndSettle();
    await tester.pump(const Duration(milliseconds: 50));
    return workspace;
  }

  testWidgets('wide screen keeps the sidebar beside the chat', (tester) async {
    final workspace = await show(tester, const Size(1280, 800));
    expect(find.byKey(const Key('open-sidebar')), findsNothing);
    expect(find.byKey(const Key('ion-sidebar')), findsOneWidget);
    expect(find.byKey(const Key('sidebar-avatar')), findsOneWidget);
    expect(find.text('ک'), findsWidgets);
    expect(find.text('فروشگاه نمونه'), findsOneWidget);
    expect(find.text('اطلاعیه رونمایی'), findsOneWidget);
    expect(find.text('از کجا شروع کنیم؟'), findsOneWidget);
    expect(find.byKey(const Key('chat-attach')), findsOneWidget);

    workspace.todosResult = const IonTodoSnapshot(
      planTitle: 'بستن حساب',
      items: [
        IonTodoItem(id: 'a1', title: 'خواندن فاکتور', status: 'in_progress'),
      ],
      completed: 0,
      total: 1,
    );
    await tester.tap(find.text('اطلاعیه رونمایی'));
    await tester.pumpAndSettle();
    expect(find.text('سه تیکت باز است.'), findsOneWidget);
    expect(find.byKey(const Key('todo-strip')), findsOneWidget);
    expect(find.textContaining('خواندن فاکتور'), findsOneWidget);
    expect(find.byKey(const Key('open-skills')), findsOneWidget);
    expect(find.byKey(const Key('open-memory')), findsOneWidget);

    await tester.tap(find.byKey(const Key('new-chat')));
    await tester.pumpAndSettle();
    expect(find.text('از کجا شروع کنیم؟'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('chat-input')), 'سلام');
    await tester.pump();
    await tester.tap(find.byKey(const Key('chat-send')));
    await tester.pumpAndSettle();
    expect(workspace.sent, ['سلام']);
    expect(find.text('حاضر است'), findsOneWidget);
    expect(find.byKey(const Key('upgrade-banner')), findsOneWidget);
    expect(find.text('برای مصرف بیشتر، پلن را ارتقا دهید'), findsWidgets);
  });

  testWidgets('paid plan hides the upgrade prompt', (tester) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: FakeWorkspaceApi(
          packageSource: 'paid',
          businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
        ),
        messengerApi: FakeMessengerApi(),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('upgrade-banner')), findsNothing);
    expect(find.byKey(const Key('upgrade-sidebar')), findsNothing);
    expect(find.text('برای مصرف بیشتر، پلن را ارتقا دهید'), findsNothing);
  });

  testWidgets('free plan upgrade prompt opens the plan offer', (tester) async {
    final workspace = await show(tester, const Size(1280, 800));
    expect(find.byKey(const Key('upgrade-sidebar')), findsOneWidget);
    await tester.tap(find.byKey(const Key('upgrade-banner-action')));
    await tester.pumpAndSettle();
    expect(find.text('ارتقا پلن هوش مصنوعی'), findsWidgets);
    expect(find.byKey(const Key('package-buy')), findsOneWidget);
    expect(workspace.sent, isEmpty);
  });

  testWidgets('upgrade checkout shows loading and then the payment step', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final workspace = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      plans: const [
        IonPlan(
          id: 4,
          name: 'Go',
          description: 'پلن Go',
          monthlyPrice: 2500000,
          yearlyPrice: 25000000,
        ),
      ],
      gateways: const [IonGateway(id: 3, name: 'بیت پی')],
      checkoutDelay: const Duration(milliseconds: 40),
      checkoutResult: const IonCheckout(
        active: false,
        paymentUrl: 'https://pay.example/checkout',
        amount: 2500000,
      ),
    );
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: workspace,
        messengerApi: FakeMessengerApi(),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('upgrade-banner-action')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('package-buy')));
    await tester.pump();
    expect(find.text('در حال خرید'), findsOneWidget);
    expect(find.byType(CircularProgressIndicator), findsWidgets);
    await tester.pumpAndSettle();
    expect(workspace.purchased, [4]);
    expect(
      find.text(
        'پرداخت را در صفحهٔ بانک تمام کنید. با برگشت به آیون، خرید پکیج کامل می‌شود.',
      ),
      findsOneWidget,
    );
    expect(find.byKey(const Key('package-open-payment')), findsOneWidget);

    await tester.tap(find.byKey(const Key('package-paid')));
    await tester.pumpAndSettle();
    expect(workspace.purchased, [4]);
    expect(
      find.text(
        'هنوز پرداخت تأیید نشده است. اگر مبلغ کم شده، کمی بعد دوباره بررسی کنید.',
      ),
      findsOneWidget,
    );

    workspace.packageActive = true;
    workspace.packageSource = 'paid';
    await tester.tap(find.byKey(const Key('package-paid')));
    await tester.pumpAndSettle();
    expect(workspace.purchased, [4]);
    expect(find.byKey(const Key('package-buy')), findsNothing);
  });

  testWidgets('phone hides the sidebar behind the menu', (tester) async {
    await show(tester, const Size(390, 844));
    expect(find.byKey(const Key('open-sidebar')), findsOneWidget);
    expect(find.text('از کجا شروع کنیم؟'), findsOneWidget);

    await tester.tap(find.byKey(const Key('open-sidebar')));
    await tester.pumpAndSettle();
    expect(find.text('فروشگاه نمونه'), findsOneWidget);
    expect(find.text('اطلاعیه رونمایی'), findsOneWidget);
  });

  testWidgets('phone menu sits below the status bar', (tester) async {
    tester.view.viewPadding = const FakeViewPadding(top: 48);
    tester.view.padding = const FakeViewPadding(top: 48);
    addTearDown(tester.view.resetViewPadding);
    addTearDown(tester.view.resetPadding);
    await show(tester, const Size(390, 844));
    final menu = tester.getRect(find.byKey(const Key('open-sidebar')));
    expect(menu.top, greaterThanOrEqualTo(48));
  });

  testWidgets('a business without a package offers purchase instead of chat', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final workspace = FakeWorkspaceApi(
      packageActive: false,
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      plans: const [
        IonPlan(
          id: 7,
          name: 'پلن پایه',
          description: 'گفتگوی ماهانه',
          monthlyPrice: 50000,
          yearlyPrice: 0,
        ),
      ],
      balance: 10000,
      currency: 'ریال',
      gateways: const [IonGateway(id: 2, name: 'زرین‌پال')],
      checkoutResult: const IonCheckout(
        active: false,
        paymentUrl: 'https://pay.example/checkout',
        amount: 50000,
        shortfall: 40000,
      ),
    );
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: workspace,
        messengerApi: FakeMessengerApi(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('ارتقا پلن هوش مصنوعی'), findsOneWidget);
    expect(find.byKey(const Key('chat-input')), findsNothing);
    expect(find.text('پلن پایه'), findsOneWidget);
    expect(find.text('5,000 تومان در ماه'), findsOneWidget);

    await tester.tap(find.byKey(const Key('package-buy')));
    await tester.pumpAndSettle();
    expect(workspace.purchased, [7]);
    expect(workspace.sent, isEmpty);
    expect(
      find.text(
        'پرداخت را در صفحهٔ بانک تمام کنید. با برگشت به آیون، خرید پکیج کامل می‌شود.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('web search stays on until the user turns it off', (
    tester,
  ) async {
    final workspace = await show(tester, const Size(1280, 800));
    await tester.tap(find.byKey(const Key('open-settings')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('گفتگو'));
    await tester.pumpAndSettle();

    final toggle = tester.widget<Switch>(
      find.byKey(const Key('web-search-enabled')),
    );
    expect(toggle.value, isTrue);

    await tester.tap(find.byKey(const Key('web-search-enabled')));
    await tester.pumpAndSettle();
    expect(
      tester.widget<Switch>(find.byKey(const Key('web-search-enabled'))).value,
      isFalse,
    );

    await tester.tap(find.byTooltip('بازگشت'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('chat-input')), 'قیمت دلار؟');
    await tester.pump();
    await tester.tap(find.byKey(const Key('chat-send')));
    await tester.pumpAndSettle();
    expect(workspace.sent, ['قیمت دلار؟']);
    expect(workspace.lastWebSearchEnabled, isFalse);
  });

  testWidgets('completion notify channels can be turned off', (tester) async {
    final workspace = await show(tester, const Size(1280, 800));
    await tester.tap(find.byKey(const Key('open-settings')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('حساب'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(
      find.byKey(const Key('completion-notify-telegram')),
    );
    await tester.pumpAndSettle();

    final telegram = tester.widget<Switch>(
      find.byKey(const Key('completion-notify-telegram')),
    );
    expect(telegram.value, isTrue);

    await tester.tap(find.byKey(const Key('completion-notify-telegram')));
    await tester.pumpAndSettle();
    expect(
      tester
          .widget<Switch>(find.byKey(const Key('completion-notify-telegram')))
          .value,
      isFalse,
    );
    expect(workspace.notifySettings.telegramEnabled, isFalse);
  });

  testWidgets('older chats stay collapsed and archive leaves the recents list', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final now = DateTime.now();
    final workspace = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: [
        IonConversation(
          id: 1,
          title: 'گفتگوی امروز',
          businessId: 3,
          updatedAt: now,
        ),
        IonConversation(
          id: 2,
          title: 'گفتگوی دیروز',
          businessId: 3,
          updatedAt: now.subtract(const Duration(days: 1)),
        ),
        IonConversation(
          id: 3,
          title: 'گفتگوی این هفته',
          businessId: 3,
          updatedAt: now.subtract(const Duration(days: 3)),
        ),
        IonConversation(
          id: 4,
          title: 'گفتگوی قدیمی',
          businessId: 3,
          updatedAt: now.subtract(const Duration(days: 20)),
        ),
      ],
    );
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: workspace,
        messengerApi: FakeMessengerApi(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('گفتگوی امروز'), findsOneWidget);
    expect(find.text('گفتگوی دیروز'), findsOneWidget);
    expect(find.text('گفتگوی این هفته'), findsNothing);
    expect(find.text('گفتگوی قدیمی'), findsNothing);
    expect(find.textContaining('این هفته'), findsOneWidget);
    expect(find.textContaining('قدیمی‌تر'), findsOneWidget);

    await tester.tap(find.byKey(const Key('chat-group-week')));
    await tester.pumpAndSettle();
    expect(find.text('گفتگوی این هفته'), findsOneWidget);

    await tester.tap(find.byKey(const Key('chat-actions')).first);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('archive-chat')));
    await tester.pumpAndSettle();
    expect(find.text('گفتگوی امروز'), findsNothing);
    expect(find.textContaining('آرشیو'), findsOneWidget);
    expect(find.text('گفتگوی امروز'), findsNothing);

    await tester.tap(find.byKey(const Key('chat-archive-group')));
    await tester.pumpAndSettle();
    expect(find.text('گفتگوی امروز'), findsOneWidget);
  });

  testWidgets('exhausted quota hides composer and shows reset plus upgrade', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final resetAt = DateTime.now()
        .toUtc()
        .add(const Duration(days: 2, hours: 7, minutes: 20))
        .toIso8601String();
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: FakeWorkspaceApi(
          businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
          plans: const [
            IonPlan(
              id: 2,
              name: 'حرفه‌ای',
              description: 'سهمیه بیشتر',
              monthlyPrice: 900000,
              yearlyPrice: 9000000,
            ),
          ],
          creditsResult: IonCredits(
            blockedWindow: 'daily',
            daily: IonCreditWindow(
              used: 40,
              limit: 40,
              remaining: 0,
              percent: 100,
              resetAt: resetAt,
              capped: true,
            ),
          ),
        ),
        messengerApi: FakeMessengerApi(),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('quota-banner')), findsOneWidget);
    expect(find.byKey(const Key('chat-input')), findsNothing);
    expect(find.byKey(const Key('voice-live')), findsNothing);
    expect(find.textContaining('2 روز و'), findsOneWidget);
    expect(find.textContaining('ساعت'), findsWidgets);
    expect(find.byKey(const Key('quota-upgrade')), findsOneWidget);
    await tester.tap(find.byKey(const Key('quota-upgrade')));
    await tester.pumpAndSettle();
    expect(find.text('ارتقا پلن هوش مصنوعی'), findsWidgets);
  });

  testWidgets('no business opens the create dialog and AI can create it', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final workspace = FakeWorkspaceApi();
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: workspace,
        messengerApi: FakeMessengerApi(),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('ایجاد کسب‌وکار'), findsWidgets);
    await tester.enterText(
      find.byKey(const Key('create-business-ai')),
      'فروشگاه پوشاک گل‌پوش در تهران',
    );
    await tester.tap(find.byKey(const Key('create-business-submit')));
    await tester.pumpAndSettle();
    expect(workspace.businessesResult.single.name, 'فروشگاه پوشاک گل‌پوش در تهران');
    expect(find.byKey(const Key('chat-input')), findsOneWidget);
  });

  testWidgets('composer keeps typing above the attach buttons', (tester) async {
    await show(tester, const Size(390, 844));
    final input = tester.getRect(find.byKey(const Key('chat-input')));
    final attach = tester.getRect(find.byKey(const Key('chat-attach')));
    expect(input.bottom, lessThanOrEqualTo(attach.top + 1));
    expect(input.width, greaterThan(280));
    await tester.pump(const Duration(milliseconds: 50));
  });

  testWidgets('sidebar shows the profile photo when one is set', (tester) async {
    const png = [
      137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 1,
      0, 0, 0, 1, 8, 6, 0, 0, 0, 31, 21, 196, 137, 0, 0, 0, 10, 73, 68, 65, 84,
      120, 156, 99, 0, 1, 0, 0, 5, 0, 1, 13, 10, 45, 180, 0, 0, 0, 0, 73, 69,
      78, 68, 174, 66, 96, 130,
    ];
    AuthSession.debugAvatarLoader = (_) async => Uint8List.fromList(png);
    addTearDown(() {
      AuthSession.debugAvatarLoader = (_) async => null;
    });
    await show(tester, const Size(1280, 800));
    final avatar = tester.widget<CircleAvatar>(
      find.byKey(const Key('sidebar-avatar')),
    );
    expect(avatar.backgroundImage, isA<MemoryImage>());
    expect(find.text('ک'), findsNothing);
  });
}
