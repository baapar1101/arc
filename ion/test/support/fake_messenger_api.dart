import 'package:ion/messenger/messenger_api.dart';

class FakeMessengerApi implements MessengerApi {
  FakeMessengerApi({
    this.prompt = const MessengerLinkPromptStatus(),
  });

  MessengerLinkPromptStatus prompt;
  bool telegramLinked = false;
  bool baleLinked = false;
  final dismissedWrites = <bool>[];
  final unlinked = <String>[];

  @override
  Future<MessengerLinkPromptStatus> linkPrompt({
    required String apiKey,
    required String languageCode,
  }) async {
    return prompt;
  }

  @override
  Future<MessengerLinkPromptStatus> setPromptDismissed({
    required String apiKey,
    required String languageCode,
    required bool dismissed,
  }) async {
    dismissedWrites.add(dismissed);
    prompt = MessengerLinkPromptStatus(
      promptEnabled: prompt.promptEnabled,
      telegramConfigured: prompt.telegramConfigured,
      baleConfigured: prompt.baleConfigured,
      telegramLinked: prompt.telegramLinked,
      baleLinked: prompt.baleLinked,
      dismissed: dismissed,
      shouldPrompt: prompt.shouldPrompt && !dismissed,
    );
    return prompt;
  }

  @override
  Future<MessengerLinkSession> createLink({
    required String apiKey,
    required String languageCode,
    required String channel,
  }) async {
    return MessengerLinkSession(
      linkToken: 'token-$channel',
      deepLink: channel == 'bale'
          ? 'https://ble.ir/ionbot?start=token-bale'
          : 'https://t.me/ionbot?start=token-telegram',
      expiresAt: DateTime.now().toUtc().add(const Duration(minutes: 10)),
    );
  }

  @override
  Future<bool> isLinked({
    required String apiKey,
    required String languageCode,
    required String channel,
  }) async {
    return channel == 'bale' ? baleLinked : telegramLinked;
  }

  @override
  Future<void> unlink({
    required String apiKey,
    required String languageCode,
    required String channel,
  }) async {
    unlinked.add(channel);
    if (channel == 'bale') {
      baleLinked = false;
    } else {
      telegramLinked = false;
    }
    prompt = MessengerLinkPromptStatus(
      promptEnabled: prompt.promptEnabled,
      telegramConfigured: prompt.telegramConfigured,
      baleConfigured: prompt.baleConfigured,
      telegramLinked: telegramLinked,
      baleLinked: baleLinked,
      dismissed: prompt.dismissed,
      shouldPrompt: prompt.promptEnabled &&
          !prompt.dismissed &&
          !telegramLinked &&
          !baleLinked &&
          (prompt.telegramConfigured || prompt.baleConfigured),
    );
  }
}
