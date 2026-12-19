import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_voice_host.dart';
import 'support/fake_workspace_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  Future<WorkspaceController> loaded(FakeWorkspaceApi api) async {
    final workspace = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
      reconnectDelay: (_) => Duration.zero,
    );
    await workspace.load();
    return workspace;
  }

  test('ion reconnect delay starts at zero then grows', () {
    expect(ionReconnectDelay(0), Duration.zero);
    expect(ionReconnectDelay(1), const Duration(seconds: 1));
    expect(ionReconnectDelay(3), const Duration(seconds: 4));
  });

  test('replay cursor starts over when the assistant bubble is missing', () {
    expect(
      ionReplayCursor(uiHasAssistantPartial: false, serverLastEventId: 42),
      0,
    );
    expect(
      ionReplayCursor(uiHasAssistantPartial: true, serverLastEventId: 42),
      42,
    );
  });

  testWidgets('a dropped stream resubscribes instead of sending the user message again', (
    tester,
  ) async {
    final api = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      events: [
        IonChatEvent.run('ab12cd34ef').withMeta(eventId: 1, runId: 'ab12cd34ef'),
        IonChatEvent.delta('سلام').withMeta(eventId: 2, runId: 'ab12cd34ef'),
      ],
    );
    api.failSendAfter = 2;
    api.subscribeEvents = [
      IonChatEvent.delta(' دنیا').withMeta(eventId: 3, runId: 'ab12cd34ef'),
      const IonChatEvent.done(),
    ];
    final workspace = await loaded(api);
    await workspace.send('قیمت دلار؟');
    await tester.pumpAndSettle();
    expect(api.sent, ['قیمت دلار؟']);
    expect(api.subscribeCount, 1);
    expect(api.lastSubscribeRunId, 'ab12cd34ef');
    expect(api.lastSubscribeEventId, 2);
    expect(workspace.sending, isFalse);
    expect(workspace.errorCode, isNull);
    expect(workspace.messages.last.content, 'سلام دنیا');
    workspace.dispose();
  });

  testWidgets('opening a chat with a live run subscribes again', (tester) async {
    final api = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: [
        IonConversation(id: 4, title: 'گفتگو', businessId: 3, updatedAt: null),
      ],
      messagesResult: const [
        IonMessage(role: 'user', content: 'ادامه بده'),
      ],
    );
    api.activeRunResult = const IonActiveRun(
      runId: 'live-run-99',
      live: true,
      lastEventId: 8,
    );
    api.subscribeEvents = [
      IonChatEvent.delta('انجام شد').withMeta(eventId: 9, runId: 'live-run-99'),
      const IonChatEvent.done(),
    ];
    final workspace = await loaded(api);
    await workspace.selectConversation(workspace.conversations.first);
    await tester.pumpAndSettle();
    expect(api.subscribeCount, 1);
    expect(api.lastSubscribeRunId, 'live-run-99');
    expect(api.lastSubscribeEventId, 0);
    expect(workspace.messages.last.content, 'انجام شد');
    expect(workspace.sending, isFalse);
    workspace.dispose();
  });

  testWidgets('an interrupted run continues from the server cursor', (tester) async {
    final api = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: [
        IonConversation(id: 4, title: 'گفتگو', businessId: 3, updatedAt: null),
      ],
      messagesResult: const [
        IonMessage(role: 'user', content: 'ادامه بده'),
        IonMessage(role: 'assistant', content: 'نیمه'),
      ],
    );
    api.activeRunResult = const IonActiveRun(
      runId: 'cont-1',
      live: false,
      canContinue: true,
      lastEventId: 5,
    );
    api.continueEvents = [
      IonChatEvent.delta(' تمام').withMeta(eventId: 6, runId: 'cont-1'),
      const IonChatEvent.done(),
    ];
    final workspace = await loaded(api);
    await workspace.selectConversation(workspace.conversations.first);
    await tester.pumpAndSettle();
    expect(api.continueCount, 1);
    expect(api.subscribeCount, 0);
    expect(api.lastContinueRunId, 'cont-1');
    expect(api.lastContinueEventId, 5);
    expect(workspace.messages.last.content, 'نیمه تمام');
    workspace.dispose();
  });

  testWidgets('closing the app during a run reports the page as hidden', (tester) async {
    final api = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      events: [
        IonChatEvent.run('run-close').withMeta(eventId: 1, runId: 'run-close'),
        IonChatEvent.delta('کار').withMeta(eventId: 2, runId: 'run-close'),
      ],
    );
    api.holdSend = Completer<void>();
    final workspace = await loaded(api);
    workspace.attachLifecycle();
    unawaited(workspace.send('ببند'));
    await tester.pump();
    await tester.pump();
    expect(workspace.sending, isTrue);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump();
    expect(api.presenceReports, contains(false));
    api.holdSend!.complete();
    workspace.dispose();
    await tester.pump();
    expect(api.presenceReports.last, isFalse);
  });
}
