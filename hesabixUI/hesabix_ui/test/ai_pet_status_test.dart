import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/widgets/ai/pet/ai_pet_models.dart';
import 'package:hesabix_ui/widgets/ai/pet/ai_pet_sprites.dart';
import 'package:hesabix_ui/widgets/ai/pet/ai_pet_status.dart';

void main() {
  test('run statuses map to Codex-like pet states', () {
    expect(
      aiPetStatusFromRun(status: 'awaiting_approval'),
      AiPetStatus.needsInput,
    );
    expect(
      aiPetStatusFromRun(status: 'running', live: true),
      AiPetStatus.running,
    );
    expect(
      aiPetStatusFromRun(status: 'running', fresh: true),
      AiPetStatus.running,
    );
    expect(
      aiPetStatusFromRun(status: 'running', live: false, fresh: false),
      AiPetStatus.blocked,
    );
    expect(aiPetStatusFromRun(status: 'error'), AiPetStatus.blocked);
    expect(aiPetStatusFromRun(status: 'completed'), AiPetStatus.ready);
  });

  test('aggregate priority prefers needs input', () {
    expect(
      pickAggregatePetStatus(const [
        AiPetStatus.running,
        AiPetStatus.ready,
        AiPetStatus.needsInput,
      ]),
      AiPetStatus.needsInput,
    );
    expect(
      pickAggregatePetStatus(const [AiPetStatus.running, AiPetStatus.blocked]),
      AiPetStatus.blocked,
    );
  });

  test('activity snapshot parses approval ops', () {
    final snap = AiPetActivitySnapshot.fromJson({
      'pet_status': 'needs_input',
      'headline': 'ثبت فاکتور',
      'items': [
        {
          'session_id': 9,
          'title': 'گفتگو',
          'run_id': 'abc',
          'status': 'awaiting_approval',
          'pet_status': 'needs_input',
          'live': false,
          'can_continue': false,
          'headline': 'ثبت فاکتور',
          'approval_ops': [
            {
              'function': 'create_invoice',
              'label': 'صدور فاکتور',
              'approval_id': 'aa',
              'arguments': {'code': 1},
            },
          ],
        },
      ],
      'alerts': [
        {
          'id': 'low',
          'level': 'warning',
          'title': 'موجودی کم',
          'action_prompt': 'موجودی را بررسی کن',
        },
      ],
    });
    expect(snap.petStatus, AiPetStatus.needsInput);
    expect(snap.petEnabled, isTrue);
    expect(snap.hasSubscription, isTrue);
    expect(snap.focused?.sessionId, 9);
    expect(snap.focused?.approvalOps.single.displayLabel, 'صدور فاکتور');
    expect(snap.alerts.single.actionPrompt, 'موجودی را بررسی کن');
  });

  test('activity snapshot respects admin pet_enabled flag', () {
    final snap = AiPetActivitySnapshot.fromJson({
      'pet_status': 'idle',
      'pet_enabled': false,
    });
    expect(snap.petEnabled, isFalse);
  });

  test('missing AI plan is a teaser pose', () {
    final snap = AiPetActivitySnapshot.fromJson({
      'pet_status': 'idle',
      'has_subscription': false,
    });
    expect(snap.hasSubscription, isFalse);
    expect(AiPetSprites.framesFor(AiPetStatus.teaser), contains('assets/images/pet/wave.png'));
  });

  test('every pet status has sprite frames', () {
    for (final status in AiPetStatus.values) {
      expect(AiPetSprites.framesFor(status), isNotEmpty);
      expect(AiPetSprites.stillFor(status), startsWith('assets/images/pet/'));
    }
  });
}
