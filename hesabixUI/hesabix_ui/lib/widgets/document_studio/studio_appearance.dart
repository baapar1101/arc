import 'package:intl/intl.dart';
import 'package:shamsi_date/shamsi_date.dart';

enum StudioPaintKey {
  height,
  minWidth,
  maxWidth,
  minHeight,
  maxHeight,
  self,
  justify,
  marginTop,
  marginRight,
  marginBottom,
  marginLeft,
  paddingTop,
  paddingRight,
  paddingBottom,
  paddingLeft,
  background,
  backgroundImage,
  backgroundSize,
  backgroundPosition,
  backgroundRepeat,
  borderColor,
  borderStyle,
  borderTop,
  borderRight,
  borderBottom,
  borderLeft,
  radiusTopLeft,
  radiusTopRight,
  radiusBottomRight,
  radiusBottomLeft,
  opacity,
  shadow,
  family,
  fallback,
  size,
  weight,
  italic,
  underline,
  strike,
  color,
  highlight,
  lineHeight,
  letterSpacing,
  wordSpacing,
  paragraphBefore,
  paragraphAfter,
  indent,
  align,
  direction,
  wrap,
  block,
  transform,
  textShadow,
  imageFit,
  tableLayout,
  collapse,
  vertical,
  tabular,
  negative,
  columnWidth,
  columnMode,
  borderTopStyle,
  borderRightStyle,
  borderBottomStyle,
  borderLeftStyle,
  borderTopColor,
  borderRightColor,
  borderBottomColor,
  borderLeftColor,
  shadowColor,
  shadowX,
  shadowY,
  shadowSpread,
  rowGap,
  columnGap,
  alignItems,
  alignContent,
  flexWrap,
  flexBasis,
  flexGrow,
  flexShrink,
  order,
}

const studioBorderWidths = [
  StudioPaintKey.borderTop,
  StudioPaintKey.borderRight,
  StudioPaintKey.borderBottom,
  StudioPaintKey.borderLeft,
];
const studioBorderStyles = [
  StudioPaintKey.borderTopStyle,
  StudioPaintKey.borderRightStyle,
  StudioPaintKey.borderBottomStyle,
  StudioPaintKey.borderLeftStyle,
];
const studioBorderColors = [
  StudioPaintKey.borderTopColor,
  StudioPaintKey.borderRightColor,
  StudioPaintKey.borderBottomColor,
  StudioPaintKey.borderLeftColor,
];
const studioLineStyles = {'none', 'solid', 'dashed', 'dotted', 'double'};

const studioResponsiveSpacing = {
  StudioPaintKey.marginTop,
  StudioPaintKey.marginRight,
  StudioPaintKey.marginBottom,
  StudioPaintKey.marginLeft,
  StudioPaintKey.paddingTop,
  StudioPaintKey.paddingRight,
  StudioPaintKey.paddingBottom,
  StudioPaintKey.paddingLeft,
  StudioPaintKey.rowGap,
  StudioPaintKey.columnGap,
};

Iterable<StudioPaintKey> get studioBoxPaintKeys => [
  ...StudioPaintKey.values.take(StudioPaintKey.family.index),
  ...studioBorderStyles,
  ...studioBorderColors,
  StudioPaintKey.shadowColor,
  StudioPaintKey.shadowX,
  StudioPaintKey.shadowY,
  StudioPaintKey.shadowSpread,
  StudioPaintKey.flexBasis,
  StudioPaintKey.flexGrow,
  StudioPaintKey.flexShrink,
];

class StudioPaint {
  const StudioPaint._(this.values);
  const StudioPaint() : values = const {};

  final Map<StudioPaintKey, Object> values;
  bool get isEmpty => values.isEmpty;
  T? get<T>(StudioPaintKey key) => values[key] as T?;
  double? length(StudioPaintKey key) => get<num>(key)?.toDouble();

  StudioPaint set(StudioPaintKey key, Object? value) {
    final next = {...values};
    if (value == null) {
      next.remove(key);
    } else {
      next[key] = value;
    }
    return StudioPaint._(Map.unmodifiable(next));
  }

  StudioPaint merge(StudioPaint patch) => patch.isEmpty
      ? this
      : StudioPaint._(Map.unmodifiable({...values, ...patch.values}));

  StudioPaint without(Iterable<StudioPaintKey> keys) => StudioPaint._(
    Map.unmodifiable({...values}..removeWhere((key, _) => keys.contains(key))),
  );

  StudioPaint only(Iterable<StudioPaintKey> keys) => StudioPaint._(
    Map.unmodifiable({
      for (final key in keys)
        if (values.containsKey(key)) key: values[key]!,
    }),
  );
}

const studioToken = r'\{\{([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\}\}';
final studioTokens = RegExp(studioToken);

typedef StudioMark = ({int start, int end, StudioPaint style});

List<StudioMark> setStudioMark(
  List<StudioMark> marks,
  int start,
  int end,
  StudioPaint style,
) {
  final result = <StudioMark>[];
  for (final mark in marks) {
    if (mark.end <= start || mark.start >= end) {
      result.add(mark);
    } else {
      if (mark.start < start) {
        result.add((start: mark.start, end: start, style: mark.style));
      }
      if (mark.end > end) {
        result.add((start: end, end: mark.end, style: mark.style));
      }
    }
  }
  if (!style.isEmpty && start < end) {
    result.add((start: start, end: end, style: style));
  }
  return result..sort((a, b) => a.start.compareTo(b.start));
}

List<StudioMark> moveStudioMarks(
  String old,
  String next,
  List<StudioMark> marks,
) {
  if (old == next || marks.isEmpty) return marks;
  var start = 0;
  while (start < old.length &&
      start < next.length &&
      old.codeUnitAt(start) == next.codeUnitAt(start)) {
    start++;
  }
  var oldEnd = old.length;
  var newEnd = next.length;
  while (oldEnd > start &&
      newEnd > start &&
      old.codeUnitAt(oldEnd - 1) == next.codeUnitAt(newEnd - 1)) {
    oldEnd--;
    newEnd--;
  }
  final delta = newEnd - oldEnd;
  final affectedTokens = studioTokens
      .allMatches(old)
      .where((token) => token.start < oldEnd && token.end > start)
      .toList();
  return <StudioMark>[
    for (final mark in marks)
      if (!affectedTokens.any(
        (token) => token.start == mark.start && token.end == mark.end,
      ))
        if (mark.end <= start)
          mark
        else if (mark.start >= oldEnd)
          (start: mark.start + delta, end: mark.end + delta, style: mark.style)
        else if (mark.start < start || mark.end > oldEnd)
          (
            start: mark.start < start ? mark.start : newEnd,
            end: mark.end > oldEnd ? mark.end + delta : start,
            style: mark.style,
          ),
  ].where((mark) => mark.start < mark.end).toList();
}

enum StudioValueKind { text, number, date, boolean }

const studioDefaultTableFontSize = 13.0;

class StudioValueFormat {
  const StudioValueFormat({
    this.decimals,
    this.grouped = true,
    this.persianDigits = false,
    this.currency = false,
    this.calendar = 'source',
    this.datePattern = 'slash',
    this.prefix = '',
    this.suffix = '',
    this.empty = '—',
    this.hideEmpty = false,
    this.yes,
    this.no,
  });

  final int? decimals;
  final bool grouped, persianDigits, currency, hideEmpty;
  final String calendar, datePattern, prefix, suffix, empty;
  final String? yes, no;

  String display(Object? value, {String? recordCurrency}) {
    if (value == null || value == '') return hideEmpty ? '' : empty;
    var text = value.toString();
    if (value is num &&
        value.isFinite &&
        (decimals != null || currency || grouped)) {
      final digits =
          decimals ??
          (value is int
              ? 0
              : (value.toString().split('.').last.split('e').first.length)
                    .clamp(0, 12));
      final formatter = NumberFormat(
        '${grouped ? '#,##0' : '0'}${digits == 0 ? '' : '.${'0' * digits}'}',
        'en',
      );
      text = formatter.format(value);
    } else if (value is bool) {
      text = (value ? yes : no) ?? text;
    } else if (value is String && calendar != 'source') {
      final match = RegExp(
        r'^([0-9]{4})[-/]([0-9]{1,2})[-/]([0-9]{1,2})$',
      ).firstMatch(value);
      if (match != null) {
        try {
          final year = int.parse(match[1]!);
          final month = int.parse(match[2]!);
          final day = int.parse(match[3]!);
          final Date display;
          if (year < 1700) {
            final date = Jalali(year, month, day);
            display = calendar == 'jalali' ? date : date.toGregorian();
          } else {
            final date = Gregorian(year, month, day);
            display = calendar == 'gregorian' ? date : date.toJalali();
          }
          final separator = datePattern == 'iso' ? '-' : '/';
          text = [
            display.year.toString(),
            display.month.toString().padLeft(2, '0'),
            display.day.toString().padLeft(2, '0'),
          ].join(separator);
        } on DateException {
          text = value;
        }
      }
    }
    if (persianDigits) {
      text = text.replaceAllMapped(
        RegExp(r'[0-9]'),
        (match) => '۰۱۲۳۴۵۶۷۸۹'[int.parse(match[0]!)],
      );
    }
    final unit = currency && value is num && recordCurrency?.isNotEmpty == true
        ? '\u00a0${recordCurrency!}'
        : '';
    return '$prefix$text$unit$suffix';
  }
}

class StudioTableDesign {
  const StudioTableDesign({
    this.styles = const {},
    this.cellPatterns = const {},
    this.footerField = '',
    this.footerLabel = '',
  });

  final Map<String, StudioPaint> styles;
  final Map<String, String> cellPatterns;
  final String footerField, footerLabel;

  StudioPaint local(String region) => styles[region] ?? const StudioPaint();

  StudioPaint cell(String region, String column, int index) {
    final body = region == 'body';
    return local('common')
        .merge(local(region))
        .merge(body && index.isOdd ? local('stripe') : const StudioPaint())
        .merge(body ? local('row:$index') : const StudioPaint())
        .merge(local('column:$column'))
        .merge(body ? local('cell:$column') : const StudioPaint())
        .merge(local(body ? 'row-divider' : 'header-divider'));
  }

  StudioTableDesign set(String region, StudioPaint style) {
    final newStyles = {...styles};
    if (style.isEmpty) {
      newStyles.remove(region);
    } else {
      newStyles[region] = style;
    }
    return copyWith(styles: Map.unmodifiable(newStyles));
  }

  StudioTableDesign copyWith({
    Map<String, StudioPaint>? styles,
    Map<String, String>? cellPatterns,
    String? footerField,
    String? footerLabel,
  }) => StudioTableDesign(
    styles: styles ?? this.styles,
    cellPatterns: cellPatterns ?? this.cellPatterns,
    footerField: footerField ?? this.footerField,
    footerLabel: footerLabel ?? this.footerLabel,
  );
}
