import 'studio_appearance.dart';
import 'studio_document.dart';
import 'studio_paper.dart';

typedef _Json = Map<String, dynamic>;

const studioSnapshotVersion = 1;

class StudioSnapshotException implements Exception {
  const StudioSnapshotException({this.unsupported = false});

  final bool unsupported;
}

Map<String, dynamic> encodeStudioSnapshot(StudioSnapshot snapshot) => {
  'schema_version': studioSnapshotVersion,
  if (snapshot.paper != const StudioPaper()) 'paper': snapshot.paper.toJson(),
  'nodes': [
    for (final id in (snapshot.nodes.keys.toList()..sort()))
      _encodeNode(snapshot.nodes[id]!),
  ],
};

_Json _encodePaint(StudioPaint paint) => {
  for (final entry in paint.values.entries) entry.key.name: entry.value,
};

_Json _encodeNode(StudioNode node) => {
  'id': node.id,
  'kind': node.kind.name,
  if (node.children.isNotEmpty) 'children': node.children,
  if (node.text.isNotEmpty) 'text': node.text,
  if (node.image.isNotEmpty) 'image': node.image,
  if (node.collection.isNotEmpty) 'collection': node.collection,
  if (node.columns.isNotEmpty) 'columns': node.columns,
  'width': node.width,
  'gap': node.gap,
  'fontSize': node.fontSize,
  'font': node.font.name,
  'alignment': node.alignment.name,
  if (!node.paint.isEmpty) 'paint': _encodePaint(node.paint),
  if (node.kind == StudioKind.table)
    'table': {
      'styles': {
        for (final entry in node.table.styles.entries)
          entry.key: _encodePaint(entry.value),
      },
      'cellPatterns': node.table.cellPatterns,
      'footerField': node.table.footerField,
      'footerLabel': node.table.footerLabel,
    },
  if (node.marks.isNotEmpty)
    'marks': [
      for (final mark in node.marks)
        {
          'start': mark.start,
          'end': mark.end,
          'paint': _encodePaint(mark.style),
        },
    ],
  if (node.formats.isNotEmpty)
    'formats': {
      for (final entry in node.formats.entries)
        entry.key: _encodeFormat(entry.value),
    },
  if (node.overrides.isNotEmpty)
    'overrides': {
      for (final entry in node.overrides.entries)
        entry.key.name: {
          'layout': entry.value.layout?.name,
          'width': entry.value.width,
          'gap': entry.value.gap,
          'fontSize': entry.value.fontSize,
        },
    },
  if (node.orders.isNotEmpty)
    'orders': {
      for (final entry in node.orders.entries) entry.key.name: entry.value,
    },
  if (node.spacing.isNotEmpty)
    'spacing': {
      for (final entry in node.spacing.entries)
        entry.key.name: _encodePaint(entry.value),
    },
};

_Json _encodeFormat(StudioValueFormat format) => {
  'decimals': format.decimals,
  'grouped': format.grouped,
  'persianDigits': format.persianDigits,
  'currency': format.currency,
  'calendar': format.calendar,
  'datePattern': format.datePattern,
  'prefix': format.prefix,
  'suffix': format.suffix,
  'empty': format.empty,
  'hideEmpty': format.hideEmpty,
  'yes': format.yes,
  'no': format.no,
};

StudioSnapshot decodeStudioSnapshot(Object? raw) {
  if (raw is! Map<String, dynamic> || raw['schema_version'] is! int) {
    throw const StudioSnapshotException();
  }
  if (raw['schema_version'] != studioSnapshotVersion) {
    throw const StudioSnapshotException(unsupported: true);
  }
  try {
    final nodes = <int, StudioNode>{};
    final rows = raw['nodes'] as List;
    if (rows.isEmpty || rows.length > 1000) throw const FormatException();
    for (final row in rows) {
      final node = _decodeNode(row as _Json);
      if (nodes.containsKey(node.id)) throw const FormatException();
      nodes[node.id] = node;
    }
    if (nodes[StudioDocument.rootId]?.kind != StudioKind.column) {
      throw const FormatException();
    }
    final pending = [(StudioDocument.rootId, 0)];
    final seen = <int>{};
    while (pending.isNotEmpty) {
      final (id, depth) = pending.removeLast();
      final node = nodes[id];
      if (node == null ||
          !seen.add(id) ||
          depth > 64 ||
          !node.kind.isContainer && node.children.isNotEmpty) {
        throw const FormatException();
      }
      pending.addAll(node.children.map((child) => (child, depth + 1)));
    }
    if (seen.length != nodes.length) throw const FormatException();
    return StudioSnapshot(
      nodes,
      null,
      paper: raw.containsKey('paper')
          ? StudioPaper.fromJson(raw['paper'])
          : const StudioPaper(),
    );
  } on TypeError {
    throw const StudioSnapshotException();
  } on ArgumentError {
    throw const StudioSnapshotException();
  } on FormatException {
    throw const StudioSnapshotException();
  }
}

int _range(int value, int min, int max) {
  if (value < min || value > max) throw const FormatException();
  return value;
}

int? _optionalRange(Object? value, int min, int max) =>
    value == null ? null : _range(value as int, min, max);

_Json _object(Object? value) => (value as _Json?) ?? const {};

StudioNode _decodeNode(_Json raw) {
  final text = raw['text'] as String? ?? '';
  final kind = StudioKind.values.byName(raw['kind'] as String);
  final table = _object(raw['table']);
  return StudioNode(
    _range(raw['id'] as int, 0, 2147483646),
    kind,
    children: (raw['children'] as List? ?? const []).cast<int>(),
    text: text,
    image: raw['image'] as String? ?? '',
    collection: raw['collection'] as String? ?? '',
    columns: (raw['columns'] as List? ?? const []).cast<String>(),
    width: _optionalRange(raw['width'], 10, 100) ?? 100,
    gap: _optionalRange(raw['gap'], 0, 40) ?? 10,
    fontSize: _optionalRange(raw['fontSize'], 10, 42) ?? 16,
    font: StudioFont.values.byName(raw['font'] as String? ?? 'document'),
    alignment: StudioAlignment.values.byName(
      raw['alignment'] as String? ?? 'start',
    ),
    paint: _decodePaint(raw['paint']),
    table: StudioTableDesign(
      styles: Map.unmodifiable(
        _object(
          table['styles'],
        ).map((key, value) => MapEntry(key, _decodePaint(value))),
      ),
      cellPatterns: Map.unmodifiable(
        _object(table['cellPatterns']).cast<String, String>(),
      ),
      footerField: table['footerField'] as String? ?? '',
      footerLabel: table['footerLabel'] as String? ?? '',
    ),
    marks: [
      for (final item in (raw['marks'] as List? ?? const []))
        _decodeMark(item as _Json, text.length),
    ],
    formats: _object(
      raw['formats'],
    ).map((key, value) => MapEntry(key, _decodeFormat(value as _Json))),
    overrides: _object(raw['overrides']).map((key, value) {
      final viewport = StudioViewport.values.byName(key);
      if (viewport == StudioViewport.desktop) throw const FormatException();
      return MapEntry(viewport, _decodeOverride(value as _Json, kind));
    }),
    orders: _object(raw['orders']).map((key, value) {
      final viewport = StudioViewport.values.byName(key);
      if (viewport == StudioViewport.desktop) throw const FormatException();
      return MapEntry(viewport, _range(value as int, -1000, 1000));
    }),
    spacing: _object(raw['spacing']).map((key, value) {
      final viewport = StudioViewport.values.byName(key);
      final paint = _decodePaint(value);
      if (viewport == StudioViewport.desktop ||
          paint.values.keys.any(
            (key) =>
                !studioResponsiveSpacing.contains(key) ||
                paint.length(key)! < 0 ||
                paint.length(key)! > 2000,
          )) {
        throw const FormatException();
      }
      return MapEntry(viewport, paint);
    }),
  );
}

StudioMark _decodeMark(_Json raw, int length) {
  final start = _range(raw['start'] as int, 0, length);
  return (
    start: start,
    end: _range(raw['end'] as int, start + 1, length),
    style: _decodePaint(raw['paint']),
  );
}

StudioOverride _decodeOverride(_Json raw, StudioKind kind) {
  final layout = raw['layout'] == null
      ? null
      : StudioKind.values.byName(raw['layout'] as String);
  if (layout != null && (!layout.isContainer || !kind.isContainer)) {
    throw const FormatException();
  }
  return (
    layout: layout,
    width: _optionalRange(raw['width'], 10, 100),
    gap: _optionalRange(raw['gap'], 0, 40),
    fontSize: _optionalRange(raw['fontSize'], 10, 42),
  );
}

StudioValueFormat _decodeFormat(_Json raw) => StudioValueFormat(
  decimals: _optionalRange(raw['decimals'], 0, 8),
  grouped: raw['grouped'] as bool? ?? true,
  persianDigits: raw['persianDigits'] as bool? ?? false,
  currency: raw['currency'] as bool? ?? false,
  calendar: raw['calendar'] as String? ?? 'source',
  datePattern: raw['datePattern'] as String? ?? 'slash',
  prefix: raw['prefix'] as String? ?? '',
  suffix: raw['suffix'] as String? ?? '',
  empty: raw['empty'] as String? ?? '—',
  hideEmpty: raw['hideEmpty'] as bool? ?? false,
  yes: raw['yes'] as String?,
  no: raw['no'] as String?,
);

StudioPaint _decodePaint(Object? raw) {
  var paint = const StudioPaint();
  for (final entry in _object(raw).entries) {
    final key = StudioPaintKey.values.byName(entry.key);
    final value = entry.value;
    final valid = switch (key) {
      StudioPaintKey.italic ||
      StudioPaintKey.underline ||
      StudioPaintKey.strike ||
      StudioPaintKey.collapse ||
      StudioPaintKey.tabular => value is bool,
      StudioPaintKey.weight => value is int && value >= 100 && value <= 900,
      StudioPaintKey.order => value is int && value >= -1000 && value <= 1000,
      StudioPaintKey.self ||
      StudioPaintKey.justify ||
      StudioPaintKey.background ||
      StudioPaintKey.backgroundImage ||
      StudioPaintKey.backgroundSize ||
      StudioPaintKey.backgroundPosition ||
      StudioPaintKey.backgroundRepeat ||
      StudioPaintKey.borderColor ||
      StudioPaintKey.borderStyle ||
      StudioPaintKey.borderTopStyle ||
      StudioPaintKey.borderRightStyle ||
      StudioPaintKey.borderBottomStyle ||
      StudioPaintKey.borderLeftStyle ||
      StudioPaintKey.borderTopColor ||
      StudioPaintKey.borderRightColor ||
      StudioPaintKey.borderBottomColor ||
      StudioPaintKey.borderLeftColor ||
      StudioPaintKey.shadowColor ||
      StudioPaintKey.alignItems ||
      StudioPaintKey.alignContent ||
      StudioPaintKey.flexWrap ||
      StudioPaintKey.flexBasis ||
      StudioPaintKey.family ||
      StudioPaintKey.fallback ||
      StudioPaintKey.color ||
      StudioPaintKey.highlight ||
      StudioPaintKey.align ||
      StudioPaintKey.direction ||
      StudioPaintKey.wrap ||
      StudioPaintKey.block ||
      StudioPaintKey.transform ||
      StudioPaintKey.imageFit ||
      StudioPaintKey.tableLayout ||
      StudioPaintKey.vertical ||
      StudioPaintKey.negative ||
      StudioPaintKey.columnMode => value is String,
      _ => value is num && value.isFinite,
    };
    if (!valid) throw const FormatException();
    paint = paint.set(key, value);
  }
  return paint;
}
