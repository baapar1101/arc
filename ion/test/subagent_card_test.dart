import 'dart:async';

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

  test('sse trace_step becomes a subagent card event', () {
    final events = SseBuffer().add(
      'data: {"type":"trace_step","kind":"subagent","state":"active","subagent_id":"call-7","title_params":{"goal":"جمع فروش ماه"},"done":false}\n\n',
    );
    expect(events, hasLength(1));
    expect(events.single.kind, IonChatEventKind.subagent);
    expect(events.single.subagentId, 'call-7');
    expect(events.single.subagentGoal, 'جمع فروش ماه');
    expect(events.single.subagentState, 'active');
  });

  test('saved function_results restore subagent cards', () {
    final message = IonMessage.fromJson({
      'id': 8,
      'role': 'assistant',
      'content': 'گزارش آماده است.',
      'function_results': {
        '_agent_trace': [
          {
            'step_id': 'subagent_call-7',
            'kind': 'subagent',
            'state': 'done',
            'subagent_id': 'child-9',
            'title_params': {'goal': 'جمع فروش ماه'},
          },
        ],
      },
    });
    expect(message.subagents, hasLength(1));
    expect(message.subagents.single.goal, 'جمع فروش ماه');
    expect(message.subagents.single.state, 'done');
  });

  testWidgets('chat shows a subagent card and cancel stops the run', (tester) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final hold = Completer<void>();
    final workspace = FakeWorkspaceApi(
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      conversationsResult: [
        IonConversation(
          id: 4,
          title: 'گزارش فروش',
          businessId: 3,
          updatedAt: DateTime.now(),
        ),
      ],
      messagesResult: const [
        IonMessage(role: 'user', content: 'فروش را جمع کن'),
        IonMessage(
          role: 'assistant',
          content: 'در حال جمع کردن',
          subagents: [
            IonSubagentCard(id: 'call-7', goal: 'جمع فروش ماه', state: 'active'),
          ],
        ),
      ],
    )..holdSend = hold;
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: workspace,
        messengerApi: FakeMessengerApi(),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('گزارش فروش'));
    await tester.pumpAndSettle();

    expect(find.text('جمع فروش ماه'), findsOneWidget);
    expect(find.text('کار فرعی'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('chat-input')), 'ادامه بده');
    await tester.pump();
    await tester.tap(find.byKey(const Key('chat-send')));
    await tester.pump();
    expect(find.byKey(const Key('subagent-cancel-call-7')), findsOneWidget);

    await tester.tap(find.byKey(const Key('subagent-cancel-call-7')));
    await tester.pump();
    expect(workspace.cancelCount, 1);
    hold.complete();
  });
}
