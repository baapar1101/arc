import 'package:flutter_test/flutter_test.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/main.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_auth_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  Future<void> pumpAt(WidgetTester tester, Size size) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await tester.pumpWidget(
      IonApp(locales: locales, session: session, authApi: fakeArcAuthApi()),
    );
    await tester.pumpAndSettle();
  }

  for (final size in const [
    Size(320, 640),
    Size(390, 844),
    Size(768, 1024),
    Size(1280, 800),
    Size(844, 390),
  ]) {
    testWidgets('auth fits ${size.width.toInt()}x${size.height.toInt()}', (
      tester,
    ) async {
      await pumpAt(tester, size);
      expect(tester.takeException(), isNull);
      expect(find.byKey(const Key('auth-identifier')), findsOneWidget);
      expect(find.text('کد یک‌بارمصرف'), findsOneWidget);

      final signup = find.text('عضویت');
      await tester.ensureVisible(signup);
      await tester.pumpAndSettle();
      await tester.tap(signup);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.text('نام'), findsOneWidget);
    });
  }
}
