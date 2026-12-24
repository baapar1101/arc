import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/widgets/ai/pet/ai_pet_layout.dart';
import 'package:hesabix_ui/widgets/ai/pet/ai_pet_models.dart';
import 'package:hesabix_ui/widgets/ai/pet/ai_pet_sprites.dart';
import 'package:hesabix_ui/widgets/ai/pet/ai_pet_status.dart';
import 'package:hesabix_ui/widgets/ai/pet/ai_pet_store.dart';

void main() {
  test('pet stays hidden until the user opts in', () {
    expect(const AiPetPrefs().visible, isFalse);
  });

  test('pet poll backs off when the API is failing', () {
    expect(
      aiPetPollInterval(busy: false, failStreak: 0),
      const Duration(seconds: 6),
    );
    expect(
      aiPetPollInterval(busy: true, failStreak: 0),
      const Duration(seconds: 3),
    );
    expect(
      aiPetPollInterval(busy: true, failStreak: 1),
      const Duration(seconds: 6),
    );
    expect(
      aiPetPollInterval(busy: false, failStreak: 2),
      const Duration(seconds: 12),
    );
    expect(
      aiPetPollInterval(busy: false, failStreak: 4),
      const Duration(seconds: 48),
    );
    expect(
      aiPetPollInterval(busy: false, failStreak: 9),
      const Duration(seconds: 48),
    );
  });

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

  test('direct pet question starts a new session unless chat is followed', () {
    expect(aiPetComposeSessionId(null), isNull);
    expect(aiPetComposeSessionId(0), isNull);
    expect(aiPetComposeSessionId(42), 42);
  });

  test('follow prefers visible host session over the URL', () {
    expect(
      aiPetFollowSessionId(
        pathSessionId: null,
        chatVisible: true,
        hostSessionId: 9,
      ),
      9,
    );
    expect(
      aiPetFollowSessionId(
        pathSessionId: 4,
        chatVisible: false,
        hostSessionId: 9,
      ),
      4,
    );
    expect(
      aiPetFollowSessionId(
        pathSessionId: 0,
        chatVisible: true,
        hostSessionId: null,
      ),
      0,
    );
    expect(
      aiPetFollowSessionId(
        pathSessionId: null,
        chatVisible: false,
        hostSessionId: 9,
      ),
      isNull,
    );
  });

  test('open chat path pins pet to that session not the inbox', () {
    expect(aiPetSessionIdFromPath('/business/1/tab0/ai/chat'), 0);
    expect(aiPetSessionIdFromPath('/business/1/tab0/ai/chat/42'), 42);
    expect(aiPetSessionIdFromPath('/business/1/tab0/invoices'), isNull);

    final snap = AiPetActivitySnapshot.fromJson({
      'pet_status': 'needs_input',
      'items': [
        {
          'session_id': 9,
          'title': 'قدیمی',
          'status': 'awaiting_approval',
          'pet_status': 'needs_input',
          'headline': 'ثبت فاکتور',
        },
        {
          'session_id': 42,
          'title': 'جدید',
          'status': 'completed',
          'pet_status': 'ready',
          'headline': 'تمام',
        },
      ],
    });
    expect(snap.focused?.sessionId, 9);
    expect(snap.statusForFollow(42), AiPetStatus.ready);
    expect(snap.statusForFollow(0), AiPetStatus.idle);
    expect(snap.itemForSession(42)?.sessionId, 42);
    expect(snap.hasAttentionBesides(42), isTrue);
    expect(snap.hasAttentionBesides(9), isFalse);
  });

  test('default pet offset sits opposite the leading rail', () {
    const view = Size(1200, 800);
    final ltr = aiPetDefaultOffset(
      viewport: view,
      petSize: 96,
      textDirection: TextDirection.ltr,
    );
    final rtl = aiPetDefaultOffset(
      viewport: view,
      petSize: 96,
      textDirection: TextDirection.rtl,
    );
    expect(ltr.dx, greaterThan(900));
    expect(rtl.dx, 24);
  });

  test('displayed size and clamp use the on-screen pet size', () {
    expect(aiPetDisplayedSize(mini: true, size: 160), 72);
    expect(aiPetDisplayedSize(mini: false, size: 96), 96);
    final clamped = aiPetClampOffset(
      offset: const Offset(5000, 5000),
      viewport: const Size(400, 300),
      petSize: 72,
    );
    expect(clamped.dx, lessThanOrEqualTo(400 - 72));
    expect(clamped.dy, lessThanOrEqualTo(300 - 72));
  });

  test('every pet status has sprite frames', () {
    for (final status in AiPetStatus.values) {
      expect(AiPetSprites.framesFor(status), isNotEmpty);
      expect(AiPetSprites.stillFor(status), startsWith('assets/images/pet/'));
    }
  });

  test('idle clips hold a pose instead of flashing unrelated photos', () {
    final clips = AiPetSprites.clipsFor(AiPetStatus.idle);
    expect(clips.length, greaterThan(1));
    expect(clips.first.hold.inMilliseconds, greaterThanOrEqualTo(4000));
    expect(clips.every((c) => c.hold.inMilliseconds >= 250), isTrue);
    expect(clips.map((c) => c.asset).toSet(), isNot(contains(AiPetSprites.sleep)));
    final sleepy = AiPetSprites.clipsFor(AiPetStatus.idle, sleepy: true);
    expect(sleepy.map((c) => c.asset).toSet(), equals({AiPetSprites.sleep}));
    final running = AiPetSprites.clipsFor(AiPetStatus.running);
    expect(running.map((c) => c.asset).toSet(), isNot(contains(AiPetSprites.sleep)));
    expect(
      running.map((c) => c.asset).toSet(),
      equals({AiPetSprites.laptop, AiPetSprites.typing2}),
    );
  });
}
