import 'package:flutter_test/flutter_test.dart';
import 'package:ion/workspace/workspace_api.dart';

void main() {
  test('chat titles stay plain text', () {
    expect(plainChatTitle('** عنوان گفتگو **'), 'عنوان گفتگو');
    expect(plainChatTitle('*مانده اشخاص*'), 'مانده اشخاص');
    final parsed = IonConversation.fromJson({
      'id': 4,
      'title': '**لیست اشخاص**',
      'business_id': 1,
    });
    expect(parsed.title, 'لیست اشخاص');
    expect(parsed.title.contains('*'), isFalse);
  });

  test('sse buffer keeps a split data line together', () {
    final buffer = SseBuffer();
    expect(buffer.add('data: {"content":"س'), isEmpty);
    final events = buffer.add('لام","done":false}\n\ndata: {"done":true}\n\n');
    expect(events, hasLength(2));
    expect(events.first.kind, IonChatEventKind.delta);
    expect(events.first.text, 'سلام');
    expect(events.last.kind, IonChatEventKind.done);
  });

  test('tool label and approval survive the proxy pad', () {
    const raw = ': pad\n'
        'data: {"type":"tool_start","label":"در حال بررسی","done":false}\n'
        '\n'
        'data: {"type":"heartbeat","done":false}\n'
        '\n'
        'data: {"type":"tool_end","approval_required":true,"done":false}\n\n';
    final events = SseBuffer().add(raw);
    expect(events.map((event) => event.kind).toList(), [
      IonChatEventKind.status,
      IonChatEventKind.approval,
    ]);
    expect(events.first.text, 'در حال بررسی');
  });

  test('a model error keeps its code and the sentence', () {
    final events = SseBuffer().add(
      'data: {"type":"error","error_code":"MODEL_NOT_ALLOWED","error":"این مدل در پلن این کسب‌وکار پشتیبانی نمی‌شود.","done":true}\n\n',
    );
    expect(events, hasLength(1));
    expect(events.single.kind, IonChatEventKind.error);
    expect(events.single.code, 'MODEL_NOT_ALLOWED');
    expect(events.single.text, 'این مدل در پلن این کسب‌وکار پشتیبانی نمی‌شود.');
  });
}
