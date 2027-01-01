import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/models/ai_stream_event.dart';
import 'package:hesabix_ui/widgets/ai/ai_chat_subagent_card.dart';

void main() {
  testWidgets('active subagent card cancel stops through the callback', (tester) async {
    String? cancelled;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: AIChatSubagentCard(
            step: const AIAgentTraceStep(
              stepId: 'subagent_call-7',
              kind: 'subagent',
              state: 'active',
              subagentId: 'call-7',
              titleParams: {'goal': 'جمع فروش ماه'},
            ),
            allSteps: const [],
            onCancelSubagent: (id) => cancelled = id,
          ),
        ),
      ),
    );

    expect(find.text('جمع فروش ماه'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.stop_circle_outlined));
    await tester.pump();
    expect(cancelled, 'call-7');
  });

  test('saved grok subagent trace restores a card step', () {
    final steps = extractAgentTraceFromResults({
      kAgentTraceStorageKey: [
        {
          'step_id': 'subagent_call-7',
          'kind': 'subagent',
          'state': 'done',
          'subagent_id': 'child-9',
          'title_params': {'goal': 'جمع فروش ماه'},
          'tool': 'task',
        },
      ],
    });
    expect(steps, hasLength(1));
    expect(steps.single.kind, 'subagent');
    expect(steps.single.subagentId, 'child-9');
  });
}
