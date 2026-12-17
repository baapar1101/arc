import 'package:flutter_test/flutter_test.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/main.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_voice_host.dart';
import 'support/fake_workspace_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  test('a model error stays after the conversation list reloads', () async {
    final api = FakeWorkspaceApi(
      packageActive: true,
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      events: const [
        IonChatEvent.error(
          'این مدل در پلن این کسب‌وکار پشتیبانی نمی‌شود.',
          code: 'MODEL_NOT_ALLOWED',
        ),
      ],
    );
    final workspace = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
    );
    await workspace.load();
    await workspace.send('سلام');
    await Future<void>.delayed(const Duration(milliseconds: 30));
    expect(workspace.errorCode, 'MODEL_NOT_ALLOWED');
    expect(workspace.errorMessage, 'این مدل در پلن این کسب‌وکار پشتیبانی نمی‌شود.');
    workspace.dispose();
  });

  test('work mode starts automatic and keeps the last choice', () async {
    final api = FakeWorkspaceApi(
      packageActive: true,
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
    );
    final first = WorkspaceController(api: api, apiKey: 'session-key', voiceHost: FakeVoiceHost());
    await first.load();
    expect(first.executionMode, 'autonomous');
    await first.send('گفتگوی تازه');
    await Future<void>.delayed(const Duration(milliseconds: 30));
    expect(api.lastExecutionMode, 'autonomous');
    expect(api.lastApproveWrites, isFalse);
    await first.setExecutionMode('analyzer');
    await first.send('سلام');
    await Future<void>.delayed(const Duration(milliseconds: 30));
    expect(api.lastExecutionMode, 'analyzer');
    first.dispose();
    final second = WorkspaceController(api: api, apiKey: 'session-key', voiceHost: FakeVoiceHost());
    await second.load();
    expect(second.executionMode, 'analyzer');
    second.dispose();
  });

  testWidgets('voice opens the microphone session instead of a dead notice', (tester) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final voice = FakeVoiceHost();
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: FakeWorkspaceApi(
          businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
        ),
        voiceHost: voice,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('خودکار'), findsOneWidget);
    await tester.tap(find.byKey(const Key('voice-live')));
    await tester.pumpAndSettle();
    expect(voice.liveStarts, 1);
    expect(voice.languageCode, 'fa');
    expect(voice.executionMode, 'autonomous');
    expect(find.text('در حال شنیدن'), findsOneWidget);
    expect(find.text('میکروفون باز نشد.'), findsNothing);
  });
}