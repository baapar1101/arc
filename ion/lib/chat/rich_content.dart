import 'dart:convert';
import 'dart:math' as math;

import 'package:ion/theme/app_fonts.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:material_ui/material_ui.dart';

const List<Color> _chartColors = [
  Color(0xFF2F6BFF),
  Color(0xFF12B5A5),
  Color(0xFFE2A100),
  Color(0xFFD4537E),
  Color(0xFF7A5AF8),
];

class IonSeries {
  const IonSeries({required this.name, required this.values});

  final String name;
  final List<double> values;
}

class IonChart {
  const IonChart({
    required this.type,
    required this.title,
    required this.labels,
    required this.series,
    this.unit,
  });

  final String type;
  final String title;
  final List<String> labels;
  final List<IonSeries> series;
  final String? unit;

  String get kind {
    switch (type.toLowerCase().trim()) {
      case 'line':
        return 'line';
      case 'pie':
        return 'pie';
      default:
        return 'bar';
    }
  }
}

class IonTable {
  const IonTable({
    required this.headers,
    required this.rows,
    this.title,
    this.aligns = const [],
  });

  final String? title;
  final List<String> headers;
  final List<List<String>> rows;
  final List<String> aligns;
}

class RichBlock {
  const RichBlock.text(this.text) : table = null, chart = null, code = null;

  const RichBlock.table(this.table) : text = '', chart = null, code = null;

  const RichBlock.chart(this.chart) : text = '', table = null, code = null;

  const RichBlock.code(this.code) : text = '', table = null, chart = null;

  final String text;
  final IonTable? table;
  final IonChart? chart;
  final String? code;

  bool get isEmpty =>
      text.trim().isEmpty && table == null && chart == null && (code == null || code!.trim().isEmpty);
}

List<RichBlock> parseRichContent(String raw) {
  final blocks = <RichBlock>[];
  final fence = RegExp(r'```([^\n`]*)\n([\s\S]*?)```');
  var cursor = 0;
  for (final match in fence.allMatches(raw)) {
    if (match.start > cursor) {
      blocks.addAll(_loose(raw.substring(cursor, match.start)));
    }
    final lang = (match.group(1) ?? '').trim().toLowerCase();
    final body = match.group(2) ?? '';
    blocks.add(_fenced(lang, body) ?? RichBlock.code(body.replaceAll(RegExp(r'\s+$'), '')));
    cursor = match.end;
  }
  if (cursor < raw.length) blocks.addAll(_loose(raw.substring(cursor)));
  return blocks.where((block) => !block.isEmpty).toList();
}

RichBlock? _fenced(String lang, String body) {
  if (lang == 'chart') {
    final chart = _chartFromJson(body);
    if (chart != null) return RichBlock.chart(chart);
  }
  if (lang == 'table') {
    final table = _tableFromJson(body);
    if (table != null) return RichBlock.table(table);
  }
  if (lang == 'json') {
    final table = _tableFromJson(body);
    if (table != null) return RichBlock.table(table);
    final chart = _chartFromJson(body);
    if (chart != null) return RichBlock.chart(chart);
  }
  return null;
}

List<RichBlock> _loose(String raw) {
  final lines = raw.split('\n');
  final blocks = <RichBlock>[];
  final buffer = StringBuffer();

  void flush() {
    final chunk = buffer.toString();
    buffer.clear();
    if (chunk.trim().isNotEmpty) blocks.add(RichBlock.text(chunk));
  }

  var index = 0;
  while (index < lines.length) {
    if (_isPipeRow(lines[index])) {
      final tableLines = <String>[];
      while (index < lines.length && _isPipeRow(lines[index])) {
        tableLines.add(lines[index]);
        index++;
      }
      final table = _tableFromPipes(tableLines);
      if (table != null) {
        flush();
        blocks.add(RichBlock.table(table));
      } else {
        for (final line in tableLines) {
          if (buffer.isNotEmpty) buffer.writeln();
          buffer.write(line);
        }
      }
    } else {
      if (buffer.isNotEmpty) buffer.writeln();
      buffer.write(lines[index]);
      index++;
    }
  }
  flush();
  return blocks;
}

bool _isPipeRow(String line) {
  final trimmed = line.trim();
  return trimmed.startsWith('|') && trimmed.split('|').length >= 3;
}

IonTable? _tableFromPipes(List<String> lines) {
  if (lines.length < 2) return null;
  final rows = lines.map(_pipeCells).toList();
  if (rows.any((row) => row.length < 2)) return null;
  var start = 1;
  if (rows.length >= 2 && rows[1].every(_isSeparatorCell)) start = 2;
  if (start >= rows.length) return null;
  final width = rows.first.length;
  final body = [
    for (final row in rows.skip(start))
      if (!row.every(_isSeparatorCell))
        [for (var column = 0; column < width; column++) column < row.length ? row[column] : ''],
  ];
  return IonTable(
    headers: rows.first,
    rows: body,
    aligns: _inferAligns(rows.first, body),
  );
}

List<String> _pipeCells(String line) {
  var value = line.trim();
  if (value.startsWith('|')) value = value.substring(1);
  if (value.endsWith('|')) value = value.substring(0, value.length - 1);
  return value.split('|').map((cell) => cell.trim()).toList();
}

bool _isSeparatorCell(String cell) {
  final compact = cell.replaceAll(' ', '');
  return RegExp(r'^:?-{3,}:?$').hasMatch(compact);
}

IonChart? _chartFromJson(String raw) {
  final decoded = _jsonMap(raw);
  if (decoded == null) return null;
  final series = <IonSeries>[];
  final rawSeries = decoded['series'];
  if (rawSeries is List) {
    for (final item in rawSeries) {
      if (item is Map) {
        series.add(
          IonSeries(
            name: item['name']?.toString() ?? '',
            values: _numbers(item['values']),
          ),
        );
      }
    }
  }
  if (series.isEmpty) {
    series.add(IonSeries(name: '', values: _numbers(decoded['values'])));
  }
  if (series.every((item) => item.values.isEmpty)) return null;
  final labels = decoded['labels'];
  return IonChart(
    type: _chartType(decoded['type']?.toString() ?? 'bar'),
    title: decoded['title']?.toString() ?? '',
    labels: labels is List ? labels.map((item) => item.toString()).toList() : const [],
    series: series,
    unit: decoded['unit']?.toString(),
  );
}

String _chartType(String raw) {
  switch (raw.toLowerCase().trim()) {
    case 'line':
      return 'line';
    case 'pie':
    case 'donut':
      return 'pie';
    default:
      return 'bar';
  }
}

IonTable? _tableFromJson(String raw) {
  final decoded = _jsonMap(raw);
  if (decoded == null) return null;
  final headers = <String>[];
  final keys = <String>[];
  final columns = decoded['columns'];
  final headerList = decoded['headers'];
  if (columns is List && columns.isNotEmpty) {
    for (var index = 0; index < columns.length; index++) {
      final item = columns[index];
      if (item is Map) {
        keys.add(item['key']?.toString() ?? 'col_$index');
        headers.add(item['label']?.toString() ?? keys.last);
      } else {
        keys.add('col_$index');
        headers.add(item.toString());
      }
    }
  } else if (headerList is List) {
    for (var index = 0; index < headerList.length; index++) {
      keys.add('col_$index');
      headers.add(headerList[index].toString());
    }
  }
  final body = <List<String>>[];
  final rawRows = decoded['rows'];
  if (rawRows is List) {
    for (final row in rawRows) {
      if (row is List) {
        body.add([
          for (var index = 0; index < math.max(headers.length, row.length); index++)
            index < row.length ? _cellText(row[index]) : '',
        ]);
      } else if (row is Map) {
        if (keys.isEmpty) {
          keys.addAll(row.keys.map((key) => key.toString()));
          headers.addAll(keys);
        }
        body.add([
          for (final key in keys) _cellText(row[key]),
        ]);
      }
    }
  }
  if (headers.isEmpty || body.isEmpty) return null;
  final width = headers.length;
  final aligns = <String>[];
  if (columns is List && columns.isNotEmpty) {
    for (var index = 0; index < width; index++) {
      final item = index < columns.length ? columns[index] : null;
      if (item is Map) {
        aligns.add(item['align']?.toString() ?? 'right');
      } else {
        aligns.add('right');
      }
    }
  } else {
    aligns.addAll(_inferAligns(headers, body));
  }
  return IonTable(
    title: decoded['title']?.toString(),
    headers: headers,
    aligns: aligns,
    rows: [
      for (final row in body)
        [for (var index = 0; index < width; index++) index < row.length ? row[index] : ''],
    ],
  );
}

Map<String, dynamic>? _jsonMap(String raw) {
  final trimmed = raw.trim();
  Map<String, dynamic>? asMap(Object? decoded) {
    if (decoded is Map) return Map<String, dynamic>.from(decoded);
    return null;
  }

  try {
    final mapped = asMap(jsonDecode(trimmed));
    if (mapped != null) return mapped;
  } catch (_) {}
  final start = trimmed.indexOf('{');
  final end = trimmed.lastIndexOf('}');
  if (start >= 0 && end > start) {
    try {
      return asMap(jsonDecode(trimmed.substring(start, end + 1)));
    } catch (_) {}
  }
  return null;
}

List<double> _numbers(Object? raw) {
  if (raw is! List) return const [];
  return [
    for (final item in raw)
      if (item is num) item.toDouble() else double.tryParse(item.toString()) ?? 0,
  ];
}

String _cellText(Object? value) {
  if (value == null) return '—';
  if (value is bool) return value ? 'بله' : 'خیر';
  if (value is int) return value.toString();
  if (value is double) {
    if (value == value.roundToDouble()) return value.round().toString();
    return value.toStringAsFixed(2);
  }
  final text = value.toString();
  final asNumber = num.tryParse(text);
  if (asNumber is int) return asNumber.toString();
  if (asNumber is double && asNumber == asNumber.roundToDouble()) {
    return asNumber.round().toString();
  }
  return text;
}

List<String> _inferAligns(List<String> headers, List<List<String>> rows) {
  return [
    for (var column = 0; column < headers.length; column++)
      rows.isNotEmpty &&
              rows.every(
                (row) =>
                    column >= row.length ||
                    row[column].trim().isEmpty ||
                    num.tryParse(row[column].replaceAll(',', '')) != null,
              )
          ? 'right'
          : 'right',
  ];
}

String _compactNumber(double value) {
  final sign = value < 0 ? '-' : '';
  final amount = value.abs();
  if (amount >= 1e9) return '$sign${(amount / 1e9).toStringAsFixed(1)}B';
  if (amount >= 1e6) return '$sign${(amount / 1e6).toStringAsFixed(1)}M';
  if (amount >= 1e3) return '$sign${(amount / 1e3).toStringAsFixed(0)}K';
  return '$sign${amount == amount.roundToDouble() ? amount.round() : amount.toStringAsFixed(1)}';
}

(double, double) _yAxisBounds(IonChart chart) {
  var minValue = 0.0;
  var maxValue = 0.0;
  var seen = false;
  for (final series in chart.series) {
    for (final value in series.values) {
      if (!value.isFinite) continue;
      if (!seen) {
        minValue = maxValue = value;
        seen = true;
      } else {
        minValue = math.min(minValue, value);
        maxValue = math.max(maxValue, value);
      }
    }
  }
  if (!seen) return (0, 1);
  final minY = minValue < 0 ? minValue * 1.15 : 0.0;
  final maxY = maxValue > 0 ? maxValue * 1.15 : 0.0;
  if (maxY <= minY) return (minY, minY + 1);
  return (minY, maxY);
}

List<double> _yTicks(IonChart chart) {
  final (minY, maxY) = _yAxisBounds(chart);
  const steps = 4;
  return [
    for (var index = steps; index >= 0; index--)
      minY + (maxY - minY) * index / steps,
  ];
}

Alignment _tableAlign(String align) {
  switch (align.toLowerCase()) {
    case 'left':
      return Alignment.centerLeft;
    case 'center':
      return Alignment.center;
    default:
      return Alignment.centerRight;
  }
}

class RichMessageView extends StatelessWidget {
  const RichMessageView({required this.text, super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    final blocks = parseRichContent(text);
    if (blocks.isEmpty) return const SizedBox.shrink();
    return SelectionArea(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final block in blocks) _block(context, block),
        ],
      ),
    );
  }

  Widget _block(BuildContext context, RichBlock block) {
    if (block.chart != null) return _ChartView(chart: block.chart!);
    if (block.table != null) return _TableView(table: block.table!);
    if (block.code != null) return _CodeView(code: block.code!);
    return _MarkdownView(text: block.text);
  }
}

class _MarkdownView extends StatelessWidget {
  const _MarkdownView({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final lines = text.split('\n');
    final children = <Widget>[];
    final paragraph = StringBuffer();

    void flushParagraph() {
      final value = paragraph.toString().trim();
      paragraph.clear();
      if (value.isEmpty) return;
      children.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text.rich(
            _inline(value, ionText(size: 16, height: 1.75)),
            textAlign: TextAlign.justify,
          ),
        ),
      );
    }

    for (final line in lines) {
      final trimmed = line.trim();
      final heading = RegExp(r'^(#{1,3})\s+(.+)$').firstMatch(trimmed);
      final bullet = RegExp(r'^[-*]\s+(.+)$').firstMatch(trimmed);
      final numbered = RegExp(r'^(\d+)[.)]\s+(.+)$').firstMatch(trimmed);
      final quote = RegExp(r'^>\s?(.*)$').firstMatch(trimmed);
      if (heading != null || bullet != null || numbered != null || quote != null || trimmed.isEmpty) {
        flushParagraph();
      }
      if (trimmed.isEmpty) continue;
      if (heading != null) {
        final level = heading.group(1)!.length;
        children.add(
          Padding(
            padding: const EdgeInsets.only(top: 6, bottom: 8),
            child: Text.rich(
              _inline(
                heading.group(2)!,
                ionText(
                  size: level == 1 ? 22 : level == 2 ? 18 : 16,
                  weight: FontWeight.w700,
                  height: 1.5,
                ),
              ),
              textAlign: TextAlign.justify,
            ),
          ),
        );
      } else if (bullet != null || numbered != null) {
        final marker = numbered != null ? '${numbered.group(1)}.' : '•';
        final body = numbered?.group(2) ?? bullet!.group(1)!;
        children.add(
          Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SizedBox(
                  width: 28,
                  child: Text(marker, style: ionText(size: 16, height: 1.75)),
                ),
                Expanded(
                  child: Text.rich(
                    _inline(body, ionText(size: 16, height: 1.75)),
                    textAlign: TextAlign.justify,
                  ),
                ),
              ],
            ),
          ),
        );
      } else if (quote != null) {
        children.add(
          Container(
            margin: const EdgeInsets.only(bottom: 8),
            padding: const EdgeInsetsDirectional.fromSTEB(12, 4, 0, 4),
            decoration: BoxDecoration(
              border: BorderDirectional(start: BorderSide(color: scheme.outline, width: 3)),
            ),
            child: Text.rich(
              _inline(
                quote.group(1) ?? '',
                ionText(size: 16, height: 1.75, color: scheme.onSurfaceVariant),
              ),
              textAlign: TextAlign.justify,
            ),
          ),
        );
      } else {
        if (paragraph.isNotEmpty) paragraph.write(' ');
        paragraph.write(trimmed);
      }
    }
    flushParagraph();
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children);
  }
}

TextSpan _inline(String input, TextStyle base) {
  final pattern = RegExp(r'\*\*([^*]+)\*\*|__([^_]+)__|`([^`]+)`|\*([^*]+)\*');
  final spans = <InlineSpan>[];
  var cursor = 0;
  for (final match in pattern.allMatches(input)) {
    if (match.start > cursor) {
      spans.add(TextSpan(text: input.substring(cursor, match.start), style: base));
    }
    final bold = match.group(1) ?? match.group(2);
    final code = match.group(3);
    final italic = match.group(4);
    if (bold != null) {
      spans.add(TextSpan(text: bold, style: base.copyWith(fontWeight: FontWeight.w700)));
    } else if (code != null) {
      spans.add(
        TextSpan(
          text: code,
          style: base.copyWith(fontFamily: 'monospace', fontSize: (base.fontSize ?? 16) - 1),
        ),
      );
    } else if (italic != null) {
      spans.add(TextSpan(text: italic, style: base.copyWith(fontStyle: FontStyle.italic)));
    }
    cursor = match.end;
  }
  if (cursor < input.length) {
    spans.add(TextSpan(text: input.substring(cursor), style: base));
  }
  return TextSpan(children: spans, style: base);
}

class _CodeView extends StatelessWidget {
  const _CodeView({required this.code});

  final String code;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Text(
        code,
        style: ionText(size: 13, height: 1.6).copyWith(fontFamily: 'monospace'),
      ),
    );
  }
}

class _TableView extends StatelessWidget {
  const _TableView({required this.table});

  final IonTable table;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final headerStyle = ionText(
      size: 13,
      weight: FontWeight.w700,
      height: 1.6,
      color: scheme.primary,
    );
    final cellStyle = ionText(size: 14, height: 1.6);
    return Container(
      key: const Key('ion-table'),
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest.withValues(alpha: 0.55),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: scheme.outline),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (table.title != null && table.title!.trim().isNotEmpty)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
              child: Text.rich(
                _inline(table.title!.trim(), ionText(size: 15, weight: FontWeight.w700)),
              ),
            ),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Table(
              defaultColumnWidth: const IntrinsicColumnWidth(),
              children: [
                TableRow(
                  decoration: BoxDecoration(color: scheme.surfaceContainerHigh),
                  children: [
                    for (var index = 0; index < table.headers.length; index++)
                      _cell(table.headers[index], headerStyle, _alignAt(index)),
                  ],
                ),
                for (final row in table.rows)
                  TableRow(
                    children: [
                      for (var index = 0; index < table.headers.length; index++)
                        _cell(
                          index < row.length ? row[index] : '',
                          cellStyle,
                          _alignAt(index),
                        ),
                    ],
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _alignAt(int index) {
    if (index < table.aligns.length) return table.aligns[index];
    return 'right';
  }

  Widget _cell(String value, TextStyle style, String align) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      child: Align(
        alignment: _tableAlign(align),
        child: Text.rich(_inline(value, style)),
      ),
    );
  }
}

class _ChartView extends StatelessWidget {
  const _ChartView({required this.chart});

  final IonChart chart;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final pie = chart.kind == 'pie';
    final namedSeries = [
      for (var index = 0; index < chart.series.length; index++)
        if (chart.series[index].name.trim().isNotEmpty) index,
    ];
    return Container(
      key: const Key('ion-chart'),
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.fromLTRB(14, 14, 14, 12),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest.withValues(alpha: 0.55),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: scheme.outline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (chart.title.trim().isNotEmpty)
            Text(chart.title, style: ionText(size: 15, weight: FontWeight.w700, height: 1.5)),
          if (chart.unit != null && chart.unit!.trim().isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                chart.unit!,
                style: ionText(size: 12, color: scheme.onSurfaceVariant),
              ),
            ),
          if (!pie && namedSeries.length > 1) ...[
            const SizedBox(height: 8),
            _ChartLegend(
              items: [
                for (final index in namedSeries)
                  (chart.series[index].name, _chartColors[index % _chartColors.length]),
              ],
            ),
          ],
          const SizedBox(height: 16),
          if (pie)
            SizedBox(
              height: 200,
              child: CustomPaint(painter: _ChartPainter(chart: chart, scheme: scheme)),
            )
          else
            SizedBox(height: 236, child: _AxisChart(chart: chart, scheme: scheme)),
          if (pie) ...[
            const SizedBox(height: 12),
            _PieLegend(chart: chart),
          ],
        ],
      ),
    );
  }
}

class _ChartLegend extends StatelessWidget {
  const _ChartLegend({required this.items});

  final List<(String, Color)> items;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Wrap(
      spacing: 12,
      runSpacing: 6,
      children: [
        for (final item in items)
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 10,
                height: 10,
                decoration: BoxDecoration(
                  color: item.$2,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
              const SizedBox(width: 6),
              Text(
                item.$1,
                style: ionText(size: 12, color: scheme.onSurfaceVariant),
              ),
            ],
          ),
      ],
    );
  }
}

class _PieLegend extends StatelessWidget {
  const _PieLegend({required this.chart});

  final IonChart chart;

  @override
  Widget build(BuildContext context) {
    final values = chart.series.isEmpty ? const <double>[] : chart.series.first.values;
    return Wrap(
      spacing: 12,
      runSpacing: 6,
      children: [
        for (var index = 0; index < values.length; index++)
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 10,
                height: 10,
                decoration: BoxDecoration(
                  color: _chartColors[index % _chartColors.length],
                  shape: BoxShape.circle,
                ),
              ),
              const SizedBox(width: 6),
              Text(
                '${index < chart.labels.length ? chart.labels[index] : index + 1} (${_compactNumber(values[index])})',
                style: ionText(size: 12),
              ),
            ],
          ),
      ],
    );
  }
}

class _AxisChart extends StatelessWidget {
  const _AxisChart({required this.chart, required this.scheme});

  final IonChart chart;
  final ColorScheme scheme;

  @override
  Widget build(BuildContext context) {
    final ticks = _yTicks(chart);
    final slotCount = _slotCount(chart);
    final labelStyle = ionText(size: 10, color: scheme.onSurfaceVariant, height: 1.2);
    return Directionality(
      textDirection: TextDirection.ltr,
      child: Column(
        children: [
          Expanded(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(
                  width: 44,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      for (var index = 0; index < ticks.length; index++) ...[
                        if (index > 0) const Spacer(),
                        Text(
                          _compactNumber(ticks[index]),
                          style: labelStyle,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: CustomPaint(
                    painter: _ChartPainter(chart: chart, scheme: scheme),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 8),
          Padding(
            padding: const EdgeInsetsDirectional.only(start: 52),
            child: Row(
              children: [
                for (var index = 0; index < slotCount; index++)
                  Expanded(
                    child: Text(
                      index < chart.labels.length ? chart.labels[index] : '',
                      textAlign: TextAlign.center,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: labelStyle,
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

int _slotCount(IonChart chart) {
  var count = chart.labels.length;
  for (final series in chart.series) {
    if (series.values.length > count) count = series.values.length;
  }
  return count;
}

class _ChartPainter extends CustomPainter {
  _ChartPainter({required this.chart, required this.scheme});

  final IonChart chart;
  final ColorScheme scheme;

  @override
  void paint(Canvas canvas, Size size) {
    if (chart.kind == 'pie') {
      _pie(canvas, size);
    } else if (chart.kind == 'line') {
      _grid(canvas, size);
      _line(canvas, size);
    } else {
      _grid(canvas, size);
      _bars(canvas, size);
    }
  }

  void _grid(Canvas canvas, Size size) {
    final (minY, maxY) = _yAxisBounds(chart);
    final span = math.max(maxY - minY, 1);
    final paint = Paint()
      ..color = scheme.outline.withValues(alpha: 0.45)
      ..strokeWidth = 1;
    for (final tick in _yTicks(chart)) {
      final y = size.height * (1 - (tick - minY) / span);
      canvas.drawLine(Offset(0, y), Offset(size.width, y), paint);
    }
    if (minY < 0 && maxY > 0) {
      final zeroY = size.height * (1 - (0 - minY) / span);
      canvas.drawLine(
        Offset(0, zeroY),
        Offset(size.width, zeroY),
        Paint()
          ..color = scheme.onSurfaceVariant.withValues(alpha: 0.55)
          ..strokeWidth = 1.2,
      );
    }
  }

  void _bars(Canvas canvas, Size size) {
    final count = _slotCount(chart);
    if (count == 0) return;
    final (minY, maxY) = _yAxisBounds(chart);
    final span = math.max(maxY - minY, 1);
    final slot = size.width / count;
    final seriesCount = chart.series.length;
    final zeroY = size.height * (1 - (0 - minY) / span);
    for (var slotIndex = 0; slotIndex < count; slotIndex++) {
      for (var seriesIndex = 0; seriesIndex < seriesCount; seriesIndex++) {
        final values = chart.series[seriesIndex].values;
        final value = slotIndex < values.length ? values[slotIndex] : 0.0;
        final barWidth = slot * 0.7 / seriesCount;
        final left = slot * slotIndex + slot * 0.15 + barWidth * seriesIndex;
        final valueY = size.height * (1 - (value - minY) / span);
        final rect = Rect.fromLTRB(
          left,
          math.min(zeroY, valueY),
          left + barWidth * 0.85,
          math.max(zeroY, valueY),
        );
        canvas.drawRRect(
          RRect.fromRectAndRadius(rect, const Radius.circular(4)),
          Paint()..color = _chartColors[seriesIndex % _chartColors.length],
        );
      }
    }
  }

  void _line(Canvas canvas, Size size) {
    final count = _slotCount(chart);
    if (count == 0) return;
    final (minY, maxY) = _yAxisBounds(chart);
    final span = math.max(maxY - minY, 1);
    for (var seriesIndex = 0; seriesIndex < chart.series.length; seriesIndex++) {
      final values = chart.series[seriesIndex].values;
      final paint = Paint()
        ..color = _chartColors[seriesIndex % _chartColors.length]
        ..strokeWidth = 2.4
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round;
      final path = Path();
      for (var index = 0; index < values.length; index++) {
        final x = count == 1 ? size.width / 2 : size.width * index / (count - 1);
        final y = size.height * (1 - (values[index] - minY) / span);
        if (index == 0) {
          path.moveTo(x, y);
        } else {
          path.lineTo(x, y);
        }
        canvas.drawCircle(Offset(x, y), 3.2, Paint()..color = paint.color);
      }
      canvas.drawPath(path, paint);
    }
  }

  void _pie(Canvas canvas, Size size) {
    final values = chart.series.isEmpty ? const <double>[] : chart.series.first.values;
    final total = values.fold<double>(0, (sum, value) => sum + value.abs());
    if (total == 0) return;
    final side = math.min(size.width, size.height);
    final rect = Rect.fromCircle(
      center: Offset(size.width / 2, size.height / 2),
      radius: side / 2 - 8,
    );
    var start = -math.pi / 2;
    for (var index = 0; index < values.length; index++) {
      final sweep = values[index].abs() / total * math.pi * 2;
      canvas.drawArc(
        rect,
        start,
        sweep,
        true,
        Paint()..color = _chartColors[index % _chartColors.length],
      );
      final percent = values[index].abs() / total * 100;
      if (percent >= 8) {
        final angle = start + sweep / 2;
        final label = Offset(
          rect.center.dx + math.cos(angle) * rect.width * 0.28,
          rect.center.dy + math.sin(angle) * rect.height * 0.28,
        );
        _paintCentered(
          canvas,
          '${percent.toStringAsFixed(0)}%',
          label,
          const TextStyle(
            color: Color(0xFFFFFFFF),
            fontSize: 11,
            fontWeight: FontWeight.w700,
            fontFamily: appFontFamily,
          ),
        );
      }
      start += sweep;
    }
    canvas.drawCircle(
      rect.center,
      36,
      Paint()..color = scheme.surfaceContainerHighest.withValues(alpha: 0.95),
    );
  }

  void _paintCentered(Canvas canvas, String text, Offset center, TextStyle style) {
    final painter = TextPainter(
      text: TextSpan(text: text, style: style),
      textDirection: TextDirection.ltr,
    )..layout();
    painter.paint(canvas, center - Offset(painter.width / 2, painter.height / 2));
  }

  @override
  bool shouldRepaint(covariant _ChartPainter oldDelegate) =>
      oldDelegate.chart != chart || oldDelegate.scheme != scheme;
}
