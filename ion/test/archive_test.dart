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

  test('archived chats leave the recents list and survive reload', () async {
    final api = FakeWorkspaceApi(
      packageActive: true,
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: const [
        IonConversation(id: 11, title: 'فروش امروز', businessId: 3, updatedAt: null),
        IonConversation(id: 12, title: 'موجودی انبار', businessId: 3, updatedAt: null),
      ],
    );
    final first = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
    );
    await first.load();
    expect(first.activeConversations.map((item) => item.id), [11, 12]);
    await first.archiveConversation(first.conversations.first);
    expect(first.activeConversations.map((item) => item.id), [12]);
    expect(first.archivedConversations.map((item) => item.id), [11]);
    first.dispose();

    final second = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
    );
    await second.load();
    expect(second.archivedIds, {11});
    expect(second.activeConversations.map((item) => item.id), [12]);
    expect(second.archivedConversations.map((item) => item.id), [11]);
    await second.unarchiveConversation(second.archivedConversations.first);
    expect(second.archivedIds, isEmpty);
    expect(second.activeConversations.map((item) => item.id), [11, 12]);
    second.dispose();
  });

  test('deleting a chat also drops it from the archive', () async {
    final api = FakeWorkspaceApi(
      packageActive: true,
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: const [
        IonConversation(id: 21, title: 'آرشیو شده', businessId: 3, updatedAt: null),
      ],
    );
    final workspace = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
    );
    await workspace.load();
    await workspace.archiveConversation(workspace.conversations.first);
    await workspace.deleteConversation(workspace.conversations.first);
    expect(workspace.archivedIds, isEmpty);
    expect(workspace.conversations, isEmpty);
    workspace.dispose();
  });
}
