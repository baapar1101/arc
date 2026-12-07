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
  static const calculator = '$prefix/calculator.png';
  static const question = '$prefix/question.png';
  static const desktop = '$prefix/desktop.png';
  static const waiting = '$prefix/waiting.png';
  static const blocked = '$prefix/blocked.png';

  static const idleGif = '$prefix/idle.gif';
  static const runningGif = '$prefix/running.gif';
  static const readyGif = '$prefix/ready.gif';
  static const needsInputGif = '$prefix/needs_input.gif';
  static const blockedGif = '$prefix/blocked.gif';

  static List<AiPetClip> clipsFor(AiPetStatus status) {
    switch (status) {
      case AiPetStatus.idle:
        return const [
          AiPetClip(wave, Duration(seconds: 5)),
          AiPetClip(wave2, Duration(milliseconds: 280), motion: AiPetMotion.still),
          AiPetClip(wave, Duration(seconds: 4)),
          AiPetClip(reading, Duration(seconds: 8)),
          AiPetClip(sleep, Duration(seconds: 10)),
        ];
      case AiPetStatus.running:
        return const [
          AiPetClip(laptop, Duration(milliseconds: 780), motion: AiPetMotion.bob),
          AiPetClip(typing2, Duration(milliseconds: 780), motion: AiPetMotion.bob),
        ];
      case AiPetStatus.needsInput:
        return const [
          AiPetClip(waiting, Duration(seconds: 4), motion: AiPetMotion.nod),
          AiPetClip(question, Duration(milliseconds: 1600), motion: AiPetMotion.bob),
        ];
      case AiPetStatus.ready:
        return const [
          AiPetClip(celebrate, Duration(milliseconds: 1400), motion: AiPetMotion.bounce),
          AiPetClip(wave, Duration(seconds: 5)),
          AiPetClip(wave2, Duration(milliseconds: 280), motion: AiPetMotion.still),
          AiPetClip(wave, Duration(seconds: 4)),
        ];
      case AiPetStatus.blocked:
        return const [
          AiPetClip(blocked, Duration(milliseconds: 900), motion: AiPetMotion.shake),
          AiPetClip(blocked, Duration(seconds: 4), motion: AiPetMotion.still),
        ];
      case AiPetStatus.teaser:
        return const [
          AiPetClip(wave, Duration(seconds: 4)),
          AiPetClip(wave2, Duration(milliseconds: 280), motion: AiPetMotion.still),
          AiPetClip(wave, Duration(seconds: 3)),
          AiPetClip(question, Duration(milliseconds: 1400), motion: AiPetMotion.bob),
        ];
    }
  }

  static List<String> framesFor(AiPetStatus status) =>
      clipsFor(status).map((clip) => clip.asset).toList();

  static String stillFor(AiPetStatus status) => clipsFor(status).first.asset;

  static Duration frameDuration(AiPetStatus status) =>
      clipsFor(status).first.hold;
}
