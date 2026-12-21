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

  testWidgets('bar charts show axis labels like Hesabix', (tester) async {
    const raw = '''
```chart
{"type":"bar","title":"فروش ماهانه","labels":["فروردین","اردیبهشت"],"values":[1200000,980000],"unit":"ریال"}
```
''';
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: RichMessageView(text: raw)),
      ),
    );
    expect(find.byKey(const Key('ion-chart')), findsOneWidget);
    expect(find.text('فروش ماهانه'), findsOneWidget);
    expect(find.text('ریال'), findsOneWidget);
    expect(find.text('فروردین'), findsOneWidget);
    expect(find.text('اردیبهشت'), findsOneWidget);
    expect(find.text('0'), findsWidgets);
  });

  testWidgets('pie charts show slice labels and values', (tester) async {
    const raw = '''
```chart
{"type":"pie","title":"سهم مشتریان","labels":["علی","رضا"],"values":[60,40]}
```
''';
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: RichMessageView(text: raw)),
      ),
    );
    expect(find.text('سهم مشتریان'), findsOneWidget);
    expect(find.text('علی (60)'), findsOneWidget);
    expect(find.text('رضا (40)'), findsOneWidget);
  });

  testWidgets('table column labels stay visible for json tables', (tester) async {
    const raw = '''
```table
{"title":"فاکتورهای امروز","columns":[{"key":"code","label":"شماره","align":"right"},{"key":"amount","label":"مبلغ","align":"right"}],"rows":[{"code":"#1024","amount":2500000}]}
```
''';
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: RichMessageView(text: raw)),
      ),
    );
    expect(find.byKey(const Key('ion-table')), findsOneWidget);
    expect(find.text('فاکتورهای امروز'), findsOneWidget);
    expect(find.text('شماره'), findsOneWidget);
    expect(find.text('مبلغ'), findsOneWidget);
    expect(find.text('#1024'), findsOneWidget);
    expect(find.text('2500000'), findsOneWidget);
  });

  test('chart fence still parses when extra text wraps the json', () {
    const raw = '''
```chart
این نمودار است
{"type":"bar","title":"فروش","labels":["الف"],"values":[3]}
```
''';
    final blocks = parseRichContent(raw);
    expect(blocks.single.chart, isNotNull);
    expect(blocks.single.chart!.title, 'فروش');
    expect(blocks.single.chart!.labels, ['الف']);
  });
}
