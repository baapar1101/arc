import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/shell/ion_sidebar.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_voice_host.dart';
import 'support/fake_workspace_api.dart';

const _png = [
  137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 1, 0, 0,
  0, 1, 8, 6, 0, 0, 0, 31, 21, 196, 137, 0, 0, 0, 10, 73, 68, 65, 84, 120, 156,
  99, 0, 1, 0, 0, 5, 0, 1, 13, 10, 45, 180, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66,
  96, 130,
];

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  Future<WorkspaceController> workspace() async {
    final controller = WorkspaceController(
      api: FakeWorkspaceApi(),
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
      reconnectDelay: (_) => Duration.zero,
    );
    await controller.load();
    return controller;
  }

  Future<void> pumpSidebar(
    WidgetTester tester, {
    Uint8List? avatarBytes,
  }) async {
    final controller = await workspace();
    addTearDown(controller.dispose);
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('fa'),
        theme: ionTheme(Brightness.light),
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(
          body: IonSidebar(
            workspace: controller,
            displayName: 'کاویان مرادی',
            avatarBytes: avatarBytes,
            onOpenSettings: () {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('sidebar keeps the initial when there is no profile photo', (
    tester,
  ) async {
    await pumpSidebar(tester);
    expect(find.text('ک'), findsOneWidget);
    final avatar = tester.widget<CircleAvatar>(
      find.byKey(const Key('sidebar-avatar')),
    );
    expect(avatar.backgroundImage, isNull);
  });

  testWidgets('sidebar shows the profile photo when bytes are present', (
    tester,
  ) async {
    await pumpSidebar(tester, avatarBytes: Uint8List.fromList(_png));
    expect(find.text('ک'), findsNothing);
    final avatar = tester.widget<CircleAvatar>(
      find.byKey(const Key('sidebar-avatar')),
    );
    expect(avatar.backgroundImage, isA<MemoryImage>());
  });
}
