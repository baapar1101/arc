import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:ion/auth/arc_config.dart';
import 'package:ion/workspace/workspace_api.dart';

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

  factory MessengerLinkPromptStatus.fromJson(Map<String, dynamic> data) {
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

class MessengerLinkSession {
  const MessengerLinkSession({
    required this.linkToken,
    this.deepLink,
    this.expiresAt,
  });

  final String linkToken;
  final String? deepLink;
  final DateTime? expiresAt;
}

abstract class MessengerApi {
  Future<MessengerLinkPromptStatus> linkPrompt({
    required String apiKey,
    required String languageCode,
  });

  Future<MessengerLinkPromptStatus> setPromptDismissed({
    required String apiKey,
    required String languageCode,
    required bool dismissed,
  });

  Future<MessengerLinkSession> createLink({
    required String apiKey,
    required String languageCode,
    required String channel,
  });

  Future<bool> isLinked({
    required String apiKey,
    required String languageCode,
    required String channel,
  });

  Future<void> unlink({
    required String apiKey,
    required String languageCode,
    required String channel,
  });
}

class ArcMessengerApi implements MessengerApi {
  ArcMessengerApi({http.Client? client, this.baseUrl = arcApiBaseUrl})
    : _client = client ?? http.Client();

  final http.Client _client;
  final String baseUrl;

  @override
  Future<MessengerLinkPromptStatus> linkPrompt({
    required String apiKey,
    required String languageCode,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/integrations/messengers/link-prompt',
      apiKey: apiKey,
      languageCode: languageCode,
    );
    return MessengerLinkPromptStatus.fromJson(data);
  }

  @override
  Future<MessengerLinkPromptStatus> setPromptDismissed({
    required String apiKey,
    required String languageCode,
    required bool dismissed,
  }) async {
    final data = await _send(
      method: 'PUT',
      path: '/api/v1/integrations/messengers/link-prompt',
      apiKey: apiKey,
      languageCode: languageCode,
      body: {'dismissed': dismissed},
    );
    return MessengerLinkPromptStatus.fromJson(data);
  }

  @override
  Future<MessengerLinkSession> createLink({
    required String apiKey,
    required String languageCode,
    required String channel,
  }) async {
    final data = await _send(
      method: 'POST',
      path: '/api/v1/integrations/$channel/link',
      apiKey: apiKey,
      languageCode: languageCode,
    );
    return MessengerLinkSession(
      linkToken: data['link_token']?.toString() ?? '',
      deepLink: data['deep_link']?.toString(),
      expiresAt: _parseExpires(data['expires_at']?.toString()),
    );
  }

  @override
  Future<bool> isLinked({
    required String apiKey,
    required String languageCode,
    required String channel,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/integrations/$channel/status',
      apiKey: apiKey,
      languageCode: languageCode,
    );
    return data['linked'] == true;
  }

  @override
  Future<void> unlink({
    required String apiKey,
    required String languageCode,
    required String channel,
  }) async {
    await _send(
      method: 'DELETE',
      path: '/api/v1/integrations/$channel/unlink',
      apiKey: apiKey,
      languageCode: languageCode,
    );
  }

  DateTime? _parseExpires(String? raw) {
    if (raw == null || raw.trim().isEmpty) return null;
    var text = raw.trim();
    final hasZone =
        text.endsWith('Z') || RegExp(r'[+-]\d{2}:?\d{2}$').hasMatch(text);
    if (!hasZone) text = '${text}Z';
    try {
      return DateTime.parse(text).toUtc();
    } catch (_) {
      return DateTime.now().toUtc().add(const Duration(minutes: 10));
    }
  }

  Future<Map<String, dynamic>> _send({
    required String method,
    required String path,
    required String apiKey,
    required String languageCode,
    Map<String, Object?>? body,
  }) async {
    final request = http.Request(method, Uri.parse('$baseUrl$path'));
    request.headers.addAll({
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      'Accept-Language': languageCode,
      'Authorization': 'ApiKey $apiKey',
      'User-Agent': 'Ion/0.1.0',
    });
    if (body != null) request.body = jsonEncode(body);
    final http.StreamedResponse streamed;
    try {
      streamed = await _client.send(request).timeout(const Duration(seconds: 25));
    } catch (_) {
      throw WorkspaceException('NETWORK', '');
    }
    final response = await http.Response.fromStream(streamed);
    Object? decoded;
    try {
      decoded = response.body.isEmpty ? const {} : jsonDecode(response.body);
    } catch (_) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    if (decoded is! Map) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    final payload = Map<String, dynamic>.from(decoded);
    if (response.statusCode >= 400 || payload['success'] == false) {
      throw WorkspaceException(
        response.statusCode == 401 ? 'UNAUTHORIZED' : 'HTTP_ERROR',
        payload['message']?.toString() ?? '',
      );
    }
    final data = payload['data'];
    if (data is Map<String, dynamic>) return data;
    if (data is Map) return Map<String, dynamic>.from(data);
    return <String, dynamic>{};
  }
}
