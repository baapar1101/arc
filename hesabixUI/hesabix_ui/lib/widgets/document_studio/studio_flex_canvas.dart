part of 'document_studio_page.dart';

const _flexContainerPaint = {
  StudioPaintKey.justify,
  StudioPaintKey.alignItems,
  StudioPaintKey.alignContent,
  StudioPaintKey.flexWrap,
  StudioPaintKey.rowGap,
  StudioPaintKey.columnGap,
};

const _flexItemPaint = {
  StudioPaintKey.flexBasis,
  StudioPaintKey.flexGrow,
  StudioPaintKey.flexShrink,
  StudioPaintKey.self,
};

extension _StudioFlexCanvas on _DocumentStudioPageState {
  bool _usesFlexStyles(StudioNode parent, StudioStyle style) =>
      style.layout.isReverse ||
      _flexContainerPaint.any(parent.paintAt(_viewport).values.containsKey) ||
      parent.children.any((id) {
        final child = _design.nodes[id]!;
        return child.order(_viewport) != null ||
            _flexItemPaint.any(child.paint.values.containsKey);
      });

  Widget _flexChildren(StudioNode parent, StudioStyle style) {
    final children = parent.children.map((id) => _design.nodes[id]!).toList();
    int indexOf(StudioNode node) => parent.children.indexOf(node.id);
    children.sort((a, b) {
      final order = (a.order(_viewport) ?? 0).compareTo(
        b.order(_viewport) ?? 0,
      );
      return order == 0 ? indexOf(a).compareTo(indexOf(b)) : order;
    });
    final layout = style.layout;
    final paint = parent.paintAt(_viewport);
    final rowGap = paint.length(StudioPaintKey.rowGap) ?? style.gap.toDouble();
    final columnGap =
        paint.length(StudioPaintKey.columnGap) ?? style.gap.toDouble();
    final flow = paint.get<String>(StudioPaintKey.flexWrap);
    final wraps = flow == 'wrap' || flow == 'wrap-reverse';
    final align = paint.get<String>(StudioPaintKey.alignItems);
    StudioSlot slot(int index) => (parent: parent.id, index: index);
    String? alignment(StudioNode item) =>
        item.paint.get<String>(StudioPaintKey.self) ?? align;

    if (!layout.isRow) {
      final ordered = layout.isReverse ? children.reversed : children;
      return Column(
        mainAxisSize: MainAxisSize.min,
        mainAxisAlignment: _distribution(parent),
        children: [
          for (final (position, child) in ordered.indexed) ...[
            _slot(slot(indexOf(child)), spacing: position == 0 ? 0 : rowGap),
            FractionallySizedBox(
              alignment: switch (alignment(child)) {
                'center' => Alignment.center,
                'flex-end' => AlignmentDirectional.centerEnd,
                _ => AlignmentDirectional.centerStart,
              },
              widthFactor: alignment(child) == 'stretch'
                  ? 1
                  : _weight(child) / 100,
              child: _node(child),
            ),
          ],
          _slot(slot(parent.children.length)),
        ],
      );
    }

    final rtl = Directionality.of(context) == TextDirection.rtl;
    final direction = rtl != layout.isReverse
        ? TextDirection.rtl
        : TextDirection.ltr;
    return LayoutBuilder(
      builder: (context, constraints) {
        const handle = 12.0;
        final gutter = math.max(handle, columnGap);
        final available = math.max(1.0, constraints.maxWidth - 2 * handle);
        final bases = <double>[];
        final minimums = <double>[];
        final maximums = <double>[];
        final grows = <double>[];
        final shrinks = <double>[];
        for (final item in children) {
          final itemPaint = item.paint;
          final basis = itemPaint.get<String>(StudioPaintKey.flexBasis);
          final minWidth = math.min(
            available,
            itemPaint.length(StudioPaintKey.minWidth) ?? 0,
          );
          final maxWidth =
              (itemPaint.length(StudioPaintKey.maxWidth) ?? available).clamp(
                minWidth,
                available,
              );
          final width = _flexBasisWidth(
            item,
            basis,
            available,
          ).clamp(minWidth, maxWidth);
          bases.add(width);
          minimums.add(minWidth);
          maximums.add(maxWidth);
          grows.add(
            itemPaint.length(StudioPaintKey.flexGrow) ??
                (basis == null ? _weight(item).toDouble() : 0),
          );
          shrinks.add(itemPaint.length(StudioPaintKey.flexShrink) ?? 1);
        }

        final lines = <List<int>>[[]];
        var occupied = 0.0;
        for (var index = 0; index < children.length; index++) {
          if (lines.last.isNotEmpty &&
              (wraps && occupied + gutter + bases[index] > available ||
                  lines.last.length * gutter >= available)) {
            lines.add([]);
            occupied = 0;
          }
          occupied += bases[index] + (lines.last.isEmpty ? 0 : gutter);
          lines.last.add(index);
        }
        final visibleLines = flow == 'wrap-reverse' ? lines.reversed : lines;
        final runs = <Widget>[];
        for (final line in visibleLines) {
          final room = math.max(0.0, available - gutter * (line.length - 1));
          final widths = [for (final id in line) bases[id]];
          final free = room - widths.fold(0.0, (a, b) => a + b);
          final weights = [
            for (final id in line)
              free >= 0 ? grows[id] : shrinks[id] * bases[id],
          ];
          final weight = weights.fold(0.0, (a, b) => a + b);
          if (weight > 0) {
            for (var i = 0; i < line.length; i++) {
              final id = line[i];
              widths[i] = (widths[i] + free * weights[i] / weight).clamp(
                minimums[id],
                maximums[id],
              );
            }
          }
          // Keep the editing controls within the canvas even if the CSS widths
          // are intentionally larger than the printable area.
          final total = widths.fold(0.0, (a, b) => a + b);
          final scale = total > room && total > 0 ? room / total : 1.0;
          runs.add(
            _StudioFlexLine(
              direction: direction,
              distribution: _distribution(parent),
              alignments: [
                for (final index in line) ...[
                  'flex-start',
                  alignment(children[index]) ??
                      switch (parent.alignment) {
                        StudioAlignment.center => 'center',
                        StudioAlignment.end => 'flex-end',
                        _ => 'flex-start',
                      },
                ],
                'flex-start',
              ],
              children: [
                for (final (i, visual) in line.indexed) ...[
                  _slot(
                    slot(indexOf(children[visual])),
                    horizontal: true,
                    spacing: i == 0 ? handle : gutter,
                  ),
                  SizedBox(
                    width: widths[i] * scale,
                    child: _node(children[visual]),
                  ),
                ],
                if (identical(line, lines.last))
                  _slot(slot(parent.children.length), horizontal: true)
                else
                  const SizedBox(width: handle),
              ],
            ),
          );
        }
        return Column(
          mainAxisSize: MainAxisSize.min,
          mainAxisAlignment: switch (paint.get<String>(
            StudioPaintKey.alignContent,
          )) {
            'center' => MainAxisAlignment.center,
            'flex-end' => MainAxisAlignment.end,
            'space-between' => MainAxisAlignment.spaceBetween,
            'space-around' => MainAxisAlignment.spaceAround,
            'space-evenly' => MainAxisAlignment.spaceEvenly,
            _ => MainAxisAlignment.start,
          },
          spacing: rowGap,
          children: runs,
        );
      },
    );
  }

  double _flexBasisWidth(StudioNode item, String? basis, double available) {
    if (basis == null) return 0;
    if (basis.endsWith('%')) {
      return available *
          (double.tryParse(basis.substring(0, basis.length - 1)) ?? 0) /
          100;
    }
    if (basis.endsWith('px')) {
      return double.tryParse(basis.substring(0, basis.length - 2)) ?? 0;
    }
    if (basis == 'content' && item.kind == StudioKind.text) {
      final measure = TextPainter(
        text: TextSpan(
          text: studioRuns(item, _catalog!).map((run) => run.text).join(),
          style: TextStyle(fontSize: item.style(_viewport).fontSize.toDouble()),
        ),
        textDirection: Directionality.of(context),
        maxLines: 1,
      )..layout();
      final width = measure.width + 12;
      measure.dispose();
      return width;
    }
    return available * _weight(item) / 100;
  }
}

class _StudioFlexLine extends MultiChildRenderObjectWidget {
  const _StudioFlexLine({
    required this.direction,
    required this.distribution,
    required this.alignments,
    required super.children,
  });

  final TextDirection direction;
  final MainAxisAlignment distribution;
  final List<String> alignments;

  @override
  _StudioFlexLineRender createRenderObject(BuildContext context) =>
      _StudioFlexLineRender(this);

  @override
  void updateRenderObject(
    BuildContext context,
    _StudioFlexLineRender renderObject,
  ) => renderObject.update(this);
}

class _StudioFlexOffset extends ContainerBoxParentData<RenderBox> {}

class _StudioFlexLineRender extends RenderBox
    with
        ContainerRenderObjectMixin<RenderBox, _StudioFlexOffset>,
        RenderBoxContainerDefaultsMixin<RenderBox, _StudioFlexOffset> {
  _StudioFlexLineRender(this._line);

  _StudioFlexLine _line;

  void update(_StudioFlexLine line) {
    _line = line;
    markNeedsLayout();
  }

  @override
  void setupParentData(RenderBox child) {
    if (child.parentData is! _StudioFlexOffset) {
      child.parentData = _StudioFlexOffset();
    }
  }

  @override
  void performLayout() {
    var width = 0.0;
    var height = 0.0;
    final children = getChildrenAsList();
    for (final child in children) {
      child.layout(
        BoxConstraints.loose(constraints.biggest),
        parentUsesSize: true,
      );
      width += child.size.width;
      height = math.max(height, child.size.height);
    }
    size = constraints.constrain(Size(constraints.maxWidth, height));
    final free = math.max(0.0, size.width - width);
    final count = (children.length - 1) ~/ 2;
    final step = switch (_line.distribution) {
      MainAxisAlignment.spaceBetween when count > 1 => free / (count - 1),
      MainAxisAlignment.spaceAround when count > 0 => free / count,
      MainAxisAlignment.spaceEvenly => free / (count + 1),
      _ => 0.0,
    };
    var start = switch (_line.distribution) {
      MainAxisAlignment.end => free,
      MainAxisAlignment.center => free / 2,
      MainAxisAlignment.spaceAround => step / 2,
      MainAxisAlignment.spaceEvenly => step,
      _ => 0.0,
    };
    for (final (index, child) in children.indexed) {
      final align = _line.alignments[index];
      if (align == 'stretch') {
        child.layout(
          BoxConstraints.tight(Size(child.size.width, size.height)),
          parentUsesSize: true,
        );
      }
      final remaining = size.height - child.size.height;
      final offset = switch (align) {
        'center' => remaining / 2,
        'flex-end' => remaining,
        _ => 0.0,
      };
      final dx = _line.direction == TextDirection.ltr
          ? start
          : size.width - start - child.size.width;
      (child.parentData! as _StudioFlexOffset).offset = Offset(dx, offset);
      start +=
          child.size.width +
          (index.isOdd && index + 2 < children.length ? step : 0);
    }
  }

  @override
  bool hitTestChildren(BoxHitTestResult result, {required Offset position}) =>
      defaultHitTestChildren(result, position: position);

  @override
  void applyPaintTransform(RenderBox child, Matrix4 transform) {
    final offset = (child.parentData! as _StudioFlexOffset).offset;
    transform.translateByDouble(offset.dx, offset.dy, 0, 1);
  }

  @override
  void paint(PaintingContext context, Offset offset) =>
      defaultPaint(context, offset);
}
