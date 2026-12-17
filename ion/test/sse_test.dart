import 'package:flutter_test/flutter_test.dart';
import 'package:ion/workspace/workspace_api.dart';

void main() {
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
}
