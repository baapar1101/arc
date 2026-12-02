import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/services/telephony/telephony_command_request.dart';

DioException failure(DioExceptionType type, {int? status}) {
  final request = RequestOptions(path: '/synthetic');
  return DioException(
    requestOptions: request,
    type: type,
    response: status == null
        ? null
        : Response<dynamic>(requestOptions: request, statusCode: status),
  );
}

void main() {
  test('each deliberate keypad action receives a new UUID', () {
    final a = TelephonyCommandRequest({'digit': '1'});
    final b = TelephonyCommandRequest({'digit': '1'});
    final uuid = RegExp(
      r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
    );
    expect(uuid.hasMatch(a.requestId), isTrue);
    expect(a.requestId, isNot(b.requestId));
    expect(a.body['digit'], '1');
  });

  test('explicit request identity is reused and intent is snapshotted', () {
    final intent = <String, dynamic>{'digit': '5', 'session_id': 'synthetic'};
    final a = TelephonyCommandRequest(intent, requestId: 'synthetic-id');
    intent['digit'] = '9';
    expect(a.requestId, 'synthetic-id');
    expect(a.body['digit'], '5');
    expect(() => a.body['digit'] = '8', throwsUnsupportedError);
  });

  test('one retry uses the exact original request body', () async {
    final a = TelephonyCommandRequest({'action': 'hangup'});
    final attempts = <Map<String, dynamic>>[];
    final result = await a.submit<String>((body) async {
      attempts.add(body);
      if (attempts.length == 1) {
        throw failure(DioExceptionType.receiveTimeout);
      }
      return 'queued';
    }, retryEnabled: true, sameContext: () => true);
    expect(result, 'queued');
    expect(attempts, hasLength(2));
    expect(identical(attempts[0], attempts[1]), isTrue);
    expect(attempts[0]['request_id'], a.requestId);
  });

  test('legacy backend default never retries', () async {
    final a = TelephonyCommandRequest({'digit': '5'});
    var attempts = 0;
    await expectLater(
      a.submit<void>((_) async {
        attempts++;
        throw failure(DioExceptionType.receiveTimeout);
      }),
      throwsA(isA<DioException>()),
    );
    expect(attempts, 1);
  });

  test('changed authentication context prevents retry', () async {
    final a = TelephonyCommandRequest({'digit': '5'});
    var attempts = 0;
    await expectLater(
      a.submit<void>((_) async {
        attempts++;
        throw failure(DioExceptionType.connectionError);
      }, retryEnabled: true, sameContext: () => false),
      throwsA(isA<DioException>()),
    );
    expect(attempts, 1);
  });

  test('HTTP rejection and cancellation are not retried', () async {
    for (final error in [
      failure(DioExceptionType.badResponse, status: 409),
      failure(DioExceptionType.badResponse, status: 503),
      failure(DioExceptionType.cancel),
    ]) {
      final a = TelephonyCommandRequest({'digit': '5'});
      var attempts = 0;
      await expectLater(
        a.submit<void>((_) async {
          attempts++;
          throw error;
        }, retryEnabled: true, sameContext: () => true),
        throwsA(same(error)),
      );
      expect(attempts, 1);
    }
  });

  test('repeated transport failure stops after two attempts', () async {
    final a = TelephonyCommandRequest({'digit': '5'});
    var attempts = 0;
    await expectLater(
      a.submit<void>((_) async {
        attempts++;
        throw failure(DioExceptionType.connectionError);
      }, retryEnabled: true, sameContext: () => true),
      throwsA(isA<DioException>()),
    );
    expect(attempts, 2);
  });
}
