part of 'document_studio_page.dart';

extension _StudioHtmlEditor on _DocumentStudioPageState {
  String get _customHtml => _draft.htmlSource ?? '';

  String get _sandboxedCustomHtml => studioSandboxedHtml(_customHtml);

  void _selectStudioTab(int index) {
    if (index == 0 && !_applyPendingBlockHtml()) {
      _tabs.animateTo(1);
      return;
    }
    if (_tabs.index != index) _tabs.animateTo(index);
    FocusManager.instance.primaryFocus?.unfocus();
    _refresh(() => _editing = null);
  }

  String get _blockHtmlSource => _draft.useHtml
      ? studioLegacyHtmlForEditing(_customHtml)
      : studioBlockHtml(
          _design,
          rtl: Directionality.of(context) == TextDirection.rtl,
        );

  bool _applyPendingBlockHtml({bool importLegacy = false}) {
    final source =
        _draft.pendingBlockHtml ??
        (importLegacy && _draft.useHtml ? _blockHtmlSource : null);
    if (source == null) return true;
    try {
      final snapshot = readStudioBlockHtml(source, _design, _catalog!);
      _refresh(() {
        _clearCanvasInteraction();
        _draft.document.applyHtmlSnapshot(snapshot);
        _draft
          ..pendingBlockHtml = null
          ..blockHtmlError = null
          ..htmlSource = null
          ..useHtml = false;
      });
      return true;
    } on FormatException catch (error) {
      _refresh(() => _draft.blockHtmlError = error.message);
      _announce(_t.docStudioInvalidDesign);
    } on StudioSnapshotException {
      _announce(_t.docStudioInvalidDesign);
    }
    return false;
  }

  Future<void> _copyStudioHtml(String source) async {
    try {
      await Clipboard.setData(ClipboardData(text: source));
      if (mounted) _announce(_t.copied);
    } on PlatformException {
      if (mounted) _announce(_t.docStudioHtmlCopyFailed);
    }
  }

  Widget _htmlEditor() {
    final source = _draft.pendingBlockHtml ?? _blockHtmlSource;
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 12,
        children: [
          Wrap(
            spacing: 12,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              FilledButton(
                onPressed:
                    _persistenceBusy ||
                        _draft.pendingBlockHtml == null && !_draft.useHtml
                    ? null
                    : () {
                        if (_applyPendingBlockHtml(importLegacy: true)) {
                          _selectStudioTab(0);
                        }
                      },
                child: Text(_t.apply),
              ),
              OutlinedButton.icon(
                onPressed: source.isEmpty
                    ? null
                    : () => _copyStudioHtml(source),
                icon: const Icon(Icons.copy_outlined),
                label: Text(_t.docStudioCopyHtml),
              ),
              if (_draft.pendingBlockHtml != null)
                TextButton.icon(
                  onPressed: () => _refresh(
                    () => _draft
                      ..pendingBlockHtml = null
                      ..blockHtmlError = null,
                  ),
                  icon: const Icon(Icons.undo),
                  label: Text(_t.cancel),
                ),
            ],
          ),
          Text(_t.docStudioVisualHtmlHint),
          if (!_draft.useHtml) ...[
            Text(_t.studioPaperHtmlNote),
            Text(
              _t.studioPaperPhysical(
                studioMm(_design.paper.width),
                studioMm(_design.paper.height),
              ),
            ),
          ],
          if (_draft.blockHtmlError case final error? when error.isNotEmpty)
            Text(
              _t.studioStyleHtmlError(error),
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          Expanded(
            child: _StudioCodeField(
              key: ObjectKey(_draft),
              source: source,
              label: _t.docStudioHtmlTab,
              readOnly: _persistenceBusy,
              onChanged: (value) => _refresh(() {
                _draft.blockHtmlError = null;
                _draft.pendingBlockHtml = value == _blockHtmlSource
                    ? null
                    : value;
              }),
            ),
          ),
        ],
      ),
    );
  }

  Widget _htmlCanvas() => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
        child: Wrap(
          spacing: 12,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(_t.docStudioCustomHtml),
            TextButton(
              onPressed: () => _selectStudioTab(1),
              child: Text(_t.docStudioHtmlTab),
            ),
          ],
        ),
      ),
      Expanded(
        child: ColoredBox(
          key: const ValueKey('studio-html-canvas'),
          color: const Color(0xffe9eef1),
          child: _customHtml.trim().isEmpty
              ? Center(child: Text(_t.docStudioEmptyHtml))
              : Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 18,
                    vertical: 12,
                  ),
                  child: LayoutBuilder(
                    builder: (context, size) {
                      if (size.maxWidth <= 0 || size.maxHeight <= 0) {
                        return const SizedBox.shrink();
                      }
                      final width = _viewport.width;
                      final scale = math.min(1.0, size.maxWidth / width);
                      return Center(
                        child: SizedBox(
                          width: width * scale,
                          height: size.maxHeight,
                          child: StudioHtmlFrame(
                            viewport: Size(width, size.maxHeight / scale),
                            scale: scale,
                            html: _htmlDesign.canvas(
                              move: _t.docStudioDrag,
                              add: _t.docStudioAddHere,
                              resize: studioDesignLabel(_t, 'box'),
                            ),
                            title: _t.docStudioPreview,
                            interactive: !_persistenceBusy,
                            revision: _htmlDesign.revision,
                            selected: _htmlDesign.selectedIndex,
                            onEdit: _applyHtmlCanvasEdit,
                          ),
                        ),
                      );
                    },
                  ),
                ),
        ),
      ),
    ],
  );
}

class _StudioCodeField extends StatefulWidget {
  const _StudioCodeField({
    super.key,
    required this.source,
    required this.label,
    required this.readOnly,
    required this.onChanged,
  });

  final String source, label;
  final bool readOnly;
  final ValueChanged<String> onChanged;

  @override
  State<_StudioCodeField> createState() => _StudioCodeFieldState();
}

class _StudioCodeFieldState extends State<_StudioCodeField> {
  late final _controller = TextEditingController(text: widget.source);

  @override
  void didUpdateWidget(covariant _StudioCodeField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.source != _controller.text) _controller.text = widget.source;
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Semantics(
    identifier: 'studio-html-source',
    child: TextField(
      key: const ValueKey('studio-html-source'),
      controller: _controller,
      readOnly: widget.readOnly,
      onChanged: widget.onChanged,
      expands: true,
      maxLines: null,
      keyboardType: TextInputType.multiline,
      autocorrect: false,
      enableSuggestions: false,
      textDirection: TextDirection.ltr,
      textAlignVertical: TextAlignVertical.top,
      style: const TextStyle(fontFamily: 'monospace', fontSize: 13),
      decoration: InputDecoration(
        labelText: widget.label,
        border: const OutlineInputBorder(),
      ),
    ),
  );
}
