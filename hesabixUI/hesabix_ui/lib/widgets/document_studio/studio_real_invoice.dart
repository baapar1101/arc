part of 'document_studio_page.dart';

enum _InvoiceStudioAction { example, realPreview }

extension _StudioRealInvoice on _DocumentStudioPageState {
  bool get _invoiceScope =>
      _scope?.module == 'invoices' &&
      (_scope?.subtype == 'detail' || _scope?.subtype == 'receipt');

  Widget _invoiceOutputMenu({required bool ready}) =>
      PopupMenuButton<_InvoiceStudioAction>(
        enabled: _pick == null && !_persistenceBusy,
        tooltip: _t.studioRealSampleHint,
        onSelected: (action) => switch (action) {
          _InvoiceStudioAction.example => _invoiceExample(),
          _InvoiceStudioAction.realPreview => _realInvoice(),
        },
        itemBuilder: (_) => [
          PopupMenuItem(
            value: _InvoiceStudioAction.example,
            child: Text(_t.studioRealExamples),
          ),
          PopupMenuItem(
            enabled: ready && kIsWeb,
            value: _InvoiceStudioAction.realPreview,
            child: Text(_t.studioRealPreview),
          ),
        ],
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: _studioSelected,
            borderRadius: BorderRadius.circular(4),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 5, horizontal: 5),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  _t.docStudioSample,
                  style: const TextStyle(fontSize: 11, color: _studioAccent),
                ),
                const Icon(
                  Icons.arrow_drop_down,
                  size: 12,
                  color: _studioAccent,
                ),
              ],
            ),
          ),
        ),
      );

  Future<void> _invoiceExample() async {
    final scope = _scope!;
    final roll = await showDialog<bool>(
      context: context,
      builder: (context) => SimpleDialog(
        title: Text(_t.studioRealExamples),
        children: [
          SimpleDialogOption(
            onPressed: () => Navigator.pop(context, false),
            child: Text(_t.studioRealExampleSheet),
          ),
          SimpleDialogOption(
            onPressed: () => Navigator.pop(context, true),
            child: Text(_t.studioRealExampleRoll),
          ),
        ],
      ),
    );
    if (!mounted || roll == null || scope != _scope) return;
    if (_draft.dirty && !await _confirmDiscard()) return;
    if (!mounted || scope != _scope) return;
    _replaceDraft(
      scope,
      _StudioDraft(
        content: (
          snapshot: _invoiceExampleSnapshot(roll: roll),
          htmlSource: null,
          useHtml: false,
        ),
      ),
    );
    _tabs.animateTo(0);
  }

  StudioSnapshot _invoiceExampleSnapshot({required bool roll}) {
    StudioNode text(int id, String text, {bool bold = false, int? size}) =>
        StudioNode(
          id,
          StudioKind.text,
          text: text,
          fontSize: size ?? (roll ? 11 : 14),
          alignment: id == 10 ? StudioAlignment.center : StudioAlignment.start,
          paint: bold
              ? const StudioPaint().set(StudioPaintKey.weight, 700)
              : const StudioPaint(),
        );
    StudioNode table(int id, String collection, List<String> keys) =>
        StudioNode(
          id,
          StudioKind.table,
          collection: collection,
          columns: keys.map((key) => '$collection[].$key').toList(),
          fontSize: roll ? 10 : 13,
          table: StudioTableDesign(
            styles: {
              'header': const StudioPaint().set(StudioPaintKey.weight, 700),
              'column:$collection[].${keys.first}': const StudioPaint().set(
                StudioPaintKey.columnWidth,
                3,
              ),
            },
            cellPatterns: {
              'empty': _t.docStudioNoRows,
              if (id == 6)
                'lines[].product_name':
                    '{{lines[].product_name}}\n{{lines[].product_code}}',
            },
            footerField: id == 6 ? 'invoice.final_payable_total' : '',
          ),
          formats: {
            for (final key in keys.skip(1))
              '$collection[].$key': const StudioValueFormat(),
            if (id == 6)
              'invoice.final_payable_total': const StudioValueFormat(),
          },
        );
    return StudioSnapshot(
      {
        0: StudioNode(
          0,
          StudioKind.column,
          gap: roll ? 5 : 12,
          children: [10, 1, 5, 6, 7, 8, 11, 9],
        ),
        10: text(10, '{{seller.name}}', bold: true, size: roll ? 15 : 23),
        1: StudioNode(
          1,
          roll ? StudioKind.column : StudioKind.row,
          children: [2, 4],
          overrides: roll
              ? const {}
              : {
                  StudioViewport.mobile: (
                    layout: StudioKind.column,
                    width: null,
                    gap: null,
                    fontSize: null,
                  ),
                },
        ),
        2: text(2, '${_field('invoice.code')}  {{invoice.code}}'),
        4: text(
          4,
          Directionality.of(context) == TextDirection.rtl
              ? '{{invoice_date_jalali}}'
              : '{{invoice_date_gregorian}}',
        ),
        5: StudioNode(
          5,
          StudioKind.text,
          text: '${_field('buyer.name')}  {{buyer.name}}\n{{buyer.address}}',
          fontSize: roll ? 11 : 14,
          formats: const {'buyer.address': StudioValueFormat(hideEmpty: true)},
        ),
        6: table(6, 'lines', [
          'product_name',
          'quantity',
          if (!roll) 'discount',
          if (!roll) 'tax_amount',
          'line_total',
        ]),
        7: text(
          7,
          '${_field('invoice.discount_total')}  {{invoice.discount_total}}\n'
          '${_field('invoice.tax_total')}  {{invoice.tax_total}}',
        ),
        8: table(8, 'payments', ['methods', 'total_amount']),
        11: text(
          11,
          '${_field('customer_balance_info.current_balance')}  '
          '{{customer_balance_info.current_balance}}',
        ),
        9: StudioNode(
          9,
          StudioKind.text,
          text: '{{invoice_footer_note}}',
          fontSize: roll ? 10 : 12,
          formats: const {
            'invoice_footer_note': StudioValueFormat(hideEmpty: true),
          },
        ),
      },
      null,
      paper: roll
          ? const StudioPaper(preset: '80mm', margins: studioRollMargins)
          : const StudioPaper(),
    );
  }

  Future<void> _realInvoice() async {
    if (!_applyPendingBlockHtml()) return;
    final draft = _draft;
    final scope = _scope!;
    final draftId = draft.id;
    final version = draft.version;
    final year = ApiClient.boundFiscalYearId;
    if (draftId == null || version == null || draft.dirty) {
      _announce(_t.studioRealSaveFirst);
      return;
    }
    if (year == null) {
      _announce(_t.studioRealFiscalYear);
      return;
    }
    final invoiceId = await showDialog<int>(
      context: context,
      builder: (_) => _StudioInvoicePicker(
        t: _t,
        search: (term, page) => InvoiceService(apiClient: _api).searchInvoices(
          businessId: widget.businessId,
          page: page,
          search: term,
          filters: {'fiscal_year_id': year},
        ),
      ),
    );
    if (!mounted || invoiceId == null || draft != _draft || draft.dirty) return;
    if (year != ApiClient.boundFiscalYearId) {
      _announce(_t.studioRealFiscalYear);
      return;
    }
    final render = _api
        .get<_Json>(
          '$_savedDesignsUrl/$draftId/invoices/$invoiceId/render',
          query: {..._designScope(scope), 'expected_version': version},
        )
        .then((response) => response.data!);
    await showDialog<void>(
      context: context,
      builder: (_) => _StudioRealOutput(
        t: _t,
        render: render,
        download: (bytes) => PdfOutputService.deliverPdf(
          context: context,
          bytes: bytes,
          filename: 'invoice-$invoiceId-studio.pdf',
          businessId: widget.businessId,
          actionOverride: PdfOutputAction.save,
        ),
      ),
    );
  }
}

class _StudioInvoicePicker extends StatefulWidget {
  const _StudioInvoicePicker({required this.t, required this.search});

  final AppLocalizations t;
  final Future<_Json> Function(String, int) search;

  @override
  State<_StudioInvoicePicker> createState() => _StudioInvoicePickerState();
}

class _StudioInvoicePickerState extends State<_StudioInvoicePicker> {
  late Future<_Json> _invoices = widget.search('', 1);
  String _term = '';
  int _page = 1;

  void _search(String term, int page) => setState(() {
    _term = term;
    _page = page;
    _invoices = widget.search(term, page);
  });

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.t.studioRealPick),
    content: SizedBox(
      width: 520,
      height: 375,
      child: Column(
        children: [
          TextField(
            autofocus: true,
            decoration: InputDecoration(
              prefixIcon: const Icon(Icons.search),
              labelText: widget.t.studioRealSearch,
            ),
            textInputAction: TextInputAction.search,
            onSubmitted: (term) => _search(term.trim(), 1),
          ),
          Expanded(
            child: FutureBuilder<_Json>(
              future: _invoices,
              builder: (context, state) {
                if (state.connectionState != ConnectionState.done) {
                  return const Center(child: CircularProgressIndicator());
                }
                if (state.hasError) {
                  return Center(
                    child: Text(
                      ErrorExtractor.userMessage(state.error!, widget.t),
                    ),
                  );
                }
                final invoices = (state.data?['items'] as List? ?? const [])
                    .whereType<Map>()
                    .toList();
                if (invoices.isEmpty && _page == 1) {
                  return Center(child: Text(widget.t.docStudioNoRows));
                }
                final total = state.data?['total'] as num?;
                return Column(
                  children: [
                    Expanded(
                      child: ListView(
                        children: [
                          for (final invoice in invoices)
                            if (invoice['id'] is int)
                              ListTile(
                                title: Text('${invoice['code'] ?? ''}'),
                                subtitle: Text(
                                  [
                                    invoice['counterparty'],
                                    invoice['document_date'],
                                  ].whereType<String>().join(' · '),
                                ),
                                onTap: () =>
                                    Navigator.pop(context, invoice['id']),
                              ),
                        ],
                      ),
                    ),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        TextButton(
                          onPressed: _page == 1
                              ? null
                              : () => _search(_term, _page - 1),
                          child: Text(widget.t.studioRealPrevious),
                        ),
                        TextButton(
                          onPressed:
                              (total != null
                                  ? _page * 20 < total
                                  : invoices.length == 20)
                              ? () => _search(_term, _page + 1)
                              : null,
                          child: Text(widget.t.studioRealNext),
                        ),
                      ],
                    ),
                  ],
                );
              },
            ),
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: Text(widget.t.cancel),
      ),
    ],
  );
}

class _StudioRealOutput extends StatefulWidget {
  const _StudioRealOutput({
    required this.t,
    required this.render,
    required this.download,
  });

  final AppLocalizations t;
  final Future<_Json> render;
  final Future<void> Function(Uint8List) download;

  @override
  State<_StudioRealOutput> createState() => _StudioRealOutputState();
}

class _StudioRealOutputState extends State<_StudioRealOutput> {
  bool _downloading = false;

  Future<void> _download(String data) async {
    setState(() => _downloading = true);
    try {
      await widget.download(base64Decode(data));
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(ErrorExtractor.userMessage(error, widget.t))),
        );
      }
    } finally {
      if (mounted) setState(() => _downloading = false);
    }
  }

  String _error(Object error) {
    final response = error is DioException ? error.response : null;
    return switch (response?.statusCode) {
      409 => widget.t.docStudioSaveConflict,
      422 => widget.t.studioRealRenderInvalid,
      _ => ErrorExtractor.userMessage(error, widget.t),
    };
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<_Json>(
    future: widget.render,
    builder: (context, state) {
      final result = state.data;
      return AlertDialog(
        title: Text(
          result == null
              ? widget.t.studioRealPreview
              : widget.t.studioRealResult(
                  result['invoice_code'] as String,
                  result['design_version'] as int,
                ),
        ),
        content: result == null
            ? state.hasError
                  ? Text(_error(state.error!))
                  : const Center(
                      widthFactor: 1,
                      heightFactor: 2,
                      child: CircularProgressIndicator(),
                    )
            : SizedBox(
                width: 820,
                height: 550,
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final screenWidth =
                        (result['width_mm'] as num) * studioPixelsPerMm + 1;
                    final scale = (constraints.maxWidth / screenWidth)
                        .clamp(0.1, 1.0)
                        .toDouble();
                    return Align(
                      alignment: Alignment.topCenter,
                      child: SizedBox(
                        width: screenWidth * scale,
                        height: constraints.maxHeight,
                        child: StudioHtmlFrame(
                          html: result['html'] as String,
                          title: widget.t.studioRealPreview,
                          viewport: Size(
                            screenWidth,
                            constraints.maxHeight / scale,
                          ),
                          scale: scale,
                          interactive: false,
                          readOnlyScroll: true,
                          revision: 'invoice',
                          selected: null,
                          onEdit: (_) {},
                        ),
                      ),
                    );
                  },
                ),
              ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(widget.t.close),
          ),
          if (result != null)
            FilledButton.icon(
              onPressed: _downloading
                  ? null
                  : () => _download(result['pdf_base64'] as String),
              icon: const Icon(Icons.download_outlined),
              label: Text(widget.t.docStudioPdf),
            ),
        ],
      );
    },
  );
}
