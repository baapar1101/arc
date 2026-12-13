import 'package:dio/dio.dart';

import 'document_policy_guard.dart';
import 'errors/api_error.dart';

/// خطاهایی که ثبت فروش را به سرور نرسانده‌اند و تکرارشان با همان
/// `quick_sale_request_id` بی‌خطر است.
class QuickSalesOfflineFailure {
  static bool isRetryable(Object error) {
    if (error is DocumentPolicyException) return false;
    if (error is DioException) {
      final type = error.type;
      if (type == DioExceptionType.connectionError ||
          type == DioExceptionType.connectionTimeout ||
          type == DioExceptionType.sendTimeout ||
          type == DioExceptionType.receiveTimeout ||
          type == DioExceptionType.transformTimeout ||
          type == DioExceptionType.badCertificate) {
        return true;
      }
      final status = error.response?.statusCode ?? 0;
      if (status >= 500) return true;
      if (type == DioExceptionType.unknown) {
        return _looksLikeTransportFailure('${error.message} ${error.error}');
      }
      return false;
    }
    return _looksLikeTransportFailure(error.toString());
  }

  static QuickSalesOfflineFailureInfo describe(Object error) {
    if (error is DocumentPolicyException) {
      return QuickSalesOfflineFailureInfo(
        code: error.code ?? 'DOCUMENT_POLICY_DENIED',
        message: error.message,
        details: error.details,
      );
    }
    if (error is DioException) {
      final body = error.response?.data;
      if (body is Map && body['error'] is Map) {
        final raw = Map<String, dynamic>.from(body['error'] as Map);
        final details = raw['details'];
        return QuickSalesOfflineFailureInfo(
          code: raw['code']?.toString(),
          message: raw['message']?.toString() ?? error.message ?? error.toString(),
          details: details is Map ? Map<String, dynamic>.from(details) : null,
        );
      }
      final inner = error.error;
      if (inner is ApiErrorDetails) {
        final nested = inner.details;
        Map<String, dynamic>? details;
        if (nested != null) {
          final innerDetails = nested['details'];
          if (innerDetails is Map) {
            details = Map<String, dynamic>.from(innerDetails);
          } else if (nested.containsKey('shortages')) {
            details = Map<String, dynamic>.from(nested);
          }
        }
        return QuickSalesOfflineFailureInfo(
          code: inner.code ?? nested?['code']?.toString(),
          message: inner.message ?? error.message ?? error.toString(),
          details: details,
        );
      }
      return QuickSalesOfflineFailureInfo(
        code: 'QUICK_SALE_OFFLINE_HTTP',
        message: error.message ?? error.toString(),
      );
    }
    return QuickSalesOfflineFailureInfo(
      code: 'QUICK_SALE_OFFLINE_FAILED',
      message: error.toString(),
    );
  }

  static bool _looksLikeTransportFailure(String raw) {
    final text = raw.toLowerCase();
    return text.contains('socketexception') ||
        text.contains('failed host lookup') ||
        text.contains('network is unreachable') ||
        text.contains('connection errored') ||
        text.contains('connection error') ||
        text.contains('clientexception') ||
        text.contains('connection refused') ||
        text.contains('connection reset') ||
        text.contains('software caused connection abort');
  }
}

class QuickSalesOfflineFailureInfo {
  final String? code;
  final String message;
  final Map<String, dynamic>? details;

  const QuickSalesOfflineFailureInfo({
    required this.code,
    required this.message,
    this.details,
  });
}
