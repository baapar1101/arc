import 'package:dio/dio.dart';
import 'package:uuid/uuid.dart';

/// One immutable command intent. Reuse this body for every transport attempt.
/// Never replay queued DTMF automatically after reconnect or app restart.
class TelephonyCommandRequest {
  TelephonyCommandRequest(Map<String, dynamic> intent, {String? requestId})
      : body = Map<String, dynamic>.unmodifiable({
          ...intent,
          'request_id': requestId ?? const Uuid().v4(),
        });

  final Map<String, dynamic> body;
  String get requestId => body['request_id'] as String;

  /// Retry only if the caller has explicitly enabled compatible-server
  /// idempotency, and the original authenticated context is still current.
  Future<T> submit<T>(
    Future<T> Function(Map<String, dynamic>) send, {
    bool retryEnabled = false,
    bool Function()? sameContext,
  }) async {
    try {
      return await send(body);
    } on DioException catch (error) {
      final ambiguousTransport = error.response == null &&
          (error.type == DioExceptionType.connectionTimeout ||
              error.type == DioExceptionType.sendTimeout ||
              error.type == DioExceptionType.receiveTimeout ||
              error.type == DioExceptionType.connectionError);
      if (!retryEnabled || !ambiguousTransport || sameContext?.call() != true) {
        rethrow;
      }
      // One bounded retry; no backoff queue or replay on a later login.
      return await send(body);
    }
  }
}
