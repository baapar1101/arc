import 'dart:convert';
import 'dart:math' as math;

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
  const IonTable({required this.headers, required this.rows, this.title});

  final String? title;
  final List<String> headers;
  final List<List<String>> rows;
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
  return IonTable(
    headers: rows.first,
    rows: [
      for (final row in rows.skip(start))
        if (!row.every(_isSeparatorCell))
          [for (var column = 0; column < width; column++) column < row.length ? row[column] : ''],
    ],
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
    type: decoded['type']?.toString() ?? 'bar',
    title: decoded['title']?.toString() ?? '',
    labels: labels is List ? labels.map((item) => item.toString()).toList() : const [],
    series: series,
    unit: decoded['unit']?.toString(),
  );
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
            index < row.length ? row[index].toString() : '',
        ]);
      } else if (row is Map) {
        if (keys.isEmpty) {
          keys.addAll(row.keys.map((key) => key.toString()));
          headers.addAll(keys);
        }
        body.add([
          for (final key in keys) row[key]?.toString() ?? '',
        ]);
      }
    }
  }
  if (headers.isEmpty || body.isEmpty) return null;
  final width = headers.length;
  return IonTable(
    title: decoded['title']?.toString(),
    headers: headers,
    rows: [
      for (final row in body)
        [for (var index = 0; index < width; index++) index < row.length ? row[index] : ''],
    ],
  );
}

Map<String, dynamic>? _jsonMap(String raw) {
  try {
    final decoded = jsonDecode(raw.trim());
    if (decoded is Map) return Map<String, dynamic>.from(decoded);
  } catch (_) {}
  return null;
}

List<double> _numbers(Object? raw) {
  if (raw is! List) return const [];
  return [
    for (final item in raw)
      if (item is num) item.toDouble() else double.tryParse(item.toString()) ?? 0,
  ];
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
    final headerStyle = ionText(size: 13, weight: FontWeight.w700, height: 1.6);
    final cellStyle = ionText(size: 14, height: 1.6);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (table.title != null && table.title!.trim().isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text.rich(
                _inline(table.title!.trim(), ionText(size: 15, weight: FontWeight.w700)),
              ),
            ),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Table(
              defaultColumnWidth: const IntrinsicColumnWidth(),
              border: TableBorder.all(color: scheme.outline, borderRadius: BorderRadius.circular(12)),
              children: [
                TableRow(
                  decoration: BoxDecoration(color: scheme.surfaceContainerHighest),
                  children: [
                    for (final header in table.headers) _cell(header, headerStyle),
                  ],
                ),
                for (final row in table.rows)
                  TableRow(
                    children: [
                      for (final cell in row) _cell(cell, cellStyle),
                    ],
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _cell(String value, TextStyle style) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      child: Text.rich(_inline(value, style)),
    );
  }
}

class _ChartView extends StatelessWidget {
  const _ChartView({required this.chart});

  final IonChart chart;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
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
            Text(chart.unit!, style: ionText(size: 12, color: scheme.onSurfaceVariant)),
          const SizedBox(height: 12),
          SizedBox(
            height: chart.kind == 'pie' ? 180 : 200,
            child: CustomPaint(
              painter: _ChartPainter(chart: chart),
            ),
          ),
          if (chart.series.length > 1) ...[
            const SizedBox(height: 8),
            Wrap(
              spacing: 12,
              runSpacing: 4,
              children: [
                for (var index = 0; index < chart.series.length; index++)
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Container(
                        width: 8,
                        height: 8,
                        decoration: BoxDecoration(
                          color: _chartColors[index % _chartColors.length],
                          shape: BoxShape.circle,
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(
                        chart.series[index].name,
                        style: ionText(size: 12, color: scheme.onSurfaceVariant),
                      ),
                    ],
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _ChartPainter extends CustomPainter {
  _ChartPainter({required this.chart});

  final IonChart chart;

  @override
  void paint(Canvas canvas, Size size) {
    if (chart.kind == 'pie') {
      _pie(canvas, size);
    } else if (chart.kind == 'line') {
      _line(canvas, size);
    } else {
      _bars(canvas, size);
    }
  }

  void _bars(Canvas canvas, Size size) {
    final count = _slotCount;
    if (count == 0) return;
    final bounds = _bounds;
    final span = math.max(bounds.$2 - bounds.$1, 1);
    final slot = size.width / count;
    final seriesCount = chart.series.length;
    for (var slotIndex = 0; slotIndex < count; slotIndex++) {
      for (var seriesIndex = 0; seriesIndex < seriesCount; seriesIndex++) {
        final values = chart.series[seriesIndex].values;
        final value = slotIndex < values.length ? values[slotIndex] : 0.0;
        final barWidth = slot * 0.7 / seriesCount;
        final left = slot * slotIndex + slot * 0.15 + barWidth * seriesIndex;
        final top = size.height * (1 - (value - bounds.$1) / span);
        final rect = Rect.fromLTWH(left, top, barWidth * 0.85, size.height - top);
        canvas.drawRRect(
          RRect.fromRectAndRadius(rect, const Radius.circular(4)),
          Paint()..color = _chartColors[seriesIndex % _chartColors.length],
        );
      }
    }
  }

  void _line(Canvas canvas, Size size) {
    final count = _slotCount;
    if (count == 0) return;
    final bounds = _bounds;
    final span = math.max(bounds.$2 - bounds.$1, 1);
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
        final y = size.height * (1 - (values[index] - bounds.$1) / span);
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
    final rect = Rect.fromLTWH((size.width - side) / 2, 0, side, side);
    var start = -math.pi / 2;
    for (var index = 0; index < values.length; index++) {
      final sweep = values[index].abs() / total * math.pi * 2;
      canvas.drawArc(
        rect.deflate(8),
        start,
        sweep,
        true,
        Paint()..color = _chartColors[index % _chartColors.length],
      );
      start += sweep;
    }
  }

  int get _slotCount {
    var count = chart.labels.length;
    for (final series in chart.series) {
      if (series.values.length > count) count = series.values.length;
    }
    return count;
  }

  (double, double) get _bounds {
    var minValue = 0.0;
    var maxValue = 0.0;
    var seen = false;
    for (final series in chart.series) {
      for (final value in series.values) {
        if (!value.isFinite) continue;
        if (!seen) {
          minValue = math.min(0, value);
          maxValue = math.max(0, value);
          seen = true;
        } else {
          minValue = math.min(minValue, value);
          maxValue = math.max(maxValue, value);
        }
      }
    }
    if (minValue == maxValue) maxValue = minValue + 1;
    return (minValue, maxValue);
  }

  @override
  bool shouldRepaint(covariant _ChartPainter oldDelegate) => oldDelegate.chart != chart;
}
