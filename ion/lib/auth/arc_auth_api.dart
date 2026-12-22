import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:ion/auth/arc_config.dart';

class AuthApiException implements Exception {
  AuthApiException(this.code, this.message);

  final String code;
  final String message;
}

class CaptchaChallenge {
  CaptchaChallenge({required this.id, required this.image});

  final String id;
  final Uint8List image;
}

class SignedInAccount {
  SignedInAccount({required this.apiKey, required this.displayName});

  final String apiKey;
  final String displayName;
}

class ArcAuthApi {
  ArcAuthApi({
    http.Client? client,
    this.baseUrl = arcApiBaseUrl,
  }) : _client = client ?? http.Client();

  final http.Client _client;
  final String baseUrl;

  Future<CaptchaChallenge> captcha({required String languageCode}) async {
    final data = await _post('/api/v1/auth/captcha', languageCode: languageCode);
    final id = data['captcha_id']?.toString() ?? '';
    final image = data['image_base64']?.toString() ?? '';
    if (id.isEmpty || image.isEmpty) {
      throw AuthApiException('HTTP_ERROR', '');
    }
    return CaptchaChallenge(id: id, image: base64Decode(image));
  }

  Future<bool> registrationEnabled({required String languageCode}) async {
    final data = await _get('/api/v1/auth/public-config', languageCode: languageCode);
    return data['enable_registration'] != false;
  }

  Future<({bool sms, bool email})> otpChannels({
    required String languageCode,
  }) async {
    final data = await _get(
      '/api/v1/auth/login/otp-channel-status',
      languageCode: languageCode,
    );
    return (sms: data['sms'] == true, email: data['email'] == true);
  }

  Future<SignedInAccount> login({
    required String languageCode,
    required String identifier,
    required String password,
    required String captchaId,
    required String captchaCode,
    required String deviceId,
  }) async {
    final data = await _post(
      '/api/v1/auth/login',
      languageCode: languageCode,
      body: {
        'identifier': identifier,
        'password': password,
        'captcha_id': captchaId,
        'captcha_code': captchaCode,
        'device_id': deviceId,
      },
    );
    return _account(data);
  }

  Future<String> sendLoginOtp({
    required String languageCode,
    required String identifier,
    required String channel,
    required String captchaId,
    required String captchaCode,
  }) async {
    final data = await _post(
      '/api/v1/auth/login/send-otp',
      languageCode: languageCode,
      body: {
        'identifier': identifier,
        'channel': channel,
        'captcha_id': captchaId,
        'captcha_code': captchaCode,
      },
    );
    final sessionId = data['session_id']?.toString() ?? '';
    if (sessionId.isEmpty) {
      throw AuthApiException('HTTP_ERROR', '');
    }
    return sessionId;
  }

  Future<SignedInAccount> verifyLoginOtp({
    required String languageCode,
    required String sessionId,
    required String otpCode,
    required String deviceId,
  }) async {
    final data = await _post(
      '/api/v1/auth/login/verify-otp',
      languageCode: languageCode,
      query: {
        'session_id': sessionId,
        'otp_code': otpCode,
        'device_id': deviceId,
      },
    );
    return _account(data);
  }

  Future<SignedInAccount> register({
    required String languageCode,
    required String firstName,
    required String lastName,
    required String identifier,
    required String password,
    required String captchaId,
    required String captchaCode,
    required String deviceId,
  }) async {
    final body = <String, Object?>{
      'password': password,
      'captcha_id': captchaId,
      'captcha_code': captchaCode,
      'device_id': deviceId,
    };
    if (firstName.isNotEmpty) body['first_name'] = firstName;
    if (lastName.isNotEmpty) body['last_name'] = lastName;
    if (identifier.contains('@')) {
      body['email'] = identifier;
    } else {
      body['mobile'] = identifier;
    }
    final data = await _post(
      '/api/v1/auth/register',
      languageCode: languageCode,
      body: body,
    );
    return _account(data);
  }

  Future<void> requestPasswordReset({
    required String languageCode,
    required String identifier,
    required String captchaId,
    required String captchaCode,
  }) async {
    await _post(
      '/api/v1/auth/forgot-password',
      languageCode: languageCode,
      body: {
        'identifier': identifier,
        'captcha_id': captchaId,
        'captcha_code': captchaCode,
      },
    );
  }

  Future<void> sendPasswordResetOtp({
    required String languageCode,
    required String identifier,
    required String captchaId,
    required String captchaCode,
  }) async {
    await _post(
      '/api/v1/auth/password-reset/send-otp',
      languageCode: languageCode,
      body: {
        'identifier': identifier,
        'captcha_id': captchaId,
        'captcha_code': captchaCode,
      },
    );
  }

  Future<String> verifyPasswordResetOtp({
    required String languageCode,
    required String identifier,
    required String otpCode,
  }) async {
    final data = await _post(
      '/api/v1/auth/password-reset/verify-otp',
      languageCode: languageCode,
      query: {
        'identifier': identifier,
        'otp_code': otpCode,
      },
    );
    final token = data['reset_token']?.toString() ?? '';
    if (token.isEmpty) {
      throw AuthApiException('HTTP_ERROR', '');
    }
    return token;
  }

  Future<void> resetPassword({
    required String languageCode,
    required String token,
    required String newPassword,
    required String captchaId,
    required String captchaCode,
  }) async {
    await _post(
      '/api/v1/auth/reset-password',
      languageCode: languageCode,
      body: {
        'token': token,
        'new_password': newPassword,
        'captcha_id': captchaId,
        'captcha_code': captchaCode,
      },
    );
  }

  SignedInAccount _account(Map<String, dynamic> data) {
    final apiKey = data['api_key']?.toString() ?? '';
    if (apiKey.isEmpty) {
      throw AuthApiException('HTTP_ERROR', '');
    }
    final user = data['user'];
    return SignedInAccount(
      apiKey: apiKey,
      displayName: displayNameFromUser(user is Map ? user : const {}),
    );
  }

  Future<Uint8List?> fetchAvatar({
    required String apiKey,
    required String languageCode,
  }) async {
    try {
      final response = await _client
          .get(
            _uri('/api/v1/users/me/avatar', {'size': 'small'}),
            headers: {
              'Accept': 'image/*',
              'Accept-Language': languageCode,
              'Authorization': 'ApiKey $apiKey',
              'User-Agent': 'Ion/0.1.0',
            },
          )
          .timeout(const Duration(seconds: 12));
      if (response.statusCode == 404) return null;
      if (response.statusCode >= 400) return null;
      if (response.bodyBytes.isEmpty) return null;
      final type = response.headers['content-type'] ?? '';
      if (type.contains('application/json')) return null;
      return response.bodyBytes;
    } catch (_) {
      return null;
    }
  }

  Future<Map<String, dynamic>> _get(
    String path, {
    required String languageCode,
    Map<String, String>? query,
  }) {
    return _send(
      () => _client.get(
        _uri(path, query),
        headers: _headers(languageCode),
      ),
    );
  }

  Future<Map<String, dynamic>> _post(
    String path, {
    required String languageCode,
    Map<String, Object?>? body,
    Map<String, String>? query,
  }) {
    return _send(
      () => _client.post(
        _uri(path, query),
        headers: _headers(languageCode),
        body: body == null ? null : jsonEncode(body),
      ),
    );
  }

  Uri _uri(String path, Map<String, String>? query) {
    return Uri.parse('$baseUrl$path').replace(queryParameters: query);
  }

  Map<String, String> _headers(String languageCode) {
    return {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      'Accept-Language': languageCode,
      'User-Agent': 'Ion/0.1.0',
    };
  }

  Future<Map<String, dynamic>> _send(
    Future<http.Response> Function() send,
  ) async {
    final http.Response response;
    try {
      response = await send().timeout(const Duration(seconds: 25));
    } catch (_) {
      throw AuthApiException('NETWORK', '');
    }
    Object? decoded;
    try {
      decoded = jsonDecode(response.body);
    } catch (_) {
      throw AuthApiException('HTTP_ERROR', '');
    }
    if (decoded is! Map) {
      throw AuthApiException('HTTP_ERROR', '');
    }
    final body = Map<String, dynamic>.from(decoded);
    if (response.statusCode >= 400 || body['success'] == false) {
      final error = body['error'];
      var code = 'HTTP_ERROR';
      var message = '';
      if (error is Map) {
        code = error['code']?.toString() ?? code;
        message = error['message']?.toString() ?? '';
      }
      throw AuthApiException(code, message);
    }
    final data = body['data'];
    if (data is Map) {
      return Map<String, dynamic>.from(data);
    }
    return const {};
  }
}

String displayNameFromUser(Map<dynamic, dynamic> user) {
  final first = user['first_name']?.toString().trim() ?? '';
  final last = user['last_name']?.toString().trim() ?? '';
  final name = '$first $last'.trim();
  if (name.isNotEmpty) return name;
  final email = user['email']?.toString().trim() ?? '';
  if (email.isNotEmpty) return email;
  return user['mobile']?.toString().trim() ?? '';
}

String asciiDigits(String value) {
  const persian = '۰۱۲۳۴۵۶۷۸۹';
  const arabic = '٠١٢٣٤٥٦٧٨٩';
  final buffer = StringBuffer();
  for (final rune in value.runes) {
    final char = String.fromCharCode(rune);
    final persianIndex = persian.indexOf(char);
    if (persianIndex >= 0) {
      buffer.write(persianIndex);
      continue;
    }
    final arabicIndex = arabic.indexOf(char);
    if (arabicIndex >= 0) {
      buffer.write(arabicIndex);
      continue;
    }
    buffer.write(char);
  }
  return buffer.toString();
}
