import 'ai_pet_status.dart';

enum AiPetMotion { still, breathe, bob, nod, bounce, shake }

class AiPetClip {
  final String asset;
  final Duration hold;
  final AiPetMotion motion;

  const AiPetClip(
    this.asset,
    this.hold, {
    this.motion = AiPetMotion.breathe,
  });
}

/// فریم‌های گربه برای هر وضعیت همراه — کلیپ با نگه‌داشت، نه اسلایدشو.
abstract final class AiPetSprites {
  static const prefix = 'assets/images/pet';

  static const wave = '$prefix/wave.png';
  static const wave2 = '$prefix/wave2.png';
  static const laptop = '$prefix/laptop.png';
  static const typing2 = '$prefix/typing2.png';
  static const reading = '$prefix/reading.png';
  static const celebrate = '$prefix/celebrate.png';
  static const sleep = '$prefix/sleep.png';
  static const question = '$prefix/question.png';
  static const blocked = '$prefix/blocked.png';

  static const idleSleepAfter = Duration(minutes: 2);

  static List<AiPetClip> clipsFor(
    AiPetStatus status, {
    bool sleepy = false,
  }) {
    switch (status) {
      case AiPetStatus.idle:
        if (sleepy) {
          return const [
            AiPetClip(sleep, Duration(seconds: 12), motion: AiPetMotion.breathe),
          ];
        }
        return const [
          AiPetClip(wave, Duration(seconds: 6)),
          AiPetClip(wave2, Duration(milliseconds: 420), motion: AiPetMotion.still),
          AiPetClip(wave, Duration(seconds: 5)),
          AiPetClip(reading, Duration(seconds: 9)),
        ];
      case AiPetStatus.running:
        return const [
          AiPetClip(laptop, Duration(milliseconds: 720), motion: AiPetMotion.bob),
          AiPetClip(typing2, Duration(milliseconds: 720), motion: AiPetMotion.bob),
        ];
      case AiPetStatus.needsInput:
        return const [
          AiPetClip(question, Duration(seconds: 3), motion: AiPetMotion.nod),
          AiPetClip(question, Duration(milliseconds: 1400), motion: AiPetMotion.bob),
        ];
      case AiPetStatus.ready:
        return const [
          AiPetClip(celebrate, Duration(milliseconds: 1600), motion: AiPetMotion.bounce),
          AiPetClip(wave, Duration(seconds: 5)),
          AiPetClip(wave2, Duration(milliseconds: 420), motion: AiPetMotion.still),
        ];
      case AiPetStatus.blocked:
        return const [
          AiPetClip(blocked, Duration(milliseconds: 700), motion: AiPetMotion.shake),
          AiPetClip(blocked, Duration(seconds: 5), motion: AiPetMotion.still),
        ];
      case AiPetStatus.teaser:
        return const [
          AiPetClip(wave, Duration(seconds: 5)),
          AiPetClip(wave2, Duration(milliseconds: 420), motion: AiPetMotion.still),
          AiPetClip(wave, Duration(seconds: 4)),
          AiPetClip(question, Duration(milliseconds: 1600), motion: AiPetMotion.bob),
        ];
    }
  }

  static List<String> framesFor(AiPetStatus status, {bool sleepy = false}) =>
      clipsFor(status, sleepy: sleepy).map((clip) => clip.asset).toList();

  static String stillFor(AiPetStatus status, {bool sleepy = false}) =>
      clipsFor(status, sleepy: sleepy).first.asset;

  static Duration frameDuration(AiPetStatus status, {bool sleepy = false}) =>
      clipsFor(status, sleepy: sleepy).first.hold;
}
