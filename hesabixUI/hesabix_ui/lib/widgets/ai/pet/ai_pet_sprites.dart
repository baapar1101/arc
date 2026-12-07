import 'ai_pet_status.dart';

/// فریم‌های گربه برای هر وضعیت همراه.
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

  static List<String> framesFor(AiPetStatus status) {
    switch (status) {
      case AiPetStatus.idle:
        return const [wave, reading, sleep];
      case AiPetStatus.running:
        return const [laptop, calculator, desktop];
      case AiPetStatus.needsInput:
        return const [waiting, question];
      case AiPetStatus.ready:
        return const [celebrate, wave];
      case AiPetStatus.blocked:
        return const [blocked];
      case AiPetStatus.teaser:
        return const [wave, waiting, question, celebrate];
    }
  }

  static String stillFor(AiPetStatus status) => framesFor(status).first;

  static Duration frameDuration(AiPetStatus status) {
    switch (status) {
      case AiPetStatus.running:
        return const Duration(milliseconds: 280);
      case AiPetStatus.ready:
        return const Duration(milliseconds: 340);
      case AiPetStatus.needsInput:
        return const Duration(milliseconds: 420);
      case AiPetStatus.blocked:
        return const Duration(milliseconds: 480);
      case AiPetStatus.idle:
        return const Duration(milliseconds: 1100);
      case AiPetStatus.teaser:
        return const Duration(milliseconds: 900);
    }
  }
}
