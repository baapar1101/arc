import 'dart:convert';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../theme/tokens/typography.dart';
import 'studio_appearance.dart';
import 'studio_render_style.dart';

Color? studioFlutterColor(Object? source) {
  final color = studioColor(source);
  if (color == null) return null;
  final raw = color.substring(1);
  return Color(
    int.parse(
      raw.length == 6 ? 'ff$raw' : raw.substring(6) + raw.substring(0, 6),
      radix: 16,
    ),
  );
}

Alignment studioImagePosition(String? value) => switch (value) {
  'left' => Alignment.centerLeft,
  'right' => Alignment.centerRight,
  'top' => Alignment.topCenter,
  'bottom' => Alignment.bottomCenter,
  _ => Alignment.center,
};

BoxFit studioImageFit(String? value) => switch (value) {
  'cover' => BoxFit.cover,
  'fill' => BoxFit.fill,
  'auto' => BoxFit.none,
  _ => BoxFit.contain,
};

TextAlign studioTextAlign(String? value, TextAlign fallback) => switch (value) {
  'start' => TextAlign.start,
  'center' => TextAlign.center,
  'end' => TextAlign.end,
  'left' => TextAlign.left,
  'right' => TextAlign.right,
  'justify' => TextAlign.justify,
  _ => fallback,
};

TextDirection? studioDirection(String? value) => switch (value) {
  'ltr' => TextDirection.ltr,
  'rtl' => TextDirection.rtl,
  _ => null,
};

String? studioFontFamily(String? value) => switch (value) {
  'yekan' => AppFonts.faPrimary,
  'vazirmatn' => AppFonts.arabicScriptPrimary,
  'latin' => AppFonts.enPrimary,
  _ => null,
};

String studioTransform(String value, StudioPaint style) =>
    switch (style.get<String>(StudioPaintKey.transform)) {
      'uppercase' => value.toUpperCase(),
      'lowercase' => value.toLowerCase(),
      _ => value,
    };

TextStyle studioFlutterText(StudioPaint p, [TextStyle? base]) {
  final explicitFallback = studioFontFamily(
    p.get<String>(StudioPaintKey.fallback),
  );
  final weight = p.get<int>(StudioPaintKey.weight);
  final italic = p.get<bool>(StudioPaintKey.italic);
  final underline = p.get<bool>(StudioPaintKey.underline);
  final strike = p.get<bool>(StudioPaintKey.strike);
  final shadow = p.length(StudioPaintKey.textShadow);
  return (base ?? const TextStyle()).copyWith(
    fontFamily: studioFontFamily(p.get<String>(StudioPaintKey.family)),
    fontFamilyFallback: explicitFallback == null
        ? null
        : [
            explicitFallback,
            AppFonts.arabicScriptPrimary,
            AppFonts.faPrimary,
            ...AppFonts.enFallback,
          ],
    fontSize: p.length(StudioPaintKey.size),
    color: studioFlutterColor(p.values[StudioPaintKey.color]),
    backgroundColor: studioFlutterColor(p.values[StudioPaintKey.highlight]),
    fontWeight: weight == null
        ? null
        : FontWeight.values[(weight ~/ 100 - 1).clamp(0, 8)],
    fontStyle: italic == null
        ? null
        : italic
        ? FontStyle.italic
        : FontStyle.normal,
    decoration: underline == null && strike == null
        ? null
        : TextDecoration.combine([
            if (underline == true ||
                underline == null &&
                    base?.decoration?.contains(TextDecoration.underline) ==
                        true)
              TextDecoration.underline,
            if (strike == true ||
                strike == null &&
                    base?.decoration?.contains(TextDecoration.lineThrough) ==
                        true)
              TextDecoration.lineThrough,
          ]),
    height: p.length(StudioPaintKey.lineHeight),
    letterSpacing: p.length(StudioPaintKey.letterSpacing),
    wordSpacing: p.length(StudioPaintKey.wordSpacing),
    shadows: shadow == null
        ? null
        : [
            Shadow(
              color: Colors.black54,
              blurRadius: shadow,
              offset: const Offset(0, 1),
            ),
          ],
    fontFeatures: p.get<bool>(StudioPaintKey.tabular) == true
        ? const [FontFeature.tabularFigures()]
        : null,
  );
}

class StudioPaintBox extends StatelessWidget {
  const StudioPaintBox({
    super.key,
    required this.paint,
    required this.child,
    this.image,
  });

  final StudioPaint paint;
  final Widget child;
  final String? Function(String)? image;

  @override
  Widget build(BuildContext context) {
    if (paint.isEmpty) return child;
    double length(StudioPaintKey key) => paint.length(key) ?? 0;
    final padding = EdgeInsets.fromLTRB(
      length(StudioPaintKey.paddingLeft),
      length(StudioPaintKey.paddingTop),
      length(StudioPaintKey.paddingRight),
      length(StudioPaintKey.paddingBottom),
    );
    final margin = EdgeInsets.fromLTRB(
      length(StudioPaintKey.marginLeft),
      length(StudioPaintKey.marginTop),
      length(StudioPaintKey.marginRight),
      length(StudioPaintKey.marginBottom),
    );
    final kinds = [
      for (final key in studioBorderStyles)
        paint.get<String>(key) ??
            paint.get<String>(StudioPaintKey.borderStyle) ??
            'solid',
    ];
    double stroke(int index) =>
        kinds[index] == 'none' ? 0 : length(studioBorderWidths[index]);
    final widths = EdgeInsets.fromLTRB(
      stroke(3),
      stroke(0),
      stroke(1),
      stroke(2),
    );
    final colors = [
      for (final key in studioBorderColors)
        studioFlutterColor(paint.values[key]) ??
            studioFlutterColor(paint.values[StudioPaintKey.borderColor]) ??
            const Color(0xff526975),
    ];
    final radius = BorderRadius.only(
      topLeft: Radius.circular(length(StudioPaintKey.radiusTopLeft)),
      topRight: Radius.circular(length(StudioPaintKey.radiusTopRight)),
      bottomLeft: Radius.circular(length(StudioPaintKey.radiusBottomLeft)),
      bottomRight: Radius.circular(length(StudioPaintKey.radiusBottomRight)),
    );
    final imageId = paint.get<String>(StudioPaintKey.backgroundImage);
    final asset = imageId == null ? null : image?.call(imageId);
    final hasShadow = [
      StudioPaintKey.shadow,
      StudioPaintKey.shadowColor,
      StudioPaintKey.shadowX,
      StudioPaintKey.shadowY,
      StudioPaintKey.shadowSpread,
    ].any(paint.values.containsKey);
    final maxWidth = paint.length(StudioPaintKey.maxWidth) ?? double.infinity;
    final maxHeight = paint.length(StudioPaintKey.maxHeight) ?? double.infinity;
    final height = paint.length(StudioPaintKey.height);
    Widget content = Padding(padding: padding.add(widths), child: child);
    if (widths != EdgeInsets.zero) {
      content = CustomPaint(
        foregroundPainter: _StudioStroke(widths, radius, kinds, colors),
        child: content,
      );
    }
    content = Container(
      margin: margin,
      height: height,
      constraints: BoxConstraints(
        minWidth: math.min(length(StudioPaintKey.minWidth), maxWidth),
        maxWidth: maxWidth,
        minHeight: math.min(length(StudioPaintKey.minHeight), maxHeight),
        maxHeight: maxHeight,
      ),
      decoration: BoxDecoration(
        color: studioFlutterColor(paint.values[StudioPaintKey.background]),
        borderRadius: radius,
        image: asset == null
            ? null
            : DecorationImage(
                image: MemoryImage(base64Decode(asset.split(',').last)),
                fit: studioImageFit(
                  paint.get<String>(StudioPaintKey.backgroundSize) ?? 'auto',
                ),
                alignment: studioImagePosition(
                  paint.get<String>(StudioPaintKey.backgroundPosition),
                ),
                repeat: switch (paint.get<String>(
                  StudioPaintKey.backgroundRepeat,
                )) {
                  'repeat' => ImageRepeat.repeat,
                  'repeat-x' => ImageRepeat.repeatX,
                  'repeat-y' => ImageRepeat.repeatY,
                  _ => ImageRepeat.noRepeat,
                },
              ),
        boxShadow: !hasShadow
            ? null
            : [
                BoxShadow(
                  color:
                      studioFlutterColor(
                        paint.values[StudioPaintKey.shadowColor],
                      ) ??
                      const Color(0x40000000),
                  blurRadius: length(StudioPaintKey.shadow),
                  spreadRadius: length(StudioPaintKey.shadowSpread),
                  offset: Offset(
                    length(StudioPaintKey.shadowX),
                    paint.length(StudioPaintKey.shadowY) ?? 2,
                  ),
                ),
              ],
      ),
      child: content,
    );
    final opacity = paint.length(StudioPaintKey.opacity);
    return opacity == null
        ? content
        : Opacity(opacity: opacity.clamp(0, 1), child: content);
  }
}

class _StudioStroke extends CustomPainter {
  const _StudioStroke(this.widths, this.radius, this.kinds, this.colors);
  final EdgeInsets widths;
  final BorderRadius radius;
  final List<String> kinds;
  final List<Color> colors;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    if (kinds.every((kind) => kind == 'solid') &&
        colors.every((color) => color == colors.first) &&
        widths.left == widths.top &&
        widths.left == widths.right &&
        widths.left == widths.bottom) {
      final stroke = Paint()
        ..color = colors.first
        ..style = PaintingStyle.stroke
        ..strokeWidth = widths.left;
      canvas.drawRRect(radius.toRRect(rect).deflate(widths.left / 2), stroke);
      return;
    }
    canvas.save();
    canvas.clipRRect(radius.toRRect(rect));
    for (final (i, (width, a, direction, length)) in [
      (widths.top, Offset(0, widths.top / 2), const Offset(1, 0), size.width),
      (
        widths.right,
        Offset(size.width - widths.right / 2, 0),
        const Offset(0, 1),
        size.height,
      ),
      (
        widths.bottom,
        Offset(0, size.height - widths.bottom / 2),
        const Offset(1, 0),
        size.width,
      ),
      (
        widths.left,
        Offset(widths.left / 2, 0),
        const Offset(0, 1),
        size.height,
      ),
    ].indexed) {
      if (width <= 0) continue;
      final kind = kinds[i];
      final stroke = Paint()
        ..color = colors[i]
        ..strokeWidth = width;
      if (kind == 'solid') {
        canvas.drawLine(a, a + direction * length, stroke);
      } else if (kind == 'double') {
        stroke.strokeWidth = width / 3;
        final normal = Offset(direction.dy, -direction.dx) * (width / 3);
        canvas.drawLine(a + normal, a + normal + direction * length, stroke);
        canvas.drawLine(a - normal, a - normal + direction * length, stroke);
      } else {
        final mark = kind == 'dotted' ? width / 2 : width * 3;
        if (kind == 'dotted') stroke.strokeCap = StrokeCap.round;
        for (var start = width / 2; start < length; start += mark + width * 2) {
          canvas.drawLine(
            a + direction * start,
            a + direction * math.min(length, start + mark),
            stroke,
          );
        }
      }
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(_StudioStroke old) =>
      old.widths != widths ||
      old.radius != radius ||
      old.kinds != kinds ||
      old.colors != colors;
}
