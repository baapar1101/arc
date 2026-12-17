import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ion/auth/arc_auth_api.dart';

const String tinyPng =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';

ArcAuthApi fakeArcAuthApi({
  void Function(http.Request request)? onRequest,
  int loginStatus = 200,
  String loginCode = '',
}) {
  return ArcAuthApi(
    client: MockClient((request) async {
      onRequest?.call(request);
      final path = request.url.path;
      if (path == '/api/v1/auth/captcha') {
        return _ok({
          'captcha_id': 'captcha-1',
          'image_base64': tinyPng,
        });
      }
      if (path == '/api/v1/auth/public-config') {
        return _ok({'enable_registration': true});
      }
      if (path == '/api/v1/auth/login/otp-channel-status') {
        return _ok({'sms': true, 'email': true});
      }
      if (path == '/api/v1/auth/login') {
        if (loginStatus >= 400) {
          return _fail(loginStatus, loginCode);
        }
        return _ok({
          'api_key': 'session-key',
          'user': {'first_name': 'کاویان', 'last_name': 'مرادی'},
        });
      }
      if (path == '/api/v1/auth/login/send-otp') {
        return _ok({'session_id': 'otp-session'});
      }
      if (path == '/api/v1/auth/login/verify-otp') {
        return _ok({
          'api_key': 'otp-key',
          'user': {'email': 'ada@example.com'},
        });
      }
      if (path == '/api/v1/auth/forgot-password') {
        return _ok({'ok': true});
      }
      return _fail(404, 'HTTP_ERROR');
    }),
  );
}

http.Response _ok(Map<String, Object?> data) {
  return http.Response(
    jsonEncode({'success': true, 'data': data}),
    200,
    headers: {'content-type': 'application/json'},
  );
}

http.Response _fail(int status, String code) {
  return http.Response(
    jsonEncode({
      'success': false,
      'error': {'code': code, 'message': code},
    }),
    status,
    headers: {'content-type': 'application/json'},
  );
}
