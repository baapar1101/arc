import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/models/ai_models.dart';
import 'package:hesabix_ui/services/voice/voice_phase.dart';
import 'package:hesabix_ui/widgets/ai/ai_chat_voice_session.dart';

void main() {
  group('interpretVoiceServerEvent', () {
    test('ready completes handshake and maps to listening', () {
      final effect = interpretVoiceServerEvent(
        const {'type': 'ready'},
        gotReady: false,
      );
      expect(effect.completeReady, isTrue);
      expect(effect.phase, VoicePhase.listening);
      expect(effect.showDummyTtsWarning, isFalse);
    });

    test('started with dummy tts warns', () {
      final effect = interpretVoiceServerEvent(
        const {
          'type': 'started',
          'tts': {'dummy_warning': true},
        },
        gotReady: false,
      );
      expect(effect.completeReady, isTrue);
      expect(effect.showDummyTtsWarning, isTrue);
      expect(effect.phase, VoicePhase.listening);
    });

    test('growing voice snapshots replace the same user bubble', () {
      final first = AIChatMessage(
        sessionId: 1,
        role: MessageRole.user,
        content: 'نه لازم',
      );
      expect(
        shouldReplaceOpenVoiceUserMessage(
          last: first,
          turnOpen: true,
          openItemId: 'item_1',
          incomingItemId: 'item_1',
        ),
        isTrue,
      );
      expect(
        shouldReplaceOpenVoiceUserMessage(
          last: first,
          turnOpen: true,
          openItemId: 'item_1',
          incomingItemId: 'item_2',
        ),
        isFalse,
      );
      expect(
        shouldReplaceOpenVoiceUserMessage(
          last: first,
          turnOpen: false,
          openItemId: 'item_1',
          incomingItemId: 'item_1',
        ),
        isFalse,
      );
    });

    test('transcript_final ignores empty and keeps text', () {
      expect(
        interpretVoiceServerEvent(
          const {'type': 'transcript_final', 'text': '  '},
          gotReady: true,
        ).userTranscript,
        isNull,
      );
      expect(
        interpretVoiceServerEvent(
          const {'type': 'transcript_final', 'text': '  فروش  '},
          gotReady: true,
        ).userTranscript,
        'فروش',
      );
    });

    test('assistant_text_delta accumulates only non-empty', () {
      expect(
        interpretVoiceServerEvent(
          const {'type': 'assistant_text_delta', 'text': ''},
          gotReady: true,
        ).assistantDelta,
        isNull,
      );
      final effect = interpretVoiceServerEvent(
        const {'type': 'assistant_text_delta', 'text': 'سلام'},
        gotReady: true,
      );
      expect(effect.assistantDelta, 'سلام');
      expect(effect.phase, VoicePhase.speaking);
    });

    test('background_run keeps the server run id and title', () {
      final effect = interpretVoiceServerEvent(
        const {
          'type': 'background_run',
          'run_id': 'run12345678',
          'title': 'حسابرسی صندوق',
        },
        gotReady: true,
      );
      expect(effect.backgroundRunId, 'run12345678');
      expect(effect.backgroundRunTitle, 'حسابرسی صندوق');
    });

    test('assistant_done commits tokens and interaction id', () {
      final effect = interpretVoiceServerEvent(
        {
          'type': 'assistant_done',
          'text': 'پاسخ',
          'interaction_id': 9,
          'usage': {'input_tokens': 3, 'output_tokens': 5},
        },
        gotReady: true,
      );
      expect(effect.clearStream, isTrue);
      expect(effect.assistantCommit?.text, 'پاسخ');
      expect(effect.assistantCommit?.tokensUsed, 8);
      expect(effect.assistantCommit?.interactionId, 9);
      expect(effect.phase, VoicePhase.listening);
    });

    test('assistant_done keeps citation sources for the committed message', () {
      final effect = interpretVoiceServerEvent(
        {
          'type': 'assistant_done',
          'text': 'جمع ۵۰ ریال',
          'function_results': {
            '_citations': [
              {'id': 1, 'name': 'بستانکار', 'entity': 'person'},
            ],
          },
        },
        gotReady: true,
      );
      final cites = effect.assistantCommit?.functionResults?['_citations'];
      expect(cites, isA<List>());
      expect((cites as List).first['name'], 'بستانکار');
    });

    test('timeout error stops session and fails handshake', () {
      final effect = interpretVoiceServerEvent(
        const {
          'type': 'error',
          'error': 'SESSION_TIMEOUT',
          'message': 'timed out',
        },
        gotReady: false,
      );
      expect(effect.phase, VoicePhase.error);
      expect(effect.errorFollowUp, AIChatVoiceErrorFollowUp.stopSession);
      expect(effect.errorKind, AIChatVoiceErrorMessageKind.timeout);
      expect(effect.completeReadyError, 'timed out');
    });

    test('empty transcript listens again', () {
      final effect = interpretVoiceServerEvent(
        const {'type': 'error', 'error': 'EMPTY_TRANSCRIPT'},
        gotReady: true,
      );
      expect(effect.errorFollowUp, AIChatVoiceErrorFollowUp.listen);
      expect(effect.errorKind, AIChatVoiceErrorMessageKind.emptyTranscript);
      expect(effect.completeReadyError, isNull);
    });

    test('unknown error does not stop session', () {
      final effect = interpretVoiceServerEvent(
        const {
          'type': 'error',
          'error': 'WEIRD',
          'message': 'boom',
        },
        gotReady: true,
      );
      expect(effect.errorFollowUp, AIChatVoiceErrorFollowUp.none);
      expect(effect.errorKind, AIChatVoiceErrorMessageKind.generic);
      expect(effect.errorServerMessage, 'boom');
    });

    test('approval_required keeps detail for write banner', () {
      final effect = interpretVoiceServerEvent(
        const {
          'type': 'approval_required',
          'detail': {
            'function': 'create_invoice',
            'label': 'صدور فاکتور',
          },
        },
        gotReady: true,
      );
      expect(effect.approvalDetail?['function'], 'create_invoice');
      expect(effect.phase, VoicePhase.processing);
    });

    test('trace_step forwards step map', () {
      final effect = interpretVoiceServerEvent(
        const {
          'type': 'trace_step',
          'step': {
            'step_id': 't1',
            'kind': 'tool',
            'state': 'active',
            'title_key': 'tool',
          },
        },
        gotReady: true,
      );
      expect(effect.traceStep?['step_id'], 't1');
      expect(effect.traceStep?['kind'], 'tool');
    });
  });

  group('AIChatVoiceSessionController', () {
    test('connecting then attach then stop', () {
      final c = AIChatVoiceSessionController();
      c.beginConnecting();
      expect(c.starting, isTrue);
      expect(c.phase, VoicePhase.connecting);
      expect(c.isActive, isFalse);
      expect(c.isBusy, isTrue);

      c.failStart();
      expect(c.starting, isFalse);
      expect(c.phase, VoicePhase.idle);
    });

    test('shouldPromptFeedback is once per interaction', () {
      final c = AIChatVoiceSessionController();
      expect(c.shouldPromptFeedback(4), isTrue);
      expect(c.shouldPromptFeedback(4), isFalse);
      expect(c.shouldPromptFeedback(5), isTrue);
    });
  });
}
