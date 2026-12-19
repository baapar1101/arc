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

  test('todo snapshots and assistant questions reach the chat', () {
    final events = SseBuffer().add(
      'data: {"type":"session_todo_snapshot","plan_title":"بستن حساب","items":[{"id":"a1","title":"خواندن فاکتور","status":"in_progress"}],"summary":{"total":1,"completed":0},"done":false}\n\n'
      'data: {"type":"ask_user","question":{"title":"کدام انبار؟","questions":[{"id":"q1","prompt":"کدام انبار؟","options":[{"id":"c","label":"مرکزی"}]}]},"done":false}\n\n',
    );
    expect(events, hasLength(2));
    expect(events.first.kind, IonChatEventKind.todos);
    expect(events.first.todos?.planTitle, 'بستن حساب');
    expect(events.first.todos?.items.single.title, 'خواندن فاکتور');
    expect(events.last.kind, IonChatEventKind.question);
    expect(events.last.question?.questions.single.options.single.label, 'مرکزی');
  });
}
