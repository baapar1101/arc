import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ion/workspace/workspace_api.dart';

void main() {
  test('attachment upload sends multipart file with a boundary', () async {
    late http.Request captured;
    final api = ArcWorkspaceApi(
      client: MockClient((request) async {
        captured = request;
        return http.Response(
          jsonEncode({
            'success': true,
            'data': {
              'id': 11,
              'filename': 'note.txt',
              'kind': 'text',
              'mime_type': 'text/plain',
              'size_bytes': 5,
            },
          }),
          200,
          headers: {'content-type': 'application/json'},
        );
      }),
    );

    final progress = <double>[];
    final uploaded = await api.uploadAttachment(
      apiKey: 'session-key',
      languageCode: 'fa',
      businessId: 3,
      conversationId: 1241,
      filename: 'note.txt',
      bytes: utf8.encode('hello'),
      onProgress: progress.add,
    );

    expect(uploaded.id, 11);
    expect(uploaded.filename, 'note.txt');
    expect(progress, isNotEmpty);
    expect(progress.last, 1);

    final contentType = captured.headers['content-type'] ?? '';
    expect(contentType, startsWith('multipart/form-data; boundary='));
    final boundary = contentType.split('boundary=').last;
    expect(boundary, isNotEmpty);
    expect(captured.body, contains('name="file"'));
    expect(captured.body, contains('filename="note.txt"'));
    expect(captured.body, contains('hello'));
    expect(captured.body, contains('--$boundary'));
    expect(captured.headers['authorization'], 'ApiKey session-key');
    expect(captured.headers['x-business-id'], '3');
  });

  test('chat send includes the web search flag', () async {
    late http.Request captured;
    final api = ArcWorkspaceApi(
      client: MockClient((request) async {
        captured = request;
        return http.Response(
          'data: {"done": true}\n\n',
          200,
          headers: {'content-type': 'text/event-stream'},
        );
      }),
    );

    await api
        .send(
          apiKey: 'session-key',
          languageCode: 'fa',
          businessId: 3,
          conversationId: 4,
          content: 'قیمت دلار؟',
          webSearchEnabled: false,
        )
        .drain();

    final body = jsonDecode(captured.body) as Map<String, dynamic>;
    expect(body['web_search_enabled'], isFalse);
    expect(body['content'], 'قیمت دلار؟');
    expect(body['watch_presence'], isTrue);
    expect(body['page_visible'], isTrue);
  });

  test('subscribe run sends Last-Event-ID and does not post a new message', () async {
    late http.Request captured;
    final api = ArcWorkspaceApi(
      client: MockClient((request) async {
        captured = request;
        return http.Response(
          'data: {"done": true}\n\n',
          200,
          headers: {'content-type': 'text/event-stream'},
        );
      }),
    );

    await api
        .subscribeRun(
          apiKey: 'session-key',
          languageCode: 'fa',
          businessId: 3,
          conversationId: 4,
          runId: 'ab12cd34ef',
          lastEventId: 12,
        )
        .drain();

    expect(captured.url.path, endsWith('/sessions/4/runs/ab12cd34ef/events'));
    expect(captured.headers['last-event-id'], '12');
    final body = jsonDecode(captured.body) as Map<String, dynamic>;
    expect(body['last_event_id'], 12);
    expect(body.containsKey('content'), isFalse);
  });

  test('generated attachments keep source and message id', () {
    final file = IonAttachment.fromJson({
      'id': 21,
      'filename': 'customers.csv',
      'kind': 'text',
      'mime_type': 'text/csv',
      'size_bytes': 12,
      'source': 'assistant',
      'message_id': 88,
    });
    expect(file.isGenerated, isTrue);
    expect(file.messageId, 88);
    expect(file.isImage, isFalse);
  });
}
