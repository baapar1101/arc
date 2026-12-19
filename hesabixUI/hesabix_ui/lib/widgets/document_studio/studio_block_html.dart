import 'dart:convert';

import 'package:html/dom.dart' as dom;
import 'package:html/parser.dart' as html;

import 'studio_appearance.dart';
import 'studio_catalog.dart';
import 'studio_document.dart';
import 'studio_render_style.dart' show studioColor;
import 'studio_snapshot_codec.dart';

const _id = 'data-studio-node';
const _image = 'data-studio-image';
const _collection = 'data-studio-collection';
const _columns = 'data-studio-columns';
const _text = 'data-studio-text';
const _colors = {
  'background-color': StudioPaintKey.background,
  'color': StudioPaintKey.color,
};
const _lengths = {
  'height': StudioPaintKey.height,
  'padding-top': StudioPaintKey.paddingTop,
  'padding-right': StudioPaintKey.paddingRight,
  'padding-bottom': StudioPaintKey.paddingBottom,
  'padding-left': StudioPaintKey.paddingLeft,
};

String studioBlockHtml(StudioSnapshot design, {required bool rtl}) {
  String escape(String value) => const HtmlEscape().convert(value);
  final out = StringBuffer(
    '<!doctype html>\n<html dir="${rtl ? 'rtl' : 'ltr'}">\n'
    '<head><meta charset="utf-8"></head>\n<body>\n',
  );
  void block(int id, int depth) {
    final node = design.nodes[id]!;
    final indent = '  ' * depth;
    final container = node.kind.isContainer;
    final tag = switch (node.kind) {
      StudioKind.row || StudioKind.column || StudioKind.grid => 'section',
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
    final style = <String, String>{
      'width': '${node.width}%',
      'text-align': node.alignment.name,
      if (container) ...{
        'display': node.kind == StudioKind.grid ? 'grid' : 'flex',
        if (node.kind != StudioKind.grid) 'flex-direction': node.kind.name,
        'gap': '${node.gap}px',
      },
      if (node.kind == StudioKind.text) 'font-size': '${node.fontSize}px',
      for (final entry in _colors.entries)
        entry.key: ?studioColor(node.paint.values[entry.value]),
      for (final entry in _lengths.entries)
        if (node.paint.length(entry.value) case final value?)
          entry.key: '${value}px',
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
    out.write(
      ' style="${escape(style.entries.map((e) => '${e.key}: ${e.value}').join('; '))}">',
    );
    if (container) {
      out.writeln();
      for (final child in node.children) {
        block(child, depth + 1);
      }
      out.writeln('$indent</$tag>');
    } else if (node.kind == StudioKind.text && (tag == 'ol' || tag == 'ul')) {
      for (final line in node.text.split('\n')) {
        out.write('<li>${escape(line)}</li>');
      }
      out.writeln('</$tag>');
    } else if (node.kind == StudioKind.text) {
      out.writeln('${escape(node.text)}</$tag>');
    } else {
      if (tag == 'table') out.write('</table>');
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
  Never invalid() => throw const FormatException();
  if (source.length > 1000000) invalid();
  final page = html.parse(source);
  if (page.head!.children.any(
        (node) =>
            node.localName != 'meta' ||
            node.attributes.length != 1 ||
            !node.attributes.containsKey('charset'),
      ) ||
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
        (axis != null &&
            (layout == 'grid' || (axis != 'row' && axis != 'column')))) {
      invalid();
    }
    final StudioKind kind;
    if (container) {
      kind = layout == 'grid'
          ? StudioKind.grid
          : axis == 'row'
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
      if (value == null || value < min || value > max) invalid();
      return value;
    }

    final width = number('width', '%', 10, 100, 100);
    final gap = container ? number('gap', 'px', 0, 40, 10) : item.gap;
    final font = kind == StudioKind.text
        ? number('font-size', 'px', 10, 42, 16)
        : item.fontSize;
    final alignment = style.remove('text-align') ?? 'start';
    final align = StudioAlignment.values
        .where((value) => value.name == alignment)
        .firstOrNull;
    if (align == null) invalid();
    for (final entry in _colors.entries) {
      final value = style.remove(entry.key);
      if (value != null && studioColor(value) == null) invalid();
      paint = paint.set(entry.value, value);
    }
    for (final entry in _lengths.entries) {
      final raw = style.remove(entry.key);
      final value = raw == null || !raw.endsWith('px')
          ? null
          : double.tryParse(raw.substring(0, raw.length - 2));
      if (raw != null &&
          (value == null || !value.isFinite || value < 0 || value > 2000)) {
        invalid();
      }
      paint = paint.set(entry.value, value);
    }
    if (style.isNotEmpty) invalid();

    var text = item.text;
    var image = item.image;
    var collection = item.collection;
    var columns = item.columns;
    final blocks = <int>[];
    if (container) {
      for (final child in children(element)) {
        blocks.add(parse(child, depth + 1));
      }
    } else if (kind == StudioKind.text) {
      final list = tag == 'ol' || tag == 'ul';
      if (list) {
        final lines = children(element);
        if (lines.any(
          (line) =>
              line.localName != 'li' ||
              line.attributes.isNotEmpty ||
              line.children.isNotEmpty,
        )) {
          invalid();
        }
        text = lines.map((line) => line.text).join('\n');
      } else {
        if (element.children.isNotEmpty) invalid();
        text = element.text;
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
        invalid();
      }
    } else {
      if (children(element).isNotEmpty) invalid();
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
      alignment: align,
      paint: paint,
      text: text,
      image: image,
      collection: collection,
      columns: columns,
      marks: moveStudioMarks(item.text, text, item.marks),
    );
    return id;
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
  final result = StudioSnapshot(
    nodes,
    nodes.containsKey(previous.selection) ? previous.selection : null,
  );
  decodeStudioSnapshot(encodeStudioSnapshot(result));
  return result;
}

Map<String, String> _readBlockCss(String source) {
  final values = <String, String>{};
  // The supported properties take single values such as 80%, 12px or #126f72.
  // Each property is validated against the block model before it is applied.
  for (final declaration in source.split(';').map((item) => item.trim())) {
    if (declaration.isEmpty) continue;
    final colon = declaration.indexOf(':');
    if (colon < 1) throw const FormatException();
    final property = declaration.substring(0, colon).trim().toLowerCase();
    final value = declaration.substring(colon + 1).trim();
    if (value.isEmpty) throw const FormatException();
    values[property] = value;
  }
  return values;
}
