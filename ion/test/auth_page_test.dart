import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/main.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_auth_api.dart';
import 'support/fake_messenger_api.dart';
import 'support/fake_workspace_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  Future<void> show(WidgetTester tester, Future<IonApp> application) async {
    tester.view.physicalSize = const Size(1280, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(await application);
    await tester.pumpAndSettle();
  }

  Future<void> tapVisible(WidgetTester tester, Finder finder) async {
    await tester.ensureVisible(finder);
    await tester.pumpAndSettle();
    await tester.tap(finder);
    await tester.pumpAndSettle();
  }

  Future<IonApp> app({
    void Function(http.Request request)? onRequest,
    int loginStatus = 200,
    String loginCode = '',
  }) async {
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    return IonApp(
      locales: locales,
      session: session,
      authApi: fakeArcAuthApi(
        onRequest: onRequest,
        loginStatus: loginStatus,
        loginCode: loginCode,
      ),
      workspaceApi: FakeWorkspaceApi(
        businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      ),
      messengerApi: FakeMessengerApi(),
    );
  }

  testWidgets('password sign-in opens the home screen', (tester) async {
    final calls = <String>[];
    await show(
      tester,
      app(
        onRequest: (request) {
          if (request.url.path == '/api/v1/auth/login') calls.add(request.body);
        },
      ),
    );

    final identifier = tester.widget<TextField>(find.byKey(const Key('auth-identifier')));
    final password = tester.widget<TextField>(find.byKey(const Key('auth-password')));
    expect(identifier.textDirection, TextDirection.ltr);
    expect(identifier.textAlign, TextAlign.left);
    expect(password.textDirection, TextDirection.ltr);
    expect(password.textAlign, TextAlign.left);

    await tester.enterText(find.byKey(const Key('auth-identifier')), 'ada@example.com');
    await tester.enterText(find.byKey(const Key('auth-password')), 'secret-pass');
    await tester.enterText(find.byKey(const Key('auth-captcha')), '1234');
    await tapVisible(tester, find.byKey(const Key('auth-submit')));

    expect(calls, hasLength(1));
    expect(calls.single, contains('ada@example.com'));
    expect(find.text('کاویان مرادی'), findsOneWidget);
    await tapVisible(tester, find.byKey(const Key('open-settings')));
    await tapVisible(tester, find.text('حساب'));
    expect(find.text('خروج'), findsOneWidget);
  });

  testWidgets('wrong password stays on the form', (tester) async {
    await show(
      tester,
      app(loginStatus: 401, loginCode: 'INVALID_CREDENTIALS'),
    );

    await tester.enterText(find.byKey(const Key('auth-identifier')), 'ada@example.com');
    await tester.enterText(find.byKey(const Key('auth-password')), 'secret-pass');
    await tester.enterText(find.byKey(const Key('auth-captcha')), '1234');
    await tapVisible(tester, find.byKey(const Key('auth-submit')));

    expect(find.text('ایمیل، موبایل یا رمز درست نیست.'), findsOneWidget);
    expect(find.text('خروج'), findsNothing);
  });

  testWidgets('one-time code asks for the digits after send', (tester) async {
    final paths = <String>[];
    await show(
      tester,
      app(onRequest: (request) => paths.add(request.url.path)),
    );

    await tapVisible(tester, find.text('کد یک‌بارمصرف'));
    await tester.enterText(find.byKey(const Key('auth-identifier')), '09120000000');
    await tester.enterText(find.byKey(const Key('auth-captcha')), '1234');
    await tapVisible(tester, find.byKey(const Key('auth-submit')));

    expect(paths, contains('/api/v1/auth/login/send-otp'));
    expect(find.byKey(const Key('auth-otp')), findsOneWidget);
    expect(find.text('کد ورود'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('auth-otp')), '123456');
    await tapVisible(tester, find.byKey(const Key('auth-submit')));

    expect(paths, contains('/api/v1/auth/login/verify-otp'));
    expect(find.text('ada@example.com'), findsOneWidget);
  });

  testWidgets('sign-up and forgot password are reachable', (tester) async {
    final paths = <String>[];
    await show(
      tester,
      app(onRequest: (request) => paths.add(request.url.path)),
    );

    await tapVisible(tester, find.text('عضویت'));
    expect(find.text('ساخت حساب'), findsWidgets);
    expect(find.text('نام'), findsOneWidget);

    await tapVisible(tester, find.text('ورود'));
    await tapVisible(tester, find.text('رمز را فراموش کرده‌اید؟'));
    expect(find.text('بازیابی رمز'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('auth-identifier')), 'ada@example.com');
    await tester.enterText(find.byKey(const Key('auth-captcha')), '1234');
    await tapVisible(tester, find.byKey(const Key('auth-submit')));

    expect(paths, contains('/api/v1/auth/forgot-password'));
    expect(
      find.text('اگر این شناسه در آرک باشد، پیام بازیابی فرستاده می‌شود.'),
      findsOneWidget,
    );
  });
}
