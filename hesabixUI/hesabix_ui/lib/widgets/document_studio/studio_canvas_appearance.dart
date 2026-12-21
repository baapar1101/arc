part of 'document_studio_page.dart';

class _StudioTextController extends TextEditingController {
  StudioNode? node;
  StudioCatalog? catalog;

  @override
  TextSpan buildTextSpan({
    required BuildContext context,
    TextStyle? style,
    required bool withComposing,
  }) {
    final snapshot = node;
    final data = catalog;
    if (snapshot == null ||
        data == null ||
        snapshot.text != text ||
        withComposing &&
            value.isComposingRangeValid &&
            !value.composing.isCollapsed) {
      return super.buildTextSpan(
        context: context,
        style: style,
        withComposing: withComposing,
      );
    }
    return TextSpan(
      style: style,
      children: [
        for (final run in studioRuns(snapshot, data, editing: true))
          TextSpan(text: run.text, style: studioFlutterText(run.style, style)),
      ],
    );
  }
}

extension _StudioCanvasAppearance on _DocumentStudioPageState {
  AlignmentGeometry _nodeAlignment(StudioNode node, StudioAlignment fallback) =>
      switch (node.paint.get<String>(StudioPaintKey.self)) {
        'flex-start' => AlignmentDirectional.centerStart,
        'flex-end' => AlignmentDirectional.centerEnd,
        'center' => Alignment.center,
        _ => _alignment(fallback),
      };

  Widget _drawText(StudioNode node, TextStyle base) {
    final data = _catalog!;
    final paint = node.paint;
    final wrap = paint.get<String>(StudioPaintKey.wrap);
    final block = paint.get<String>(StudioPaintKey.block);
    final runs = studioRuns(node, data).toList();
    final direction = studioDirection(
      paint.get<String>(StudioPaintKey.direction) ??
          studioBaseDirection(runs.map((run) => run.text).join()),
    );
    final align = studioTextAlign(
      paint.get<String>(StudioPaintKey.align),
      _textAlign(node.alignment),
    );
    final spans = <List<TextSpan>>[[]];
    for (final run in runs) {
      final runStyle = paint.merge(run.style);
      var text = studioTransform(run.text, runStyle);
      if (wrap == 'normal') text = text.replaceAll(RegExp(r'\s+'), ' ');
      final runDirection = run.style.get<String>(StudioPaintKey.direction);
      if (runDirection != null && text.isNotEmpty) {
        text = '${runDirection == 'rtl' ? '\u2067' : '\u2066'}$text\u2069';
      }
      final listing = block == 'numbered' || block == 'bulleted';
      final lines = listing ? text.split('\n') : [text];
      for (var index = 0; index < lines.length; index++) {
        if (index > 0) spans.add([]);
        spans.last.add(
          TextSpan(
            text: lines[index],
            style: studioFlutterText(runStyle, base),
          ),
        );
      }
    }
    final maxLines = wrap == 'single' || wrap == 'ellipsis' ? 1 : null;
    Widget paragraph(int index) => Text.rich(
      TextSpan(
        children: [
          if (block == 'numbered') TextSpan(text: '${index + 1}. '),
          if (block == 'bulleted') const TextSpan(text: '• '),
          ...spans[index],
        ],
      ),
      style: block == 'heading'
          ? base.copyWith(fontWeight: FontWeight.w700)
          : base,
      textAlign: align,
      textDirection: direction,
      softWrap: maxLines == null,
      maxLines: maxLines,
      overflow: wrap == 'ellipsis' ? TextOverflow.ellipsis : TextOverflow.clip,
    );
    return Padding(
      padding: EdgeInsetsDirectional.only(
        top: paint.length(StudioPaintKey.paragraphBefore) ?? 0,
        bottom: paint.length(StudioPaintKey.paragraphAfter) ?? 0,
        start: paint.length(StudioPaintKey.indent) ?? 0,
      ),
      child: spans.length == 1
          ? paragraph(0)
          : Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (var index = 0; index < spans.length; index++)
                  paragraph(index),
              ],
            ),
    );
  }

  void _focusTable(StudioNode node, String region, [String? field]) {
    _select(node.id);
    _refresh(() {
      _tableRegion = region;
      _formatField = field;
    });
  }

  Widget _tableCell(
    StudioNode node,
    StudioPaint style,
    String text,
    String region, {
    String? field,
    bool header = false,
  }) {
    final selected = _design.selection == node.id && _tableRegion == region;
    final separated = node.paint.get<bool>(StudioPaintKey.collapse) == false;
    final paint = const StudioPaint()
        .set(StudioPaintKey.marginTop, separated ? 1 : null)
        .set(StudioPaintKey.marginRight, separated ? 1 : null)
        .set(StudioPaintKey.marginBottom, separated ? 1 : null)
        .set(StudioPaintKey.marginLeft, separated ? 1 : null)
        .set(StudioPaintKey.paddingTop, 5)
        .set(StudioPaintKey.paddingBottom, 5)
        .set(StudioPaintKey.paddingLeft, 8)
        .set(StudioPaintKey.paddingRight, 8)
        .set(StudioPaintKey.borderBottom, 1)
        .set(StudioPaintKey.borderRight, 1)
        .set(StudioPaintKey.borderColor, '#cdd9dd')
        .set(StudioPaintKey.background, header ? '#e6eff0' : null)
        .merge(style);
    final wrap = paint.get<String>(StudioPaintKey.wrap);
    final vertical = switch (paint.get<String>(StudioPaintKey.vertical)) {
      'middle' => Alignment.center,
      'bottom' => Alignment.bottomCenter,
      _ => Alignment.topCenter,
    };
    return TableCell(
      verticalAlignment: TableCellVerticalAlignment.intrinsicHeight,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: () => _focusTable(node, region, field),
        child: Stack(
          fit: StackFit.passthrough,
          children: [
            StudioPaintBox(
              paint: paint,
              image: _catalog!.image,
              child: Align(
                alignment: vertical,
                heightFactor: 1,
                child: SizedBox(
                  width: double.infinity,
                  child: Text(
                    studioTransform(text, paint),
                    style: studioFlutterText(
                      paint,
                      _documentText(
                        size: studioDefaultTableFontSize,
                      ).copyWith(fontWeight: header ? FontWeight.w700 : null),
                    ),
                    textDirection: studioDirection(
                      paint.get<String>(StudioPaintKey.direction),
                    ),
                    textAlign: studioTextAlign(
                      paint.get<String>(StudioPaintKey.align),
                      TextAlign.start,
                    ),
                    maxLines: wrap == 'single' || wrap == 'ellipsis' ? 1 : null,
                    overflow: wrap == 'ellipsis'
                        ? TextOverflow.ellipsis
                        : TextOverflow.clip,
                  ),
                ),
              ),
            ),
            if (selected)
              Positioned.fill(
                child: IgnorePointer(
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      border: Border.all(color: _studioAccent, width: 1.5),
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _drawTable(StudioNode node) {
    if (node.columns.isEmpty) return Text(_t.docStudioNoRows);
    final catalog = _catalog!;
    final rows = catalog.rows(node.collection).toList();
    final footerField = node.table.footerField;
    final footer = node.table.local('common').merge(node.table.local('footer'));
    return Table(
      columnWidths: {
        for (final (index, id) in node.columns.indexed)
          index: _columnSize(node, id),
      },
      children: [
        TableRow(
          children: [
            for (final id in node.columns)
              _tableCell(
                node,
                node.table.cell('header', id, 0),
                _field(id),
                'header',
                header: true,
              ),
          ],
        ),
        if (rows.isEmpty)
          TableRow(
            children: [
              for (var index = 0; index < node.columns.length; index++)
                _tableCell(
                  node,
                  node.table.local('empty'),
                  index == 0
                      ? node.table.cellPatterns['empty'] ?? _t.docStudioNoRows
                      : '',
                  'empty',
                ),
            ],
          ),
        for (final (index, row) in rows.indexed)
          TableRow(
            children: [
              for (final id in node.columns)
                _styledBodyCell(node, id, row, index),
            ],
          ),
        if (node.columns.length >= 2 && catalog.fields.containsKey(footerField))
          TableRow(
            children: [
              _tableCell(
                node,
                footer.merge(node.table.local('footer-label')),
                node.table.footerLabel.isEmpty
                    ? _field(footerField)
                    : node.table.footerLabel,
                'footer-label',
              ),
              for (var index = 1; index < node.columns.length - 1; index++)
                _tableCell(node, footer, '', 'footer'),
              _tableCell(
                node,
                footer.merge(node.table.local('footer-value')),
                catalog.display(footerField, node.formats[footerField]),
                'footer-value',
                field: footerField,
              ),
            ],
          ),
      ],
    );
  }

  TableColumnWidth _columnSize(StudioNode node, String id) {
    final style = node.table.local('column:$id');
    final width = style.length(StudioPaintKey.columnWidth);
    final min = style.length(StudioPaintKey.minWidth) ?? 0;
    if (style.get<String>(StudioPaintKey.columnMode) == 'fixed' &&
        width != null) {
      return FixedColumnWidth(math.max(min, width));
    }
    final TableColumnWidth base =
        width == null &&
            node.paint.get<String>(StudioPaintKey.tableLayout) == 'auto'
        ? const IntrinsicColumnWidth(flex: 1)
        : FlexColumnWidth(width ?? 1);
    return min > 0 ? MaxColumnWidth(base, FixedColumnWidth(min)) : base;
  }

  Widget _styledBodyCell(StudioNode node, String id, Map row, int index) {
    var paint = node.table.cell('body', id, index);
    final raw = _catalog!.value(id, row);
    final negative = paint.get<String>(StudioPaintKey.negative);
    if (raw is num && raw < 0 && negative != null) {
      paint = paint.set(StudioPaintKey.color, negative);
    }
    return _tableCell(
      node,
      paint,
      studioCellText(node, id, row, _catalog!),
      'cell:$id',
      field: id,
    );
  }
}
