import 'studio_appearance.dart';
import 'studio_style_css.dart';
import 'studio_catalog.dart';
import 'studio_document.dart';

typedef StudioRun = ({String text, StudioPaint style, String? field});

final _strongCharacter = RegExp(
  r'[A-Za-z\u05d0-\u05ea\u0620-\u064a\u066e-\u06d3\u0750-\u08ff]',
);

String? studioBaseDirection(String text) {
  final first = _strongCharacter.firstMatch(text);
  if (first == null) return null;
  return first[0]!.codeUnitAt(0) < 128 ? 'ltr' : 'rtl';
}

Iterable<StudioRun> studioRuns(
  StudioNode node,
  StudioCatalog catalog, {
  bool editing = false,
}) sync* {
  var offset = 0;
  for (final token in studioTokens.allMatches(node.text)) {
    yield* _literalRuns(node, offset, token.start);
    final id = token[1]!;
    final field = catalog.fields[id];
    final mark = node.marks
        .where((mark) => mark.start <= token.start && mark.end >= token.end)
        .firstOrNull;
    final available =
        field != null && !field.isImage && field.collection == null;
    yield (
      text: editing || !available
          ? token[0]!
          : catalog.display(id, node.formats[id]),
      style: mark?.style ?? const StudioPaint(),
      field: available ? id : null,
    );
    offset = token.end;
  }
  yield* _literalRuns(node, offset, node.text.length);
}

Iterable<StudioRun> _literalRuns(StudioNode node, int start, int end) sync* {
  if (start >= end) return;
  var cursor = start;
  for (final mark in node.marks) {
    if (mark.end <= cursor || mark.start >= end) continue;
    if (mark.start > cursor) {
      yield (
        text: node.text.substring(cursor, mark.start),
        style: const StudioPaint(),
        field: null,
      );
    }
    final stop = mark.end.clamp(cursor, end);
    yield (
      text: node.text.substring(mark.start.clamp(cursor, end), stop),
      style: mark.style,
      field: null,
    );
    cursor = stop;
  }
  if (cursor < end) {
    yield (
      text: node.text.substring(cursor, end),
      style: const StudioPaint(),
      field: null,
    );
  }
}

String studioCellText(
  StudioNode node,
  String field,
  Map row,
  StudioCatalog catalog,
) {
  return (node.table.cellPatterns[field] ?? '{{$field}}').replaceAllMapped(
    _cellTokens,
    (token) {
      final id = token[1]!;
      if (catalog.fields[id]?.collection != node.collection) return token[0]!;
      return catalog.display(id, node.formats[id], row);
    },
  );
}

final _cellTokens = RegExp(
  r'\{\{([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\[\]\.[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\}\}',
);

String? studioColor(Object? source) =>
    source is String &&
        RegExp(r'^#[a-fA-F0-9]{6}(?:[a-fA-F0-9]{2})?$').hasMatch(source)
    ? source
    : null;

String studioFontCss(String? font) => switch (font) {
  'yekan' => 'StudioYekan, StudioPrint',
  'vazirmatn' => 'StudioVazirmatn, StudioPrint',
  'latin' => 'Arial, StudioVazirmatn, StudioPrint',
  _ => 'StudioVazirmatn, StudioPrint',
};

String studioCss(
  StudioPaint p, {
  String? Function(String)? image,
  bool inline = false,
  bool browser = false,
}) {
  final css = StringBuffer();
  void prop(String key, String? value) {
    if (value != null) css.write('$key:$value;');
  }

  void length(StudioPaintKey key, String name) {
    final value = p.length(key);
    if (value != null) prop(name, '${value}px');
  }

  String? option(StudioPaintKey key, Set<String> allowed) {
    final value = p.get<String>(key);
    return allowed.contains(value) ? value : null;
  }

  if (!inline) {
    for (final (key, name) in const [
      (StudioPaintKey.height, 'height'),
      (StudioPaintKey.minWidth, 'min-width'),
      (StudioPaintKey.maxWidth, 'max-width'),
      (StudioPaintKey.minHeight, 'min-height'),
      (StudioPaintKey.maxHeight, 'max-height'),
      (StudioPaintKey.marginTop, 'margin-top'),
      (StudioPaintKey.marginRight, 'margin-right'),
      (StudioPaintKey.marginBottom, 'margin-bottom'),
      (StudioPaintKey.marginLeft, 'margin-left'),
      (StudioPaintKey.paddingTop, 'padding-top'),
      (StudioPaintKey.paddingRight, 'padding-right'),
      (StudioPaintKey.paddingBottom, 'padding-bottom'),
      (StudioPaintKey.paddingLeft, 'padding-left'),
      (StudioPaintKey.radiusTopLeft, 'border-top-left-radius'),
      (StudioPaintKey.radiusTopRight, 'border-top-right-radius'),
      (StudioPaintKey.radiusBottomRight, 'border-bottom-right-radius'),
      (StudioPaintKey.radiusBottomLeft, 'border-bottom-left-radius'),
    ]) {
      length(key, name);
    }
    prop('background-color', studioColor(p.values[StudioPaintKey.background]));
    final background = p.get<String>(StudioPaintKey.backgroundImage);
    final uri = background == null
        ? null
        : studioImage(image?.call(background));
    if (uri != null) prop('background-image', 'url($uri)');
    prop(
      'background-size',
      option(StudioPaintKey.backgroundSize, {'auto', 'cover', 'contain'}),
    );
    prop(
      'background-position',
      option(StudioPaintKey.backgroundPosition, {
        'left',
        'center',
        'right',
        'top',
        'bottom',
      }),
    );
    prop(
      'background-repeat',
      option(StudioPaintKey.backgroundRepeat, {
        'no-repeat',
        'repeat',
        'repeat-x',
        'repeat-y',
      }),
    );
    final borderKind = option(StudioPaintKey.borderStyle, studioLineStyles);
    final borderColor =
        studioColor(p.values[StudioPaintKey.borderColor]) ?? '#526975';
    for (final (i, side) in studioCssSides.indexed) {
      final width = p.length(studioBorderWidths[i]);
      final kind =
          option(studioBorderStyles[i], studioLineStyles) ?? borderKind;
      final color = studioColor(p.values[studioBorderColors[i]]) ?? borderColor;
      if (width != null) {
        prop('border-$side', '${width}px ${kind ?? 'solid'} $color');
      }
      if (width == null && kind == 'none') prop('border-$side', 'none');
    }
    if (browser) {
      prop(
        'box-shadow',
        studioBoxShadow(
          p.set(
            StudioPaintKey.shadowColor,
            studioColor(p.values[StudioPaintKey.shadowColor]),
          ),
        ),
      );
    }
    length(StudioPaintKey.rowGap, 'row-gap');
    length(StudioPaintKey.columnGap, 'column-gap');
    prop('flex-grow', p.length(StudioPaintKey.flexGrow)?.toString());
    prop('flex-shrink', p.length(StudioPaintKey.flexShrink)?.toString());
    final basis = p.get<String>(StudioPaintKey.flexBasis);
    if (basis != null &&
        RegExp(r'^(auto|content|\d+(?:\.\d+)?(?:px|%))$').hasMatch(basis)) {
      prop('flex-basis', basis);
    }
    prop(
      'flex-wrap',
      option(StudioPaintKey.flexWrap, {'wrap', 'nowrap', 'wrap-reverse'}),
    );
    prop(
      'align-items',
      option(StudioPaintKey.alignItems, {
        'flex-start',
        'center',
        'flex-end',
        'stretch',
      }),
    );
    prop(
      'align-content',
      option(StudioPaintKey.alignContent, {
        'flex-start',
        'center',
        'flex-end',
        'stretch',
        'space-between',
        'space-around',
        'space-evenly',
      }),
    );
    prop('opacity', p.length(StudioPaintKey.opacity)?.toString());
    prop(
      'align-self',
      option(StudioPaintKey.self, {
        'flex-start',
        'center',
        'flex-end',
        'stretch',
      }),
    );
    prop(
      'justify-content',
      option(StudioPaintKey.justify, {
        'flex-start',
        'center',
        'flex-end',
        'space-between',
        'space-around',
        'space-evenly',
      }),
    );
    prop(
      'vertical-align',
      option(StudioPaintKey.vertical, {'top', 'middle', 'bottom'}),
    );
  }
  if (p.values.containsKey(StudioPaintKey.family) ||
      p.values.containsKey(StudioPaintKey.fallback)) {
    final family = studioFontCss(p.get<String>(StudioPaintKey.family));
    final fallback = studioFontCss(p.get<String>(StudioPaintKey.fallback));
    prop('font-family', '$family, $fallback, sans-serif');
  }
  length(StudioPaintKey.size, 'font-size');
  prop('color', studioColor(p.values[StudioPaintKey.color]));
  prop('background-color', studioColor(p.values[StudioPaintKey.highlight]));
  prop('font-weight', p.get<int>(StudioPaintKey.weight)?.toString());
  final italic = p.get<bool>(StudioPaintKey.italic);
  if (italic != null) prop('font-style', italic ? 'italic' : 'normal');
  final underline = p.get<bool>(StudioPaintKey.underline);
  final strike = p.get<bool>(StudioPaintKey.strike);
  if (underline != null || strike != null) {
    prop(
      'text-decoration',
      [
        if (underline == true) 'underline',
        if (strike == true) 'line-through',
        if (underline != true && strike != true) 'none',
      ].join(' '),
    );
  }
  prop('line-height', p.length(StudioPaintKey.lineHeight)?.toString());
  length(StudioPaintKey.letterSpacing, 'letter-spacing');
  length(StudioPaintKey.wordSpacing, 'word-spacing');
  final textShadow = p.length(StudioPaintKey.textShadow);
  if (browser && textShadow != null) {
    prop('text-shadow', '0 1px ${textShadow}px #00000060');
  }
  prop('direction', option(StudioPaintKey.direction, {'rtl', 'ltr'}));
  prop(
    'text-transform',
    option(StudioPaintKey.transform, {'none', 'uppercase', 'lowercase'}),
  );
  if (!inline) {
    length(StudioPaintKey.paragraphBefore, 'padding-block-start');
    length(StudioPaintKey.paragraphAfter, 'padding-block-end');
    length(StudioPaintKey.indent, 'text-indent');
    prop(
      'text-align',
      option(StudioPaintKey.align, {
        'start',
        'center',
        'end',
        'left',
        'right',
        'justify',
      }),
    );
    switch (p.get<String>(StudioPaintKey.wrap)) {
      case 'single':
        prop('white-space', 'nowrap');
        prop('overflow', 'hidden');
      case 'ellipsis':
        prop('white-space', 'nowrap');
        prop('overflow', 'hidden');
        prop('text-overflow', 'ellipsis');
      case 'normal':
        prop('white-space', 'normal');
      case 'break':
        prop('white-space', 'pre-wrap');
        prop('overflow-wrap', 'anywhere');
      case 'preserve':
        prop('white-space', 'pre-wrap');
    }
  }
  if (p.get<bool>(StudioPaintKey.tabular) == true) {
    prop('font-variant-numeric', 'tabular-nums');
  }
  return css.toString();
}
