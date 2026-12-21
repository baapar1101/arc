import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/widgets/ai/desktop/ai_chat_host.dart';

void _resetHost() {
  final host = AiChatHostController.instance;
  host.presentation = AiChatHostPresentation.hidden;
  host.mountedChat = false;
  host.busyKeepAlive = false;
  host.openGeneration = 0;
  host.sessionsEpoch = 0;
  host.openSessionId = null;
  host.mutatedSessionId = null;
  host.openPrompt = null;
  host.autoSendPrompt = true;
  host.shellAttached = false;
}

void main() {
  setUp(_resetHost);
  tearDown(_resetHost);

  test('ingestPrompt is ignored while chat is hidden', () {
    final host = AiChatHostController.instance;
    expect(host.ingestPrompt(prompt: 'سلام'), isFalse);
    expect(host.openPrompt, isNull);
    expect(host.openGeneration, 0);
  });

  test('ingestPrompt sends through the visible chat without changing layout', () {
    final host = AiChatHostController.instance;
    host.open(sessionId: 5);
    expect(host.presentation, AiChatHostPresentation.page);
    final generation = host.openGeneration;
    expect(
      host.ingestPrompt(sessionId: 5, prompt: 'موجودی کالا'),
      isTrue,
    );
    expect(host.openPrompt, 'موجودی کالا');
    expect(host.openGeneration, generation + 1);
    expect(host.presentation, AiChatHostPresentation.page);
    expect(host.openSessionId, 5);
  });

  test('notifySessionMutated refreshes the conversation list epoch', () {
    final host = AiChatHostController.instance;
    host.notifySessionMutated(sessionId: 18);
    expect(host.sessionsEpoch, 1);
    expect(host.mutatedSessionId, 18);
    expect(host.openSessionId, 18);
  });

  test('leavePageSurface hides the full-page chat without disposing it', () {
    final host = AiChatHostController.instance;
    host.open(sessionId: 9);
    expect(host.presentation, AiChatHostPresentation.page);
    expect(host.mountedChat, isTrue);

    host.leavePageSurface();

    expect(host.presentation, AiChatHostPresentation.hidden);
    expect(host.mountedChat, isTrue);
    expect(host.isSurfaceVisible, isFalse);
    expect(host.openSessionId, 9);
  });

  test('leavePageSurface does not hide overlay or docked chat', () {
    final host = AiChatHostController.instance;
    host.open(fullscreen: true);
    expect(host.presentation, AiChatHostPresentation.overlay);

    host.leavePageSurface();
    expect(host.presentation, AiChatHostPresentation.overlay);

    host.requestClose(busy: true);
    expect(host.presentation, AiChatHostPresentation.docked);
    host.leavePageSurface();
    expect(host.presentation, AiChatHostPresentation.docked);
  });
}
