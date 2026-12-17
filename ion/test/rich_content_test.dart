import 'package:flutter_test/flutter_test.dart';
import 'package:ion/chat/rich_content.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  test('markdown, pipe table and chart fence become blocks', () {
    const raw = '''
# فروش
سلام **امروز**

| نام | مبلغ |
| --- | --- |
| الف | ۱۰ |

```chart
{"type":"bar","title":"نمودار فروش","labels":["فروردین","اردیبهشت"],"values":[3,5]}
```
''';
    final blocks = parseRichContent(raw);
    expect(blocks.first.text, contains('فروش'));
    expect(blocks.where((block) => block.table != null), hasLength(1));
    expect(blocks.where((block) => block.chart != null), hasLength(1));
    final table = blocks.firstWhere((block) => block.table != null).table!;
    expect(table.headers, ['نام', 'مبلغ']);
    expect(table.rows.single, ['الف', '۱۰']);
    final chart = blocks.firstWhere((block) => block.chart != null).chart!;
    expect(chart.title, 'نمودار فروش');
    expect(chart.series.single.values, [3, 5]);
  });

  testWidgets('table cells render markdown instead of raw asterisks', (tester) async {
    const raw = '''
| مورد | مقدار |
| --- | --- |
| **نام** | حسابیکس |
| *نوع* | شرکت |
''';
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: RichMessageView(text: raw)),
      ),
    );
    expect(find.text('**نام**'), findsNothing);
    expect(find.text('*نوع*'), findsNothing);
    expect(find.text('نام'), findsOneWidget);
    expect(find.text('نوع'), findsOneWidget);
    expect(find.text('حسابیکس'), findsOneWidget);
  });

  testWidgets('a reply can be selected and shows the table and chart', (tester) async {
    const raw = '''
وضعیت **امروز**

| نام | مبلغ |
| --- | --- |
| الف | ۱۰ |

```chart
{"type":"line","title":"روند","labels":["الف"],"values":[2]}
```
''';
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: RichMessageView(text: raw)),
      ),
    );
    expect(find.byType(SelectionArea), findsOneWidget);
    expect(find.text('الف'), findsWidgets);
    expect(find.text('**امروز**'), findsNothing);
    expect(find.text('روند'), findsOneWidget);
    expect(find.textContaining('امروز'), findsOneWidget);
  });
}
