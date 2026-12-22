part of 'document_studio_page.dart';

extension _StudioPaperControls on _DocumentStudioPageState {
  Future<void> _editPaper() async {
    if (!_applyPendingBlockHtml() || _draft.useHtml) return;
    final draft = _draft;
    final paper = await showDialog<StudioPaper>(
      context: context,
      builder: (context) =>
          _StudioPaperDialog(initial: draft.document.current.paper),
    );
    if (!mounted || paper == null || !identical(draft, _draft)) return;
    _refresh(() {
      _document.updatePaper(paper);
      _viewport = StudioViewport.desktop;
      _printView = true;
      _hovered = null;
    });
  }
}

class _StudioPaperDialog extends StatefulWidget {
  const _StudioPaperDialog({required this.initial});

  final StudioPaper initial;

  @override
  State<_StudioPaperDialog> createState() => _StudioPaperDialogState();
}

class _StudioPaperDialogState extends State<_StudioPaperDialog> {
  final _form = GlobalKey<FormState>();
  late String _preset = widget.initial.preset;
  late bool _landscape = widget.initial.landscape;
  bool _linked = false;

  late final _width = TextEditingController(
    text: studioMm(
      widget.initial.customWidth ?? (widget.initial.isRoll ? 80 : 210),
    ),
  );
  late final _height = TextEditingController(
    text: studioMm(widget.initial.customHeight ?? 297),
  );
  late final _margins = [
    for (final value in widget.initial.marginValues)
      TextEditingController(text: studioMm(value)),
  ];

  AppLocalizations get _t => AppLocalizations.of(context);

  bool get _roll => _preset == 'customRoll' || _preset.endsWith('mm');

  double? _value(TextEditingController controller) => double.tryParse(
    toEnglishDigits(controller.text.trim()).replaceAll('٫', '.'),
  );

  StudioPaper get _paper => StudioPaper(
    preset: _preset,
    landscape: _landscape && !_roll,
    customWidth: _preset.startsWith('custom') ? _value(_width) : null,
    customHeight: _preset == 'customSheet' ? _value(_height) : null,
    margins: (
      top: _value(_margins[0]) ?? 0,
      right: _value(_margins[1]) ?? 0,
      bottom: _value(_margins[2]) ?? 0,
      left: _value(_margins[3]) ?? 0,
    ),
  );

  void _resetMargins() {
    final defaults = StudioPaper(
      margins: _roll ? studioRollMargins : studioSheetMargins,
    );
    for (final (index, value) in defaults.marginValues.indexed) {
      _margins[index].text = studioMm(value);
    }
  }

  String? _checkDimension(TextEditingController field, double maximum) {
    final value = _value(field);
    return value == null || !value.isFinite || value < 20 || value > maximum
        ? _t.studioPaperDimensionRange(studioMm(maximum))
        : null;
  }

  String? _checkMargin(int index) {
    final value = _value(_margins[index]);
    if (value == null || !value.isFinite || value < 0 || value > 100) {
      return _t.studioPaperInvalidMargin;
    }
    final paper = _paper;
    if (index.isEven ? paper.contentHeight <= 0 : paper.contentWidth <= 0) {
      return _t.studioPaperNoArea;
    }
    return null;
  }

  Widget _numberField(
    String id,
    String label,
    TextEditingController controller,
    String? Function() validate, {
    ValueChanged<String>? onChanged,
  }) => Semantics(
    identifier: id,
    child: TextFormField(
      key: ValueKey(id),
      controller: controller,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      textDirection: TextDirection.ltr,
      decoration: InputDecoration(labelText: label, errorMaxLines: 2),
      validator: (_) => validate(),
      onChanged: (value) => setState(() => onChanged?.call(value)),
    ),
  );

  @override
  void dispose() {
    _width.dispose();
    _height.dispose();
    for (final controller in _margins) {
      controller.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final sides = [
      _t.studioDesignTop,
      _t.studioDesignRight,
      _t.studioDesignBottom,
      _t.studioDesignLeft,
    ];
    final paper = _paper;
    return AlertDialog(
      title: Text(_t.studioPaperTitle),
      content: SizedBox(
        width: 430,
        child: Form(
          key: _form,
          autovalidateMode: AutovalidateMode.onUserInteraction,
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              spacing: 12,
              children: [
                SegmentedButton<bool>(
                  segments: [
                    ButtonSegment(
                      value: false,
                      label: Text(_t.rptMedPagedPaper),
                    ),
                    ButtonSegment(value: true, label: Text(_t.productTaxRoll)),
                  ],
                  selected: {_roll},
                  onSelectionChanged: (selected) => setState(() {
                    _preset = selected.single ? '80mm' : 'A4';
                    _landscape = false;
                    _resetMargins();
                  }),
                ),
                Semantics(
                  identifier: 'studio-paper-preset',
                  child: DropdownButtonFormField<String>(
                    key: ValueKey('studio-paper-preset-$_roll'),
                    initialValue: _preset,
                    isExpanded: true,
                    decoration: InputDecoration(labelText: _t.oaPaperSize),
                    items: [
                      for (final preset in [
                        ...(_roll
                            ? kInvoiceReceiptPaperSizeOptions
                            : kReportTemplatePaperSizeOptions),
                        _roll ? 'customRoll' : 'customSheet',
                      ])
                        DropdownMenuItem(
                          value: preset,
                          child: Text(
                            preset.startsWith('custom')
                                ? _t.rptMedCustomSize
                                : reportTemplatePaperSizeLabel(preset, _t),
                          ),
                        ),
                    ],
                    onChanged: (value) {
                      if (value == null) return;
                      setState(() {
                        if (value.startsWith('custom') &&
                            !_preset.startsWith('custom')) {
                          _width.text = studioMm(
                            _landscape ? paper.height : paper.width,
                          );
                          _height.text = studioMm(
                            _landscape ? paper.width : paper.height,
                          );
                        }
                        _preset = value;
                      });
                    },
                  ),
                ),
                if (!_roll)
                  SegmentedButton<bool>(
                    segments: [
                      ButtonSegment(
                        value: false,
                        label: Text(_t.labelPdfOrientationPortrait),
                      ),
                      ButtonSegment(
                        value: true,
                        label: Text(_t.labelPdfOrientationLandscape),
                      ),
                    ],
                    selected: {_landscape},
                    onSelectionChanged: (value) =>
                        setState(() => _landscape = value.single),
                  ),
                if (paper.isCustom)
                  _numberField(
                    'studio-paper-width',
                    _t.rptMedWidthMm,
                    _width,
                    () => _checkDimension(_width, _roll ? 500 : 2000),
                  ),
                if (_preset == 'customSheet')
                  _numberField(
                    'studio-paper-height',
                    _t.rptMedHeightMm,
                    _height,
                    () => _checkDimension(_height, 2000),
                  ),
                Row(
                  children: [
                    Expanded(child: Text(_t.rptMedPrintMarginMm)),
                    IconButton(
                      key: const ValueKey('studio-paper-link-margins'),
                      tooltip: _linked
                          ? _t.studioStyleUnlinkEdges
                          : _t.studioStyleLinkEdges,
                      isSelected: _linked,
                      icon: const Icon(Icons.link_off),
                      selectedIcon: const Icon(Icons.link),
                      onPressed: () => setState(() => _linked = !_linked),
                    ),
                    TextButton(
                      onPressed: () => setState(_resetMargins),
                      child: Text(_t.reset),
                    ),
                  ],
                ),
                for (final (index, side) in studioPaperSides.indexed)
                  _numberField(
                    'studio-paper-margin-$side',
                    sides[index],
                    _margins[index],
                    () => _checkMargin(index),
                    onChanged: (text) {
                      if (!_linked) return;
                      for (final (other, controller) in _margins.indexed) {
                        if (other != index) controller.text = text;
                      }
                    },
                  ),
                if (paper.valid &&
                    _margins.every((field) => _value(field) != null)) ...[
                  Text(
                    _t.studioPaperPhysical(
                      studioMm(paper.width),
                      studioMm(paper.height),
                    ),
                  ),
                  Text(
                    _t.studioPaperArea(
                      studioMm(paper.contentWidth),
                      studioMm(paper.contentHeight),
                    ),
                  ),
                ],
                if (_roll) Text(_t.studioPaperRollPaging),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text(_t.cancel),
        ),
        FilledButton(
          onPressed: () {
            if (_form.currentState!.validate() && _paper.valid) {
              Navigator.pop(context, _paper);
            }
          },
          child: Text(_t.apply),
        ),
      ],
    );
  }
}
