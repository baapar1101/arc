import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_appearance.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_catalog.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_document.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_output.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_snapshot_codec.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_render_style.dart';

StudioCatalog _catalog() => StudioCatalog.fromSchema({
  'keys': [
    for (final name in ['invoice', 'buyer', 'lines', 'business_logo_data_uri'])
      {'name': name},
  ],
  'sample_context': {
    'invoice': {
      'code': 'INV-1001',
      'payable_total': 5000,
      'currency_code': 'IRR',
    },
    'buyer': {'name': 'مشتری نمونه'},
    'lines': [
      {'product_name': 'شرح بلند کالا', 'line_total': -1500, 'quantity': 1},
      {'product_name': 'کالای رایگان', 'line_total': 0, 'quantity': 2},
    ],
  },
});

void main() {
  test(
    'draft snapshot preserves the full editable graph and rejects damage',
    () {
      final document = StudioDocument();
      int insert(int parent, int index, StudioNode node) =>
          document.insert((parent: parent, index: index), node)!;
      final row = insert(
        0,
        0,
        StudioNode(0, StudioKind.row).withSetting(
          StudioViewport.mobile,
          StudioProperty.layout,
          StudioKind.column,
        ),
      );
      final col = insert(row, 0, StudioNode(0, StudioKind.column, width: 60));
      const text = 'فاکتور {{invoice.code}} برای {{buyer.name}}';
      const color = '#126f72';
      final ink = const StudioPaint().set(StudioPaintKey.color, color);
      final caption = insert(
        col,
        0,
        StudioNode(
          0,
          StudioKind.text,
          text: text,
          paint: ink,
          marks: [
            (start: 0, end: 6, style: ink.set(StudioPaintKey.weight, 700)),
          ],
        ),
      );
      final table = insert(
        col,
        1,
        StudioNode(
          0,
          StudioKind.table,
          collection: 'lines',
          columns: ['lines[].line_total'],
          table: StudioTableDesign(
            styles: {'header': ink},
            footerField: 'invoice.payable_total',
            cellPatterns: {'lines[].line_total': '{{lines[].line_total}}'},
          ),
          formats: const {
            'lines[].line_total': StudioValueFormat(
              decimals: 2,
              currency: true,
            ),
          },
        ),
      );
      document.select(caption);
      final encoded = encodeStudioSnapshot(document.current);
      final decoded = decodeStudioSnapshot(encoded);
      expect(encodeStudioSnapshot(decoded), encoded);
      expect(decoded.selection, isNull);
      expect(
        decoded.nodes[row]!.style(StudioViewport.mobile).layout,
        StudioKind.column,
      );
      final opened = StudioDocument.fromSnapshot(decoded);
      expect(opened.canUndo, isFalse);
      expect(
        opened.insert((parent: col, index: 2), StudioNode(0, StudioKind.image)),
        greaterThan(table),
      );

      expect(
        decodeStudioSnapshot({
          'schema_version': 1,
          'nodes': [
            {'id': 0, 'kind': 'column'},
          ],
        }).root.width,
        100,
      );
      expect(
        () => decodeStudioSnapshot({...encoded, 'schema_version': 99}),
        throwsA(
          isA<StudioSnapshotException>().having(
            (error) => error.unsupported,
            'unsupported',
            true,
          ),
        ),
      );
      expect(
        () => decodeStudioSnapshot({
          'schema_version': 1,
          'nodes': [
            {
              'id': 0,
              'kind': 'column',
              'children': [0],
            },
          ],
        }),
        throwsA(isA<StudioSnapshotException>()),
      );
    },
  );

  test(
    'clipboard trees are detached and paste styles preserve report bindings',
    () {
      final document = StudioDocument();
      final section = document.insert((
        parent: 0,
        index: 0,
      ), StudioNode(0, StudioKind.column))!;
      final formatted = const StudioPaint()
          .set(StudioPaintKey.color, '#126f72')
          .set(StudioPaintKey.weight, 700);
      const sourceText = 'Invoice {{invoice.code}}';
      final source = document.insert(
        (parent: section, index: 0),
        StudioNode(
          0,
          StudioKind.text,
          text: sourceText,
          marks: [(start: 8, end: sourceText.length, style: formatted)],
          paint: const StudioPaint().set(StudioPaintKey.borderBottom, 1),
        ),
      )!;
      final destination = document.insert((
        parent: 0,
        index: 1,
      ), StudioNode(0, StudioKind.column))!;
      final target = document.insert(
        (parent: destination, index: 0),
        StudioNode(
          0,
          StudioKind.text,
          text: 'برای {{buyer.name}}: {{invoice.code}}',
          formats: const {'buyer.name': StudioValueFormat(prefix: 'آقای ')},
        ),
      )!;
      final copy = document.copy(section)!;
      document.remove(section);
      final pasted = document.insertBlueprint((
        parent: destination,
        index: 1,
      ), copy)!;
      final duplicate = document.current.nodes[pasted]!.children.single;
      expect(duplicate, isNot(source));
      expect(document.current.nodes[duplicate]!.text, sourceText);
      document.undo();
      expect(document.current.nodes[pasted], isNull);
      document.undo();
      expect(document.current.nodes[source]!.text, sourceText);

      document.pasteStyle(target, document.copy(source)!);
      final styled = document.current.nodes[target]!;
      expect(styled.text, 'برای {{buyer.name}}: {{invoice.code}}');
      expect(styled.formats['buyer.name']!.prefix, 'آقای ');
      expect(
        studioRuns(
          styled,
          _catalog(),
        ).singleWhere((run) => run.field == 'invoice.code').style.values,
        formatted.values,
      );
      expect(
        studioRuns(
          styled,
          _catalog(),
        ).singleWhere((run) => run.field == 'buyer.name').style.isEmpty,
        isTrue,
      );
      document.undo();
      expect(document.current.nodes[target]!.marks, isEmpty);
    },
  );

  test('display formatting leaves amounts, zero and false distinct', () {
    const format = StudioValueFormat(
      decimals: 2,
      currency: true,
      persianDigits: true,
      empty: 'خالی',
      no: 'خیر',
    );
    expect(format.display(0, recordCurrency: 'IRR'), '۰.۰۰\u00a0IRR');
    expect(format.display(false), 'خیر');
    expect(format.display(null), 'خالی');
    expect(format.display(-1250.5), '-۱,۲۵۰.۵۰');
    expect(
      const StudioValueFormat(calendar: 'jalali').display('2025-03-21'),
      '1404/01/01',
    );
    expect(_catalog().value('invoice.payable_total'), 5000);
    expect(
      _catalog().display('invoice.payable_total', format),
      '۵,۰۰۰.۰۰\u00a0IRR',
    );
  });

  test('printed rows retain the child weights without screen-only layout', () {
    final document = StudioDocument();
    final row = document.insert((
      parent: 0,
      index: 0,
    ), StudioNode(0, StudioKind.row, gap: 10))!;
    document.insert((
      parent: row,
      index: 0,
    ), StudioNode(0, StudioKind.column, width: 60));
    document.insert((
      parent: row,
      index: 1,
    ), StudioNode(0, StudioKind.column, width: 40));
    String output({required bool browser}) => studioOutput(
      design: document.current,
      catalog: _catalog(),
      rtl: false,
      fieldLabel: (value) => value,
      title: '',
      noImage: '',
      noRows: '',
      browser: browser,
    );

    expect(
      output(browser: true),
      isNot(contains('class="studio-print-row-member"')),
    );
    expect(output(browser: false), contains('width:60.0%;vertical-align:top;'));
    expect(
      output(browser: false),
      contains('width:40.0%;vertical-align:top;padding-left:10px;'),
    );
  });

  test(
    'HTML and PDF share ranges, table hierarchy, and report footer data',
    () {
      final document = StudioDocument();
      final token = studioTokens.firstMatch('فاکتور {{invoice.code}}')!;
      document.insert(
        (parent: 0, index: 0),
        StudioNode(
          0,
          StudioKind.text,
          text: 'فاکتور {{invoice.code}}',
          paint: const StudioPaint()
              .set(StudioPaintKey.borderBottom, 2)
              .set(StudioPaintKey.borderColor, '#64748b'),
          marks: [
            (
              start: token.start,
              end: token.end,
              style: const StudioPaint()
                  .set(StudioPaintKey.weight, 700)
                  .set(StudioPaintKey.color, '#126f72'),
            ),
          ],
        ),
      );
      const name = 'lines[].product_name';
      const total = 'lines[].line_total';
      final table =
          const StudioTableDesign(
                footerField: 'invoice.payable_total',
                footerLabel: 'جمع',
              )
              .set(
                'header',
                const StudioPaint().set(StudioPaintKey.background, '#126f72'),
              )
              .set(
                'stripe',
                const StudioPaint().set(StudioPaintKey.background, '#e6f4f3'),
              )
              .set(
                'column:$total',
                const StudioPaint().set(StudioPaintKey.align, 'end'),
              )
              .set(
                'cell:$total',
                const StudioPaint().set(StudioPaintKey.negative, '#b91c1c'),
              )
              .set(
                'footer-value',
                const StudioPaint().set(StudioPaintKey.weight, 700),
              )
              .copyWith(
                cellPatterns: {name: '{{$name}} · {{lines[].quantity}}'},
              );
      document.insert(
        (parent: 0, index: 1),
        StudioNode(
          0,
          StudioKind.table,
          collection: 'lines',
          columns: [name, total],
          table: table,
          formats: const {total: StudioValueFormat(decimals: 0)},
        ),
      );
      for (final browser in [true, false]) {
        final output = studioOutput(
          design: document.current,
          catalog: _catalog(),
          rtl: true,
          fieldLabel: (value) => value,
          title: '',
          noImage: '',
          noRows: '',
          browser: browser,
        );
        expect(output, contains('border-bottom:2.0px solid #64748b'));
        expect(
          output,
          contains(
            '<bdi style="color:#126f72;font-weight:700;">INV-1001</bdi>',
          ),
        );
        expect(output, contains('شرح بلند کالا · 1'));
        expect(output, contains('color:#b91c1c'));
        expect(output, contains('>-1,500</td>'));
        expect(output, contains('>0</td>'));
        expect(output, contains('<tfoot>'));
        expect(output, contains('>5000</td>'));
      }
    },
  );
}
