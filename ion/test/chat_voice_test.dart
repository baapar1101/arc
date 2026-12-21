import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/main.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:ion/voice/dictation_stt.dart';

import 'support/fake_live_dictation.dart';
import 'support/fake_messenger_api.dart';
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
    expect(
      workspace.errorMessage,
      'این مدل در پلن این کسب‌وکار پشتیبانی نمی‌شود.',
    );
    workspace.dispose();
  });

  test('work mode starts automatic and keeps the last choice', () async {
    final api = FakeWorkspaceApi(
      packageActive: true,
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
    );
    final first = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
    );
    await first.load();
    expect(first.executionMode, 'sovereign');
    await first.send('گفتگوی تازه');
    await Future<void>.delayed(const Duration(milliseconds: 30));
    expect(api.lastExecutionMode, 'sovereign');
    expect(api.lastApproveWrites, isFalse);
    await first.setExecutionMode('analyzer');
    await first.send('سلام');
    await Future<void>.delayed(const Duration(milliseconds: 30));
    expect(api.lastExecutionMode, 'analyzer');
    first.dispose();
    final second = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
    );
    await second.load();
    expect(second.executionMode, 'analyzer');
    second.dispose();
  });

  test(
    'a message sent while the reply is running waits in the queue',
    () async {
      final hold = Completer<void>();
      final api = FakeWorkspaceApi(
        packageActive: true,
        businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
        conversationsResult: const [
          IonConversation(
            id: 9,
            title: 'گفتگو',
            businessId: 3,
            updatedAt: null,
          ),
        ],
        events: const [IonChatEvent.delta('در حال بررسی'), IonChatEvent.done()],
      )..holdSend = hold;
      final workspace = WorkspaceController(
        api: api,
        apiKey: 'session-key',
        voiceHost: FakeVoiceHost(),
      );
      await workspace.load();
      await workspace.selectConversation(workspace.conversations.first);
      final first = workspace.send('اول');
      await Future<void>.delayed(Duration.zero);
      expect(workspace.sending, isTrue);
      await workspace.send('دوم', busySendMode: 'queue');
      expect(
        workspace.messages.any(
          (message) => message.queued && message.content == 'دوم',
        ),
        isTrue,
      );
      hold.complete();
      await first;
      await Future<void>.delayed(const Duration(milliseconds: 30));
      expect(api.sent, ['اول', 'دوم']);
      workspace.dispose();
    },
  );

  test(
    'steer delivers a busy message without putting it in the queue',
    () async {
      final hold = Completer<void>();
      final api =
          FakeWorkspaceApi(
              packageActive: true,
              businessesResult: const [
                IonBusiness(id: 3, name: 'فروشگاه نمونه'),
              ],
              conversationsResult: const [
                IonConversation(
                  id: 9,
                  title: 'گفتگو',
                  businessId: 3,
                  updatedAt: null,
                ),
              ],
              events: const [
                IonChatEvent.delta('در حال بررسی'),
                IonChatEvent.done(),
              ],
            )
            ..holdSend = hold
            ..steerDelivered = true;
      final workspace = WorkspaceController(
        api: api,
        apiKey: 'session-key',
        voiceHost: FakeVoiceHost(),
      );
      await workspace.load();
      await workspace.selectConversation(workspace.conversations.first);
      final first = workspace.send('اول');
      await Future<void>.delayed(Duration.zero);
      expect(workspace.sending, isTrue);
      await workspace.send('دوم', busySendMode: 'steer');
      expect(api.steered, ['دوم']);
      expect(workspace.messages.any((message) => message.queued), isFalse);
      expect(
        workspace.messages.any(
          (message) => message.fromUser && message.content == 'دوم',
        ),
        isTrue,
      );
      hold.complete();
      await first;
      await Future<void>.delayed(const Duration(milliseconds: 30));
      expect(api.sent, ['اول']);
      workspace.dispose();
    },
  );

  test('quota blocks send before a new conversation is created', () async {
    final api = FakeWorkspaceApi(
      packageActive: true,
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      creditsResult: IonCredits(
        blockedWindow: 'daily',
        daily: IonCreditWindow(
          used: 40,
          limit: 40,
          remaining: 0,
          percent: 100,
          resetAt: DateTime.now()
              .toUtc()
              .add(const Duration(hours: 5))
              .toIso8601String(),
          capped: true,
        ),
      ),
    );
    final workspace = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
    );
    await workspace.load();
    expect(workspace.quotaBlocked, isTrue);
    await workspace.send('سلام');
    expect(api.sent, isEmpty);
    expect(api.conversationsResult, isEmpty);
    workspace.dispose();
  });

  test('quota stream error drops an empty new conversation', () async {
    final api = FakeWorkspaceApi(
      packageActive: true,
      businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      events: const [
        IonChatEvent.error('سهمیه روزانه تمام شده', code: 'CREDIT'),
      ],
    );
    final workspace = WorkspaceController(
      api: api,
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
    );
    await workspace.load();
    await workspace.send('سلام');
    await Future<void>.delayed(const Duration(milliseconds: 40));
    expect(workspace.conversation, isNull);
    expect(workspace.conversations, isEmpty);
    workspace.dispose();
  });

  testWidgets('voice opens the microphone session instead of a dead notice', (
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
    final voice = FakeVoiceHost();
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: FakeWorkspaceApi(
          businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
        ),
        messengerApi: FakeMessengerApi(),
        voiceHost: voice,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('خودمختار'), findsOneWidget);
    await tester.tap(find.byKey(const Key('voice-live')));
    await tester.pumpAndSettle();
    expect(voice.liveStarts, 1);
    expect(voice.languageCode, 'fa');
    expect(voice.executionMode, 'sovereign');
    expect(find.text('در حال شنیدن'), findsOneWidget);
    expect(find.text('میکروفون باز نشد.'), findsNothing);
  });

  testWidgets('dictate writes into the composer without opening a stage', (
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
    final dictation = FakeLiveDictation()
      ..emitOnStart = [const DictationPartial('سلام')];
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: FakeWorkspaceApi(
          businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
        ),
        messengerApi: FakeMessengerApi(),
        voiceHost: FakeVoiceHost(),
        liveDictation: dictation,
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('voice-dictate')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    expect(dictation.starts, 1);
    expect(find.byKey(const Key('chat-input')), findsOneWidget);
    expect(find.byKey(const Key('voice-capture')), findsNothing);
    expect(find.text('سلام'), findsOneWidget);
    expect(find.text('شروع ضبط'), findsNothing);
    final field = tester.widget<TextField>(find.byKey(const Key('chat-input')));
    field.controller!.selection = const TextSelection.collapsed(offset: 0);
    await tester.pump();
    expect(dictation.cancels, 0);
    dictation.push(const DictationPartial('سلام خوبی'));
    await tester.pump();
    expect(find.text('سلام خوبی'), findsOneWidget);
    await tester.enterText(find.byKey(const Key('chat-input')), 'typed');
    await tester.pump();
    expect(dictation.cancels, 1);
  });

  testWidgets(
    'dictation shows connecting then speak now, and keeps typed text',
    (tester) async {
      tester.view.physicalSize = const Size(1280, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final locales = LocaleController();
      final session = AuthSession();
      await Future.wait([locales.load(), session.load()]);
      await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
      final dictation = FakeLiveDictation()
        ..startDelay = const Duration(milliseconds: 80);
      await tester.pumpWidget(
        IonApp(
          locales: locales,
          session: session,
          workspaceApi: FakeWorkspaceApi(
            businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
          ),
          messengerApi: FakeMessengerApi(),
          voiceHost: FakeVoiceHost(),
          liveDictation: dictation,
        ),
      );
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('chat-input')), 'سلام');
      await tester.pump();
      expect(find.byKey(const Key('voice-dictate')), findsOneWidget);
      expect(find.byKey(const Key('chat-send')), findsOneWidget);
      await tester.tap(find.byKey(const Key('voice-dictate')));
      await tester.pump();
      expect(find.text('در حال اتصال…'), findsOneWidget);
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('اکنون صحبت کنید'), findsOneWidget);
      dictation.push(const DictationPartial('خوبی'));
      await tester.pump();
      expect(find.text('سلام خوبی'), findsOneWidget);
      dictation.push(const DictationLevel(0.8));
      await tester.pump();
      expect(find.byKey(const Key('voice-dictate')), findsOneWidget);
    },
  );

  testWidgets('a failed dictation asks the user to try again', (tester) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final locales = LocaleController();
    final session = AuthSession();
    await Future.wait([locales.load(), session.load()]);
    await session.signIn(apiKey: 'session-key', displayName: 'کاویان مرادی');
    final dictation = FakeLiveDictation()
      ..startError = const DictationException('NETWORK', 'offline');
    await tester.pumpWidget(
      IonApp(
        locales: locales,
        session: session,
        workspaceApi: FakeWorkspaceApi(
          businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
        ),
        messengerApi: FakeMessengerApi(),
        voiceHost: FakeVoiceHost(),
        liveDictation: dictation,
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('voice-dictate')));
    await tester.pumpAndSettle();
    expect(find.text('ارتباط برقرار نشد، دوباره تلاش کنید'), findsOneWidget);
    expect(find.byKey(const Key('voice-dictate')), findsOneWidget);
  });

  test('dictation stays off the live overlay and forwards partials', () async {
    final dictation = FakeLiveDictation()
      ..emitOnStart = [const DictationPartial('hi')];
    final workspace = WorkspaceController(
      api: FakeWorkspaceApi(
        packageActive: true,
        businessesResult: const [IonBusiness(id: 3, name: 'فروشگاه نمونه')],
      ),
      apiKey: 'session-key',
      voiceHost: FakeVoiceHost(),
      liveDictation: dictation,
    );
    await workspace.load();
    final events = <DictationEvent>[];
    workspace.dictationEvents.listen(events.add);
    await workspace.startDictation();
    expect(workspace.dictating, isTrue);
    expect(workspace.voice, isNull);
    expect(events.whereType<DictationPartial>().single.text, 'hi');
    await workspace.stopDictation();
    expect(workspace.dictating, isFalse);
    expect(dictation.stops, 1);
    workspace.dispose();
  });
}
