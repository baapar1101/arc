import 'studio_appearance.dart';
import 'studio_paper.dart';

enum StudioKind {
  row,
  column,
  grid,
  text,
  image,
  table,
  rowReverse,
  columnReverse;

  bool get isContainer =>
      isRow || this == column || this == columnReverse || this == grid;
  bool get isRow => this == row || this == rowReverse;
  bool get isReverse => this == rowReverse || this == columnReverse;
  String get axis => switch (this) {
    row || grid || text || image || table => 'row',
    column => 'column',
    rowReverse => 'row-reverse',
    columnReverse => 'column-reverse',
  };
}

enum StudioAlignment { start, center, end }

enum StudioViewport {
  desktop(1200),
  tablet(768),
  mobile(390);

  const StudioViewport(this.width);
  final double width;
}

enum StudioFont { document, vazirmatn, yekan }

enum StudioProperty { layout, width, gap, fontSize }

typedef StudioOverride = ({
  StudioKind? layout,
  int? width,
  int? gap,
  int? fontSize,
});

typedef StudioStyle = ({StudioKind layout, int width, int gap, int fontSize});

typedef StudioSlot = ({int parent, int index});

class StudioNode {
  StudioNode(
    this.id,
    this.kind, {
    List<int> children = const [],
    this.text = '',
    this.image = '',
    this.collection = '',
    List<String> columns = const [],
    this.width = 100,
    this.gap = 10,
    this.fontSize = 16,
    this.font = StudioFont.document,
    this.alignment = StudioAlignment.start,
    this.paint = const StudioPaint(),
    this.table = const StudioTableDesign(),
    List<StudioMark> marks = const [],
    Map<String, StudioValueFormat> formats = const {},
    Map<StudioViewport, StudioOverride> overrides = const {},
    Map<StudioViewport, int> orders = const {},
    Map<StudioViewport, StudioPaint> spacing = const {},
  }) : children = List.unmodifiable(children),
       columns = List.unmodifiable(columns),
       marks = List.unmodifiable(marks),
       formats = Map.unmodifiable(formats),
       overrides = Map.unmodifiable(overrides),
       orders = Map.unmodifiable(orders),
       spacing = Map.unmodifiable(spacing);

  final int id;
  final StudioKind kind;
  final List<int> children;
  final String text;
  final String image;
  final String collection;
  final List<String> columns;
  final int width;
  final int gap;
  final int fontSize;
  final StudioFont font;
  final StudioAlignment alignment;
  final StudioPaint paint;
  final StudioTableDesign table;
  final List<StudioMark> marks;
  final Map<String, StudioValueFormat> formats;
  final Map<StudioViewport, StudioOverride> overrides;
  final Map<StudioViewport, int> orders;
  final Map<StudioViewport, StudioPaint> spacing;

  StudioPaint paintAt(StudioViewport viewport) {
    var resolved = paint;
    for (final screen in StudioViewport.values.skip(1).take(viewport.index)) {
      resolved = resolved.merge(spacing[screen] ?? const StudioPaint());
    }
    return resolved;
  }

  int? order(StudioViewport viewport) => switch (viewport) {
    StudioViewport.desktop => paint.get<int>(StudioPaintKey.order),
    StudioViewport.tablet => orders[viewport] ?? order(StudioViewport.desktop),
    StudioViewport.mobile => orders[viewport] ?? order(StudioViewport.tablet),
  };

  StudioStyle style(StudioViewport viewport) {
    var layout = kind;
    var resolvedWidth = width;
    var resolvedGap = gap;
    var resolvedFont = fontSize;
    for (final screen in StudioViewport.values.skip(1).take(viewport.index)) {
      final values = overrides[screen];
      layout = values?.layout ?? layout;
      resolvedWidth = values?.width ?? resolvedWidth;
      resolvedGap = values?.gap ?? resolvedGap;
      resolvedFont = values?.fontSize ?? resolvedFont;
    }
    return (
      layout: layout,
      width: resolvedWidth,
      gap: resolvedGap,
      fontSize: resolvedFont,
    );
  }

  StudioViewport source(StudioViewport viewport, StudioProperty property) {
    for (final screen
        in StudioViewport.values
            .take(viewport.index + 1)
            .skip(1)
            .toList()
            .reversed) {
      final values = overrides[screen];
      final value = switch (property) {
        StudioProperty.layout => values?.layout,
        StudioProperty.width => values?.width,
        StudioProperty.gap => values?.gap,
        StudioProperty.fontSize => values?.fontSize,
      };
      if (value != null) return screen;
    }
    return StudioViewport.desktop;
  }

  StudioNode withSetting(
    StudioViewport viewport,
    StudioProperty property,
    Object? value,
  ) {
    if (viewport == StudioViewport.desktop) {
      return switch (property) {
        StudioProperty.layout => copyWith(kind: value as StudioKind?),
        StudioProperty.width => copyWith(width: value as int?),
        StudioProperty.gap => copyWith(gap: value as int?),
        StudioProperty.fontSize => copyWith(fontSize: value as int?),
      };
    }
    final old = overrides[viewport];
    final values = (
      layout: property == StudioProperty.layout
          ? value as StudioKind?
          : old?.layout,
      width: property == StudioProperty.width ? value as int? : old?.width,
      gap: property == StudioProperty.gap ? value as int? : old?.gap,
      fontSize: property == StudioProperty.fontSize
          ? value as int?
          : old?.fontSize,
    );
    return copyWith(overrides: {...overrides, viewport: values});
  }

  StudioNode copyWith({
    int? id,
    StudioKind? kind,
    List<int>? children,
    String? text,
    String? image,
    String? collection,
    List<String>? columns,
    int? width,
    int? gap,
    int? fontSize,
    StudioFont? font,
    StudioAlignment? alignment,
    StudioPaint? paint,
    StudioTableDesign? table,
    List<StudioMark>? marks,
    Map<String, StudioValueFormat>? formats,
    Map<StudioViewport, StudioOverride>? overrides,
    Map<StudioViewport, int>? orders,
    Map<StudioViewport, StudioPaint>? spacing,
  }) => StudioNode(
    id ?? this.id,
    kind ?? this.kind,
    children: children ?? this.children,
    text: text ?? this.text,
    image: image ?? this.image,
    collection: collection ?? this.collection,
    columns: columns ?? this.columns,
    width: width ?? this.width,
    gap: gap ?? this.gap,
    fontSize: fontSize ?? this.fontSize,
    font: font ?? this.font,
    alignment: alignment ?? this.alignment,
    paint: paint ?? this.paint,
    table: table ?? this.table,
    marks: marks ?? this.marks,
    formats: formats ?? this.formats,
    overrides: overrides ?? this.overrides,
    orders: orders ?? this.orders,
    spacing: spacing ?? this.spacing,
  );
}

class StudioBlueprint {
  const StudioBlueprint(this.item, [this.children = const []]);

  final StudioNode item;
  final List<StudioBlueprint> children;
}

class StudioSnapshot {
  StudioSnapshot(
    Map<int, StudioNode> nodes,
    this.selection, {
    this.paper = const StudioPaper(),
  }) : nodes = Map.unmodifiable(nodes);

  final Map<int, StudioNode> nodes;
  final int? selection;
  final StudioPaper paper;

  StudioNode get root => nodes[0]!;
}

class StudioDocument {
  StudioDocument();

  StudioDocument.fromSnapshot(StudioSnapshot snapshot) {
    _current = snapshot;
    _nextId = snapshot.nodes.keys.fold(
      1,
      (next, id) => id >= next ? id + 1 : next,
    );
  }

  static const rootId = 0;
  static const _historyLimit = 100;

  StudioSnapshot _current = StudioSnapshot({
    rootId: StudioNode(rootId, StudioKind.column),
  }, null);
  final _undo = <StudioSnapshot>[];
  final _redo = <StudioSnapshot>[];
  var _nextId = 1;

  StudioSnapshot get current => _current;
  bool get canUndo => _undo.isNotEmpty;
  bool get canRedo => _redo.isNotEmpty;

  void select(int? id) {
    if (id == rootId || (id != null && !_current.nodes.containsKey(id))) return;
    if (id != _current.selection) {
      _current = StudioSnapshot(_current.nodes, id, paper: _current.paper);
    }
  }

  StudioSlot? location(int id) {
    for (final node in _current.nodes.values) {
      final index = node.children.indexOf(id);
      if (index >= 0) return (parent: node.id, index: index);
    }
    return null;
  }

  bool _valid(StudioSlot slot) {
    final parent = _current.nodes[slot.parent];
    return parent != null &&
        parent.kind.isContainer &&
        slot.index >= 0 &&
        slot.index <= parent.children.length;
  }

  bool _contains(int ancestor, int node) =>
      ancestor == node ||
      _current.nodes[ancestor]!.children.any((child) => _contains(child, node));

  int? insert(StudioSlot slot, StudioNode item) =>
      insertBlueprint(slot, StudioBlueprint(item));

  int? insertBlueprint(StudioSlot slot, StudioBlueprint blueprint) {
    bool valid(StudioBlueprint branch) =>
        branch.item.children.isEmpty &&
        (branch.children.isEmpty || branch.item.kind.isContainer) &&
        branch.children.every(valid);
    if (!_valid(slot) || !valid(blueprint)) return null;
    final nodes = {..._current.nodes};
    int add(StudioBlueprint branch) {
      final id = _nextId++;
      nodes[id] = branch.item.copyWith(
        id: id,
        children: branch.children.map(add).toList(),
      );
      return id;
    }

    final root = add(blueprint);
    _insertChild(nodes, slot, root);
    _commit(nodes, root);
    return root;
  }

  void update(StudioNode item, {bool coalesce = false}) {
    final old = _current.nodes[item.id];
    if (old == null ||
        item.id == rootId ||
        old.kind.isContainer != item.kind.isContainer) {
      return;
    }
    _commit(
      {..._current.nodes, item.id: item.copyWith(children: old.children)},
      item.id,
      coalesce: coalesce,
    );
  }

  void resizePair(
    int first,
    int second,
    StudioViewport viewport,
    int firstWidth,
  ) {
    final left = location(first);
    final right = location(second);
    if (left == null ||
        right == null ||
        left.parent != right.parent ||
        left.index + 1 != right.index ||
        _current.nodes[left.parent]!.style(viewport).layout != StudioKind.row) {
      return;
    }
    final nodes = {..._current.nodes};
    final width = firstWidth.clamp(10, 90);
    nodes[first] = nodes[first]!.withSetting(
      viewport,
      StudioProperty.width,
      width,
    );
    nodes[second] = nodes[second]!.withSetting(
      viewport,
      StudioProperty.width,
      100 - width,
    );
    _commit(nodes, _current.selection);
  }

  bool canMove(int id, StudioSlot slot) {
    final source = location(id);
    return source != null &&
        _valid(slot) &&
        !_contains(id, slot.parent) &&
        (source.parent != slot.parent ||
            (slot.index != source.index && slot.index != source.index + 1));
  }

  bool move(int id, StudioSlot slot) {
    if (!canMove(id, slot)) return false;
    final source = location(id)!;
    final nodes = {..._current.nodes};
    final parent = nodes[source.parent]!;
    nodes[parent.id] = parent.copyWith(
      children: [...parent.children]..removeAt(source.index),
    );
    final index = source.parent == slot.parent && source.index < slot.index
        ? slot.index - 1
        : slot.index;
    _insertChild(nodes, (parent: slot.parent, index: index), id);
    _commit(nodes, id);
    return true;
  }

  int? duplicate(int id) {
    final source = location(id);
    final snapshot = copy(id);
    if (source == null || snapshot == null) return null;
    return insertBlueprint((
      parent: source.parent,
      index: source.index + 1,
    ), snapshot);
  }

  StudioBlueprint? copy(int id) {
    final node = _current.nodes[id];
    if (node == null || id == rootId) return null;
    return StudioBlueprint(
      node.copyWith(children: const []),
      List.unmodifiable(node.children.map((child) => copy(child)!)),
    );
  }

  void pasteStyle(int destination, StudioBlueprint from) {
    final target = _current.nodes[destination];
    if (target == null || destination == rootId) return;
    final source = from.item;
    final same = target.kind == source.kind;
    final containers = target.kind.isContainer && source.kind.isContainer;
    final overrides = <StudioViewport, StudioOverride>{};
    for (final screen in {...target.overrides.keys, ...source.overrides.keys}) {
      final previous = target.overrides[screen];
      final copied = source.overrides[screen];
      overrides[screen] = (
        layout: containers ? copied?.layout : previous?.layout,
        width: copied?.width,
        gap: containers ? copied?.gap : previous?.gap,
        fontSize: same && target.kind == StudioKind.text
            ? copied?.fontSize
            : previous?.fontSize,
      );
    }
    final compatible = studioCompatiblePaint(target.kind);
    final tableStyles = {...target.table.styles};
    if (same && target.kind == StudioKind.table) {
      for (final entry in source.table.styles.entries) {
        final field = entry.key.split(':').last;
        if (!entry.key.startsWith('column:') &&
                !entry.key.startsWith('cell:') ||
            target.columns.contains(field)) {
          tableStyles[entry.key] = entry.value;
        }
      }
    }
    update(
      target.copyWith(
        paint: target.paint.merge(source.paint.only(compatible)),
        kind: containers ? source.kind : target.kind,
        width: source.width,
        gap: containers ? source.gap : target.gap,
        alignment: source.alignment,
        font: same ? source.font : target.font,
        fontSize: same ? source.fontSize : target.fontSize,
        overrides: overrides,
        marks: same && source.kind == StudioKind.text
            ? _pasteMarks(source, target)
            : target.marks,
        table: target.table.copyWith(styles: Map.unmodifiable(tableStyles)),
      ),
    );
  }

  List<StudioMark> _pasteMarks(StudioNode source, StudioNode target) {
    if (source.text == target.text) return source.marks;
    var result = target.marks;
    final byField = <String, List<StudioPaint>>{};
    for (final token in studioTokens.allMatches(source.text)) {
      final mark = source.marks
          .where((mark) => mark.start <= token.start && mark.end >= token.end)
          .firstOrNull;
      (byField[token[1]!] ??= []).add(mark?.style ?? const StudioPaint());
    }
    for (final token in studioTokens.allMatches(target.text)) {
      final matching = byField[token[1]];
      if (matching != null && matching.isNotEmpty) {
        result = setStudioMark(
          result,
          token.start,
          token.end,
          matching.removeAt(0),
        );
      }
    }
    return result;
  }

  void remove(int id) {
    final source = location(id);
    if (source == null) return;
    final nodes = {..._current.nodes};
    final parent = nodes[source.parent]!;
    nodes[parent.id] = parent.copyWith(
      children: [...parent.children]..removeAt(source.index),
    );
    void removeBranch(int id) {
      final node = nodes.remove(id)!;
      node.children.forEach(removeBranch);
    }

    removeBranch(id);
    _commit(nodes, parent.id == rootId ? null : parent.id);
  }

  void undo() {
    if (!canUndo) return;
    _redo.add(_current);
    _current = _undo.removeLast();
  }

  void redo() {
    if (!canRedo) return;
    _undo.add(_current);
    _current = _redo.removeLast();
  }

  void applyHtmlSnapshot(StudioSnapshot snapshot) {
    for (final id in snapshot.nodes.keys) {
      if (id >= _nextId) _nextId = id + 1;
    }
    _commit(snapshot.nodes, snapshot.selection, paper: snapshot.paper);
  }

  void updatePaper(StudioPaper paper) {
    if (paper.valid && paper != _current.paper) {
      _commit(_current.nodes, _current.selection, paper: paper);
    }
  }

  void _insertChild(Map<int, StudioNode> nodes, StudioSlot slot, int id) {
    final parent = nodes[slot.parent]!;
    nodes[parent.id] = parent.copyWith(
      children: [...parent.children]..insert(slot.index, id),
    );
  }

  void _commit(
    Map<int, StudioNode> nodes,
    int? selection, {
    bool coalesce = false,
    StudioPaper? paper,
  }) {
    if (!coalesce) {
      _undo.add(_current);
      if (_undo.length > _historyLimit) _undo.removeAt(0);
    }
    _redo.clear();
    _current = StudioSnapshot(nodes, selection, paper: paper ?? _current.paper);
  }
}

Iterable<StudioPaintKey> studioCompatiblePaint(StudioKind kind) sync* {
  yield* studioBoxPaintKeys.where(
    (key) => key != StudioPaintKey.justify || kind.isContainer,
  );
  if (kind == StudioKind.text || kind == StudioKind.table) {
    yield* StudioPaintKey.values
        .skip(StudioPaintKey.family.index)
        .take(StudioPaintKey.imageFit.index - StudioPaintKey.family.index);
  }
  if (kind == StudioKind.table) {
    yield* StudioPaintKey.values
        .skip(StudioPaintKey.tableLayout.index)
        .take(
          StudioPaintKey.borderTopStyle.index -
              StudioPaintKey.tableLayout.index,
        );
  }
  if (kind == StudioKind.image) yield StudioPaintKey.imageFit;
}

/// Preserves existing text around the caret, including bindings already placed.
String insertStudioToken(String text, int start, int end, String field) {
  final safeStart = start < 0
      ? text.length
      : start.clamp(0, text.length).toInt();
  final safeEnd = end < safeStart
      ? safeStart
      : end.clamp(safeStart, text.length).toInt();
  return text.replaceRange(safeStart, safeEnd, '{{$field}}');
}
