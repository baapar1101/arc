part of 'document_studio_page.dart';

const _defaultStructureWidth = 200.0;
const _defaultPropertiesWidth = 272.0;
const _structureRange = (min: 156.0, max: 360.0);
const _propertiesRange = (min: 212.0, max: 444.0);
const _panelHandleWidth = 12.0;

extension _StudioWorkspace on _DocumentStudioPageState {
  String get _workspaceKey =>
      'document-studio.workspace.${widget.userId ?? 'device'}';

  Future<void> _loadWorkspace() async {
    try {
      final preferences = await SharedPreferences.getInstance();
      if (!mounted) return;
      _workspacePreferences = preferences;
      if (_workspaceChanged) {
        await _saveWorkspace();
        return;
      }
      final key = _workspaceKey;
      final tree = preferences.getDouble('$key.structure');
      final properties = preferences.getDouble('$key.properties');
      _refresh(() {
        if (tree != null && tree.isFinite) {
          _structureWidth = tree.clamp(
            _structureRange.min,
            _structureRange.max,
          );
        }
        if (properties != null && properties.isFinite) {
          _propertiesWidth = properties.clamp(
            _propertiesRange.min,
            _propertiesRange.max,
          );
        }
        _showTree = preferences.getBool('$key.showStructure') ?? true;
        _showProperties = preferences.getBool('$key.showProperties') ?? true;
        _preferStructure = preferences.getBool('$key.preferStructure') ?? false;
      });
    } on MissingPluginException {
      // The editor can still use in-memory preferences.
    } on PlatformException {
      // The editor can still use in-memory preferences.
    }
  }

  Future<void> _saveWorkspace() async {
    final preferences = _workspacePreferences;
    if (preferences == null) return;
    final key = _workspaceKey;
    try {
      await Future.wait([
        preferences.setDouble('$key.structure', _structureWidth),
        preferences.setDouble('$key.properties', _propertiesWidth),
        preferences.setBool('$key.showStructure', _showTree),
        preferences.setBool('$key.showProperties', _showProperties),
        preferences.setBool('$key.preferStructure', _preferStructure),
      ]);
    } on PlatformException {
      // Keep the current layout if storing it fails.
    }
  }

  double _panelBudget(double width) =>
      math.max(0, width - math.min(280, width * .52));
  bool _fitsPanels(double budget) =>
      budget >=
      _structureRange.min + _propertiesRange.min + 2 * _panelHandleWidth;

  void _togglePanel({required bool structure}) {
    final workspaceWidth =
        context.size?.width ?? MediaQuery.sizeOf(context).width;
    final single = !_fitsPanels(_panelBudget(workspaceWidth));
    final hiddenBySize =
        single && _showTree && _showProperties && _preferStructure != structure;
    _refresh(() {
      _workspaceChanged = true;
      if (!hiddenBySize) {
        if (structure) {
          _showTree = !_showTree;
        } else {
          _showProperties = !_showProperties;
        }
      }
      _preferStructure = structure;
    });
    unawaited(_saveWorkspace());
  }

  void _resizePanel({
    required bool structure,
    required double width,
    bool save = false,
  }) {
    _refresh(() {
      _workspaceChanged = true;
      if (structure) {
        _structureWidth = width.clamp(_structureRange.min, _structureRange.max);
      } else {
        _propertiesWidth = width.clamp(
          _propertiesRange.min,
          _propertiesRange.max,
        );
      }
    });
    if (save) unawaited(_saveWorkspace());
  }

  Widget _workspace(_Pick? pick) => LayoutBuilder(
    builder: (context, constraints) {
      final budget = _panelBudget(constraints.maxWidth);
      final fitBoth = _fitsPanels(budget);
      final tree =
          _showTree && (!_showProperties || fitBoth || _preferStructure);
      final properties =
          _showProperties && (!_showTree || fitBoth || !_preferStructure);
      final usable = math.max(
        0.0,
        budget - _panelHandleWidth * ((tree ? 1 : 0) + (properties ? 1 : 0)),
      );
      var treeWidth = tree ? math.min(usable, _structureWidth) : 0.0;
      var propertiesWidth = properties
          ? math.min(usable, _propertiesWidth)
          : 0.0;
      if (tree && properties && treeWidth + propertiesWidth > usable) {
        final extra = treeWidth + propertiesWidth - usable;
        treeWidth -= math.min(extra / 2, treeWidth - _structureRange.min);
        propertiesWidth = math.max(_propertiesRange.min, usable - treeWidth);
        treeWidth = usable - propertiesWidth;
      }
      final direction = Directionality.of(context);
      Widget pane(Widget child) => ExcludeFocus(
        excluding: pick != null,
        child: IgnorePointer(ignoring: pick != null, child: child),
      );
      Widget handle(bool structure, double width, double otherWidth) {
        final effectiveMaximum = math.max(width, usable - otherWidth);
        return pane(
          _StudioPanelHandle(
            structure: structure,
            direction: direction,
            width: width,
            title: _t.studioPanelResize(
              structure ? _t.docStudioStructure : _t.docStudioProperties,
            ),
            change: (delta, save) => _resizePanel(
              structure: structure,
              width: math.min(effectiveMaximum, width + delta),
              save: save,
            ),
            reset: () => _resizePanel(
              structure: structure,
              width: structure
                  ? _defaultStructureWidth
                  : _defaultPropertiesWidth,
              save: true,
            ),
            save: () => unawaited(_saveWorkspace()),
          ),
        );
      }

      return Row(
        children: [
          if (tree) ...[
            SizedBox(
              width: treeWidth,
              child: pane(
                _draft.useHtml
                    ? _htmlStructure()
                    : _sidebar(_t.docStudioStructure, [
                        if (_design.root.children.isEmpty)
                          Padding(
                            padding: const EdgeInsets.all(12),
                            child: Text(_t.docStudioEmptyStructure),
                          ),
                        ..._tree(StudioDocument.rootId, 0),
                      ], structure: true),
              ),
            ),
            handle(true, treeWidth, propertiesWidth),
          ],
          Expanded(
            child: Stack(
              fit: StackFit.expand,
              children: [
                ExcludeFocus(
                  excluding: pick != null,
                  child: ExcludeSemantics(
                    excluding: pick != null,
                    child: IgnorePointer(
                      ignoring: pick != null,
                      child: _draft.useHtml ? _htmlCanvas() : _canvas(),
                    ),
                  ),
                ),
                if (pick != null) _picker(pick),
              ],
            ),
          ),
          if (properties) ...[
            handle(false, propertiesWidth, treeWidth),
            SizedBox(
              width: propertiesWidth,
              child: pane(_draft.useHtml ? _htmlProperties() : _properties()),
            ),
          ],
        ],
      );
    },
  );
}

class _StudioPanelHandle extends StatefulWidget {
  const _StudioPanelHandle({
    required this.structure,
    required this.direction,
    required this.width,
    required this.title,
    required this.change,
    required this.reset,
    required this.save,
  });

  final bool structure;
  final TextDirection direction;
  final double width;
  final String title;
  final void Function(double, bool) change;
  final VoidCallback reset;
  final VoidCallback save;

  @override
  State<_StudioPanelHandle> createState() => _StudioPanelHandleState();
}

class _StudioPanelHandleState extends State<_StudioPanelHandle> {
  final _focus = FocusNode();
  bool _focused = false;
  double get _sign =>
      (widget.direction == TextDirection.ltr) == widget.structure ? 1 : -1;
  String get _id =>
      widget.structure ? 'studio-resize-structure' : 'studio-resize-properties';
  String _widthLabel(double delta) {
    final range = widget.structure ? _structureRange : _propertiesRange;
    return '${(widget.width + delta).clamp(range.min, range.max).round()} px';
  }

  @override
  void dispose() {
    _focus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Semantics(
    identifier: _id,
    label: widget.title,
    value: '${widget.width.round()} px',
    increasedValue: _widthLabel(12),
    decreasedValue: _widthLabel(-12),
    slider: true,
    onIncrease: () => widget.change(12, true),
    onDecrease: () => widget.change(-12, true),
    child: Focus(
      focusNode: _focus,
      onFocusChange: (focused) => setState(() => _focused = focused),
      onKeyEvent: (_, event) {
        if (event is KeyUpEvent) return KeyEventResult.ignored;
        final key = event.logicalKey;
        if (key == LogicalKeyboardKey.home) {
          widget.reset();
        } else if (key == LogicalKeyboardKey.arrowLeft ||
            key == LogicalKeyboardKey.arrowRight) {
          widget.change(
            (key == LogicalKeyboardKey.arrowRight ? 12 : -12) * _sign,
            true,
          );
        } else {
          return KeyEventResult.ignored;
        }
        return KeyEventResult.handled;
      },
      child: Tooltip(
        excludeFromSemantics: true,
        message: widget.title,
        child: MouseRegion(
          cursor: SystemMouseCursors.resizeColumn,
          child: Listener(
            onPointerDown: (_) => _focus.requestFocus(),
            child: GestureDetector(
              key: ValueKey(_id),
              behavior: HitTestBehavior.opaque,
              onDoubleTap: widget.reset,
              onHorizontalDragUpdate: (details) =>
                  widget.change(details.delta.dx * _sign, false),
              onHorizontalDragEnd: (_) => widget.save(),
              onHorizontalDragCancel: widget.save,
              child: ColoredBox(
                color: _focused ? _studioSelected : const Color(0xffe6edf0),
                child: SizedBox(
                  width: _panelHandleWidth,
                  height: double.infinity,
                  child: Center(
                    child: Container(
                      width: 3,
                      height: 32,
                      color: _focused ? _studioAccent : const Color(0xff8ba1ac),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    ),
  );
}
