import 'dart:convert';

import 'package:html/dom.dart' as dom;
import 'package:html/parser.dart' as html;

import 'studio_appearance.dart';
import 'studio_catalog.dart';
import 'studio_document.dart';
import 'studio_snapshot_codec.dart';
import 'studio_style_css.dart';

const _id = 'data-studio-node';
const _image = 'data-studio-image';
const _collection = 'data-studio-collection';
const _columns = 'data-studio-columns';
const _text = 'data-studio-text';
const _responsive = 'data-studio-responsive';
const studioScreenBreakpoints = {
  StudioViewport.tablet: 900,
  StudioViewport.mobile: 520,
};
const _tableRegions = {'thead': 'header-divider', 'tbody': 'row-divider'};

StudioKind _axis(String axis) => switch (axis) {
  'row' => StudioKind.row,
  'column' => StudioKind.column,
  'row-reverse' => StudioKind.rowReverse,
  'column-reverse' => StudioKind.columnReverse,
  _ => invalidStudioCss('flex-direction'),
};

String studioBlockHtml(StudioSnapshot design, {required bool rtl}) {
  String escape(String value) => const HtmlEscape().convert(value);
  final out = StringBuffer(
    '<!doctype html>\n<html dir="${rtl ? 'rtl' : 'ltr'}">\n'
    '<head><meta charset="utf-8">\n<style $_responsive>\n',
  );
  final sortedIds =
      design.nodes.keys.where((id) => id != StudioDocument.rootId).toList()
        ..sort();
  for (final (device, breakpoint) in studioScreenBreakpoints.entries.map(
    (entry) => (entry.key, entry.value),
  )) {
    final rules = <String>[];
    for (final id in sortedIds) {
      final node = design.nodes[id]!;
      final override = node.overrides[device];
      final css = <String, String>{
        if (override?.layout case final layout?) ...{
          'display': layout == StudioKind.grid ? 'grid' : 'flex',
          if (layout != StudioKind.grid) 'flex-direction': layout.axis,
        },
        if (override?.width case final width?) 'width': '$width%',
        if (override?.gap case final gap?) 'gap': '${gap}px',
        if (override?.fontSize case final size?) 'font-size': '${size}px',
        if (node.orders[device] case final order?) 'order': '$order',
        if (node.spacing[device] case final spacing?)
          ...studioEditableCss(spacing),
      };
      if (css.isNotEmpty) {
        final declarations = studioSerializeCss(
          css.map((name, value) => MapEntry(name, '$value !important')),
        );
        rules.add('  [$_id="${node.id}"] { $declarations; }');
      }
    }
    if (rules.isNotEmpty) {
      out.writeln(
        '@media (max-width: ${breakpoint}px) {\n${rules.join('\n')}\n}',
      );
    }
  }
  out.writeln('</style>\n</head>\n<body>');

  String marked(StudioNode node, int start, int end) {
    final result = StringBuffer();
    var cursor = start;
    for (final mark in node.marks) {
      if (mark.end <= cursor || mark.start >= end) continue;
      final from = mark.start.clamp(cursor, end);
      final to = mark.end.clamp(from, end);
      result.write(escape(node.text.substring(cursor, from)));
      final css = escape(
        studioSerializeCss(studioEditableCss(mark.style, inline: true)),
      );
      result.write(
        '<span style="$css">${escape(node.text.substring(from, to))}</span>',
      );
      cursor = to;
    }
    result.write(escape(node.text.substring(cursor, end)));
    return result.toString();
  }

  void block(int id, int depth) {
    final node = design.nodes[id]!;
    final indent = '  ' * depth;
    final container = node.kind.isContainer;
    final tag = switch (node.kind) {
      StudioKind.row ||
      StudioKind.column ||
      StudioKind.rowReverse ||
      StudioKind.columnReverse ||
      StudioKind.grid => 'section',
      StudioKind.image => 'img',
      StudioKind.table => 'table',
      StudioKind.text => switch (node.paint.get<String>(StudioPaintKey.block)) {
        'heading' => 'h2',
        'paragraph' => 'p',
        'numbered' => 'ol',
        'bulleted' => 'ul',
        _ => 'div',
      },
    };
    final paint =
        node.kind == StudioKind.text &&
            node.font != StudioFont.document &&
            node.paint.get<String>(StudioPaintKey.family) == null
        ? node.paint.set(StudioPaintKey.family, node.font.name)
        : node.paint;
    final style = <String, String>{
      'width': '${node.width}%',
      'text-align': node.alignment.name,
      if (container) ...{
        'display': node.kind == StudioKind.grid ? 'grid' : 'flex',
        if (node.kind != StudioKind.grid) 'flex-direction': node.kind.axis,
        'gap': '${node.gap}px',
      },
      if (node.kind == StudioKind.text) 'font-size': '${node.fontSize}px',
      ...studioEditableCss(paint),
    };
    out.write('$indent<$tag $_id="$id"');
    if (node.kind == StudioKind.text && tag == 'div') out.write(' $_text');
    if (node.kind == StudioKind.image) {
      out.write(' $_image="${escape(node.image)}"');
    }
    if (node.kind == StudioKind.table) {
      out.write(
        ' $_collection="${escape(node.collection)}"'
        ' $_columns="${escape(node.columns.join(','))}"',
      );
    }
    out.write(' style="${escape(studioSerializeCss(style))}">');
    if (container) {
      out.writeln();
      for (final child in node.children) {
        block(child, depth + 1);
      }
      out.writeln('$indent</$tag>');
    } else if (node.kind == StudioKind.text && (tag == 'ol' || tag == 'ul')) {
      var offset = 0;
      for (final line in node.text.split('\n')) {
        out.write('<li>${marked(node, offset, offset + line.length)}</li>');
        offset += line.length + 1;
      }
      out.writeln('</$tag>');
    } else if (node.kind == StudioKind.text) {
      out.writeln('${marked(node, 0, node.text.length)}</$tag>');
    } else {
      if (tag == 'table') {
        if (_tableRegions.values.any(
          (region) => !node.table.local(region).isEmpty,
        )) {
          for (final entry in _tableRegions.entries) {
            final css = escape(
              studioSerializeCss(
                studioEditableCss(node.table.local(entry.value)),
              ),
            );
            out.write('<${entry.key} style="$css"></${entry.key}>');
          }
        }
        out.write('</table>');
      }
      out.writeln();
    }
  }

  for (final id in design.root.children) {
    block(id, 1);
  }
  return (out..write('</body>\n</html>')).toString();
}

StudioSnapshot readStudioBlockHtml(
  String source,
  StudioSnapshot previous,
  StudioCatalog catalog,
) {
  Never invalid() => invalidStudioCss('HTML');
  if (source.length > 1000000) invalid();
  final page = html.parse(source);
  if (page
      .querySelectorAll('style')
      .any(
        (style) =>
            RegExp(r'@page\b', caseSensitive: false).hasMatch(style.text),
      )) {
    throw const FormatException('@page');
  }
  final media = page.head!.children
      .where(
        (node) =>
            node.localName == 'style' &&
            node.attributes.length == 1 &&
            node.attributes.containsKey(_responsive),
      )
      .toList();
  if (page.head!.children.any(
        (node) =>
            !media.contains(node) &&
            (node.localName != 'meta' ||
                node.attributes.length != 1 ||
                !node.attributes.containsKey('charset')),
      ) ||
      media.length > 1 ||
      page.documentElement!.attributes.keys.any(
        (key) => key != 'dir' && key != 'lang',
      ) ||
      page.body!.attributes.isNotEmpty) {
    invalid();
  }
  final nodes = <int, StudioNode>{};
  final used = <int>{StudioDocument.rootId};
  var next = previous.nodes.keys.fold(
    1,
    (next, id) => id >= next ? id + 1 : next,
  );
  final blockIds = <int, int>{};

  List<dom.Element> children(dom.Element element) {
    if (element.nodes.whereType<dom.Text>().any(
      (text) => text.data.trim().isNotEmpty,
    )) {
      invalid();
    }
    return element.children;
  }

  int parse(dom.Element element, int depth) {
    if (used.length >= 1000 || depth > 64) invalid();
    final attrs = element.attributes;
    final tag = element.localName;
    final oldId = int.tryParse(attrs[_id] ?? '');
    if (attrs.containsKey(_id) && (oldId == null || oldId <= 0)) invalid();
    final old = previous.nodes[oldId];
    final id = old?.id ?? next++;
    if (!used.add(id)) invalid();
    if (oldId != null && blockIds.putIfAbsent(oldId, () => id) != id) invalid();

    try {
      final style = _readBlockCss(attrs['style'] ?? '');
      final container =
          tag == 'section' ||
          (tag == 'div' &&
              !attrs.containsKey(_text) &&
              (element.children.isNotEmpty || style.containsKey('display')));
      final layout = style.remove('display');
      final axis = style.remove('flex-direction');
      if ((!container && (layout != null || axis != null)) ||
          (layout != null && layout != 'flex' && layout != 'grid') ||
          (axis != null && layout == 'grid')) {
        invalid();
      }
      final StudioKind kind;
      if (container) {
        kind = layout == 'grid'
            ? StudioKind.grid
            : axis != null
            ? _axis(axis)
            : layout == 'flex'
            ? StudioKind.row
            : StudioKind.column;
      } else {
        kind = switch (tag) {
          'img' => StudioKind.image,
          'table' => StudioKind.table,
          'div' || 'p' || 'h2' || 'ol' || 'ul' || 'span' => StudioKind.text,
          _ => invalid(),
        };
      }
      if (old != null &&
          old.kind != kind &&
          !(old.kind.isContainer && container)) {
        invalid();
      }
      if (attrs.keys.any(
        (key) =>
            key != _id &&
            key != 'style' &&
            !(tag == 'div' && !container && key == _text) &&
            !(kind == StudioKind.image && key == _image) &&
            !(kind == StudioKind.table &&
                (key == _collection || key == _columns)),
      )) {
        invalid();
      }

      final item = old ?? StudioNode(id, kind);
      var paint = item.paint;
      int number(String property, String unit, int min, int max, int fallback) {
        final raw = style.remove(property);
        if (raw == null) return fallback;
        final value = raw.endsWith(unit)
            ? int.tryParse(raw.substring(0, raw.length - unit.length))
            : null;
        if (value == null || value < min || value > max) {
          invalidStudioCss(property);
        }
        return value;
      }

      final width = number('width', '%', 10, 100, 100);
      final gapParts = container ? style['gap']?.split(RegExp(r'\s+')) : null;
      if (gapParts?.length == 2) {
        style.remove('gap');
        style.putIfAbsent('row-gap', () => gapParts!.first);
        style.putIfAbsent('column-gap', () => gapParts!.last);
      }
      final gap = container ? number('gap', 'px', 0, 40, 10) : item.gap;
      final font = kind == StudioKind.text
          ? number('font-size', 'px', 10, 42, 16)
          : item.fontSize;
      final alignment = style['text-align'] ?? 'start';
      final align = StudioAlignment.values
          .where((value) => value.name == alignment)
          .firstOrNull;
      if (align != null) style.remove('text-align');
      paint = readStudioEditableCss(style, paint);
      if (style.isNotEmpty) invalidStudioCss(style.keys.first);

      var text = item.text;
      var image = item.image;
      var collection = item.collection;
      var columns = item.columns;
      var table = item.table;
      var marks = item.marks;
      final blocks = <int>[];
      if (container) {
        for (final child in children(element)) {
          blocks.add(parse(child, depth + 1));
        }
      } else if (kind == StudioKind.text) {
        final list = tag == 'ol' || tag == 'ul';
        final raw = StringBuffer();
        final ranges = <StudioMark>[];
        void runs(dom.Node node, StudioPaint inherited, {bool styled = false}) {
          if (node is dom.Text) {
            final start = raw.length;
            raw.write(node.data);
            if (styled && raw.length > start) {
              ranges.add((start: start, end: raw.length, style: inherited));
            }
          } else if (node is dom.Element &&
              node.localName == 'span' &&
              node.attributes.keys.every((key) => key == 'style')) {
            final css = _readBlockCss(node.attributes['style'] ?? '');
            final from = raw.length;
            final to = from + node.text.length;
            final old = item.marks
                .where((mark) => mark.start == from && mark.end == to)
                .firstOrNull;
            final styling = inherited.merge(
              readStudioEditableCss(
                css,
                old?.style ?? const StudioPaint(),
                inline: true,
              ),
            );
            if (css.isNotEmpty) invalidStudioCss(css.keys.first);
            for (final child in node.nodes) {
              runs(child, styling, styled: true);
            }
          } else {
            invalidStudioCss('inline markup');
          }
        }

        if (list) {
          final lines = children(element);
          if (lines.any(
            (line) => line.localName != 'li' || line.attributes.isNotEmpty,
          )) {
            invalid();
          }
          for (final (index, line) in lines.indexed) {
            if (index > 0) raw.write('\n');
            for (final child in line.nodes) {
              runs(child, const StudioPaint());
            }
          }
        } else {
          for (final child in element.nodes) {
            runs(child, const StudioPaint());
          }
        }
        text = raw.toString();
        marks = ranges.where((mark) => !mark.style.isEmpty).toList();
        for (final token in studioTokens.allMatches(text)) {
          if (marks.any(
            (mark) =>
                mark.start < token.end &&
                mark.end > token.start &&
                (mark.start > token.start || mark.end < token.end),
          )) {
            invalidStudioCss(token[0]!);
          }
        }
        paint = paint.set(StudioPaintKey.block, switch (tag) {
          'p' => 'paragraph',
          'h2' => 'heading',
          'ol' => 'numbered',
          'ul' => 'bulleted',
          _ =>
            item.paint.get<String>(StudioPaintKey.block) == 'normal'
                ? 'normal'
                : null,
        });
      } else if (kind == StudioKind.image) {
        image = attrs[_image] ?? '';
        if (image != item.image &&
            image.isNotEmpty &&
            catalog.fields[image]?.isImage != true) {
          invalidStudioCss('display / flex-direction');
        }
      } else {
        final seen = <String>{};
        for (final section in children(element)) {
          final region = _tableRegions[section.localName];
          if (region == null ||
              !seen.add(region) ||
              children(section).isNotEmpty ||
              section.attributes.keys.any((key) => key != 'style')) {
            invalidStudioCss('table structure');
          }
          final css = _readBlockCss(section.attributes['style'] ?? '');
          final line = readStudioEditableCss(css, table.local(region));
          if (css.isNotEmpty) invalidStudioCss(css.keys.first);
          table = table.set(region, line);
        }
        collection = attrs[_collection] ?? '';
        final raw = attrs[_columns] ?? '';
        columns = raw.isEmpty
            ? const []
            : raw.split(',').map((field) => field.trim()).toList();
        if (columns.toSet().length != columns.length ||
            columns.any(
              (field) =>
                  catalog.fields[field]?.collection != collection &&
                  (collection != item.collection ||
                      !item.columns.contains(field)),
            )) {
          invalid();
        }
      }
      nodes[id] = item.copyWith(
        kind: kind,
        children: blocks,
        width: width,
        gap: gap,
        fontSize: font,
        font: kind == StudioKind.text ? StudioFont.document : item.font,
        alignment: align ?? item.alignment,
        paint: paint,
        text: text,
        image: image,
        collection: collection,
        columns: columns,
        marks: marks,
        table: table,
      );
      return id;
    } on FormatException catch (error) {
      if (error.message.startsWith('#')) rethrow;
      throw FormatException('#${oldId ?? id} <$tag> ${error.message}');
    }
  }

  final root = previous.root;
  final topLevel = children(page.body!);
  final content =
      topLevel.length == 1 &&
          topLevel.single.localName == 'main' &&
          topLevel.single.attributes.isEmpty
      ? children(topLevel.single)
      : topLevel;
  nodes[root.id] = root.copyWith(
    children: [for (final child in content) parse(child, 1)],
  );
  if (media.isNotEmpty) _applyMedia(media.single.text, nodes, blockIds);
  final result = StudioSnapshot(
    nodes,
    nodes.containsKey(previous.selection) ? previous.selection : null,
    paper: previous.paper,
  );
  decodeStudioSnapshot(encodeStudioSnapshot(result));
  return result;
}

void _applyMedia(String source, Map<int, StudioNode> nodes, Map<int, int> ids) {
  for (final node in nodes.values.toList()) {
    nodes[node.id] = node.copyWith(overrides: {}, orders: {}, spacing: {});
  }
  const mediaPrefix = r'@media\s*\(\s*max-width\s*:\s*(900|520)px\s*\)\s*\{';
  final groups = RegExp('$mediaPrefix((?:[^{}]|\\{[^{}]*\\})*)\\}');
  final rules = RegExp(r'\[data-studio-node\s*=\s*"([0-9]+)"\]\s*\{([^{}]*)\}');
  if (source.replaceAll(groups, '').trim().isNotEmpty) {
    invalidStudioCss('@media');
  }
  for (final group in groups.allMatches(source)) {
    final device = group[1] == '900'
        ? StudioViewport.tablet
        : StudioViewport.mobile;
    final content = group[2]!;
    if (content.replaceAll(rules, '').trim().isNotEmpty) {
      invalidStudioCss('@media selector');
    }
    for (final rule in rules.allMatches(content)) {
      final id = ids[int.parse(rule[1]!)];
      var node = nodes[id];
      if (node == null) invalidStudioCss('#${rule[1]} @media selector');
      try {
        final css = _readBlockCss(rule[2]!).map(
          (property, value) => MapEntry(
            property,
            value.replaceFirst(RegExp(r'\s*!important$'), '').trim(),
          ),
        );
        final layout = css.remove('display');
        final axis = css.remove('flex-direction');
        if (layout != null || axis != null) {
          if (!node.kind.isContainer ||
              (layout != null && layout != 'grid' && layout != 'flex') ||
              (layout == 'grid' && axis != null)) {
            invalidStudioCss('display');
          }
          node = node.withSetting(
            device,
            StudioProperty.layout,
            layout == 'grid' ? StudioKind.grid : _axis(axis ?? 'row'),
          );
        }
        for (final (key, unit, min, max, property) in const [
          ('width', '%', 10, 100, StudioProperty.width),
          ('gap', 'px', 0, 40, StudioProperty.gap),
          ('font-size', 'px', 10, 42, StudioProperty.fontSize),
        ]) {
          final raw = css.remove(key);
          if (raw == null) continue;
          final value = raw.endsWith(unit)
              ? int.tryParse(raw.substring(0, raw.length - unit.length))
              : null;
          if (value == null || value < min || value > max) {
            invalidStudioCss(key);
          }
          node = node!.withSetting(device, property, value);
        }
        if (css.remove('order') case final value?) {
          final order = int.tryParse(value);
          if (order == null || order < -1000 || order > 1000) {
            invalidStudioCss('order');
          }
          node = node!.copyWith(orders: {...node.orders, device: order});
        }
        final spacing = readStudioEditableCss(css, const StudioPaint());
        if (css.isNotEmpty) invalidStudioCss(css.keys.first);
        for (final property in spacing.values.keys) {
          if (!studioResponsiveSpacing.contains(property)) {
            invalidStudioCss(
              studioEditableCss(spacing.only([property])).keys.firstOrNull ??
                  property.name,
            );
          }
        }
        if (!spacing.isEmpty) {
          node = node!.copyWith(spacing: {...node.spacing, device: spacing});
        }
        nodes[id!] = node!;
      } on FormatException catch (error) {
        throw FormatException(
          '#${rule[1]} @media ${group[1]}px ${error.message}',
        );
      }
    }
  }
}

Map<String, String> _readBlockCss(String source) {
  final values = <String, String>{};
  // The supported properties take single values such as 80%, 12px or #126f72.
  // Each property is validated against the block model before it is applied.
  for (final declaration in source.split(';').map((item) => item.trim())) {
    if (declaration.isEmpty) continue;
    final colon = declaration.indexOf(':');
    if (colon < 1) invalidStudioCss(declaration);
    final property = declaration.substring(0, colon).trim().toLowerCase();
    final value = declaration.substring(colon + 1).trim();
    if (value.isEmpty || values.containsKey(property)) {
      invalidStudioCss(property);
    }
    values[property] = value;
  }
  return values;
}
