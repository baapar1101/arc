import '../core/api_client.dart';

class MessengerLinkPromptStatus {
  const MessengerLinkPromptStatus({
    this.promptEnabled = true,
    this.telegramConfigured = false,
    this.baleConfigured = false,
    this.telegramLinked = false,
    this.baleLinked = false,
    this.dismissed = false,
    this.shouldPrompt = false,
  });

  final bool promptEnabled;
  final bool telegramConfigured;
  final bool baleConfigured;
  final bool telegramLinked;
  final bool baleLinked;
  final bool dismissed;
  final bool shouldPrompt;

  factory MessengerLinkPromptStatus.fromJson(Map<String, dynamic>? data) {
    if (data == null) return const MessengerLinkPromptStatus();
    return MessengerLinkPromptStatus(
      promptEnabled: data['prompt_enabled'] != false,
      telegramConfigured: data['telegram_configured'] == true,
      baleConfigured: data['bale_configured'] == true,
      telegramLinked: data['telegram_linked'] == true,
      baleLinked: data['bale_linked'] == true,
      dismissed: data['dismissed'] == true,
      shouldPrompt: data['should_prompt'] == true,
    );
  }
}

class MessengerLinkPromptService {
  MessengerLinkPromptService(this._api);

  final ApiClient _api;

  Future<MessengerLinkPromptStatus> getStatus() async {
    final res = await _api.get<Map<String, dynamic>>(
      '/api/v1/integrations/messengers/link-prompt',
    );
    final data = res.data?['data'];
    if (data is Map<String, dynamic>) {
      return MessengerLinkPromptStatus.fromJson(data);
    }
    if (data is Map) {
      return MessengerLinkPromptStatus.fromJson(Map<String, dynamic>.from(data));
    }
    return const MessengerLinkPromptStatus();
  }

  Future<MessengerLinkPromptStatus> setDismissed(bool dismissed) async {
    final res = await _api.put<Map<String, dynamic>>(
      '/api/v1/integrations/messengers/link-prompt',
      data: {'dismissed': dismissed},
    );
    final data = res.data?['data'];
    if (data is Map<String, dynamic>) {
      return MessengerLinkPromptStatus.fromJson(data);
    }
    if (data is Map) {
      return MessengerLinkPromptStatus.fromJson(Map<String, dynamic>.from(data));
    }
    return MessengerLinkPromptStatus(dismissed: dismissed);
  }
}
