part of 'document_studio_page.dart';

const _margins = [
  StudioPaintKey.marginTop,
  StudioPaintKey.marginRight,
  StudioPaintKey.marginBottom,
  StudioPaintKey.marginLeft,
];
const _paddings = [
  StudioPaintKey.paddingTop,
  StudioPaintKey.paddingRight,
  StudioPaintKey.paddingBottom,
  StudioPaintKey.paddingLeft,
];
const _borderWidths = [
  StudioPaintKey.borderTop,
  StudioPaintKey.borderRight,
  StudioPaintKey.borderBottom,
  StudioPaintKey.borderLeft,
];
const _corners = [
  StudioPaintKey.radiusTopLeft,
  StudioPaintKey.radiusTopRight,
  StudioPaintKey.radiusBottomRight,
  StudioPaintKey.radiusBottomLeft,
];
const _fontKeys = [
  StudioPaintKey.family,
  StudioPaintKey.fallback,
  StudioPaintKey.size,
  StudioPaintKey.weight,
  StudioPaintKey.italic,
  StudioPaintKey.underline,
  StudioPaintKey.strike,
  StudioPaintKey.color,
  StudioPaintKey.highlight,
  StudioPaintKey.direction,
  StudioPaintKey.lineHeight,
  StudioPaintKey.letterSpacing,
  StudioPaintKey.wordSpacing,
  StudioPaintKey.textShadow,
];
const _paragraphKeys = [
  StudioPaintKey.paragraphBefore,
  StudioPaintKey.paragraphAfter,
  StudioPaintKey.indent,
  StudioPaintKey.align,
  StudioPaintKey.wrap,
  StudioPaintKey.block,
];
const _lineOptions = {
  'none': 'none',
  'solid': 'solid',
  'dashed': 'dashed',
  'dotted': 'dotted',
  'double': 'double',
};
const _crossOptions = {
  'flex-start': 'start',
  'center': 'center',
  'flex-end': 'end',
  'stretch': 'stretch',
};
const _distributionOptions = {
  'flex-start': 'start',
  'center': 'center',
  'flex-end': 'end',
  'space-between': 'between',
  'space-around': 'around',
  'space-evenly': 'evenly',
};
const _paintOptions = <StudioPaintKey, Map<String, String>>{
  StudioPaintKey.self: _crossOptions,
  StudioPaintKey.alignItems: _crossOptions,
  StudioPaintKey.alignContent: {..._distributionOptions, 'stretch': 'stretch'},
  StudioPaintKey.justify: _distributionOptions,
  StudioPaintKey.flexWrap: {
    'nowrap': 'nowrap',
    'wrap': 'wrapLines',
    'wrap-reverse': 'wrapReverse',
  },
  StudioPaintKey.backgroundSize: {
    'auto': 'auto',
    'cover': 'cover',
    'contain': 'contain',
  },
  StudioPaintKey.backgroundPosition: {
    'left': 'left',
    'center': 'center',
    'right': 'right',
    'top': 'top',
    'bottom': 'bottom',
  },
  StudioPaintKey.backgroundRepeat: {
    'no-repeat': 'noRepeat',
    'repeat': 'repeat',
    'repeat-x': 'repeatX',
    'repeat-y': 'repeatY',
  },
  StudioPaintKey.borderStyle: _lineOptions,
  StudioPaintKey.borderTopStyle: _lineOptions,
  StudioPaintKey.borderRightStyle: _lineOptions,
  StudioPaintKey.borderBottomStyle: _lineOptions,
  StudioPaintKey.borderLeftStyle: _lineOptions,
  StudioPaintKey.family: {
    'vazirmatn': 'vazirmatn',
    'yekan': 'yekan',
    'latin': 'latin',
  },
  StudioPaintKey.fallback: {
    'vazirmatn': 'vazirmatn',
    'yekan': 'yekan',
    'latin': 'latin',
  },
  StudioPaintKey.align: {
    'start': 'start',
    'center': 'center',
    'end': 'end',
    'left': 'left',
    'right': 'right',
    'justify': 'justifyText',
  },
  StudioPaintKey.direction: {'rtl': 'rtl', 'ltr': 'ltr'},
  StudioPaintKey.wrap: {
    'normal': 'normal',
    'preserve': 'preserve',
    'break': 'break',
    'single': 'single',
    'ellipsis': 'ellipsis',
  },
  StudioPaintKey.block: {
    'heading': 'heading',
    'paragraph': 'paragraph',
    'numbered': 'numbered',
    'bulleted': 'bulleted',
  },
  StudioPaintKey.transform: {
    'none': 'none',
    'uppercase': 'uppercase',
    'lowercase': 'lowercase',
  },
  StudioPaintKey.imageFit: {
    'cover': 'cover',
    'contain': 'contain',
    'fill': 'fill',
  },
  StudioPaintKey.tableLayout: {'auto': 'auto', 'fixed': 'fixed'},
  StudioPaintKey.vertical: {
    'top': 'top',
    'middle': 'middle',
    'bottom': 'bottom',
  },
  StudioPaintKey.columnMode: {'fixed': 'fixed', 'ratio': 'ratio'},
};

const _colorKeys = {
  StudioPaintKey.color,
  StudioPaintKey.background,
  StudioPaintKey.borderColor,
  StudioPaintKey.borderTopColor,
  StudioPaintKey.borderRightColor,
  StudioPaintKey.borderBottomColor,
  StudioPaintKey.borderLeftColor,
  StudioPaintKey.shadowColor,
  StudioPaintKey.highlight,
  StudioPaintKey.negative,
};
const _booleanKeys = {
  StudioPaintKey.italic,
  StudioPaintKey.underline,
  StudioPaintKey.strike,
  StudioPaintKey.tabular,
  StudioPaintKey.collapse,
};
const _swatches = [
  '#162c38',
  '#64748b',
  '#cbd5e1',
  '#ffffff',
  '#126f72',
  '#e6f4f3',
  '#b91c1c',
  '#fff1be',
];

extension _StudioInspector on _DocumentStudioPageState {
  Widget _studioSection(
    String name,
    List<Widget> children, {
    bool open = false,
  }) {
    final title = _label(name);
    return ExpansionTile(
      key: ValueKey('studio-section-${_design.selection}-$name'),
      initiallyExpanded: open,
      tilePadding: EdgeInsets.zero,
      childrenPadding: const EdgeInsets.only(bottom: 8),
      expandedCrossAxisAlignment: CrossAxisAlignment.stretch,
      title: Text(
        title,
        style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
      ),
      children: children,
    );
  }

  Widget _styleInput(
    String id,
    String label,
    String? value,
    ValueChanged<String> change, {
    String? hint,
    TextInputType? keyboard,
    Iterable<String> colors = const [],
    String? error,
    bool allowReset = true,
  }) => Semantics(
    identifier: id,
    child: TextFormField(
      key: ValueKey('$id:${_design.selection}:$value'),
      initialValue: value,
      keyboardType: keyboard,
      onFieldSubmitted: change,
      style: const TextStyle(fontSize: 12),
      decoration: InputDecoration(
        isDense: true,
        labelText: label,
        hintText: hint,
        errorText: error,
        suffixIconConstraints: const BoxConstraints(minWidth: 24),
        suffixIcon: colors.isNotEmpty
            ? PopupMenuButton<String>(
                tooltip: label,
                padding: EdgeInsets.zero,
                onSelected: change,
                icon: Icon(
                  Icons.palette_outlined,
                  size: 15,
                  color: studioFlutterColor(value),
                ),
                itemBuilder: (_) => [
                  for (final color in colors)
                    PopupMenuItem(
                      value: color,
                      child: Row(
                        children: [
                          Container(
                            width: 20,
                            height: 20,
                            color: studioFlutterColor(color),
                          ),
                          const SizedBox(width: 8),
                          Text(color),
                        ],
                      ),
                    ),
                  if (allowReset)
                    PopupMenuItem(value: '', child: Text(_label('inherit'))),
                ],
              )
            : value == null || !allowReset
            ? null
            : IconButton(
                padding: EdgeInsets.zero,
                icon: const Icon(Icons.restart_alt, size: 14),
                tooltip: _t.docStudioInherit,
                onPressed: () => change(''),
              ),
      ),
    ),
  );

  Widget _styleChoice<T>(
    String id,
    String label,
    T? value,
    Map<T, String> options,
    void Function(T?) change, {
    bool inherits = true,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(fontSize: 11)),
        Semantics(
          identifier: id,
          child: DropdownButton<T>(
            key: ValueKey(id),
            value: options.containsKey(value) ? value : null,
            isDense: true,
            isExpanded: true,
            hint: inherits ? Text(_label('inherit')) : null,
            items: [
              if (inherits) DropdownMenuItem<T>(child: Text(_label('inherit'))),
              for (final entry in options.entries)
                DropdownMenuItem(
                  value: entry.key,
                  child: Text(entry.value, overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: change,
          ),
        ),
      ],
    );
  }

  Widget _paintControl(
    StudioPaintKey key,
    StudioPaint paint,
    ValueChanged<StudioPaint> update, {
    StudioPaint? inherited,
  }) {
    final id = 'studio-style-${key.name}';
    final label = _label(key.name);
    final value = paint.values[key];
    final options = _paintOptions[key];
    void set(Object? next) => update(paint.set(key, next));
    if (options != null) {
      return _styleChoice(
        id,
        label,
        value as String?,
        options.map((k, v) => MapEntry(k, _label(v))),
        set,
      );
    }
    if (key == StudioPaintKey.backgroundImage) {
      return _styleChoice(id, label, value as String?, {
        for (final field in _catalog!.fields.values)
          if (field.isImage && (field.insertable || field.id == value))
            field.id: _field(field.id),
      }, set);
    }
    if (_booleanKeys.contains(key)) {
      return _styleChoice<bool>(id, label, value as bool?, {
        true: _label('on'),
        false: _label('off'),
      }, set);
    }
    if (key == StudioPaintKey.weight) {
      return _styleChoice<int>(id, label, value as int?, {
        for (var weight = 100; weight <= 900; weight += 100) weight: '$weight',
      }, set);
    }
    final isColor = _colorKeys.contains(key);
    final isBasis = key == StudioPaintKey.flexBasis;
    return _styleInput(
      id,
      label,
      value?.toString(),
      (input) {
        final trimmed = input.trim();
        if (trimmed.isEmpty) {
          set(null);
        } else if (isColor) {
          if (studioColor(trimmed) != null) set(trimmed);
        } else if (isBasis) {
          try {
            set(studioCssBasis(trimmed, 'flex-basis'));
          } on FormatException {
            _announce(_t.studioStyleHtmlError('flex-basis'));
          }
        } else {
          final value = double.tryParse(trimmed);
          if (value == null || !value.isFinite) return;
          final (min, max) = switch (key) {
            StudioPaintKey.opacity => (0.0, 1.0),
            StudioPaintKey.lineHeight => (.5, 5.0),
            StudioPaintKey.letterSpacing ||
            StudioPaintKey.wordSpacing => (-8.0, 40.0),
            StudioPaintKey.size => (5.0, 200.0),
            StudioPaintKey.shadowX ||
            StudioPaintKey.shadowY ||
            StudioPaintKey.shadowSpread => (-2000.0, 2000.0),
            StudioPaintKey.flexGrow ||
            StudioPaintKey.flexShrink => (0.0, 100.0),
            StudioPaintKey.columnWidth => (1.0, 1500.0),
            _ => (0.0, 2000.0),
          };
          set(value.clamp(min, max));
        }
      },
      hint:
          inherited?.values[key]?.toString() ??
          (isColor ? _label('colorHint') : null),
      keyboard: isColor || isBasis
          ? TextInputType.text
          : const TextInputType.numberWithOptions(decimal: true, signed: true),
      colors: isColor ? _swatches : const [],
    );
  }

  List<Widget> _linkedEdges(
    StudioNode node,
    String id,
    List<StudioPaintKey> keys,
    ValueChanged<StudioPaint> update,
  ) {
    final group = (node.id, id);
    final linked = _linkedStyleEdges.contains(group);
    final responsive =
        _viewport != StudioViewport.desktop &&
        keys.every(studioResponsiveSpacing.contains);
    final paint = responsive
        ? node.spacing[_viewport] ?? const StudioPaint()
        : node.paint;
    final inherited = responsive
        ? node.paintAt(StudioViewport.values[_viewport.index - 1])
        : null;
    return [
      Row(
        children: [
          Expanded(child: _allEdges(id, keys, paint, update)),
          IconButton(
            tooltip: _label(linked ? 'unlinkEdges' : 'linkEdges'),
            isSelected: linked,
            icon: const Icon(Icons.link_off),
            selectedIcon: const Icon(Icons.link),
            onPressed: () => _refresh(() {
              if (linked) {
                _linkedStyleEdges.remove(group);
              } else {
                _linkedStyleEdges.add(group);
              }
            }),
          ),
        ],
      ),
      for (final key in keys)
        Padding(
          padding: const EdgeInsets.only(top: 7),
          child: _paintControl(key, paint, (next) {
            if (linked) {
              final value = next.values[key];
              for (final edge in keys) {
                next = next.set(edge, value);
              }
            }
            update(next);
          }, inherited: inherited),
        ),
    ];
  }

  Widget _flexItemControls(StudioNode node, ValueChanged<StudioPaint> update) {
    final paint = node.paint;
    const presets = {
      'sizeContent': ('content', 0.0, 0.0),
      'sizeFill': ('0px', 1.0, 1.0),
      'sizeManual': ('100px', 0.0, 1.0),
    };
    final preset = (
      paint.get<String>(StudioPaintKey.flexBasis),
      paint.length(StudioPaintKey.flexGrow),
      paint.length(StudioPaintKey.flexShrink),
    );
    final base = _viewport == StudioViewport.desktop;
    final deviceOrder = base ? node.order(_viewport) : node.orders[_viewport];
    final effective = node.order(_viewport);
    return _studioSection('flexChild', [
      _styleChoice(
        'studio-flex-size',
        _label('flexSize'),
        presets.entries
            .where((entry) => entry.value == preset)
            .firstOrNull
            ?.key,
        {for (final key in presets.keys) key: _label(key)},
        (key) {
          final values = presets[key];
          update(
            paint
                .set(StudioPaintKey.flexBasis, values?.$1)
                .set(StudioPaintKey.flexGrow, values?.$2)
                .set(StudioPaintKey.flexShrink, values?.$3),
          );
        },
      ),
      ..._paintControls(
        [
          StudioPaintKey.flexBasis,
          StudioPaintKey.flexGrow,
          StudioPaintKey.flexShrink,
          StudioPaintKey.self,
        ],
        paint,
        update,
      ),
      _styleInput(
        'studio-flex-order',
        _label('order'),
        deviceOrder?.toString(),
        (raw) {
          final value = int.tryParse(raw);
          if (raw.isNotEmpty &&
              (value == null || value < -1000 || value > 1000)) {
            return;
          }
          if (base) {
            update(paint.set(StudioPaintKey.order, value));
            return;
          }
          final orders = {...node.orders};
          if (value == null) {
            orders.remove(_viewport);
          } else {
            orders[_viewport] = value;
          }
          _refresh(() => _document.update(node.copyWith(orders: orders)));
        },
        hint: effective?.toString() ?? '0',
        keyboard: const TextInputType.numberWithOptions(signed: true),
      ),
    ]);
  }

  Widget _tableDivider(StudioNode node, String region, String label) =>
      _studioSection(
        label,
        _paintControls(
          [
            StudioPaintKey.borderBottom,
            StudioPaintKey.borderBottomStyle,
            StudioPaintKey.borderBottomColor,
          ],
          node.table.local(region),
          (style) {
            _refresh(
              () => _document.update(
                node.copyWith(table: node.table.set(region, style)),
              ),
            );
          },
        ),
      );

  Widget _shadowOpacity(StudioPaint paint, ValueChanged<StudioPaint> update) {
    final color = paint.get<String>(StudioPaintKey.shadowColor);
    final alpha = color?.length == 9
        ? int.tryParse(color!.substring(7), radix: 16)
        : null;
    return _styleInput(
      'studio-style-shadow-opacity',
      _t.studioStyleShadowOpacity,
      alpha == null ? null : studioCssNumber((alpha * 1000 / 255).round() / 10),
      (raw) {
        final rgb = color?.substring(0, 7) ?? '#000000';
        final percent = double.tryParse(raw);
        if (raw.isEmpty) {
          update(
            paint.set(StudioPaintKey.shadowColor, color == null ? null : rgb),
          );
        } else if (percent != null &&
            percent.isFinite &&
            percent >= 0 &&
            percent <= 100) {
          final suffix = (percent * 255 / 100)
              .round()
              .toRadixString(16)
              .padLeft(2, '0');
          update(paint.set(StudioPaintKey.shadowColor, '$rgb$suffix'));
        }
      },
      hint: color == null ? '25' : '100',
      keyboard: const TextInputType.numberWithOptions(decimal: true),
    );
  }

  List<Widget> _paintControls(
    Iterable<StudioPaintKey> keys,
    StudioPaint paint,
    ValueChanged<StudioPaint> update, {
    StudioPaint? inherited,
  }) => [
    for (final key in keys)
      Padding(
        padding: const EdgeInsets.only(top: 7),
        child: _paintControl(key, paint, update, inherited: inherited),
      ),
  ];

  Widget _allEdges(
    String id,
    List<StudioPaintKey> keys,
    StudioPaint paint,
    ValueChanged<StudioPaint> update,
  ) {
    final first = paint.values[keys.first];
    final equal = keys.every((key) => paint.values[key] == first);
    final name = identical(keys, _corners) ? 'allCorners' : 'allSides';
    return _styleInput(id, _label(name), equal ? first?.toString() : null, (
      text,
    ) {
      final size = text.isEmpty ? null : double.tryParse(text);
      if (text.isNotEmpty && (size == null || !size.isFinite)) return;
      var result = paint;
      for (final key in keys) {
        result = result.set(key, size?.clamp(0, 300));
      }
      update(result);
    }, keyboard: const TextInputType.numberWithOptions(decimal: true));
  }

  void _updateNodePaint(int id, StudioPaint paint) => _refresh(() {
    _textChanged = false;
    final node = _design.nodes[id]!;
    _document.update(node.copyWith(paint: paint));
  });

  void _updateNodeSpacing(StudioNode node, StudioPaint spacing) {
    if (_viewport == StudioViewport.desktop) {
      _updateNodePaint(node.id, spacing);
      return;
    }
    final next = {...node.spacing};
    if (spacing.isEmpty) {
      next.remove(_viewport);
    } else {
      next[_viewport] = spacing;
    }
    _refresh(() => _document.update(node.copyWith(spacing: next)));
  }

  List<Widget> _designControls(StudioNode node) {
    final paint = node.paint;
    void update(StudioPaint style) => _updateNodePaint(node.id, style);
    void updateSpacing(StudioPaint style) => _updateNodeSpacing(node, style);
    final desktop = _viewport == StudioViewport.desktop;
    final spacing = desktop
        ? paint
        : node.spacing[_viewport] ?? const StudioPaint();
    final inherited = desktop
        ? null
        : node.paintAt(StudioViewport.values[_viewport.index - 1]);
    return [
      const SizedBox(height: 10),
      _studioSection('box', [
        ..._paintControls(
          [
            StudioPaintKey.height,
            StudioPaintKey.minWidth,
            StudioPaintKey.maxWidth,
            StudioPaintKey.minHeight,
            StudioPaintKey.maxHeight,
            if (node.kind == StudioKind.image) StudioPaintKey.imageFit,
          ],
          paint,
          update,
        ),
        ..._linkedEdges(node, 'studio-margin-all', _margins, updateSpacing),
        ..._linkedEdges(node, 'studio-padding-all', _paddings, updateSpacing),
      ]),
      if (node.kind.isContainer)
        _studioSection('flexContainer', [
          ..._paintControls(
            [
              StudioPaintKey.justify,
              StudioPaintKey.alignItems,
              StudioPaintKey.flexWrap,
              StudioPaintKey.alignContent,
            ],
            paint,
            update,
          ),
          ..._paintControls(
            [StudioPaintKey.rowGap, StudioPaintKey.columnGap],
            spacing,
            updateSpacing,
            inherited: inherited,
          ),
        ]),
      if (_document.location(node.id) case final location?
          when _design.nodes[location.parent]!.style(_viewport).layout !=
              StudioKind.grid)
        _flexItemControls(node, update),
      _studioSection('backgroundGroup', [
        ..._paintControls(
          [
            StudioPaintKey.background,
            StudioPaintKey.backgroundImage,
            if (paint.values.containsKey(StudioPaintKey.backgroundImage)) ...[
              StudioPaintKey.backgroundSize,
              StudioPaintKey.backgroundPosition,
              StudioPaintKey.backgroundRepeat,
            ],
          ],
          paint,
          update,
        ),
      ]),
      _studioSection('advanced', [
        ..._paintControls(
          [
            StudioPaintKey.opacity,
            StudioPaintKey.shadowColor,
            StudioPaintKey.shadowX,
            StudioPaintKey.shadowY,
            StudioPaintKey.shadow,
            StudioPaintKey.shadowSpread,
          ],
          paint,
          update,
        ),
        _shadowOpacity(paint, update),
        Text(_label('printShadow'), style: const TextStyle(fontSize: 11)),
      ]),
      _studioSection('borderGroup', [
        ..._paintControls(
          [StudioPaintKey.borderStyle, StudioPaintKey.borderColor],
          paint,
          update,
        ),
        _allEdges('studio-border-all', _borderWidths, paint, update),
        for (var side = 0; side < 4; side++)
          ..._paintControls(
            [
              _borderWidths[side],
              studioBorderStyles[side],
              studioBorderColors[side],
            ],
            paint,
            update,
          ),
        ..._linkedEdges(node, 'studio-radius-all', _corners, update),
      ]),
      if (node.kind == StudioKind.table) ...[
        _tableDivider(node, 'row-divider', 'rowDivider'),
        _tableDivider(node, 'header-divider', 'headerDivider'),
      ],
      if (node.kind == StudioKind.text) ...[
        _studioSection('typography', [
          _paintControl(
            StudioPaintKey.family,
            paint.set(
              StudioPaintKey.family,
              paint.get<String>(StudioPaintKey.family) ??
                  (node.font == StudioFont.document ? null : node.font.name),
            ),
            (style) => _refresh(
              () => _document.update(
                node.copyWith(paint: style, font: StudioFont.document),
              ),
            ),
          ),
          ..._paintControls(
            [
              ..._fontKeys.where(
                (key) =>
                    key != StudioPaintKey.size && key != StudioPaintKey.family,
              ),
              ..._paragraphKeys,
              if (RegExp(
                r'[A-Za-z]',
              ).hasMatch(node.text.replaceAll(studioTokens, '')))
                StudioPaintKey.transform,
            ],
            paint,
            update,
          ),
          Text(_label('printShadow'), style: const TextStyle(fontSize: 11)),
        ]),
        _selectionControls(node),
      ],
      if (node.kind == StudioKind.table) _tableControls(node),
      if (!paint.isEmpty)
        TextButton(
          onPressed: () => update(const StudioPaint()),
          child: Text(_label('clearAppearance')),
        ),
    ];
  }

  (int, int)? _markRange(StudioNode node) {
    final selected = _styleSelection;
    if (selected == null ||
        !selected.isValid ||
        selected.isCollapsed ||
        selected.end > node.text.length) {
      return null;
    }
    var start = selected.start;
    var end = selected.end;
    for (final token in studioTokens.allMatches(node.text)) {
      if (token.start < end && token.end > start) {
        start = math.min(start, token.start);
        end = math.max(end, token.end);
      }
    }
    return (start, end);
  }

  Widget _selectionControls(StudioNode node) {
    final tokens = studioTokens.allMatches(node.text).toList();
    final range = _markRange(node);
    final mark = range == null
        ? null
        : node.marks
              .where((mark) => mark.start <= range.$1 && mark.end >= range.$2)
              .firstOrNull;
    final paint = mark?.style ?? const StudioPaint();
    void update(StudioPaint style) => _refresh(() {
      _textChanged = false;
      final current = _design.nodes[node.id]!;
      _document.update(
        current.copyWith(
          marks: setStudioMark(current.marks, range!.$1, range.$2, style),
        ),
      );
    });
    final match = range == null
        ? null
        : tokens
              .where((m) => m.start == range.$1 && m.end == range.$2)
              .firstOrNull;
    return _studioSection('selection', [
      if (tokens.isNotEmpty)
        _styleChoice<int>(
          'studio-inline-target',
          _label('fieldInText'),
          match?.start,
          {
            for (final (index, token) in tokens.indexed)
              token.start: '${index + 1}. ${_field(token[1]!)}',
          },
          (start) => _refresh(() {
            final token = tokens
                .where((item) => item.start == start)
                .firstOrNull;
            _styleSelection = token == null
                ? null
                : TextSelection(
                    baseOffset: token.start,
                    extentOffset: token.end,
                  );
          }),
        ),
      if (range == null)
        Text(_label('selectionHint'), style: const TextStyle(fontSize: 11)),
      if (range != null) ...[
        Text(
          node.text.substring(range.$1, range.$2),
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
        Text(
          _label(paint.isEmpty ? 'inherit' : 'local'),
          style: const TextStyle(fontSize: 11),
        ),
        ..._paintControls(_fontKeys, paint, update, inherited: node.paint),
        if (!paint.isEmpty)
          TextButton(
            onPressed: () => update(const StudioPaint()),
            child: Text(_label('clearAppearance')),
          ),
      ],
      if (match != null) _formatButton(node, match[1]!),
      if (match == null && tokens.length == 1)
        _formatButton(node, tokens.single[1]!),
    ], open: range != null);
  }

  Widget _tableControls(StudioNode node) {
    final styles = node.table;
    final data = _catalog!;
    final sections = {
      for (final area in [
        'common',
        'header',
        'body',
        'stripe',
        'footer',
        'footer-label',
        'footer-value',
        'empty',
      ])
        area: _label(switch (area) {
          'footer-label' => 'footerLabel',
          'footer-value' => 'footerValue',
          _ => area,
        }),
      for (final (index, _) in data.rows(node.collection).indexed)
        'row:$index': '${_label('rowRegion')} ${index + 1}',
      for (final id in node.columns)
        'column:$id': '${_label('columnRegion')} · ${_field(id)}',
      for (final id in node.columns)
        'cell:$id': '${_label('cellRegion')} · ${_field(id)}',
    };
    final region = sections.containsKey(_tableRegion) ? _tableRegion : 'common';
    final column = region.startsWith('column:') || region.startsWith('cell:')
        ? region.split(':').last
        : null;
    final local = styles.local(region);
    final field =
        column ??
        (region == 'footer-value' ? styles.footerField : _formatField);
    void update(StudioTableDesign table) => _refresh(
      () => _document.update(_design.nodes[node.id]!.copyWith(table: table)),
    );
    void change(StudioPaint style) =>
        update(_design.nodes[node.id]!.table.set(region, style));
    final inherited = region == 'common'
        ? node.paint
        : styles
              .local('common')
              .merge(
                region.startsWith('cell:')
                    ? styles.local('body').merge(styles.local('column:$column'))
                    : const StudioPaint(),
              );
    return _studioSection('tableStyle', [
      _styleChoice('studio-table-region', _label('region'), region, sections, (
        target,
      ) {
        if (target != null) _refresh(() => _tableRegion = target);
      }, inherits: false),
      Text(
        _label(local.isEmpty ? 'inherit' : 'local'),
        style: const TextStyle(fontSize: 11),
      ),
      if (region == 'common')
        ..._paintControls(
          [StudioPaintKey.tableLayout, StudioPaintKey.collapse],
          node.paint,
          (paint) => _updateNodePaint(node.id, paint),
        ),
      if (region.startsWith('column:') && column != null) ...[
        ..._paintControls(
          [
            StudioPaintKey.columnWidth,
            StudioPaintKey.columnMode,
            StudioPaintKey.minWidth,
          ],
          local,
          change,
        ),
        Row(
          children: [
            IconButton(
              tooltip: _label('moveEarlier'),
              onPressed: () => _moveColumn(node, column, -1),
              icon: const Icon(Icons.arrow_upward),
            ),
            IconButton(
              tooltip: _label('moveLater'),
              onPressed: () => _moveColumn(node, column, 1),
              icon: const Icon(Icons.arrow_downward),
            ),
          ],
        ),
      ],
      if (region == 'footer' ||
          region == 'footer-label' ||
          region == 'footer-value') ...[
        _styleChoice(
          'studio-footer-field',
          _label('footerField'),
          styles.footerField.isEmpty ? null : styles.footerField,
          {
            for (final field in data.fields.values)
              if ((field.insertable || field.id == styles.footerField) &&
                  field.collection == null &&
                  data.valueKind(field.id) == StudioValueKind.number)
                field.id: _field(field.id),
          },
          (value) => update(styles.copyWith(footerField: value ?? '')),
        ),
        _styleInput(
          'studio-footer-label',
          _label('footerLabel'),
          styles.footerLabel,
          (value) => update(styles.copyWith(footerLabel: value)),
        ),
      ],
      if (region.startsWith('cell:') && column != null) ...[
        _styleInput(
          'studio-cell-pattern',
          _label('cellPattern'),
          styles.cellPatterns[column] ?? '{{$column}}',
          (text) => update(
            styles.copyWith(
              cellPatterns: Map.unmodifiable({
                ...styles.cellPatterns,
                column: text,
              }),
            ),
          ),
        ),
        _styleChoice<String>(
          'studio-cell-insert',
          _label('cellInsert'),
          null,
          {
            for (final field in data.insertableFields)
              if (field.collection == node.collection && !field.isImage)
                field.id: _field(field.id),
          },
          (value) {
            if (value == null) return;
            final text = styles.cellPatterns[column] ?? '{{$column}}';
            update(
              styles.copyWith(
                cellPatterns: Map.unmodifiable({
                  ...styles.cellPatterns,
                  column: '$text {{$value}}',
                }),
              ),
            );
          },
        ),
      ],
      if (region == 'empty')
        _styleInput(
          'studio-empty-table',
          _label('emptyValue'),
          styles.cellPatterns['empty'],
          (value) => update(
            styles.copyWith(
              cellPatterns: Map.unmodifiable({
                ...styles.cellPatterns,
                'empty': value,
              }),
            ),
          ),
        ),
      ..._paintControls(
        [
          StudioPaintKey.background,
          StudioPaintKey.height,
          StudioPaintKey.minHeight,
          ..._fontKeys,
          StudioPaintKey.align,
          StudioPaintKey.vertical,
          StudioPaintKey.wrap,
          StudioPaintKey.tabular,
          StudioPaintKey.negative,
          StudioPaintKey.borderStyle,
          StudioPaintKey.borderColor,
          ..._borderWidths,
          ..._paddings,
        ],
        local,
        change,
        inherited: inherited,
      ),
      if (field != null && data.fields.containsKey(field))
        _formatButton(node, field),
      if (!local.isEmpty)
        TextButton(
          onPressed: () => change(const StudioPaint()),
          child: Text(_label('clearAppearance')),
        ),
    ]);
  }

  void _moveColumn(StudioNode node, String column, int delta) {
    final from = node.columns.indexOf(column);
    final to = from + delta;
    if (to < 0 || to >= node.columns.length) return;
    final columns = [...node.columns]
      ..removeAt(from)
      ..insert(to, column);
    _refresh(() => _document.update(node.copyWith(columns: columns)));
  }

  Widget _formatButton(StudioNode node, String field) => OutlinedButton(
    onPressed: () => unawaited(_editValueFormat(node, field)),
    child: Text('${_label('dataFormat')} · ${_field(field)}', maxLines: 2),
  );

  Future<void> _editValueFormat(StudioNode node, String field) async {
    final format = node.formats[field] ?? const StudioValueFormat();
    final kind = _catalog!.valueKind(field);
    var decimals = format.decimals;
    var grouped = format.grouped;
    var digits = format.persianDigits;
    var currency = format.currency;
    var hide = format.hideEmpty;
    var calendar = format.calendar;
    var date = format.datePattern;
    var prefix = format.prefix;
    var suffix = format.suffix;
    var empty = format.empty;
    var truth = format.yes;
    var falsity = format.no;
    final result = await showDialog<StudioValueFormat>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, refresh) {
          Widget text(String key, String? value, ValueChanged<String> change) =>
              TextFormField(
                initialValue: value,
                onChanged: change,
                decoration: InputDecoration(labelText: _label(key)),
              );
          Widget toggle(String key, bool value, ValueChanged<bool> change) =>
              CheckboxListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(_label(key)),
                value: value,
                onChanged: (next) => refresh(() => change(next!)),
              );
          return AlertDialog(
            title: Text('${_label('dataFormat')} · ${_field(field)}'),
            content: SizedBox(
              width: 400,
              child: SingleChildScrollView(
                child: Column(
                  children: [
                    if (kind == StudioValueKind.number) ...[
                      _styleChoice<int>(
                        'studio-format-decimals',
                        _label('decimals'),
                        decimals,
                        {
                          for (var index = 0; index <= 8; index++)
                            index: '$index',
                        },
                        (value) => refresh(() => decimals = value),
                      ),
                      toggle('grouped', grouped, (value) => grouped = value),
                      toggle('currency', currency, (value) => currency = value),
                    ],
                    if (kind == StudioValueKind.date) ...[
                      _styleChoice(
                        'studio-format-calendar',
                        _label('calendar'),
                        calendar,
                        {
                          for (final value in ['source', 'jalali', 'gregorian'])
                            value: _label(value),
                        },
                        (value) => refresh(() => calendar = value ?? 'source'),
                        inherits: false,
                      ),
                      _styleChoice(
                        'studio-format-date',
                        _label('datePattern'),
                        date,
                        {
                          for (final value in ['slash', 'iso'])
                            value: _label(value),
                        },
                        (value) => refresh(() => date = value ?? 'slash'),
                        inherits: false,
                      ),
                    ],
                    if (kind == StudioValueKind.boolean) ...[
                      text('truth', truth, (value) => truth = value),
                      text('falsity', falsity, (value) => falsity = value),
                    ],
                    toggle('persianDigits', digits, (value) => digits = value),
                    text('prefix', prefix, (value) => prefix = value),
                    text('suffix', suffix, (value) => suffix = value),
                    text('emptyValue', empty, (value) => empty = value),
                    toggle('emptyHide', hide, (value) => hide = value),
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context),
                child: Text(_t.docStudioClose),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(
                  context,
                  StudioValueFormat(
                    decimals: decimals,
                    grouped: grouped,
                    persianDigits: digits,
                    currency: currency,
                    calendar: calendar,
                    datePattern: date,
                    prefix: prefix,
                    suffix: suffix,
                    empty: empty,
                    hideEmpty: hide,
                    yes: truth,
                    no: falsity,
                  ),
                ),
                child: Text(_t.docStudioDone),
              ),
            ],
          );
        },
      ),
    );
    if (!mounted || result == null) return;
    _refresh(() {
      final current = _design.nodes[node.id];
      if (current != null) {
        _document.update(
          current.copyWith(formats: {...current.formats, field: result}),
        );
      }
    });
  }
}
