import 'studio_appearance.dart';

const studioCssSides = ['top', 'right', 'bottom', 'left'];
const _inside = [
  StudioPaintKey.paddingTop,
  StudioPaintKey.paddingRight,
  StudioPaintKey.paddingBottom,
  StudioPaintKey.paddingLeft,
];
const _outside = [
  StudioPaintKey.marginTop,
  StudioPaintKey.marginRight,
  StudioPaintKey.marginBottom,
  StudioPaintKey.marginLeft,
];
const _radii = [
  StudioPaintKey.radiusTopLeft,
  StudioPaintKey.radiusTopRight,
  StudioPaintKey.radiusBottomRight,
  StudioPaintKey.radiusBottomLeft,
];
const _corners = ['top-left', 'top-right', 'bottom-right', 'bottom-left'];
const _horizontal = {
  'flex-start',
  'center',
  'flex-end',
  'space-between',
  'space-around',
  'space-evenly',
};
const _cross = {'flex-start', 'center', 'flex-end', 'stretch'};
const _boxLengths = {
  'height': StudioPaintKey.height,
  'min-width': StudioPaintKey.minWidth,
  'max-width': StudioPaintKey.maxWidth,
  'min-height': StudioPaintKey.minHeight,
  'max-height': StudioPaintKey.maxHeight,
  'row-gap': StudioPaintKey.rowGap,
  'column-gap': StudioPaintKey.columnGap,
};
const _textLengths = {
  'font-size': StudioPaintKey.size,
  'letter-spacing': StudioPaintKey.letterSpacing,
  'word-spacing': StudioPaintKey.wordSpacing,
};
const _boxOptions = {
  'border-style': (StudioPaintKey.borderStyle, studioLineStyles),
  'align-items': (StudioPaintKey.alignItems, _cross),
  'align-self': (StudioPaintKey.self, _cross),
  'align-content': (StudioPaintKey.alignContent, {..._horizontal, 'stretch'}),
  'justify-content': (StudioPaintKey.justify, _horizontal),
  'flex-wrap': (StudioPaintKey.flexWrap, {'wrap', 'nowrap', 'wrap-reverse'}),
};
const _textOptions = {
  'text-align': (
    StudioPaintKey.align,
    {'start', 'center', 'end', 'left', 'right', 'justify'},
  ),
  'direction': (StudioPaintKey.direction, {'rtl', 'ltr'}),
};
const _boxNumbers = {
  'flex-grow': StudioPaintKey.flexGrow,
  'flex-shrink': StudioPaintKey.flexShrink,
  'order': StudioPaintKey.order,
};
const _shadow = {
  StudioPaintKey.shadow,
  StudioPaintKey.shadowColor,
  StudioPaintKey.shadowX,
  StudioPaintKey.shadowY,
  StudioPaintKey.shadowSpread,
};

Never invalidStudioCss(String property) => throw FormatException(property);

String studioCssNumber(num value) =>
    value == value.toInt() ? value.toInt().toString() : value.toString();

String? studioBoxShadow(StudioPaint p) {
  if (!_shadow.any(p.values.containsKey)) return null;
  String length(StudioPaintKey key, double fallback) =>
      '${studioCssNumber(p.length(key) ?? fallback)}px';
  return '${length(StudioPaintKey.shadowX, 0)} ${length(StudioPaintKey.shadowY, 2)} '
      '${length(StudioPaintKey.shadow, 0)} ${length(StudioPaintKey.shadowSpread, 0)} '
      '${p.get<String>(StudioPaintKey.shadowColor) ?? '#00000040'}';
}

Map<String, String> studioEditableCss(StudioPaint p, {bool inline = false}) {
  final css = <String, String>{};
  void prop(String key, Object? value) {
    if (value != null) css[key] = value.toString();
  }

  void length(String key, StudioPaintKey paintKey) {
    if (p.length(paintKey) case final value?) {
      prop(key, '${studioCssNumber(value)}px');
    }
  }

  if (!inline) {
    _boxLengths.forEach(length);
    final borderKind = p.get<String>(StudioPaintKey.borderStyle);
    prop('border-style', borderKind);
    prop('border-color', p.values[StudioPaintKey.borderColor]);
    for (var i = 0; i < 4; i++) {
      final side = studioCssSides[i];
      length('padding-$side', _inside[i]);
      length('margin-$side', _outside[i]);
      length('border-$side-width', studioBorderWidths[i]);
      prop(
        'border-$side-style',
        p.get<String>(studioBorderStyles[i]) ??
            (borderKind == null && p.values.containsKey(studioBorderWidths[i])
                ? 'solid'
                : null),
      );
      prop('border-$side-color', p.values[studioBorderColors[i]]);
      length('border-${_corners[i]}-radius', _radii[i]);
    }
    prop('background-color', p.values[StudioPaintKey.background]);
    prop('box-shadow', studioBoxShadow(p));
    prop('flex-basis', p.values[StudioPaintKey.flexBasis]);
    for (final entry in _boxOptions.entries) {
      if (entry.key != 'border-style') {
        prop(entry.key, p.values[entry.value.$1]);
      }
    }
    for (final entry in _boxNumbers.entries) {
      if (p.length(entry.value) case final value?) {
        prop(entry.key, studioCssNumber(value));
      }
    }
  }
  _textLengths.forEach(length);
  for (final entry in _textOptions.entries) {
    prop(entry.key, p.values[entry.value.$1]);
  }
  prop('color', p.values[StudioPaintKey.color]);
  prop('font-weight', p.values[StudioPaintKey.weight]);
  if (p.length(StudioPaintKey.lineHeight) case final value?) {
    prop('line-height', studioCssNumber(value));
  }
  if (p.get<String>(StudioPaintKey.family) case final value?) {
    prop('font-family', switch (value) {
      'vazirmatn' => 'Vazirmatn',
      'yekan' => 'Yekan Bakh',
      _ => 'Arial',
    });
  }
  if (p.get<bool>(StudioPaintKey.italic) case final value?) {
    prop('font-style', value ? 'italic' : 'normal');
  }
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
  return css;
}

String studioSerializeCss(Map<String, String> css) =>
    css.entries.map((entry) => '${entry.key}: ${entry.value}').join('; ');

double studioCssLength(
  String raw,
  String property, {
  double min = 0,
  double max = 2000,
}) {
  final value = raw.endsWith('px')
      ? double.tryParse(raw.substring(0, raw.length - 2))
      : raw == '0'
      ? 0.0
      : null;
  if (value == null || !value.isFinite || value < min || value > max) {
    invalidStudioCss(property);
  }
  return value;
}

String studioCssHex(String value, String property) {
  if (RegExp(r'^#[a-fA-F0-9]{6}(?:[a-fA-F0-9]{2})?$').hasMatch(value)) {
    return value;
  }
  if (RegExp(r'^#[a-fA-F0-9]{3}$').hasMatch(value)) {
    return '#${value.substring(1).split('').map((character) => character * 2).join()}';
  }
  return invalidStudioCss(property);
}

double _number(String value, String property, double min, double max) {
  final parsed = double.tryParse(value);
  if (parsed == null || !parsed.isFinite || parsed < min || parsed > max) {
    invalidStudioCss(property);
  }
  return parsed;
}

String studioCssBasis(String value, String property) {
  if (value == 'auto' || value == 'content') return value;
  if (value.endsWith('%')) {
    return '${studioCssNumber(_number(value.substring(0, value.length - 1), property, 0, 100))}%';
  }
  return '${studioCssNumber(studioCssLength(value, property))}px';
}

List<String> _tokens(String raw) => raw.trim().split(RegExp(r'\s+'));

List<String> _edges(String raw, String property) {
  final parts = _tokens(raw);
  return switch (parts.length) {
    1 => List.filled(4, parts.first),
    2 => [parts[0], parts[1], parts[0], parts[1]],
    3 => [parts[0], parts[1], parts[2], parts[1]],
    4 => parts,
    _ => invalidStudioCss(property),
  };
}

StudioPaint readStudioEditableCss(
  Map<String, String> css,
  StudioPaint previous, {
  bool inline = false,
}) {
  final owned = <StudioPaintKey>{
    ..._textLengths.values,
    ..._textOptions.values.map((entry) => entry.$1),
    StudioPaintKey.color,
    StudioPaintKey.weight,
    StudioPaintKey.lineHeight,
    StudioPaintKey.family,
    StudioPaintKey.italic,
    StudioPaintKey.underline,
    StudioPaintKey.strike,
    if (!inline) ...[
      ..._boxLengths.values,
      ..._inside,
      ..._outside,
      ..._radii,
      ...studioBorderWidths,
      ...studioBorderStyles,
      ...studioBorderColors,
      ..._boxOptions.values.map((entry) => entry.$1),
      ..._boxNumbers.values,
      ..._shadow,
      StudioPaintKey.background,
      StudioPaintKey.borderColor,
      StudioPaintKey.flexBasis,
    ],
  };
  var paint = previous.without(owned);
  void set(StudioPaintKey key, Object value) => paint = paint.set(key, value);
  void border(String raw, String property, int? side) {
    final parts = _tokens(raw);
    if (parts.length == 1 && parts.single == 'none') {
      if (side == null) {
        paint = paint.without([
          ...studioBorderStyles,
          ...studioBorderColors,
          ...studioBorderWidths,
          StudioPaintKey.borderColor,
        ]);
        set(StudioPaintKey.borderStyle, 'none');
      } else {
        set(studioBorderStyles[side], 'none');
        set(studioBorderWidths[side], 0);
      }
      return;
    }
    if (parts.length != 3 || !studioLineStyles.contains(parts[1])) {
      invalidStudioCss(property);
    }
    final width = studioCssLength(parts[0], property);
    final color = studioCssHex(parts[2], property);
    if (side == null) {
      paint = paint.without([...studioBorderStyles, ...studioBorderColors]);
      for (final key in studioBorderWidths) {
        set(key, width);
      }
      set(StudioPaintKey.borderStyle, parts[1]);
      set(StudioPaintKey.borderColor, color);
    } else {
      set(studioBorderWidths[side], width);
      set(studioBorderStyles[side], parts[1]);
      set(studioBorderColors[side], color);
    }
  }

  for (final entry in css.entries.toList()) {
    final name = entry.key;
    final value = entry.value;
    final boxOption = inline ? null : _boxOptions[name];
    final option = boxOption ?? _textOptions[name];
    final length = (inline ? null : _boxLengths[name]) ?? _textLengths[name];
    if (length != null) {
      final (min, max) = switch (name) {
        'font-size' => (5.0, 200.0),
        'letter-spacing' || 'word-spacing' => (-8.0, 40.0),
        _ => (0.0, 2000.0),
      };
      set(length, studioCssLength(value, name, min: min, max: max));
    } else if (!inline && (name == 'border-style' || name == 'border-color')) {
      final keys = name == 'border-style'
          ? studioBorderStyles
          : studioBorderColors;
      final shared = name == 'border-style'
          ? StudioPaintKey.borderStyle
          : StudioPaintKey.borderColor;
      final parsed = _edges(value, name).map((edge) {
        if (name == 'border-color') return studioCssHex(edge, name);
        if (!studioLineStyles.contains(edge)) invalidStudioCss(name);
        return edge;
      }).toList();
      paint = paint.without([...keys, shared]);
      if (parsed.every((edge) => edge == parsed.first)) {
        set(shared, parsed.first);
      } else {
        for (var index = 0; index < keys.length; index++) {
          set(keys[index], parsed[index]);
        }
      }
    } else if (option != null) {
      if (!option.$2.contains(value)) invalidStudioCss(name);
      set(option.$1, value);
    } else if (name == 'color') {
      set(StudioPaintKey.color, studioCssHex(value, name));
    } else if (name == 'font-weight') {
      final weight = int.tryParse(value);
      if (weight == null || weight < 100 || weight > 900 || weight % 100 != 0) {
        invalidStudioCss(name);
      }
      set(StudioPaintKey.weight, weight);
    } else if (name == 'line-height') {
      set(StudioPaintKey.lineHeight, _number(value, name, .5, 5));
    } else if (name == 'font-family') {
      final family = switch (value.toLowerCase().replaceAll(
        RegExp('["\']'),
        '',
      )) {
        'vazirmatn' => 'vazirmatn',
        'yekan bakh' || 'yekan' => 'yekan',
        'arial' => 'latin',
        _ => invalidStudioCss(name),
      };
      set(StudioPaintKey.family, family);
    } else if (name == 'font-style') {
      if (value != 'normal' && value != 'italic') invalidStudioCss(name);
      set(StudioPaintKey.italic, value == 'italic');
    } else if (name == 'text-decoration') {
      final parts = _tokens(value);
      if (value != 'none' &&
          parts.any((part) => part != 'underline' && part != 'line-through')) {
        invalidStudioCss(name);
      }
      set(StudioPaintKey.underline, parts.contains('underline'));
      set(StudioPaintKey.strike, parts.contains('line-through'));
    } else if (inline) {
      continue;
    } else if (name == 'border') {
      border(value, name, null);
    } else if (name == 'background-color') {
      set(StudioPaintKey.background, studioCssHex(value, name));
    } else if (name == 'padding' ||
        name == 'margin' ||
        name == 'border-radius' ||
        name == 'border-width') {
      final keys = switch (name) {
        'padding' => _inside,
        'margin' => _outside,
        'border-width' => studioBorderWidths,
        _ => _radii,
      };
      final values = _edges(value, name);
      for (var i = 0; i < 4; i++) {
        set(keys[i], studioCssLength(values[i], name));
      }
    } else if (RegExp(
      r'^(padding|margin)-(top|right|bottom|left)$',
    ).hasMatch(name)) {
      final side = studioCssSides.indexOf(name.split('-').last);
      set(
        (name.startsWith('padding') ? _inside : _outside)[side],
        studioCssLength(value, name),
      );
    } else if (RegExp(
      r'^border-(top|right|bottom|left)(-(width|style|color))?$',
    ).hasMatch(name)) {
      final parts = name.split('-');
      final side = studioCssSides.indexOf(parts[1]);
      if (parts.length == 2) {
        border(value, name, side);
      } else if (parts.last == 'width') {
        set(studioBorderWidths[side], studioCssLength(value, name));
      } else if (parts.last == 'color') {
        set(studioBorderColors[side], studioCssHex(value, name));
      } else {
        if (!studioLineStyles.contains(value)) invalidStudioCss(name);
        set(studioBorderStyles[side], value);
      }
    } else if (name.startsWith('border-') && name.endsWith('-radius')) {
      final corner = _corners.indexOf(name.substring(7, name.length - 7));
      if (corner < 0) invalidStudioCss(name);
      set(_radii[corner], studioCssLength(value, name));
    } else if (name == 'box-shadow') {
      if (value != 'none') {
        final parts = _tokens(value);
        if (parts.length < 3 || parts.length > 5) invalidStudioCss(name);
        set(
          StudioPaintKey.shadowX,
          studioCssLength(parts[0], name, min: -2000),
        );
        set(
          StudioPaintKey.shadowY,
          studioCssLength(parts[1], name, min: -2000),
        );
        set(
          StudioPaintKey.shadow,
          parts.length >= 4 ? studioCssLength(parts[2], name) : 0,
        );
        set(
          StudioPaintKey.shadowSpread,
          parts.length == 5 ? studioCssLength(parts[3], name, min: -2000) : 0,
        );
        set(StudioPaintKey.shadowColor, studioCssHex(parts.last, name));
      }
    } else if (name == 'flex-basis') {
      set(StudioPaintKey.flexBasis, studioCssBasis(value, name));
    } else if (name == 'flex') {
      final parts = _tokens(value);
      if (parts.length != 3) invalidStudioCss(name);
      set(StudioPaintKey.flexGrow, _number(parts[0], name, 0, 100));
      set(StudioPaintKey.flexShrink, _number(parts[1], name, 0, 100));
      set(StudioPaintKey.flexBasis, studioCssBasis(parts[2], name));
    } else if (name == 'order') {
      final order = int.tryParse(value);
      if (order == null || order < -1000 || order > 1000) {
        invalidStudioCss(name);
      }
      set(StudioPaintKey.order, order);
    } else if (_boxNumbers[name] case final key?) {
      set(key, _number(value, name, 0, 100));
    } else {
      continue;
    }
    css.remove(name);
  }
  return paint;
}
