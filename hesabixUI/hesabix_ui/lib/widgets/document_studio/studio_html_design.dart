part of 'document_studio_page.dart';

class _StudioHtmlDesign {
  late html_dom.Document _document;
  String? _source;
  final _id = const Uuid().v4();
  int _revision = 0;
  List<html_dom.Element> _nodes = [];
  String? _canvasHtml;
  html_dom.Element? selected;
  final _undo = <String>[];
  final _redo = <String>[];

  html_dom.Element get body => _document.body!;
  html_dom.Element get element => selected ?? body;
  bool get canUndo => _undo.isNotEmpty;
  bool get canRedo => _redo.isNotEmpty;
  String get revision => '$_id.$_revision';
  int? get selectedIndex => selected == null ? null : _nodes.indexOf(selected!);

  html_dom.Element? node(Object? index) =>
      index is int && index >= 0 && index < _nodes.length
      ? _nodes[index]
      : null;

  void _updateCanvas() {
    _revision++;
    _canvasHtml = null;
    _nodes = [body, ...body.querySelectorAll('*')];
  }

  void _load(String source) {
    _document = html_parser.parse(source);
    _source = source;
    selected = null;
    _updateCanvas();
  }

  void synchronize(String source) {
    if (_source == source) return;
    final previous = _source;
    if (previous != null) _remember(previous);
    _load(source);
  }

  void _remember(String previous) {
    if (_undo.length == 20) _undo.removeAt(0);
    _undo.add(previous);
    _redo.clear();
  }

  String change(VoidCallback edit) {
    final before = _document.outerHtml;
    edit();
    final after = _document.outerHtml;
    if (before == after) return _source!;
    _remember(_source!);
    _updateCanvas();
    return _source = after;
  }

  String history({required bool redo}) {
    final from = redo ? _redo : _undo;
    final to = redo ? _undo : _redo;
    to.add(_source!);
    _load(from.removeLast());
    return _source!;
  }

  String canvas({
    required String move,
    required String add,
    required String resize,
  }) {
    final previous = _canvasHtml;
    if (previous != null) return previous;
    final copy = _document.clone(true);
    final copyBody = copy.body!;
    final copyNodes = [copyBody, ...copyBody.querySelectorAll('*')];
    for (final (index, node) in copyNodes.indexed) {
      node.attributes['data-hesabix-studio-node'] = '$index';
      node.attributes.remove('contenteditable');
    }
    copyBody.attributes.addAll({
      'data-hesabix-studio-revision': revision,
      'data-hesabix-studio-move': move,
      'data-hesabix-studio-add': add,
      'data-hesabix-studio-resize': resize,
    });
    return _canvasHtml = studioEditableHtml(copy.outerHtml);
  }
}

class _StudioInlineStyle {
  _StudioInlineStyle(this.source) {
    final rules = css_parser.parse('$_prefix$source}').topLevels;
    final rule = rules.whereType<RuleSet>().firstOrNull;
    declarations =
        rule?.declarationGroup.declarations.whereType<Declaration>().toList() ??
        const [];
  }

  static const _prefix = ':root {';
  final String source;
  late final List<Declaration> declarations;

  Iterable<Declaration> _matching(String name) =>
      declarations.where((item) => item.property.toLowerCase() == name);

  String? value(String name) {
    final matches = _matching(name);
    final active =
        matches.where((item) => item.important).lastOrNull ??
        matches.lastOrNull;
    return active?.expression?.span?.text;
  }

  String withValue(String name, String? value) {
    var result = source;
    for (final item in _matching(name).toList().reversed) {
      final start = item.span.start.offset - _prefix.length;
      final end = item.span.end.offset - _prefix.length;
      if (start >= 0 && end <= result.length) {
        final next = end < result.length && result[end] == ';' ? end + 1 : end;
        result = result.replaceRange(start, next, '');
      }
    }
    result = result.trim();
    if (value == null) return result;
    final separator = result.isEmpty || result.endsWith(';') ? '' : '; ';
    return '$result$separator$name: $value;';
  }
}

extension _StudioHtmlDesignEditor on _DocumentStudioPageState {
  _StudioHtmlDesign get _htmlDesign =>
      _draft.htmlDesign..synchronize(_customHtml);

  void _editHtml(VoidCallback edit) =>
      _refresh(() => _draft.htmlSource = _htmlDesign.change(edit));

  void _htmlUndoRedo({required bool redo}) =>
      _refresh(() => _draft.htmlSource = _htmlDesign.history(redo: redo));

  String _htmlTag(html_dom.Element element) =>
      '<${element.localName}${element.id.isEmpty ? '' : ' #${element.id}'}>';

  void _htmlAdd(String tag, {html_dom.Element? near}) {
    final design = _htmlDesign;
    final added = html_dom.Element.tag(tag);
    if (tag == 'p') added.text = _t.docStudioText;
    const containers = {
      'body',
      'div',
      'section',
      'main',
      'header',
      'footer',
      'article',
      'aside',
      'td',
      'th',
      'li',
      'blockquote',
    };
    var sibling = near;
    while (sibling != null &&
        !containers.contains(sibling.localName) &&
        !containers.contains(sibling.parent?.localName)) {
      sibling = sibling.parent;
    }
    _editHtml(() {
      if (sibling != null && containers.contains(sibling.localName)) {
        sibling.append(added);
      } else if (sibling?.parent case final parent?) {
        parent.insertBefore(added, sibling?.nextElementSibling);
      } else {
        design.body.append(added);
      }
      design.selected = added;
    });
  }

  void _applyHtmlCanvasEdit(Map<String, dynamic> edit) {
    final design = _htmlDesign;
    final node = design.node(edit['node']);
    if (node == null || _tabs.index != 0 || !_draft.useHtml) return;
    switch (edit['action']) {
      case 'select':
        if (design.selected != node) _refresh(() => design.selected = node);
      case 'text':
        final value = edit['text'];
        if (value is String && node.children.isEmpty && node != design.body) {
          _editHtml(() => node.text = value);
        }
      case 'add':
        _htmlAdd('p', near: node);
      case 'move':
        final target = design.node(edit['target']);
        final parent = node.parent;
        if (target == null ||
            target == node ||
            parent == null ||
            target.parent != parent ||
            node == design.body) {
          return;
        }
        final anchor = edit['before'] == true
            ? target
            : target.nextElementSibling;
        if (anchor != node) _editHtml(() => parent.insertBefore(node, anchor));
      case 'resize':
        final width = edit['width'];
        final height = edit['height'];
        if (node == design.body ||
            width is! int ||
            height is! int ||
            width < 12 ||
            height < 12 ||
            width > 8192 ||
            height > 8192) {
          return;
        }
        final changes = <String, String>{
          'box-sizing': 'border-box',
          'width': '${width}px',
          'height': '${height}px',
          if (edit['horizontal'] == true) 'flex': '0 0 ${width}px',
          if (edit['inline'] == true) 'display': 'inline-block',
        };
        _editHtml(() {
          var style = node.attributes['style'] ?? '';
          for (final MapEntry(key: property, value: value) in changes.entries) {
            style = _StudioInlineStyle(style).withValue(property, value);
          }
          node.attributes['style'] = style;
        });
    }
  }

  Iterable<Widget> _htmlTree(html_dom.Element root) sync* {
    final pending = <(html_dom.Element, int)>[(root, 0)];
    while (pending.isNotEmpty) {
      final (element, depth) = pending.removeLast();
      if (const {'script', 'style', 'template'}.contains(element.localName)) {
        continue;
      }
      yield Padding(
        padding: EdgeInsetsDirectional.only(start: 8.0 * math.min(depth, 8)),
        child: ListTile(
          title: Text(
            _htmlTag(element),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
          dense: true,
          selected: identical(element, _htmlDesign.selected),
          onTap: () => _refresh(() => _htmlDesign.selected = element),
        ),
      );
      pending.addAll([
        for (final child in element.children.reversed) (child, depth + 1),
      ]);
    }
  }

  Widget _htmlStructure() => _sidebar(_t.docStudioStructure, [
    Wrap(
      children: [
        TextButton.icon(
          onPressed: () => _htmlAdd('p'),
          icon: const Icon(Icons.add),
          label: Text(_t.docStudioText),
        ),
        TextButton.icon(
          onPressed: () => _htmlAdd('div'),
          icon: const Icon(Icons.add),
          label: Text(studioDesignLabel(_t, 'box')),
        ),
      ],
    ),
    ..._htmlTree(_htmlDesign.body),
  ], structure: true);

  List<Widget> _htmlDesignActions() {
    final design = _htmlDesign;
    final target = design.element;
    final parent = target.parent;
    final canEditStructure = target != design.body && parent != null;
    return [
      IconButton(
        tooltip: _t.docStudioUndo,
        icon: const Icon(Icons.undo),
        onPressed: design.canUndo ? () => _htmlUndoRedo(redo: false) : null,
      ),
      IconButton(
        tooltip: _t.docStudioRedo,
        icon: const Icon(Icons.redo),
        onPressed: design.canRedo ? () => _htmlUndoRedo(redo: true) : null,
      ),
      IconButton(
        tooltip: _t.docStudioDuplicate,
        icon: const Icon(Icons.copy_outlined),
        onPressed: canEditStructure
            ? () => _editHtml(() {
                final copy = target.clone(true);
                copy.attributes.remove('id');
                for (final child in copy.querySelectorAll('[id]')) {
                  child.attributes.remove('id');
                }
                parent.insertBefore(copy, target.nextElementSibling);
                design.selected = copy;
              })
            : null,
      ),
      IconButton(
        tooltip: _t.docStudioDelete,
        icon: const Icon(Icons.delete_outline),
        onPressed: canEditStructure
            ? () => _editHtml(() {
                target.remove();
                design.selected = parent;
              })
            : null,
      ),
    ];
  }

  Widget _htmlProperties() {
    final node = _htmlDesign.element;
    final parent = node.parent;
    final before = node.previousElementSibling;
    final after = node.nextElementSibling;
    final textNodes = node.nodes
        .whereType<html_dom.Text>()
        .where((text) => node.children.isEmpty || text.data.trim().isNotEmpty)
        .toList();
    final canAddText =
        node.nodes.isEmpty &&
        const {
          'div',
          'p',
          'section',
          'span',
          'td',
          'th',
        }.contains(node.localName);
    final style = _StudioInlineStyle(node.attributes['style'] ?? '');
    void setStyle(String value) {
      if (value.isEmpty) {
        node.attributes.remove('style');
      } else {
        node.attributes['style'] = value;
      }
    }

    void setProperty(String property, String? value) =>
        _editHtml(() => setStyle(style.withValue(property, value)));
    final fieldId = 'studio-html-style-${identityHashCode(node)}';
    final children = <Widget>[
      Text(_htmlTag(node)),
      if (node != _htmlDesign.body)
        Row(
          children: [
            IconButton(
              tooltip: _t.docStudioMoveUp,
              icon: const Icon(Icons.arrow_upward),
              onPressed: before == null
                  ? null
                  : () => _editHtml(() => parent!.insertBefore(node, before)),
            ),
            IconButton(
              tooltip: _t.docStudioMoveDown,
              icon: const Icon(Icons.arrow_downward),
              onPressed: after == null
                  ? null
                  : () => _editHtml(() => parent!.insertBefore(after, node)),
            ),
          ],
        ),
      for (final (index, text) in textNodes.indexed)
        _htmlProperty(
          key: ValueKey((node, index)),
          label: _t.docStudioText,
          value: text.data,
          onSubmitted: (value) => _editHtml(() => text.data = value),
          live: true,
        ),
      if (canAddText)
        _htmlProperty(
          key: ValueKey((node, 0)),
          label: _t.docStudioText,
          value: '',
          onSubmitted: (value) => _editHtml(() => node.text = value),
          live: true,
        ),
      for (final (property, label, unit) in [
        ('width', _t.docStudioWidth, '%'),
        ('font-size', _t.docStudioFont, 'px'),
        ('gap', _t.docStudioGap, 'px'),
      ])
        _styleInput(
          '$fieldId-$property',
          label,
          style.value(property)?.replaceFirst(RegExp('$unit\$'), ''),
          (input) {
            final value = double.tryParse(input.trim());
            if (input.trim().isEmpty) {
              setProperty(property, null);
            } else if (value != null && value.isFinite && value >= 0) {
              setProperty(property, '$value$unit');
            }
          },
          keyboard: const TextInputType.numberWithOptions(decimal: true),
        ),
      for (final (property, label) in [
        ('color', _t.studioDesignColor),
        ('background-color', _t.studioDesignBackground),
      ])
        _styleInput('$fieldId-$property', label, style.value(property), (
          input,
        ) {
          final value = input.trim();
          if (value.isEmpty || studioColor(value) != null) {
            setProperty(property, value.isEmpty ? null : value);
          }
        }, colors: _swatches),
      _styleChoice<String>(
        '$fieldId-layout',
        _t.docStudioLayout,
        style.value('display') == 'flex'
            ? style.value('flex-direction') ?? 'row'
            : null,
        {'row': _t.docStudioRow, 'column': _t.docStudioColumn},
        (value) => _editHtml(() {
          final display = style.withValue(
            'display',
            value == null ? null : 'flex',
          );
          setStyle(
            _StudioInlineStyle(display).withValue('flex-direction', value),
          );
        }),
      ),
      _styleChoice<String>(
        '$fieldId-alignment',
        _t.docStudioAlignment,
        style.value('text-align'),
        {
          'start': _label('start'),
          'center': _label('center'),
          'end': _label('end'),
        },
        (value) => setProperty('text-align', value),
      ),
      _htmlProperty(
        key: ValueKey((node, style.source)),
        label: studioDesignLabel(_t, 'style'),
        value: style.source,
        onSubmitted: (value) => _editHtml(() => setStyle(value)),
      ),
    ];
    return _sidebar(_t.docStudioProperties, [
      Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: 12,
          children: children,
        ),
      ),
    ], structure: false);
  }

  Widget _htmlProperty({
    required Key key,
    required String label,
    required String value,
    required ValueChanged<String> onSubmitted,
    bool live = false,
  }) => _StudioHtmlField(
    key: key,
    label: label,
    value: value,
    onChange: onSubmitted,
    live: live,
  );
}

class _StudioHtmlField extends StatefulWidget {
  const _StudioHtmlField({
    super.key,
    required this.label,
    required this.value,
    required this.onChange,
    required this.live,
  });

  final String label, value;
  final ValueChanged<String> onChange;
  final bool live;

  @override
  State<_StudioHtmlField> createState() => _StudioHtmlFieldState();
}

class _StudioHtmlFieldState extends State<_StudioHtmlField> {
  late final _controller = TextEditingController(text: widget.value);

  @override
  void didUpdateWidget(covariant _StudioHtmlField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.value != oldWidget.value && widget.value != _controller.text) {
      _controller.text = widget.value;
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => TextFormField(
    controller: _controller,
    decoration: InputDecoration(labelText: widget.label),
    onChanged: widget.live ? widget.onChange : null,
    onFieldSubmitted: widget.live ? null : widget.onChange,
  );
}
