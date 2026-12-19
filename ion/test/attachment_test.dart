import 'dart:async';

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

  testWidgets('composer drops attachments after send even if the session still lists them', (
    tester,
  ) async {
    final api = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      events: const [
        IonChatEvent.delta('خواندم'),
        IonChatEvent.done(),
      ],
    );
    final workspace = await loaded(api);
    await workspace.attachFile(filename: 'factor.txt', bytes: [1, 2, 3]);
    expect(workspace.attachments.map((item) => item.filename), ['factor.txt']);
    await workspace.send('این فاکتور را بررسی کن');
    await tester.pumpAndSettle();
    expect(workspace.sending, isFalse);
    expect(workspace.attachments, isEmpty);
    expect(api.attachmentsResult.map((item) => item.filename), ['factor.txt']);
    expect(api.sent, ['این فاکتور را بررسی کن']);
    workspace.dispose();
  });

  testWidgets('a file attached during a run stays after that run finishes', (tester) async {
    final api = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      events: const [
        IonChatEvent.delta('باشه'),
        IonChatEvent.done(),
      ],
    );
    api.holdSend = Completer<void>();
    final workspace = await loaded(api);
    unawaited(workspace.send('شروع کن'));
    await tester.pump();
    await tester.pump();
    expect(workspace.sending, isTrue);
    await workspace.attachFile(filename: 'note.txt', bytes: [9, 8, 7]);
    expect(workspace.attachments.map((item) => item.filename), ['note.txt']);
    api.holdSend!.complete();
    await tester.pumpAndSettle();
    expect(workspace.sending, isFalse);
    expect(workspace.attachments.map((item) => item.filename), ['note.txt']);
    workspace.dispose();
  });

  testWidgets('opening a chat with history does not put old files back in the composer', (
    tester,
  ) async {
    final api = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: [
        IonConversation(id: 4, title: 'گفتگو', businessId: 3, updatedAt: null),
      ],
      messagesResult: const [IonMessage(role: 'user', content: 'سلام')],
    );
    api.attachmentsResult = const [
      IonAttachment(id: 1, filename: 'old.txt', kind: 'text'),
    ];
    final workspace = await loaded(api);
    await workspace.selectConversation(workspace.conversations.first);
    expect(workspace.attachments, isEmpty);
    expect(workspace.generatedFiles, isEmpty);
    workspace.dispose();
  });

  testWidgets('unsent files come back when reopening a chat that has no user messages', (
    tester,
  ) async {
    final api = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: [
        IonConversation(id: 4, title: 'گفتگو', businessId: 3, updatedAt: null),
      ],
    );
    api.attachmentsResult = const [
      IonAttachment(id: 1, filename: 'draft.txt', kind: 'text'),
    ];
    final workspace = await loaded(api);
    await workspace.selectConversation(workspace.conversations.first);
    expect(workspace.attachments.map((item) => item.filename), ['draft.txt']);
    workspace.dispose();
  });
}
