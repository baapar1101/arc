import 'package:dio/dio.dart';
import 'package:flutter/gestures.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/theme/app_theme.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_block_html.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_appearance.dart';
import 'package:hesabix_ui/widgets/document_studio/document_studio_page.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_catalog.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_document.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_html_frame.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_output.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_paper.dart';
import 'package:hesabix_ui/widgets/document_studio/studio_snapshot_codec.dart';

const _schema = <String, dynamic>{
  'keys': [
    {'name': 'invoice'},
    {'name': 'buyer'},
    {'name': 'seller'},
    {'name': 'lines'},
    {'name': 'business_logo_data_uri'},
  ],
  'sample_context': {
    'invoice': {'code': 'INV-1001'},
    'buyer': {'name': 'Sample buyer'},
    'seller': {'name': 'Sample seller'},
    'lines': [
      {'product_name': 'Sample item', 'quantity': 2},
    ],
    'business_logo_data_uri': '',
  },
};

const _documentSchema = <String, dynamic>{
  'keys': [
    {'name': 'title_text'},
  ],
  'sample_context': {'title_text': 'Sample accounting document'},
};

Map<String, String> _declaredField(
  String path,
  String kind, {
  String? collection,
  String titleFa = 'آدرس خریدار',
  String titleEn = 'Buyer address',
  String descriptionFa = 'نشانی ثبت‌شدهٔ طرف‌حساب این فاکتور، در صورت ثبت',
  String descriptionEn = 'Registered address of the invoice counterparty',
}) => {
  'id': collection == null ? path : '$collection[].$path',
  'path': path,
  'type': kind,
  'group': collection ?? 'buyer',
  'group_fa': collection ?? 'خریدار',
  'group_en': collection ?? 'Buyer',
  'title_fa': titleFa,
  'title_en': titleEn,
  'description_fa': descriptionFa,
  'description_en': descriptionEn,
  'collection': ?collection,
};

Map<String, dynamic> get _explicitCatalogSchema => {
  ..._schema,
  'sample_context': {
    'buyer': {'name': 'Old buyer binding'},
    'lines': [],
    'payments': [],
  },
  'studio_fields': [
    _declaredField('buyer.address', 'text'),
    _declaredField('product_code', 'text', collection: 'lines'),
    _declaredField('description', 'text', collection: 'lines'),
    _declaredField('total_amount', 'number', collection: 'payments'),
    _declaredField(
      'total',
      'number',
      collection: 'installment_plan.data.schedule',
    ),
  ],
};

class _Api implements ApiClient {
  _Api({this.invoiceSchema = _schema});

  final Map<String, dynamic> invoiceSchema;

  @override
  Future<Response<T>> get<T>(
    String path, {
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
    ResponseType? responseType,
  }) async => Response<T>(
    requestOptions: RequestOptions(path: path),
    data:
        (path.endsWith('/schema')
                ? (query?['module_key'] == 'documents'
                      ? _documentSchema
                      : invoiceSchema)
                : <String, dynamic>{
                    'items': [
                      {
                        'scope_id': 'invoices:detail',
                        'module_key': 'invoices',
                        'subtype': 'detail',
                        'label_fa': 'جزئیات فاکتور',
                        'label_en': 'Invoice detail',
                      },
                      {
                        'scope_id': 'documents:detail',
                        'module_key': 'documents',
                        'subtype': 'detail',
                        'label_fa': 'جزئیات سند',
                        'label_en': 'Document detail',
                      },
                    ],
                  })
            as T,
  );

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _DraftApi extends _Api {
  _DraftApi({super.invoiceSchema});

  Map<String, dynamic>? stored;
  final requestIds = <String>[];
  bool failFirst = true;

  Response<T> _response<T>(String path, Object body) => Response(
    requestOptions: RequestOptions(path: path),
    data: body as T,
  );

  @override
  Future<Response<T>> get<T>(
    String path, {
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
    ResponseType? responseType,
  }) async {
    if (path.endsWith('/document-studio/designs')) {
      return _response(path, {
        'items': [?stored],
      });
    }
    if (path.endsWith('/document-studio/designs/17')) {
      return _response(path, stored!);
    }
    return super.get<T>(path, query: query);
  }

  @override
  Future<Response<T>> post<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
    ResponseType? responseType,
    ProgressCallback? onSendProgress,
  }) async {
    expect(options?.extra?[ApiClient.preserveRequestText], isTrue);
    final request = data as Map;
    requestIds.add(request['request_id'] as String);
    if (failFirst) {
      failFirst = false;
      throw DioException.connectionError(
        requestOptions: RequestOptions(path: path),
        reason: 'fixture offline',
      );
    }
    return _response(
      path,
      stored = {
        'id': 17,
        'version': 1,
        'name': request['name'],
        'design': request['design'],
      },
    );
  }

  @override
  Future<Response<T>> put<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    expect(options?.extra?[ApiClient.preserveRequestText], isTrue);
    expect(path, endsWith('/document-studio/designs/17'));
    expect((data as Map)['expected_version'], 1);
    final request = RequestOptions(path: path);
    throw DioException.badResponse(
      statusCode: 409,
      requestOptions: request,
      response: Response(requestOptions: request, statusCode: 409),
    );
  }
}

void main() {
  test(
    'declared bindings survive missing values and render the correct rows',
    () {
      final schema = _explicitCatalogSchema;
      final empty = StudioCatalog.fromSchema(schema);
      expect(empty.insertableFields.map((field) => field.id), [
        'buyer.address',
        'lines[].product_code',
        'lines[].description',
        'payments[].total_amount',
        'installment_plan.data.schedule[].total',
      ]);
      expect(empty.value('buyer.address'), isNull);
      expect(empty.rows('lines'), isEmpty);
      expect(empty.rows('payments'), isEmpty);
      expect(
        empty.valueKind('payments[].total_amount'),
        StudioValueKind.number,
      );
      expect(empty.fields['buyer.name']?.insertable, isFalse);
      expect(empty.resolveText('{{buyer.name}}'), 'Old buyer binding');

      final design = readStudioBlockHtml(
        '''
<p style="color: #126f72">{{buyer.address}}</p>
<table data-studio-collection="lines" data-studio-columns="lines[].product_code,lines[].description"></table>
<table data-studio-collection="payments" data-studio-columns="payments[].total_amount"></table>
<table data-studio-collection="installment_plan.data.schedule"
  data-studio-columns="installment_plan.data.schedule[].total"></table>
''',
        StudioDocument().current,
        empty,
      );
      final saved = decodeStudioSnapshot(encodeStudioSnapshot(design));
      expect(studioBlockHtml(saved, rtl: true), contains('{{buyer.address}}'));
      expect(studioBlockHtml(saved, rtl: true), contains('#126f72'));

      final filled = StudioCatalog.fromSchema({
        ...schema,
        'sample_context': {
          'buyer': {'address': 'نشانی ثبت‌شده'},
          'lines': [
            {'product_code': 'SVC-731', 'description': 'شرح خدمت نمونه'},
          ],
          'payments': [
            {'total_amount': 369750},
          ],
          'installment_plan': {
            'data': {
              'schedule': [
                {'total': 719500},
              ],
            },
          },
        },
      });
      for (final browser in [true, false]) {
        final output = studioOutput(
          design: saved,
          catalog: filled,
          rtl: true,
          fieldLabel: (id) => id,
          title: 'Preview',
          noRows: '',
          noImage: '',
          browser: browser,
        );
        expect(output, contains('نشانی ثبت‌شده'));
        expect(output, contains('>SVC-731</td>'));
        expect(output, contains('>شرح خدمت نمونه</td>'));
        expect(output, contains('>369750</td>'));
        expect(output, contains('>719500</td>'));
        expect(output, isNot(contains('{{installment_plan.data.schedule')));
      }
    },
  );

  testWidgets('searches collapsed variable groups and restores their state', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(620, 880));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('fa'),
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: DocumentStudioPage(
          businessId: 7,
          api: _Api(invoiceSchema: _explicitCatalogSchema),
        ),
      ),
    );
    await tester.pumpAndSettle();
    Finder keyed(String id) => find.byKey(ValueKey(id));
    final t = AppLocalizations.of(
      tester.element(find.byType(DocumentStudioPage)),
    );
    final address = keyed('studio-field-buyer.address');
    final buyer = keyed('studio-variable-group-root-buyer');
    final payments = keyed('studio-variable-group-row-payments-payments');
    final searchBox = keyed('studio-picker-search');
    bool? expanded(Finder group) => tester
        .getSemantics(group)
        .getSemanticsData()
        .flagsCollection
        .isExpanded
        .toBoolOrNull();
    Future<void> tap(Finder item) async {
      await tester.ensureVisible(item);
      await tester.tap(item);
      await tester.pumpAndSettle();
    }

    Future<void> openPicker() async {
      await tap(keyed('studio-slot-0-0'));
      await tap(find.text(t.docStudioVariables));
    }

    await openPicker();
    expect(expanded(buyer), isFalse);
    expect(expanded(payments), isFalse);
    expect(address, findsNothing);
    await tester.showKeyboard(searchBox);
    await tester.sendKeyEvent(LogicalKeyboardKey.tab);
    await tester.sendKeyEvent(LogicalKeyboardKey.enter);
    await tester.pumpAndSettle();
    expect(expanded(buyer), isTrue);
    expect(address, findsOneWidget);
    await tap(payments);
    expect(expanded(buyer), isTrue);
    expect(expanded(payments), isTrue);
    await tap(buyer);
    expect(expanded(buyer), isFalse);

    for (final search in [
      'آدرس خریدار',
      'طرف‌حساب این فاکتور',
      'buyer.address',
    ]) {
      await tester.enterText(searchBox, search);
      await tester.pumpAndSettle();
      expect(address, findsOneWidget);
      final resultHeading = tester.getSemantics(buyer).getSemanticsData();
      expect(resultHeading.flagsCollection.isExpanded.toBoolOrNull(), isTrue);
      expect(resultHeading.headingLevel, 3);
      expect(resultHeading.label, contains(t.docStudioVariableGroupCount(1)));
      expect(payments, findsNothing);
    }
    expect(
      find.text('نشانی ثبت‌شدهٔ طرف‌حساب این فاکتور، در صورت ثبت'),
      findsOneWidget,
    );
    expect(
      find.descendant(of: address, matching: find.text('buyer.address')),
      findsOneWidget,
    );
    await tester.enterText(searchBox, '');
    await tester.pumpAndSettle();
    expect(expanded(buyer), isFalse);
    expect(expanded(payments), isTrue);
    expect(address, findsNothing);

    await tap(find.byTooltip(t.docStudioClose));
    await openPicker();
    expect(expanded(buyer), isFalse);
    expect(expanded(payments), isTrue);
    await tester.enterText(searchBox, 'buyer.address');
    await tester.pumpAndSettle();
    await tap(address);
    await tap(find.text(t.docStudioHtmlTab));
    final source = tester.widget<TextField>(keyed('studio-html-source'));
    expect(source.controller!.text, contains('{{buyer.address}}'));
    expect(tester.takeException(), isNull);
  });

  testWidgets('column group counts only remaining fields in its collection', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1400, 960));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('en'),
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: DocumentStudioPage(
          businessId: 7,
          api: _Api(invoiceSchema: _explicitCatalogSchema),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final t = AppLocalizations.of(
      tester.element(find.byType(DocumentStudioPage)),
    );
    Finder keyed(String id) => find.byKey(ValueKey(id));
    Future<void> tap(Finder item) async {
      await tester.ensureVisible(item);
      await tester.tap(item);
      await tester.pumpAndSettle();
    }

    await tap(keyed('studio-slot-0-0'));
    await tap(find.text(t.docStudioVariables));
    final search = keyed('studio-picker-search');
    await tester.enterText(search, 'lines[].product_code');
    await tester.pumpAndSettle();
    await tap(keyed('studio-field-lines[].product_code'));
    await tap(find.text(t.docStudioAddColumn));
    final lines = keyed('studio-variable-group-row-lines-lines');
    expect(lines, findsOneWidget);
    expect(
      find.descendant(of: lines, matching: find.text('1')),
      findsOneWidget,
    );
    expect(keyed('studio-variable-group-root-buyer'), findsNothing);
    expect(keyed('studio-variable-group-row-payments-payments'), findsNothing);
    expect(keyed('studio-field-lines[].description'), findsNothing);
    await tap(lines);
    expect(keyed('studio-field-lines[].product_code'), findsNothing);
    await tap(keyed('studio-field-lines[].description'));
    await tap(find.text(t.docStudioHtmlTab));
    final source = tester.widget<TextField>(keyed('studio-html-source'));
    expect(
      source.controller!.text,
      contains('lines[].product_code,lines[].description'),
    );
  });

  testWidgets(
    'paper settings reject an empty area and RTL panel controls preserve the sheet',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1400, 960));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      final api = _DraftApi();
      await tester.pumpWidget(
        MaterialApp(
          locale: const Locale('fa'),
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          home: DocumentStudioPage(businessId: 7, api: api),
        ),
      );
      await tester.pumpAndSettle();
      Finder keyed(String id) => find.byKey(ValueKey(id));
      Future<void> tap(Finder item) async {
        await tester.ensureVisible(item);
        await tester.tap(item);
        await tester.pumpAndSettle();
      }

      final t = AppLocalizations.of(
        tester.element(find.byType(DocumentStudioPage)),
      );
      await tap(keyed('studio-paper-settings'));
      await tap(find.text(t.productTaxRoll));
      expect(find.text(t.studioPaperArea('76', '290')), findsOneWidget);
      final right = keyed('studio-paper-margin-right');
      await tester.ensureVisible(right);
      await tester.enterText(right, '۴');
      await tester.pumpAndSettle();
      expect(find.text(t.studioPaperArea('74', '290')), findsOneWidget);
      await tester.enterText(right, '78');
      await tester.pumpAndSettle();
      expect(find.text(t.studioPaperNoArea), findsWidgets);
      await tap(find.widgetWithText(FilledButton, t.apply));
      expect(right, findsOneWidget);
      await tester.ensureVisible(right);
      await tester.enterText(right, '4');
      await tap(find.widgetWithText(FilledButton, t.apply));
      final sheet = keyed('studio-paper');
      expect(tester.getSize(sheet).width, closeTo(80 * studioPixelsPerMm, .01));
      final properties = keyed('studio-resize-properties');
      final start = tester.getCenter(properties).dx;
      await tester.drag(properties, const Offset(70, 0));
      await tester.pumpAndSettle();
      expect(tester.getCenter(properties).dx, greaterThan(start));
      expect(tester.getSize(sheet).width, closeTo(80 * studioPixelsPerMm, .01));
      await tap(properties);
      await tester.sendKeyEvent(LogicalKeyboardKey.home);
      await tester.pumpAndSettle();
      expect(tester.getCenter(properties).dx, closeTo(start, .5));
      await tap(find.byTooltip(t.docStudioUndo));
      expect(
        tester.getSize(sheet).width,
        closeTo(210 * studioPixelsPerMm, .01),
      );
      await tap(find.byTooltip(t.docStudioRedo));
      expect(tester.getSize(sheet).width, closeTo(80 * studioPixelsPerMm, .01));

      await tester.binding.setSurfaceSize(const Size(620, 880));
      await tester.pumpAndSettle();
      final structure = keyed('studio-resize-structure');
      expect(sheet, findsOneWidget);
      expect(properties, findsOneWidget);
      expect(structure, findsNothing);
      await tap(find.byTooltip(t.docStudioToggleStructure));
      expect(structure, findsOneWidget);
      expect(properties, findsNothing);
      expect(tester.takeException(), isNull);
    },
  );

  test('paper participates in block history and saved drafts', () {
    final catalog = StudioCatalog.fromSchema(_schema);
    final document = StudioDocument();
    final legacy = decodeStudioSnapshot(encodeStudioSnapshot(document.current));
    expect(legacy.paper, const StudioPaper());

    const sheet = StudioPaper(
      preset: 'A5',
      landscape: true,
      margins: (top: 12, right: 15, bottom: 10, left: 8),
    );
    document.updatePaper(sheet);
    expect((sheet.width, sheet.height), (210, 148));
    expect((sheet.contentWidth, sheet.contentHeight), (187, 126));
    expect(sheet.pdfSize, 'A5');
    final edited = readStudioBlockHtml(
      '<p>{{invoice.code}} برای {{buyer.name}}</p>',
      document.current,
      catalog,
    );
    document.applyHtmlSnapshot(edited);
    expect(document.current.paper, sheet);
    expect(
      () => readStudioBlockHtml(
        '<style>@page {size: A4}</style><p>{{invoice.code}}</p>',
        edited,
        catalog,
      ),
      throwsA(
        isA<FormatException>().having((e) => e.message, 'message', '@page'),
      ),
    );
    const receipt = StudioPaper(
      preset: '80mm',
      margins: (top: 3, right: 4, bottom: 4, left: 2),
    );
    document.updatePaper(receipt);
    expect(receipt.contentWidth, 74);
    expect(receipt.pdfSize, '80mm');
    expect(document.current.root.children.single, edited.root.children.single);
    document.undo();
    expect(document.current.paper, sheet);
    document.redo();
    expect(document.current.paper, receipt);
    final saved = encodeStudioSnapshot(document.current);
    expect(decodeStudioSnapshot(saved).paper, receipt);
    final paper = saved['paper'] as Map<String, dynamic>;
    expect(
      () => decodeStudioSnapshot({
        ...saved,
        'paper': {
          ...paper,
          'margins_mm': {...receipt.marginsJson, 'left': 76},
        },
      }),
      throwsA(isA<StudioSnapshotException>()),
    );
    const custom = StudioPaper(
      preset: 'customSheet',
      customWidth: 111.5,
      customHeight: 139,
      landscape: true,
      margins: (top: 0, right: 0, bottom: 0, left: 0),
    );
    expect(StudioPaper.fromJson(custom.toJson()), custom);
    expect(custom.pdfSize, '139mm 111.5mm');
  });

  test(
    'style CSS keeps ranges, dividers and inherited device values in block drafts',
    () {
      final catalog = StudioCatalog.fromSchema(_schema);
      final document = StudioDocument();
      const source = '''
<!doctype html><html dir="rtl"><head><style data-studio-responsive>
@media (max-width: 900px) {
  [data-studio-node="1"] { padding-right: 20px; }
}
@media (max-width: 520px) {
  [data-studio-node="1"] { flex-direction: column; gap: 8px; padding-right: 0px; }
  [data-studio-node="3"] { order: -1; }
}
</style></head><body>
<section data-studio-node="1" style="display: flex; flex-direction: row; gap: 16px; border-bottom: 2px solid #126f72; padding: 12px 16px; margin-bottom: 0; border-top-left-radius: 6px; box-shadow: -2px 3px 4px 1px #126f7280">
  <p data-studio-node="2" style="flex: 1 1 0; font-size: 15px; line-height: 1.6">خریدار <span style="font-weight: 700; color: #126f72">{{buyer.name}}</span></p>
  <p data-studio-node="3" style="flex: 1 1 0">فروشنده {{seller.name}}</p>
</section>
<table data-studio-collection="lines" data-studio-columns="lines[].product_name" style="border: 1px double #123456">
  <thead style="border-bottom: 3px solid #111111"></thead>
  <tbody style="border-bottom: 1px dashed #222222"></tbody>
</table>
</body></html>
''';
      final first = readStudioBlockHtml(source, document.current, catalog);
      document.applyHtmlSnapshot(first);
      final section = first.nodes[1]!;
      expect(section.paint.length(StudioPaintKey.borderBottom), 2);
      expect(section.paint.length(StudioPaintKey.borderTop), isNull);
      expect(section.paint.length(StudioPaintKey.marginBottom), 0);
      expect(section.paint.length(StudioPaintKey.paddingTop), 12);
      expect(section.paint.length(StudioPaintKey.paddingRight), 16);
      expect(section.paint.length(StudioPaintKey.shadowX), -2);
      expect(
        section
            .paintAt(StudioViewport.mobile)
            .length(StudioPaintKey.paddingRight),
        0,
      );
      expect(first.nodes[3]!.order(StudioViewport.desktop), isNull);
      expect(first.nodes[3]!.order(StudioViewport.mobile), -1);
      expect(
        first.nodes[2]!.marks.single.style.get<int>(StudioPaintKey.weight),
        700,
      );
      final table = first.nodes[4]!;
      expect(
        table.table
            .cell('header', table.columns.single, 0)
            .length(StudioPaintKey.borderBottom),
        3,
      );
      expect(
        table.table
            .cell('body', table.columns.single, 0)
            .get<String>(StudioPaintKey.borderBottomStyle),
        'dashed',
      );

      document.update(
        section.copyWith(
          paint: section.paint.set(StudioPaintKey.paddingRight, 24),
        ),
      );
      final html = studioBlockHtml(document.current, rtl: true);
      expect(html, contains('padding-right: 24px'));
      expect(html, contains('{{buyer.name}}'));
      expect(html, isNot(contains('base64')));
      final changed = html
          .replaceFirst('border-bottom-width: 2px', 'border-bottom-width: 3px')
          .replaceFirst('font-weight: 700', 'font-weight: 400')
          .replaceFirst('gap: 8px', 'gap: 10px');
      final updated = readStudioBlockHtml(changed, document.current, catalog);
      document.applyHtmlSnapshot(updated);
      expect(updated.nodes[1]!.paint.length(StudioPaintKey.borderBottom), 3);
      expect(updated.nodes[1]!.style(StudioViewport.desktop).gap, 16);
      expect(updated.nodes[1]!.style(StudioViewport.mobile).gap, 10);
      expect(
        updated.nodes[2]!.marks.single.style.get<int>(StudioPaintKey.weight),
        400,
      );
      document.undo();
      expect(
        document.current.nodes[1]!.paint.length(StudioPaintKey.borderBottom),
        2,
      );
      document.redo();
      expect(
        document.current.nodes[1]!.paint.length(StudioPaintKey.borderBottom),
        3,
      );
      final resetSpacing = updated.nodes[1]!.copyWith(
        spacing: {
          StudioViewport.tablet:
              updated.nodes[1]!.spacing[StudioViewport.tablet]!,
        },
      );
      expect(
        resetSpacing
            .paintAt(StudioViewport.mobile)
            .length(StudioPaintKey.paddingRight),
        20,
      );
      final reopened = decodeStudioSnapshot(encodeStudioSnapshot(updated));
      expect(
        studioBlockHtml(reopened, rtl: true),
        studioBlockHtml(updated, rtl: true),
      );
      expect(
        () => readStudioBlockHtml(
          changed.replaceFirst('margin-bottom: 0px', 'position: fixed'),
          document.current,
          catalog,
        ),
        throwsA(
          isA<FormatException>().having(
            (e) => e.message,
            'description',
            contains('#1 <section> position'),
          ),
        ),
      );
      expect(document.current.nodes[2]!.text, 'خریدار {{buyer.name}}');
    },
  );

  test(
    'HTML edits keep existing block identity, table bindings and device overrides',
    () {
      final catalog = StudioCatalog.fromSchema(_schema);
      final original = StudioSnapshot({
        0: StudioNode(0, StudioKind.column, children: [1, 2]),
        1: StudioNode(
          1,
          StudioKind.text,
          text: '{{invoice.code}}',
          overrides: {
            StudioViewport.mobile: (
              layout: null,
              width: 75,
              gap: null,
              fontSize: null,
            ),
          },
        ),
        2: StudioNode(
          2,
          StudioKind.table,
          collection: 'lines',
          columns: ['lines[].product_name', 'lines[].quantity'],
          table: const StudioTableDesign(footerField: 'invoice.code'),
        ),
      }, 1);
      final source = studioBlockHtml(original, rtl: true);
      final edited = source
          .replaceFirst('{{invoice.code}}', 'شماره {{invoice.code}}')
          .replaceFirst('width: 100%', 'width: 80%; color: #126f72');
      final snapshot = readStudioBlockHtml(edited, original, catalog);
      expect(snapshot.selection, 1);
      expect(snapshot.nodes[1]!.text, 'شماره {{invoice.code}}');
      expect(snapshot.nodes[1]!.width, 80);
      expect(snapshot.nodes[1]!.style(StudioViewport.mobile).width, 75);
      expect(snapshot.nodes[1]!.paint.values[StudioPaintKey.color], '#126f72');
      expect(snapshot.nodes[2]!.columns, original.nodes[2]!.columns);
      expect(snapshot.nodes[2]!.table.footerField, 'invoice.code');
      expect(
        studioBlockHtml(snapshot, rtl: true),
        contains('شماره {{invoice.code}}'),
      );
      expect(
        () => readStudioBlockHtml(
          '$edited<script>example()</script>',
          original,
          catalog,
        ),
        throwsFormatException,
      );
    },
  );

  testWidgets('edits one block draft from HTML and the variable picker', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1400, 960));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final t = lookupAppLocalizations(const Locale('en'));
    final api = _DraftApi()..failFirst = false;
    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: DocumentStudioPage(businessId: 7, api: api),
      ),
    );
    await tester.pumpAndSettle();
    Future<void> tap(Finder finder) async {
      await tester.tap(finder);
      await tester.pumpAndSettle();
    }

    final code = find.widgetWithText(Tab, t.docStudioHtmlTab);
    final design = find.widgetWithText(Tab, t.docStudioDesignTab);
    final field = find.byKey(const ValueKey('studio-html-source'));
    String source() => tester.widget<TextField>(field).controller!.text;
    Finder at(String id) => find.bySemanticsIdentifier(id);
    const html =
        '<section style="display: flex; flex-direction: row; gap: 12px">'
        '<p style="width: 50%">Invoice {{invoice.code}}</p></section>';
    await tap(code);
    expect(tester.widget<TextField>(field).readOnly, isFalse);
    await tester.enterText(field, html);
    await tester.pumpAndSettle();
    await tap(design);
    expect(find.text('Invoice INV-1001'), findsWidgets);
    expect(at('studio-node-2'), findsOneWidget);
    expect(find.byType(StudioHtmlFrame), findsNothing);

    await tap(at('studio-slot-1-1'));
    await tap(at('studio-add-text'));
    await tap(at('studio-tree-3'));
    await tap(at('studio-edit-3'));
    final edit = at('studio-text-3');
    await tester.enterText(edit, 'Customer: ');
    await tap(find.text(t.docStudioInsertVariable));
    await tester.enterText(at('studio-picker-search'), 'buyer.name');
    await tester.pumpAndSettle();
    await tap(at('studio-field-buyer.name'));
    await tap(find.text(t.docStudioDone));
    expect(find.text('Customer: Sample buyer'), findsWidgets);
    await tap(code);
    final unified = source();
    expect(unified, contains('Invoice {{invoice.code}}'));
    expect(unified, contains('Customer: {{buyer.name}}'));
    expect(unified, contains('gap: 12px'));
    await tester.enterText(
      field,
      unified.replaceFirst('Invoice ', 'Invoice number '),
    );
    await tester.pumpAndSettle();
    await tap(find.text(t.apply));
    expect(at('studio-tree-3'), findsOneWidget);
    expect(find.text('Invoice number INV-1001'), findsWidgets);
    await tap(find.byTooltip(t.docStudioUndo));
    expect(find.text('Invoice INV-1001'), findsWidgets);
    await tap(find.byTooltip(t.docStudioRedo));
    expect(find.text('Invoice number INV-1001'), findsWidgets);

    await tap(code);
    final supported = source();
    const unsupported = '<script>example()</script>';
    await tester.enterText(field, '$supported$unsupported');
    await tester.pumpAndSettle();
    await tap(design);
    expect(source(), endsWith(unsupported));
    expect(find.text(t.docStudioInvalidDesign), findsOneWidget);
    await tap(find.widgetWithText(TextButton, t.cancel));
    expect(source(), supported);

    final save = find.text(t.docStudioSaveDesign);
    await tap(save);
    await tester.enterText(find.byType(TextFormField), 'Shared invoice');
    await tester.pump();
    await tap(save.last);
    final stored = api.stored?['design'] as Map;
    expect(stored['schema_version'], 1);
    expect(stored.containsKey('html_source'), isFalse);
    expect(
      (stored['nodes'] as List).map((value) => value['text']),
      containsAll([
        'Invoice number {{invoice.code}}',
        'Customer: {{buyer.name}}',
      ]),
    );
    await tap(find.text(t.docStudioNewDesign));
    await tap(find.text(t.docStudioOpenSaved));
    await tap(find.text('Shared invoice'));
    expect(source(), supported);
    await tap(design);
    expect(at('studio-slot-1-2'), findsOneWidget);
    expect(find.text('Customer: Sample buyer'), findsWidgets);
  });

  testWidgets(
    'opens a legacy HTML draft and applies supported code to its block canvas',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1400, 960));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      final t = lookupAppLocalizations(const Locale('en'));
      const source = '<p>Legacy {{invoice.code}}</p>';
      const font =
          '@font-face{font-family:StudioVazirmatn;font-weight:400;'
          'src:url(data:font/ttf;base64,AA==) format("truetype");}';
      final api = _DraftApi()
        ..stored = {
          'id': 17,
          'version': 1,
          'name': 'Legacy draft',
          'design': {
            'schema_version': 2,
            'nodes': [
              {'id': 0, 'kind': 'column'},
            ],
            'html_source': '<style>$font\n</style>$source',
            'mode': 'html',
          },
        };
      await tester.pumpWidget(
        MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: DocumentStudioPage(businessId: 7, api: api),
        ),
      );
      await tester.pumpAndSettle();
      Future<void> tap(Finder finder) async {
        await tester.tap(finder);
        await tester.pumpAndSettle();
      }

      await tap(find.text(t.docStudioOpenSaved));
      await tap(find.text('Legacy draft'));
      expect(find.byType(StudioHtmlFrame), findsOneWidget);
      expect(
        tester.widget<StudioHtmlFrame>(find.byType(StudioHtmlFrame)).html,
        contains(font),
      );
      expect(
        studioLegacyHtmlForEditing('<style>$font\np{color:red}</style>'),
        '<style>p{color:red}</style>',
      );
      await tap(find.widgetWithText(Tab, t.docStudioHtmlTab));
      expect(
        tester
            .widget<TextField>(find.byKey(const ValueKey('studio-html-source')))
            .controller!
            .text,
        source,
      );
      await tap(find.text(t.apply));
      expect(find.byType(StudioHtmlFrame), findsNothing);
      expect(find.text('Legacy INV-1001'), findsWidgets);
      expect(find.bySemanticsIdentifier('studio-slot-0-1'), findsOneWidget);
    },
  );

  testWidgets(
    'keeps unsaved work on failed and stale saves and opens a saved design',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1400, 960));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      final t = lookupAppLocalizations(const Locale('en'));
      final api = _DraftApi();
      await tester.pumpWidget(
        MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: DocumentStudioPage(businessId: 7, api: api),
        ),
      );
      await tester.pumpAndSettle();
      Future<void> tap(Finder finder) async {
        await tester.tap(finder);
        await tester.pumpAndSettle();
      }

      await tap(find.byTooltip(t.docStudioSuggested));
      final node = find.bySemanticsIdentifier('studio-tree-1');
      final save = find.text(t.docStudioSaveDesign);
      Future<void> saveNamed({required bool fill}) async {
        await tap(save);
        final name = find.descendant(
          of: find.byType(AlertDialog),
          matching: find.byType(TextFormField),
        );
        if (fill) {
          await tester.enterText(name, 'نمونهٔ ذخیرهٔ ۳');
          await tester.pump();
        } else {
          expect(find.text('نمونهٔ ذخیرهٔ ۳'), findsOneWidget);
        }
        await tap(save.last);
      }

      await saveNamed(fill: true);
      expect(find.text(t.docStudioSaveFailed), findsOneWidget);
      expect(node, findsOneWidget);
      await saveNamed(fill: false);
      expect(api.requestIds.length, 2);
      expect(api.requestIds.toSet(), hasLength(1));
      await tap(find.text(t.docStudioNewDesign));
      expect(node, findsNothing);
      await tap(find.text(t.docStudioOpenSaved));
      await tap(find.text('نمونهٔ ذخیرهٔ ۳'));
      expect(node, findsOneWidget);
      await tap(find.byTooltip(t.docStudioSuggested));
      await tap(save);
      expect(find.text(t.docStudioSaveConflict), findsOneWidget);
      expect(find.bySemanticsIdentifier('studio-tree-8'), findsOneWidget);
      await tap(find.text(t.docStudioOpenSaved));
      await tap(find.text('نمونهٔ ذخیرهٔ ۳').last);
      expect(find.text(t.docStudioDiscardQuestion), findsOneWidget);
      await tap(find.text(t.cancel));
      expect(find.bySemanticsIdentifier('studio-tree-8'), findsOneWidget);
    },
  );

  testWidgets(
    'saves editable invoice examples with independent paper profiles',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1500, 960));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      final t = lookupAppLocalizations(const Locale('fa'));
      final api = _DraftApi(invoiceSchema: _explicitCatalogSchema)
        ..failFirst = false;
      await tester.pumpWidget(
        MaterialApp(
          locale: const Locale('fa'),
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: DocumentStudioPage(businessId: 7, api: api),
        ),
      );
      await tester.pumpAndSettle();
      expect(t.studioRealPreview, 'پیش‌نمایش فاکتور واقعی');
      expect(
        lookupAppLocalizations(const Locale('en')).studioRealPreview,
        'Preview real invoice',
      );

      Future<void> tap(Finder finder) async {
        await tester.tap(finder);
        await tester.pumpAndSettle();
      }

      Future<StudioSnapshot> saveExample(String example) async {
        await tap(find.text(t.docStudioSample));
        await tap(find.text(t.studioRealExamples));
        await tap(find.text(example));
        final save = find.text(t.docStudioSaveDesign);
        await tap(save);
        await tester.enterText(
          find.descendant(
            of: find.byType(AlertDialog),
            matching: find.byType(TextFormField),
          ),
          example,
        );
        await tester.pump();
        await tap(save.last);
        return decodeStudioSnapshot(api.stored!['design']);
      }

      final sheet = await saveExample(t.studioRealExampleSheet);
      final receipt = await saveExample(t.studioRealExampleRoll);
      expect(sheet.paper.preset, 'A4');
      expect(receipt.paper.preset, '80mm');
      expect(sheet.paper.margins, studioSheetMargins);
      expect(receipt.paper.margins, studioRollMargins);
      expect(
        sheet.nodes[1]!.style(StudioViewport.mobile).layout,
        StudioKind.column,
      );
      for (final design in [sheet, receipt]) {
        expect(design.nodes[5]!.text, contains('{{buyer.address}}'));
        expect(
          design.nodes[6]!.table.footerField,
          'invoice.final_payable_total',
        );
        expect(design.nodes[8]!.columns, contains('payments[].total_amount'));
      }
    },
  );

  testWidgets('keeps the canvas and undo history scoped to the report', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1400, 960));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final t = lookupAppLocalizations(const Locale('en'));
    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: DocumentStudioPage(businessId: 7, api: _Api()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byTooltip(t.studioRealSampleHint), findsOneWidget);
    await tester.tap(find.byTooltip(t.docStudioSuggested));
    await tester.pumpAndSettle();
    expect(find.bySemanticsIdentifier('studio-tree-1'), findsOneWidget);

    Future<void> switchScope(String current, String target) async {
      await tester.tap(find.text(current));
      await tester.pumpAndSettle();
      await tester.tap(find.text(target).last);
      await tester.pumpAndSettle();
    }

    await switchScope('Invoice detail', 'Document detail');
    expect(find.bySemanticsIdentifier('studio-tree-1'), findsNothing);
    expect(
      tester
          .widget<IconButton>(find.widgetWithIcon(IconButton, Icons.undo))
          .onPressed,
      isNull,
    );
    await switchScope('Document detail', 'Invoice detail');
    expect(find.bySemanticsIdentifier('studio-tree-1'), findsOneWidget);
    expect(
      tester
          .widget<IconButton>(find.widgetWithIcon(IconButton, Icons.undo))
          .onPressed,
      isNotNull,
    );
  });

  testWidgets('renders the Persian studio and variable picker in RTL', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1400, 960));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('fa'),
        theme: AppTheme.buildFromSeed(
          isDark: false,
          locale: const Locale('fa'),
          seed: const Color(0xff126f72),
        ),
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: DocumentStudioPage(businessId: 7, api: _Api()),
      ),
    );
    await tester.pumpAndSettle();
    final title = find.text('استودیوی طراحی سند');
    expect(title, findsOneWidget);
    expect(tester.widget<Text>(title).style!.color, Colors.white);
    expect(Directionality.of(tester.element(title)), TextDirection.rtl);
    await tester.tap(find.byKey(const ValueKey('studio-slot-0-0')));
    await tester.pumpAndSettle();
    final t = AppLocalizations.of(tester.element(title));
    await tester.tap(find.text(t.docStudioVariables));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const ValueKey('studio-picker-search')),
      'نام خریدار',
    );
    await tester.pumpAndSettle();
    expect(find.text('نام خریدار'), findsWidgets);
    expect(
      find.byKey(const ValueKey('studio-field-buyer.name')),
      findsOneWidget,
    );
    await tester.tap(find.byKey(const ValueKey('studio-field-buyer.name')));
    await tester.pumpAndSettle();
    expect(find.text('تایپوگرافی'), findsOneWidget);
    final mouse = await tester.createGesture(
      kind: PointerDeviceKind.mouse,
      buttons: kSecondaryMouseButton,
    );
    await mouse.down(
      tester.getCenter(find.bySemanticsIdentifier('studio-tree-1')),
    );
    await mouse.up();
    await tester.pumpAndSettle();
    expect(find.text('کپی المان'), findsOneWidget);
  });

  test(
    'moves and duplicates subtrees transactionally with stable identifiers',
    () {
      final doc = StudioDocument();
      final span = doc.insert((
        parent: 0,
        index: 0,
      ), StudioNode(0, StudioKind.row))!;
      final left = doc.insert((
        parent: span,
        index: 0,
      ), StudioNode(0, StudioKind.column))!;
      final right = doc.insert((
        parent: span,
        index: 1,
      ), StudioNode(0, StudioKind.grid))!;
      final first = doc.insert((
        parent: left,
        index: 0,
      ), StudioNode(0, StudioKind.image))!;
      final second = doc.insert((
        parent: left,
        index: 1,
      ), StudioNode(0, StudioKind.text))!;
      expect(doc.move(span, (parent: left, index: 0)), isFalse);
      expect(doc.move(first, (parent: left, index: 1)), isFalse);
      expect(doc.move(first, (parent: left, index: 2)), isTrue);
      expect(doc.current.nodes[left]!.children, [second, first]);
      expect(doc.move(first, (parent: right, index: 0)), isTrue);
      expect(doc.current.selection, first);
      expect(doc.current.nodes[right]!.children, [first]);

      doc.undo();
      expect(doc.current.nodes[left]!.children, [second, first]);
      doc.redo();
      final cloned = doc.duplicate(right)!;
      final duplicate = doc.current.nodes[cloned]!.children.single;
      expect(duplicate, isNot(first));
      expect(doc.current.root.children, [span]);
      expect(doc.current.nodes[span]!.children, [left, right, cloned]);
      doc.remove(right);
      expect(doc.current.nodes[first], isNull);
      expect(doc.current.nodes[duplicate]!.kind, StudioKind.image);
      doc.undo();
      expect(doc.current.nodes[first]!.id, first);
    },
  );

  test(
    'dispatches catalog bindings and leaves user text literal in preview and PDF',
    () {
      final catalog = StudioCatalog.fromSchema(_schema);
      expect(catalog.fields['lines[].quantity']!.collection, 'lines');
      expect(
        catalog.image('business_logo_data_uri'),
        startsWith('data:image/png;base64,'),
      );
      final doc = StudioDocument();
      final text = insertStudioToken('A: ! B: .', 3, 3, 'invoice.code');
      expect(text, 'A: {{invoice.code}}! B: .');
      doc.insert(
        (parent: 0, index: 0),
        StudioNode(
          0,
          StudioKind.text,
          text: '$text {{buyer.name}} {{7*7}} <b>',
        ),
      );
      doc.insert(
        (parent: 0, index: 1),
        StudioNode(
          0,
          StudioKind.table,
          collection: 'lines',
          columns: ['lines[].product_name'],
        ),
      );
      final html = studioOutput(
        design: doc.current,
        catalog: catalog,
        rtl: true,
        title: 'Preview',
        fieldLabel: (id) => id,
        noRows: '',
        noImage: '',
        browser: true,
      );
      expect(html, contains('A: INV-1001! B: . Sample buyer'));
      expect(html, contains('&#123;&#123;7*7&#125;&#125; &lt;b&gt;'));
      expect(html, contains('<td>Sample item</td>'));
      final tab = studioPreviewTab(
        content: html,
        title: 'Preview',
        desktop: 'Desktop',
        mobile: 'Mobile',
        rtl: true,
      );
      expect(tab, contains('sandbox=""'));
      expect(tab, contains('390px'));
    },
  );

  test('resolves responsive values and commits paired widths together', () {
    final doc = StudioDocument();
    final row = doc.insert((
      parent: 0,
      index: 0,
    ), StudioNode(0, StudioKind.row))!;
    final a = doc.insert((
      parent: row,
      index: 0,
    ), StudioNode(0, StudioKind.column))!;
    final b = doc.insert((
      parent: row,
      index: 1,
    ), StudioNode(0, StudioKind.column))!;
    doc.resizePair(a, b, StudioViewport.tablet, 68);
    expect(doc.current.nodes[a]!.style(StudioViewport.mobile).width, 68);
    expect(doc.current.nodes[b]!.style(StudioViewport.desktop).width, 100);
    expect(doc.current.nodes[b]!.style(StudioViewport.tablet).width, 32);
    doc.undo();
    expect(doc.current.nodes[a]!.style(StudioViewport.tablet).width, 100);
    expect(doc.current.nodes[b]!.style(StudioViewport.tablet).width, 100);
    doc.redo();
    final section = doc.current.nodes[row]!
        .withSetting(StudioViewport.tablet, StudioProperty.gap, 18)
        .withSetting(
          StudioViewport.mobile,
          StudioProperty.layout,
          StudioKind.column,
        )
        .withSetting(StudioViewport.mobile, StudioProperty.gap, 4);
    expect(section.style(StudioViewport.desktop).layout, StudioKind.row);
    expect(section.style(StudioViewport.mobile).layout, StudioKind.column);
    expect(
      section.source(StudioViewport.mobile, StudioProperty.gap),
      StudioViewport.mobile,
    );
    final inherited = section.withSetting(
      StudioViewport.mobile,
      StudioProperty.gap,
      null,
    );
    expect(inherited.style(StudioViewport.mobile).gap, 18);
    expect(
      inherited.source(StudioViewport.mobile, StudioProperty.gap),
      StudioViewport.tablet,
    );
    expect(inherited.style(StudioViewport.mobile).layout, StudioKind.column);
    doc.update(inherited);
    String output({required bool browser}) => studioOutput(
      design: doc.current,
      catalog: StudioCatalog.fromSchema(_schema),
      rtl: false,
      title: '',
      fieldLabel: (id) => id,
      noRows: '',
      noImage: '',
      browser: browser,
    );
    expect(output(browser: true), contains('--mobile-axis:column;'));
    expect(output(browser: true), contains('--mobile-gap:18;'));
    expect(output(browser: false), contains('studio-layout studio-row'));
    expect(output(browser: false), isNot(contains('--mobile-axis')));
  });

  testWidgets(
    'a two-column invoice shares picker, canvas, drag and tree selection',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1500, 1000));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      final t = lookupAppLocalizations(const Locale('en'));
      await tester.pumpWidget(
        MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: DocumentStudioPage(businessId: 7, api: _Api()),
        ),
      );
      await tester.pumpAndSettle();

      Finder at(String key) => find.byKey(ValueKey(key));
      Future<void> tap(Finder finder) async {
        await tester.tap(finder);
        await tester.pumpAndSettle();
      }

      Future<void> add(String slot, String kind) async {
        await tap(at('studio-slot-$slot'));
        await tap(at('studio-add-$kind'));
      }

      Future<void> field(String path, {String? slot}) async {
        if (slot != null) {
          await tap(at('studio-slot-$slot'));
          await tap(find.text(t.docStudioVariables));
        }
        await tester.enterText(at('studio-picker-search'), path);
        await tester.pumpAndSettle();
        await tap(at('studio-field-$path'));
      }

      expect(find.text(t.docStudioEmptyCanvas), findsOneWidget);
      await tap(at('studio-slot-0-0'));
      await tap(find.byTooltip(t.docStudioClose));
      expect(find.text(t.docStudioEmptyCanvas), findsOneWidget);
      await add('0-0', 'row');
      await add('1-0', 'column');
      await add('1-1', 'column');
      await field('business_logo_data_uri', slot: '2-0');
      await field('seller.name', slot: '2-1');
      await field('invoice.code', slot: '3-0');
      await field('buyer.name', slot: '3-1');
      expect(
        find.descendant(of: at('studio-node-2'), matching: at('studio-node-4')),
        findsOneWidget,
      );

      await tap(at('studio-tree-2'));
      final oldWidth = tester.getSize(at('studio-node-2')).width;
      expect(find.text('50'), findsOneWidget);
      final boundary = tester.getCenter(at('studio-resize-1'));
      final resize = await tester.startGesture(
        boundary,
        kind: PointerDeviceKind.mouse,
      );
      await resize.moveBy(const Offset(90, 0));
      await tester.pump();
      final currentWidth = tester.getSize(at('studio-node-2')).width;
      final otherWidth = tester.getSize(at('studio-node-3')).width;
      expect(currentWidth, greaterThan(oldWidth));
      final percentage = (100 * currentWidth / (currentWidth + otherWidth))
          .round();
      expect(find.text('$percentage'), findsOneWidget);
      await resize.up();
      await tester.pumpAndSettle();
      final resizedWidth = tester.getSize(at('studio-node-2')).width;
      await tap(find.byTooltip(t.docStudioUndo));
      expect(tester.getSize(at('studio-node-2')).width, oldWidth);
      await tap(find.byTooltip(t.docStudioRedo));
      expect(tester.getSize(at('studio-node-2')).width, resizedWidth);

      await tap(at('studio-tree-4'));

      final drag = await tester.startGesture(
        tester.getCenter(at('studio-drag-4')),
        kind: PointerDeviceKind.mouse,
      );
      await drag.moveBy(const Offset(30, 0));
      await tester.pump();
      await drag.moveTo(tester.getCenter(at('studio-slot-3-0')));
      await tester.pump(const Duration(milliseconds: 150));
      await drag.up();
      await tester.pumpAndSettle();
      expect(
        find.descendant(of: at('studio-node-3'), matching: at('studio-node-4')),
        findsOneWidget,
      );
      await tap(at('studio-tree-4'));
      expect(tester.widget<ListTile>(at('studio-tree-4')).selected, isTrue);
      await tap(find.byTooltip(t.docStudioUndo));
      expect(
        find.descendant(of: at('studio-node-2'), matching: at('studio-node-4')),
        findsOneWidget,
      );
      expect(tester.widget<ListTile>(at('studio-tree-4')).selected, isTrue);
      await tap(find.byTooltip(t.docStudioRedo));
      expect(
        find.descendant(of: at('studio-node-3'), matching: at('studio-node-4')),
        findsOneWidget,
      );
      await tap(find.byTooltip(t.docStudioUndo));

      await add('3-1', 'text');
      expect(tester.widget<ListTile>(at('studio-tree-8')).selected, isTrue);
      final editButton = at('studio-edit-8');
      await tester.ensureVisible(editButton);
      await tester.pumpAndSettle();
      expect(editButton.hitTestable(), findsOneWidget);
      await tester.tap(editButton, kind: PointerDeviceKind.mouse);
      await tester.pumpAndSettle();
      expect(tester.widget<ListTile>(at('studio-tree-8')).selected, isTrue);
      final edit = at('studio-text-8');
      expect(edit, findsOneWidget);
      await tester.enterText(edit, 'Ref:  / ');
      final controller = tester.widget<TextField>(edit).controller!;
      controller.selection = const TextSelection.collapsed(offset: 5);
      await tap(find.text(t.docStudioInsertVariable));
      expect(
        tester.widget<TextField>(edit).focusNode!.canRequestFocus,
        isFalse,
      );
      expect(
        tester
            .widget<TextField>(at('studio-picker-search'))
            .focusNode!
            .hasFocus,
        isTrue,
      );
      await tap(find.byTooltip(t.docStudioClose));
      expect(controller.selection, const TextSelection.collapsed(offset: 5));
      expect(tester.widget<TextField>(edit).focusNode!.hasFocus, isTrue);
      await tap(find.text(t.docStudioInsertVariable));
      await field('invoice.code');
      expect(controller.text, 'Ref: {{invoice.code}} / ');
      controller.selection = TextSelection.collapsed(
        offset: controller.text.length,
      );
      await tap(find.text(t.docStudioInsertVariable));
      await field('buyer.name');
      await tap(find.text(t.docStudioDone));
      expect(find.text('Ref: INV-1001 / Sample buyer'), findsWidgets);

      final selectedText = find.text(t.studioDesignSelection);
      await tester.ensureVisible(selectedText);
      await tap(selectedText);
      final inlineTarget = at('studio-inline-target');
      await tester.ensureVisible(inlineTarget);
      await tap(inlineTarget);
      await tap(find.text('1. ${t.docStudioInvoiceNumber}').last);
      expect(tester.takeException(), isNull);
      expect(at('studio-style-weight'), findsOneWidget);

      await tap(find.byTooltip(t.docStudioUndo));
      expect(find.text('Ref: INV-1001 / Sample buyer'), findsNothing);
      await tap(find.byTooltip(t.docStudioRedo));
      expect(find.text('Ref: INV-1001 / Sample buyer'), findsWidgets);

      await tap(at('studio-tree-1'));
      await tap(at('studio-viewport-mobile'));
      expect(find.text(t.docStudioSource(t.docStudioDesktop)), findsWidgets);
      await tap(at('studio-layout'));
      await tap(find.text(t.docStudioColumn).last);
      expect(
        tester.getTopLeft(at('studio-node-3')).dy,
        greaterThan(tester.getTopLeft(at('studio-node-2')).dy),
      );
      expect(at('studio-reset-layout'), findsOneWidget);
      await tap(at('studio-reset-layout'));
      expect(
        tester.getTopLeft(at('studio-node-3')).dy,
        tester.getTopLeft(at('studio-node-2')).dy,
      );

      await tap(at('studio-viewport-desktop'));
      await tester.tap(
        at('studio-tree-4'),
        kind: PointerDeviceKind.mouse,
        buttons: kSecondaryMouseButton,
      );
      await tester.pumpAndSettle();
      await tap(find.text(t.studioDesignCopy));
      await tester.tap(
        at('studio-tree-3'),
        kind: PointerDeviceKind.mouse,
        buttons: kSecondaryMouseButton,
      );
      await tester.pumpAndSettle();
      await tap(find.text(t.studioDesignPasteInside));
      expect(
        find.descendant(of: at('studio-node-3'), matching: at('studio-node-9')),
        findsOneWidget,
      );
      await tap(find.byTooltip(t.docStudioUndo));
      expect(at('studio-node-9'), findsNothing);

      await tap(find.byTooltip(t.docStudioToggleStructure).first);
      expect(find.text(t.docStudioStructure), findsNothing);
      await tap(find.byTooltip(t.docStudioToggleProperties).first);
      expect(find.text(t.docStudioProperties), findsNothing);
    },
  );
}
