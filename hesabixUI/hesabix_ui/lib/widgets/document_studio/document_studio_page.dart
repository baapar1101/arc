import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:csslib/parser.dart' as css_parser;
import 'package:csslib/visitor.dart' show Declaration, RuleSet;
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart' show Uint8List, kIsWeb, mapEquals;
import 'package:flutter/gestures.dart' show DragStartBehavior;
import 'package:material_ui/material_ui.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:html/dom.dart' as html_dom;
import 'package:html/parser.dart' as html_parser;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

import '../../core/api_client.dart';
import '../../constants/report_template_constants.dart';
import '../../l10n/app_localizations.dart';
import '../../services/invoice_service.dart';
import '../../services/pdf_output_service.dart';
import '../../theme/tokens/typography.dart';
import '../../utils/error_extractor.dart';
import '../../utils/number_normalizer.dart' show toEnglishDigits;
import '../../utils/web/web_utils.dart' as web_utils;
import 'studio_catalog.dart';
import 'studio_appearance.dart';
import 'studio_block_html.dart';
import 'studio_document.dart';
import 'studio_html_frame.dart';
import 'studio_output.dart';
import 'studio_paper.dart';
import 'studio_paint_widget.dart';
import 'studio_render_style.dart';
import 'studio_snapshot_codec.dart';
import 'studio_style_labels.dart';
import 'studio_style_css.dart';

part 'studio_real_invoice.dart';
part 'studio_inspector.dart';
part 'studio_flex_canvas.dart';
part 'studio_canvas_appearance.dart';
part 'studio_html_editor.dart';
part 'studio_html_design.dart';
part 'studio_persistence.dart';
part 'studio_paper_controls.dart';
part 'studio_workspace.dart';

typedef _Json = Map<String, dynamic>;

enum _PickMode { add, text, image, column }

typedef _VariableGroup = (String?, String);

enum _StudioMenu { copy, inside, before, after, style, duplicate, delete }

enum _DropEdge { inside, before, after }

typedef _ColumnResize = ({
  int first,
  int second,
  int initial,
  int width,
  double start,
  double available,
});

const _studioInk = Color(0xff162c38);
const _studioMuted = Color(0xff526975);
const _studioAccent = Color(0xff126f72);
const _studioBorder = Color(0xffdce5e8);
const _studioSelected = Color(0xffe6f4f3);

class _Pick {
  const _Pick(this.mode, {this.slot, this.node, this.selection});

  final _PickMode mode;
  final StudioSlot? slot;
  final int? node;
  final TextSelection? selection;
}

class DocumentStudioPage extends StatefulWidget {
  const DocumentStudioPage({
    super.key,
    required this.businessId,
    this.userId,
    this.api,
  });

  final int businessId;
  final int? userId;
  final ApiClient? api;

  @override
  State<DocumentStudioPage> createState() => _DocumentStudioPageState();
}

class _DocumentStudioPageState extends State<DocumentStudioPage>
    with SingleTickerProviderStateMixin {
  late final _api = widget.api ?? ApiClient();
  final _drafts = <String, _StudioDraft>{};
  final _openVariableGroups = <String, Set<_VariableGroup>>{};
  _StudioDraft _draft = _StudioDraft();
  StudioDocument get _document => _draft.document;
  final _search = TextEditingController();
  final _text = _StudioTextController();
  final _searchFocus = FocusNode();
  final _textFocus = FocusNode();
  final _previewUrls = <String>[];
  late final TabController _tabs;
  String _browserFonts = '';
  List<StudioScope> _scopes = [];
  StudioScope? _scope;
  StudioCatalog? _catalog;
  String? _error;
  int? _editing;
  bool _textChanged = false;
  StudioBlueprint? _clipboard;
  Future<void>? _browserMenuDisabled;
  StudioSlot? _pasteHint;
  _DropEdge? _pasteEdge;
  TextSelection? _styleSelection;
  String _tableRegion = 'common';
  String? _formatField;
  int? _hovered;
  int? _dragging;
  StudioViewport _viewport = StudioViewport.desktop;
  _ColumnResize? _resize;
  _Pick? _pick;
  bool _variables = false;
  bool _showTree = true;
  bool _showProperties = true;
  bool _printView = false;
  bool _preferStructure = false;
  double _structureWidth = _defaultStructureWidth;
  double _propertiesWidth = _defaultPropertiesWidth;
  SharedPreferences? _workspacePreferences;
  bool _workspaceChanged = false;
  bool _pdfBusy = false;
  bool _persistenceBusy = false;
  bool _persistenceLoading = false;
  bool _confirmingLeave = false;
  bool _allowLeaving = false;
  int _loadVersion = 0;

  AppLocalizations get _t => AppLocalizations.of(context);
  StudioSnapshot get _design => _document.current;
  String get _url => '/report-templates/business/${widget.businessId}';

  @override
  void initState() {
    super.initState();
    _tabs = TabController(length: 2, vsync: this);
    _text.addListener(_captureSelection);
    unawaited(_loadWorkspace());
    if (kIsWeb) {
      unawaited(_loadPreviewFonts());
      if (BrowserContextMenu.enabled) {
        _browserMenuDisabled = BrowserContextMenu.disableContextMenu();
      }
    }
  }

  Future<void> _loadPreviewFonts() async {
    final fonts = await Future.wait([
      for (final (family, path, weight) in [
        ('StudioVazirmatn', 'assets/fonts/Vazirmatn-Regular.ttf', 400),
        ('StudioVazirmatn', 'assets/fonts/Vazirmatn-Bold.ttf', 700),
        ('StudioYekan', 'assets/fonts/YekanBakhFaNum-Regular.ttf', 400),
        ('StudioYekan', 'assets/fonts/YekanBakhFaNum-Bold.ttf', 700),
      ])
        rootBundle.load(path).then((bytes) {
          final data = base64Encode(
            bytes.buffer.asUint8List(bytes.offsetInBytes, bytes.lengthInBytes),
          );
          return '@font-face{font-family:$family;font-weight:$weight;src:url(data:font/ttf;base64,$data) format("truetype");}\n';
        }, onError: (Object _) => ''),
    ]);
    if (mounted) setState(() => _browserFonts = fonts.join());
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_loadVersion == 0) unawaited(_load());
  }

  @override
  void dispose() {
    final menu = _browserMenuDisabled;
    if (menu != null) {
      unawaited(menu.then((_) => BrowserContextMenu.enableContextMenu()));
    }
    _search.dispose();
    _text.dispose();
    _searchFocus.dispose();
    _textFocus.dispose();
    _tabs.dispose();
    for (final url in _previewUrls) {
      web_utils.revokeBlobUrl(url);
    }
    super.dispose();
  }

  Future<void> _load([StudioScope? scope]) async {
    final version = ++_loadVersion;
    setState(() {
      _error = null;
      _catalog = null;
      _clearCanvasInteraction();
      _scope = scope;
    });
    try {
      if (_scopes.isEmpty) {
        final response = await _api.get<_Json>('$_url/scope-catalog');
        if (!mounted || version != _loadVersion) return;
        final language = Localizations.localeOf(context).languageCode;
        _scopes = (response.data!['items'] as List)
            .cast<_Json>()
            .map(
              (item) => StudioScope.fromJson(item, persian: language == 'fa'),
            )
            .toList();
      }
      final active =
          scope ??
          _scopes.firstWhere(
            (item) => item.module == 'invoices' && item.subtype == 'detail',
            orElse: () => _scopes.first,
          );
      final response = await _api.get<_Json>(
        '$_url/schema',
        query: {
          'module_key': active.module,
          if (active.subtype != null) 'subtype': active.subtype,
        },
      );
      if (!mounted || version != _loadVersion) return;
      final catalog = StudioCatalog.fromSchema(response.data!);
      setState(() {
        _scope = active;
        _catalog = catalog;
        _draft = _drafts.putIfAbsent(active.id, _StudioDraft.new);
      });
    } catch (error) {
      if (!mounted || version != _loadVersion) return;
      setState(() => _error = ErrorExtractor.userMessage(error, _t));
    }
  }

  void _clearCanvasInteraction() {
    _editing = null;
    _pick = null;
    _clipboard = null;
    _pasteHint = null;
    _pasteEdge = null;
    _styleSelection = null;
    _tableRegion = 'common';
    _formatField = null;
    _hovered = null;
    _dragging = null;
    _resize = null;
  }

  String _kind(StudioKind kind) => switch (kind) {
    StudioKind.row => _t.docStudioRow,
    StudioKind.column => _t.docStudioColumn,
    StudioKind.rowReverse => _label('rowReverse'),
    StudioKind.columnReverse => _label('columnReverse'),
    StudioKind.grid => _t.docStudioGrid,
    StudioKind.text => _t.docStudioText,
    StudioKind.image => _t.docStudioImage,
    StudioKind.table => _t.docStudioTable,
  };

  IconData _icon(StudioKind kind) => switch (kind) {
    StudioKind.row => Icons.view_week_outlined,
    StudioKind.column || StudioKind.columnReverse => Icons.view_agenda_outlined,
    StudioKind.rowReverse => Icons.view_week_outlined,
    StudioKind.grid => Icons.grid_view_outlined,
    StudioKind.text => Icons.title,
    StudioKind.image => Icons.image_outlined,
    StudioKind.table => Icons.table_chart_outlined,
  };

  bool get _persianFields =>
      Localizations.localeOf(context).languageCode == 'fa';

  String _field(String id) =>
      _catalog?.fields[id]?.title(_persianFields) ?? _legacyFieldLabel(id);

  String _legacyFieldLabel(String id) => switch (id) {
    'invoice.code' => _t.docStudioInvoiceNumber,
    'buyer.name' => _t.docStudioBuyerName,
    'seller.name' => _t.docStudioSellerName,
    'business_logo_data_uri' => _t.docStudioLogo,
    'lines[].product_name' => _t.docStudioItemName,
    'lines[].quantity' => _t.docStudioQuantity,
    'lines[].line_total' => _t.docStudioLineTotal,
    _ => id,
  };

  String _group(String name) =>
      _catalog?.insertableFields
          .where((field) => field.group == name || field.collection == name)
          .firstOrNull
          ?.groupLabel(_persianFields) ??
      _legacyGroupLabel(name);

  String _legacyGroupLabel(String name) => switch (name) {
    'invoice' => _t.docStudioInvoice,
    'buyer' => _t.docStudioBuyer,
    'seller' => _t.docStudioSeller,
    'lines' => _t.docStudioItems,
    _ => name,
  };

  String _viewportLabel(StudioViewport viewport) => switch (viewport) {
    StudioViewport.desktop => _t.docStudioDesktop,
    StudioViewport.tablet => _t.docStudioTablet,
    StudioViewport.mobile => _t.docStudioMobile,
  };

  IconData _viewportIcon(StudioViewport viewport) => switch (viewport) {
    StudioViewport.desktop => Icons.desktop_windows_outlined,
    StudioViewport.tablet => Icons.tablet_mac_outlined,
    StudioViewport.mobile => Icons.smartphone_outlined,
  };

  TextStyle _documentText({
    StudioFont font = StudioFont.document,
    double? size,
  }) => TextStyle(
    fontFamily: switch (font) {
      StudioFont.document => AppFonts.enPrimary,
      StudioFont.vazirmatn => AppFonts.arabicScriptPrimary,
      StudioFont.yekan => AppFonts.faPrimary,
    },
    fontFamilyFallback: const [
      AppFonts.arabicScriptPrimary,
      AppFonts.faPrimary,
      ...AppFonts.enFallback,
    ],
    fontSize: size,
    color: _studioInk,
    height: 1.4,
  );

  void _select(int id) => setState(() {
    if (_editing != id) _editing = null;
    if (_design.selection != id) {
      _styleSelection = null;
      _tableRegion = 'common';
      _formatField = null;
    }
    _document.select(id);
  });

  void _refresh(VoidCallback action) => setState(action);

  void _captureSelection() {
    final selection = _text.selection;
    if (_editing == null ||
        !selection.isValid ||
        selection.isCollapsed ||
        _styleSelection == selection ||
        !_textFocus.hasFocus) {
      return;
    }
    setState(() => _styleSelection = selection);
  }

  void _deselect() => setState(() {
    _editing = null;
    _document.select(null);
  });

  void _startText(StudioNode node) => setState(() {
    _document.select(node.id);
    if (_editing == node.id) return;
    _editing = node.id;
    _textChanged = false;
    _styleSelection = null;
    _text.value = TextEditingValue(
      text: node.text,
      selection: TextSelection.collapsed(offset: node.text.length),
    );
    _afterBuildFocus(_textFocus);
  });

  void _afterBuildFocus(FocusNode focus) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && focus.context != null) focus.requestFocus();
    });
  }

  void _choose(_Pick request) {
    setState(() {
      _search.clear();
      _variables = request.mode != _PickMode.add;
      _pick = request;
    });
    _afterBuildFocus(_searchFocus);
  }

  void _closePicker() {
    final request = _pick;
    setState(() => _pick = null);
    if (request?.mode == _PickMode.text && request?.node == _editing) {
      final selection = request!.selection!;
      if (selection.isValid) _text.selection = selection;
      _afterBuildFocus(_textFocus);
    }
  }

  void _updateText(int id, String value) {
    final node = _design.nodes[id]!;
    if (node.text == value) return;
    _document.update(
      node.copyWith(
        text: value,
        marks: moveStudioMarks(node.text, value, node.marks),
      ),
      coalesce: _textChanged,
    );
    _textChanged = true;
  }

  void _add(StudioSlot slot, StudioNode item) => setState(() {
    _editing = null;
    _document.insert(slot, item);
    _pick = null;
  });

  void _applyField(StudioField field) {
    final pick = _pick!;
    if (pick.mode == _PickMode.add) {
      final item = field.collection != null
          ? StudioNode(
              0,
              StudioKind.table,
              collection: field.collection!,
              columns: [field.id],
            )
          : field.isImage
          ? StudioNode(0, StudioKind.image, image: field.id)
          : StudioNode(0, StudioKind.text, text: '{{${field.id}}}');
      _add(pick.slot!, item);
      return;
    }
    final node = _design.nodes[pick.node];
    if (node == null) {
      setState(() => _pick = null);
      return;
    }
    setState(() {
      _pick = null;
      switch (pick.mode) {
        case _PickMode.text:
          final selection = pick.selection!;
          final value = insertStudioToken(
            node.text,
            selection.start,
            selection.end,
            field.id,
          );
          final offset =
              (selection.start < 0 ? node.text.length : selection.start) +
              field.id.length +
              4;
          _text.value = TextEditingValue(
            text: value,
            selection: TextSelection.collapsed(offset: offset),
          );
          _updateText(node.id, value);
          _afterBuildFocus(_textFocus);
        case _PickMode.image:
          _document.update(node.copyWith(image: field.id));
        case _PickMode.column:
          if (!node.columns.contains(field.id)) {
            _document.update(
              node.copyWith(
                collection: field.collection,
                columns: [...node.columns, field.id],
              ),
            );
          }
        case _PickMode.add:
          break;
      }
    });
  }

  void _move(int id, StudioSlot slot) => setState(() {
    _editing = null;
    _document.move(id, slot);
    _dragging = null;
  });

  void _changeHistory({required bool redo}) => setState(() {
    _editing = null;
    if (redo) {
      _document.redo();
    } else {
      _document.undo();
    }
  });

  StudioSlot? _pasteSlot(int id, _StudioMenu operation) {
    if (operation == _StudioMenu.inside) {
      final node = _design.nodes[id];
      return node?.kind.isContainer == true
          ? (parent: id, index: node!.children.length)
          : null;
    }
    final target = _document.location(id);
    if (target == null) return null;
    return (
      parent: target.parent,
      index: target.index + (operation == _StudioMenu.after ? 1 : 0),
    );
  }

  void _operate(int id, _StudioMenu operation) => setState(() {
    switch (operation) {
      case _StudioMenu.copy:
        _clipboard = _document.copy(id);
      case _StudioMenu.style:
        final copied = _clipboard;
        if (copied != null) _document.pasteStyle(id, copied);
      case _StudioMenu.duplicate:
        _document.duplicate(id);
      case _StudioMenu.delete:
        _document.remove(id);
      case _StudioMenu.inside || _StudioMenu.before || _StudioMenu.after:
        final slot = _pasteSlot(id, operation);
        final copied = _clipboard;
        if (slot != null && copied != null) {
          _document.insertBlueprint(slot, copied);
        }
    }
    _editing = null;
    _styleSelection = null;
    _formatField = null;
    _tableRegion = 'common';
  });

  final _linkedStyleEdges = <(int, String)>{};

  String _label(String key) => studioDesignLabel(_t, key);

  Future<void> _elementMenu(int id, Offset position) async {
    if (_pick != null) return;
    final loadVersion = _loadVersion;
    _select(id);
    final overlay =
        Overlay.of(context, rootOverlay: true).context.findRenderObject()!
            as RenderBox;
    final local = overlay.globalToLocal(position);
    final copied = _clipboard != null;
    final selection = await showMenu<_StudioMenu>(
      context: context,
      useRootNavigator: true,
      position: RelativeRect.fromSize(local & Size.zero, overlay.size),
      items: [
        for (final (item, label, icon) in [
          (_StudioMenu.copy, _label('copy'), Icons.copy_outlined),
          (_StudioMenu.inside, _label('pasteInside'), Icons.input),
          (_StudioMenu.before, _label('pasteBefore'), Icons.vertical_align_top),
          (
            _StudioMenu.after,
            _label('pasteAfter'),
            Icons.vertical_align_bottom,
          ),
          (
            _StudioMenu.style,
            _label('pasteStyle'),
            Icons.format_paint_outlined,
          ),
          (
            _StudioMenu.duplicate,
            _t.docStudioDuplicate,
            Icons.control_point_duplicate_outlined,
          ),
          (_StudioMenu.delete, _t.docStudioDelete, Icons.delete_outline),
        ])
          PopupMenuItem(
            value: item,
            enabled: switch (item) {
              _StudioMenu.style => copied,
              _StudioMenu.inside =>
                copied && _design.nodes[id]!.kind.isContainer,
              _StudioMenu.before || _StudioMenu.after => copied,
              _ => true,
            },
            child: MouseRegion(
              onEnter: (_) {
                if (!mounted || !copied) return;
                final edge = switch (item) {
                  _StudioMenu.inside => _DropEdge.inside,
                  _StudioMenu.before => _DropEdge.before,
                  _StudioMenu.after => _DropEdge.after,
                  _ => null,
                };
                setState(() {
                  _pasteEdge = edge;
                  _pasteHint = edge == null ? null : _pasteSlot(id, item);
                });
              },
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(icon, size: 16),
                  const SizedBox(width: 8),
                  Text(label),
                ],
              ),
            ),
          ),
      ],
    );
    if (!mounted || loadVersion != _loadVersion) return;
    setState(() {
      _pasteHint = null;
      _pasteEdge = null;
    });
    if (selection != null && _design.nodes.containsKey(id)) {
      _operate(id, selection);
    }
  }

  KeyEventResult _studioKey(FocusNode _, KeyEvent event) {
    if (event is! KeyDownEvent ||
        _tabs.index == 1 ||
        _pick != null ||
        _persistenceBusy) {
      return KeyEventResult.ignored;
    }
    final focused = FocusManager.instance.primaryFocus?.context;
    if (_textFocus.hasFocus ||
        _searchFocus.hasFocus ||
        focused?.widget is EditableText ||
        focused?.findAncestorWidgetOfExactType<EditableText>() != null) {
      return KeyEventResult.ignored;
    }
    final keys = HardwareKeyboard.instance;
    final command = keys.isControlPressed || keys.isMetaPressed;
    final id = _design.selection;
    final key = event.logicalKey;
    if (command &&
        (key == LogicalKeyboardKey.keyZ || key == LogicalKeyboardKey.keyY)) {
      final redo = key == LogicalKeyboardKey.keyY || keys.isShiftPressed;
      if (_draft.useHtml) {
        final design = _htmlDesign;
        if (redo ? design.canRedo : design.canUndo) _htmlUndoRedo(redo: redo);
      } else {
        _changeHistory(redo: redo);
      }
      return KeyEventResult.handled;
    }
    if (_draft.useHtml) return KeyEventResult.ignored;
    if (id == null) return KeyEventResult.ignored;
    final operation = switch ((key, command)) {
      (LogicalKeyboardKey.keyC, true) => _StudioMenu.copy,
      (LogicalKeyboardKey.keyV, true) =>
        _design.nodes[id]!.kind.isContainer
            ? _StudioMenu.inside
            : _StudioMenu.after,
      (LogicalKeyboardKey.delete, false) => _StudioMenu.delete,
      _ => null,
    };
    if (operation == null ||
        key == LogicalKeyboardKey.keyV && _clipboard == null) {
      return KeyEventResult.ignored;
    }
    _operate(id, operation);
    return KeyEventResult.handled;
  }

  String _output({required bool browser}) => studioOutput(
    design: _design,
    catalog: _catalog!,
    rtl: Directionality.of(context) == TextDirection.rtl,
    fieldLabel: _field,
    title: _t.docStudioPreview,
    noImage: _t.docStudioNoImage,
    noRows: _t.docStudioNoRows,
    browser: browser,
    browserFonts: _browserFonts,
  );

  void _preview() {
    if (!_applyPendingBlockHtml()) return;
    final paper = _design.paper;
    final html = studioPreviewTab(
      content: _draft.useHtml ? _sandboxedCustomHtml : _output(browser: true),
      title: _t.docStudioPreview,
      desktop: _t.docStudioDesktop,
      tablet: _t.docStudioTablet,
      mobile: _t.docStudioMobile,
      rtl: Directionality.of(context) == TextDirection.rtl,
      viewport: _viewport,
      printContent: _draft.useHtml
          ? null
          : studioPrintPreview(_output(browser: false), paper, _browserFonts),
      printLabel: _t.studioPaperPrintView,
      paper: paper,
      showPrint: _printView && !_draft.useHtml,
    );
    final url = web_utils.createObjectUrlFromBytes(
      utf8.encode(html),
      mimeType: 'text/html;charset=utf-8',
    );
    _previewUrls.add(url);
    web_utils.openUrlInNewTabWeb(url, noOpener: true);
  }

  Future<void> _download() async {
    if (!_applyPendingBlockHtml() || _draft.useHtml) return;
    final paper = _design.paper;
    final body = {
      'engine': 'jinja2',
      'content_html': _output(browser: false),
      'content_css': studioPdfCss(paper, _browserFonts),
      'paper_size': paper.pdfSize,
      'orientation': paper.orientation,
      'margins': paper.marginsJson,
      'context': {'is_fa': true},
    };
    setState(() => _pdfBusy = true);
    try {
      final bytes = await _api.downloadPdf('$_url/preview-pdf', data: body);
      if (!mounted) return;
      await PdfOutputService.deliverPdf(
        context: context,
        bytes: bytes,
        filename: 'document-studio-preview.pdf',
        businessId: widget.businessId,
        actionOverride: PdfOutputAction.save,
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ErrorExtractor.userMessage(error, _t))),
      );
    } finally {
      if (mounted) setState(() => _pdfBusy = false);
    }
  }

  void _suggest() {
    final catalog = _catalog!;
    final textFields = catalog.insertableFields.where(
      (field) => field.collection == null && !field.isImage,
    );
    final first = [
      'seller.name',
      'business_name',
      'title_text',
      ...textFields.map((f) => f.id),
    ].where(textFields.map((item) => item.id).toSet().contains).firstOrNull;
    final other = [
      'invoice.code',
      'buyer.name',
      'code',
      'document_date',
    ].where(catalog.fields.containsKey).where((id) => id != first);
    final image = catalog.insertableFields
        .where(
          (field) =>
              field.collection == null && catalog.image(field.id) != null,
        )
        .firstOrNull;
    StudioBlueprint text(String id) =>
        StudioBlueprint(StudioNode(0, StudioKind.text, text: '{{$id}}'));
    setState(() {
      _editing = null;
      _document.insertBlueprint(
        (parent: StudioDocument.rootId, index: _design.root.children.length),
        StudioBlueprint(StudioNode(0, StudioKind.row), [
          StudioBlueprint(StudioNode(0, StudioKind.column), [
            if (image != null)
              StudioBlueprint(StudioNode(0, StudioKind.image, image: image.id)),
            if (first != null) text(first),
          ]),
          StudioBlueprint(
            StudioNode(0, StudioKind.column),
            other.take(2).map(text).toList(),
          ),
        ]),
      );
    });
  }

  Widget _toolbar() {
    final custom = _draft.useHtml;
    final ready =
        (custom
            ? _customHtml.trim().isNotEmpty
            : _design.root.children.isNotEmpty) &&
        _pick == null;
    final id = _design.selection;
    return Material(
      color: Colors.white,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
        child: Wrap(
          alignment: WrapAlignment.center,
          spacing: 4,
          runSpacing: 4,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            if (_tabs.index == 0) ...[
              IconButton(
                tooltip: _t.docStudioToggleStructure,
                isSelected: _showTree,
                icon: const Icon(Icons.account_tree_outlined),
                onPressed: () => _togglePanel(structure: true),
              ),
              IconButton(
                tooltip: _t.docStudioToggleProperties,
                isSelected: _showProperties,
                icon: const Icon(Icons.tune),
                onPressed: () => _togglePanel(structure: false),
              ),
              if (!custom) ...[
                IconButton(
                  tooltip: _t.docStudioUndo,
                  icon: const Icon(Icons.undo),
                  onPressed: _document.canUndo && _pick == null
                      ? () => _changeHistory(redo: false)
                      : null,
                ),
                IconButton(
                  tooltip: _t.docStudioRedo,
                  icon: const Icon(Icons.redo),
                  onPressed: _document.canRedo && _pick == null
                      ? () => _changeHistory(redo: true)
                      : null,
                ),
                IconButton(
                  tooltip: _t.docStudioDuplicate,
                  icon: const Icon(Icons.copy_outlined),
                  onPressed: id == null || _pick != null
                      ? null
                      : () => setState(() {
                          _editing = null;
                          _document.duplicate(id);
                        }),
                ),
                IconButton(
                  tooltip: _t.docStudioDelete,
                  icon: const Icon(Icons.delete_outline),
                  onPressed: id == null || _pick != null
                      ? null
                      : () => setState(() {
                          _editing = null;
                          _document.remove(id);
                        }),
                ),
              ] else
                ..._htmlDesignActions(),
            ],
            SizedBox(
              width: 180,
              child: DropdownButton<StudioScope>(
                isExpanded: true,
                value: _scope,
                hint: Text(_t.docStudioScope),
                items: [
                  for (final scope in _scopes)
                    DropdownMenuItem(
                      value: scope,
                      child: Text(scope.label, overflow: TextOverflow.ellipsis),
                    ),
                ],
                onChanged: _pick == null
                    ? (value) {
                        if (value != null && value != _scope) {
                          unawaited(_load(value));
                        }
                      }
                    : null,
              ),
            ),
            if (!custom && _invoiceScope) _invoiceOutputMenu(ready: ready),
            if (!custom && !_invoiceScope)
              Tooltip(
                message: _t.docStudioPersistenceLimitations,
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: _studioSelected,
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      vertical: 5,
                      horizontal: 8,
                    ),
                    child: Text(
                      _t.docStudioSample,
                      style: const TextStyle(
                        fontSize: 11,
                        color: _studioAccent,
                      ),
                    ),
                  ),
                ),
              ),
            _viewportPicker(),
            if (!custom)
              Semantics(
                identifier: 'studio-paper-settings',
                child: OutlinedButton.icon(
                  key: const ValueKey('studio-paper-settings'),
                  onPressed: _pick == null && !_persistenceBusy
                      ? _editPaper
                      : null,
                  icon: const Icon(Icons.description_outlined),
                  label: Text(_t.studioPaperTitle),
                ),
              ),
            if (!custom && _tabs.index == 0)
              IconButton(
                tooltip: _t.docStudioSuggested,
                icon: const Icon(Icons.view_week_outlined),
                onPressed: _pick == null && _catalog!.fields.isNotEmpty
                    ? _suggest
                    : null,
              ),
            FilledButton.icon(
              onPressed: ready && kIsWeb ? _preview : null,
              icon: const Icon(Icons.open_in_new),
              label: Text(_t.docStudioPreview),
            ),
            if (!custom)
              OutlinedButton.icon(
                onPressed: ready && !_pdfBusy ? _download : null,
                icon: const Icon(Icons.picture_as_pdf_outlined),
                label: Text(_t.docStudioPdf),
              ),
          ],
        ),
      ),
    );
  }

  Widget _viewportPicker() => Semantics(
    label: _t.docStudioViewport,
    child: DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xffeff4f5),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (final viewport in StudioViewport.values)
            Semantics(
              identifier: 'studio-viewport-${viewport.name}',
              selected: viewport == _viewport && !_printView,
              child: IconButton(
                key: ValueKey('studio-viewport-${viewport.name}'),
                isSelected: viewport == _viewport && !_printView,
                tooltip: _viewportLabel(viewport),
                icon: Icon(_viewportIcon(viewport)),
                style: IconButton.styleFrom(
                  backgroundColor: viewport == _viewport && !_printView
                      ? _studioSelected
                      : null,
                ),
                onPressed: _pick == null
                    ? () => setState(() {
                        _viewport = viewport;
                        _printView = false;
                        _hovered = null;
                      })
                    : null,
              ),
            ),
          if (!_draft.useHtml)
            Semantics(
              identifier: 'studio-viewport-print',
              selected: _printView,
              child: IconButton(
                key: const ValueKey('studio-viewport-print'),
                tooltip: _t.studioPaperPrintView,
                isSelected: _printView,
                icon: const Icon(Icons.print_outlined),
                style: IconButton.styleFrom(
                  backgroundColor: _printView ? _studioSelected : null,
                ),
                onPressed: _pick == null
                    ? () => _refresh(() {
                        _viewport = StudioViewport.desktop;
                        _printView = true;
                        _hovered = null;
                      })
                    : null,
              ),
            ),
        ],
      ),
    ),
  );

  String _dropLabel(_DropEdge edge) => switch (edge) {
    _DropEdge.inside => _t.docStudioDropInside,
    _DropEdge.before => _t.docStudioDropBefore,
    _DropEdge.after => _t.docStudioDropAfter,
  };

  Widget _slot(
    StudioSlot slot, {
    bool horizontal = false,
    double spacing = 0,
    bool empty = false,
  }) {
    final children = _design.nodes[slot.parent]!.children;
    final edge = empty
        ? _DropEdge.inside
        : slot.index == children.length
        ? _DropEdge.after
        : _DropEdge.before;
    final id = 'studio-slot-${slot.parent}-${slot.index}';
    return DragTarget<int>(
      onWillAcceptWithDetails: (event) => _document.canMove(event.data, slot),
      onAcceptWithDetails: (event) => _move(event.data, slot),
      builder: (context, candidates, rejected) {
        final paste = _pasteHint == slot;
        final over = candidates.isNotEmpty || paste;
        final prominent =
            empty ||
            _dragging != null ||
            _hovered == slot.parent ||
            _design.selection == slot.parent;
        return SizedBox(
          height: horizontal
              ? 26
              : empty
              ? 36
              : 14 + spacing,
          width: horizontal ? math.max(12.0, spacing) : double.infinity,
          child: Stack(
            alignment: Alignment.center,
            clipBehavior: Clip.none,
            children: [
              if (over)
                Positioned.fill(
                  child: _dropMark(
                    paste ? _pasteEdge! : edge,
                    horizontal: horizontal,
                  ),
                ),
              if (!over)
                Semantics(
                  identifier: id,
                  child: IconButton(
                    key: ValueKey(id),
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                    tooltip: _t.docStudioAddHere,
                    icon: Icon(Icons.add_circle_outline, size: empty ? 22 : 14),
                    color: prominent ? _studioAccent : const Color(0xff93a6af),
                    onPressed: () => _choose(_Pick(_PickMode.add, slot: slot)),
                  ),
                ),
            ],
          ),
        );
      },
    );
  }

  Widget _dropMark(_DropEdge edge, {bool horizontal = false}) {
    final inside = edge == _DropEdge.inside;
    return IgnorePointer(
      child: Stack(
        clipBehavior: Clip.none,
        alignment: Alignment.center,
        children: [
          if (inside)
            Positioned.fill(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: _studioAccent.withValues(alpha: .10),
                  border: Border.all(color: _studioAccent, width: 2),
                  borderRadius: BorderRadius.circular(3),
                ),
              ),
            )
          else if (horizontal)
            const Positioned(
              top: 0,
              bottom: 0,
              width: 3,
              child: ColoredBox(color: _studioAccent),
            )
          else
            const Positioned(
              left: 0,
              right: 0,
              height: 3,
              child: ColoredBox(color: _studioAccent),
            ),
          Positioned(
            top: inside ? 0 : -20,
            child: DecoratedBox(
              decoration: BoxDecoration(
                color: _studioAccent,
                borderRadius: BorderRadius.circular(3),
              ),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 2),
                child: Text(
                  _dropLabel(edge),
                  style: const TextStyle(color: Colors.white, fontSize: 10),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  AlignmentGeometry _alignment(StudioAlignment value) => switch (value) {
    StudioAlignment.start => AlignmentDirectional.centerStart,
    StudioAlignment.center => Alignment.center,
    StudioAlignment.end => AlignmentDirectional.centerEnd,
  };

  TextAlign _textAlign(StudioAlignment value) => switch (value) {
    StudioAlignment.start => TextAlign.start,
    StudioAlignment.center => TextAlign.center,
    StudioAlignment.end => TextAlign.end,
  };

  Widget _leaf(StudioNode node) {
    final catalog = _catalog!;
    if (node.kind == StudioKind.text) {
      final style = studioFlutterText(
        node.paint,
        _documentText(
          font: node.font,
          size: node.style(_viewport).fontSize.toDouble(),
        ),
      );
      if (_editing == node.id) {
        _text
          ..node = node
          ..catalog = catalog;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Semantics(
              identifier: 'studio-text-${node.id}',
              child: TextField(
                key: ValueKey('studio-text-${node.id}'),
                focusNode: _textFocus,
                controller: _text,
                minLines: 1,
                maxLines: null,
                textAlign: studioTextAlign(
                  node.paint.get<String>(StudioPaintKey.align),
                  _textAlign(node.alignment),
                ),
                textDirection: studioDirection(
                  node.paint.get<String>(StudioPaintKey.direction),
                ),
                style: style,
                decoration: const InputDecoration(
                  isDense: true,
                  border: InputBorder.none,
                  contentPadding: EdgeInsets.zero,
                ),
                onChanged: (value) =>
                    setState(() => _updateText(node.id, value)),
              ),
            ),
            Wrap(
              children: [
                TextButton.icon(
                  onPressed: () => _choose(
                    _Pick(
                      _PickMode.text,
                      node: node.id,
                      selection: _text.selection,
                    ),
                  ),
                  icon: const Icon(Icons.data_object, size: 16),
                  label: Text(_t.docStudioInsertVariable),
                ),
                TextButton(
                  onPressed: () => setState(() => _editing = null),
                  child: Text(_t.docStudioDone),
                ),
              ],
            ),
          ],
        );
      }
      return GestureDetector(
        behavior: HitTestBehavior.opaque,
        onDoubleTap: () => _startText(node),
        child: SizedBox(width: double.infinity, child: _drawText(node, style)),
      );
    }
    if (node.kind == StudioKind.image) {
      final image = catalog.image(node.image);
      return Align(
        alignment: _alignment(node.alignment),
        child: image == null
            ? Text(_t.docStudioNoImage)
            : Image.memory(
                base64Decode(image.substring(image.indexOf(',') + 1)),
                height: node.paint.length(StudioPaintKey.height) ?? 76,
                fit: studioImageFit(
                  node.paint.get<String>(StudioPaintKey.imageFit),
                ),
                semanticLabel: _field(node.image),
                errorBuilder: (_, _, _) => Text(_t.docStudioNoImage),
              ),
      );
    }
    return _drawTable(node);
  }

  int _weight(StudioNode node) {
    final resize = _resize;
    if (resize != null) {
      if (node.id == resize.first) return resize.width;
      if (node.id == resize.second) return 100 - resize.width;
    }
    return node.style(_viewport).width;
  }

  MainAxisAlignment _distribution(StudioNode node) =>
      switch (node.paint.get<String>(StudioPaintKey.justify)) {
        'center' => MainAxisAlignment.center,
        'flex-end' => MainAxisAlignment.end,
        'space-between' => MainAxisAlignment.spaceBetween,
        'space-around' => MainAxisAlignment.spaceAround,
        'space-evenly' => MainAxisAlignment.spaceEvenly,
        _ => MainAxisAlignment.start,
      };

  Widget _children(StudioNode parent) {
    final ids = parent.children;
    StudioSlot slot(int index) => (parent: parent.id, index: index);
    if (ids.isEmpty) return _slot(slot(0), empty: true);
    final style = parent.style(_viewport);
    if (style.layout != StudioKind.grid && _usesFlexStyles(parent, style)) {
      return _flexChildren(parent, style);
    }
    if (style.layout.isRow) return _row(parent, style);

    Widget child(int index) {
      final item = _design.nodes[ids[index]]!;
      return FractionallySizedBox(
        alignment: _nodeAlignment(item, parent.alignment),
        widthFactor: _weight(item) / 100,
        child: _node(item),
      );
    }

    if (style.layout == StudioKind.grid) {
      return Column(
        mainAxisAlignment: _distribution(parent),
        children: [
          for (var start = 0; start < ids.length; start += 2) ...[
            if (start > 0) SizedBox(height: style.gap.toDouble()),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(children: [_slot(slot(start)), child(start)]),
                ),
                SizedBox(width: style.gap.toDouble()),
                Expanded(
                  child: start + 1 == ids.length
                      ? const SizedBox.shrink()
                      : Column(
                          children: [_slot(slot(start + 1)), child(start + 1)],
                        ),
                ),
              ],
            ),
          ],
          _slot(slot(ids.length)),
        ],
      );
    }

    return Column(
      mainAxisAlignment: _distribution(parent),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var index = 0; index < ids.length; index++) ...[
          _slot(slot(index), spacing: index == 0 ? 0 : style.gap.toDouble()),
          child(index),
        ],
        _slot(slot(ids.length)),
      ],
    );
  }

  Widget _row(StudioNode parent, StudioStyle style) {
    final items = parent.children.map((id) => _design.nodes[id]!).toList();
    final gap = 12.0 + style.gap;
    StudioSlot slot(int index) => (parent: parent.id, index: index);
    return LayoutBuilder(
      builder: (context, constraints) {
        const edge = 12.0;
        final available = math.max(
          1.0,
          constraints.maxWidth - 2 * edge - gap * (items.length - 1),
        );
        final resizeable =
            items.length == 2 && items.every((item) => item.kind.isContainer);
        final boundary = resizeable
            ? edge +
                  gap / 2 +
                  available *
                      _weight(items.first) /
                      (_weight(items.first) + _weight(items.last))
            : 0.0;
        return Stack(
          children: [
            Row(
              crossAxisAlignment: switch (parent.alignment) {
                StudioAlignment.start => CrossAxisAlignment.start,
                StudioAlignment.center => CrossAxisAlignment.center,
                StudioAlignment.end => CrossAxisAlignment.end,
              },
              children: [
                _slot(slot(0), horizontal: true),
                for (var index = 0; index < items.length; index++) ...[
                  if (index > 0)
                    _slot(slot(index), horizontal: true, spacing: gap),
                  Expanded(
                    flex: _weight(items[index]),
                    child: _node(items[index]),
                  ),
                ],
                _slot(slot(items.length), horizontal: true),
              ],
            ),
            if (resizeable && _dragging == null)
              PositionedDirectional(
                start: boundary - 7,
                top: 26,
                bottom: 1,
                width: 14,
                child: _resizeHandle(
                  parent.id,
                  items.first,
                  items.last,
                  available,
                ),
              ),
          ],
        );
      },
    );
  }

  Widget _resizeHandle(
    int row,
    StudioNode first,
    StudioNode second,
    double available,
  ) {
    final rtl = Directionality.of(context) == TextDirection.rtl;
    final id = 'studio-resize-$row';
    final active =
        _resize?.first == first.id ||
        _hovered == row ||
        {
          _design.selection,
          _hovered,
        }.any((id) => id == first.id || id == second.id);
    return Semantics(
      identifier: id,
      label: _t.docStudioResizeColumns,
      child: Tooltip(
        message: _t.docStudioResizeColumns,
        child: MouseRegion(
          cursor: SystemMouseCursors.resizeColumn,
          child: GestureDetector(
            key: ValueKey(id),
            behavior: HitTestBehavior.opaque,
            dragStartBehavior: DragStartBehavior.down,
            onHorizontalDragStart: (details) => setState(() {
              final width =
                  (100 * _weight(first) / (_weight(first) + _weight(second)))
                      .round();
              _resize = (
                first: first.id,
                second: second.id,
                initial: width,
                width: width,
                start: details.globalPosition.dx,
                available: available,
              );
            }),
            onHorizontalDragUpdate: (details) => setState(() {
              final resize = _resize!;
              final delta = details.globalPosition.dx - resize.start;
              final width =
                  (resize.initial +
                          delta * (rtl ? -100 : 100) / resize.available)
                      .round()
                      .clamp(10, 90);
              _resize = (
                first: resize.first,
                second: resize.second,
                initial: resize.initial,
                width: width,
                start: resize.start,
                available: resize.available,
              );
            }),
            onHorizontalDragEnd: (_) => setState(() {
              final resize = _resize!;
              _resize = null;
              if (resize.initial != resize.width) {
                _document.resizePair(
                  first.id,
                  second.id,
                  _viewport,
                  resize.width,
                );
              }
            }),
            onHorizontalDragCancel: () => setState(() => _resize = null),
            child: Center(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: active ? _studioAccent : const Color(0xffbdcccf),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: const SizedBox(width: 4, height: 24),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _edgeTarget(
    StudioSlot slot,
    _DropEdge edge, {
    required bool horizontal,
  }) => DragTarget<int>(
    onWillAcceptWithDetails: (event) => _document.canMove(event.data, slot),
    onAcceptWithDetails: (event) => _move(event.data, slot),
    builder: (context, candidates, rejected) => candidates.isEmpty
        ? const SizedBox.expand()
        : _dropMark(edge, horizontal: horizontal),
  );

  Widget _node(StudioNode node) {
    final active = _design.selection == node.id;
    final showChrome = active || _hovered == node.id || _dragging == node.id;
    final kind = node.style(_viewport).layout;
    final label = _kind(kind);
    final id = 'studio-node-${node.id}';
    final location = _document.location(node.id)!;
    final horizontal = _design.nodes[location.parent]!
        .style(_viewport)
        .layout
        .isRow;
    Widget edge(_DropEdge side, int shift) {
      final before = side == _DropEdge.before;
      return PositionedDirectional(
        start: horizontal && before
            ? 0
            : horizontal
            ? null
            : 0,
        end: horizontal && !before
            ? 0
            : horizontal
            ? null
            : 0,
        width: horizontal ? 6 : null,
        top: !horizontal && !before ? null : 0,
        bottom: !horizontal && before ? null : 0,
        height: horizontal ? null : 6,
        child: _edgeTarget(
          (parent: location.parent, index: location.index + shift),
          side,
          horizontal: horizontal,
        ),
      );
    }

    Widget content = Padding(
      padding: node.kind.isContainer
          ? const EdgeInsets.symmetric(horizontal: 6)
          : const EdgeInsets.symmetric(vertical: 3),
      child: StudioPaintBox(
        paint: node.paintAt(_viewport).only(studioBoxPaintKeys),
        image: _catalog!.image,
        child: node.kind.isContainer ? _children(node) : _leaf(node),
      ),
    );
    if (node.kind.isContainer && node.children.isNotEmpty) {
      final slot = (parent: node.id, index: node.children.length);
      final body = content;
      content = DragTarget<int>(
        onWillAcceptWithDetails: (event) => _document.canMove(event.data, slot),
        onAcceptWithDetails: (event) => _move(event.data, slot),
        builder: (context, candidates, rejected) => Stack(
          children: [
            body,
            if (candidates.isNotEmpty)
              Positioned.fill(child: _dropMark(_DropEdge.inside)),
          ],
        ),
      );
    }

    return Semantics(
      identifier: id,
      selected: active,
      child: MouseRegion(
        onEnter: (_) => setState(() => _hovered = node.id),
        onExit: (_) {
          if (mounted && _hovered == node.id) setState(() => _hovered = null);
        },
        child: GestureDetector(
          key: ValueKey(id),
          behavior: HitTestBehavior.opaque,
          onTap: () => _select(node.id),
          onSecondaryTapUp: (details) =>
              unawaited(_elementMenu(node.id, details.globalPosition)),
          child: Stack(
            clipBehavior: Clip.none,
            children: [
              ConstrainedBox(
                constraints: const BoxConstraints(
                  minHeight: 30,
                  minWidth: double.infinity,
                ),
                child: content,
              ),
              if (showChrome)
                Positioned.fill(
                  child: IgnorePointer(
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        border: Border.all(
                          color: active
                              ? _studioAccent
                              : const Color(0xff89a8ae),
                          width: active ? 1.5 : 1,
                        ),
                        borderRadius: BorderRadius.circular(3),
                      ),
                    ),
                  ),
                ),
              if (showChrome &&
                  _editing != node.id &&
                  (_dragging == null || _dragging == node.id))
                PositionedDirectional(
                  end: node.kind.isContainer ? 18 : 0,
                  top: 0,
                  child: _nodeTools(node, label, active),
                ),
              if (_dragging != null && _dragging != node.id) ...[
                edge(_DropEdge.before, 0),
                edge(_DropEdge.after, 1),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _nodeTools(StudioNode node, String label, bool active) => Material(
    borderRadius: const BorderRadius.all(Radius.circular(3)),
    color: active ? _studioAccent : const Color(0xff496a74),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Draggable<int>(
          data: node.id,
          dragAnchorStrategy: pointerDragAnchorStrategy,
          maxSimultaneousDrags: 1,
          onDragStarted: () => setState(() {
            _dragging = node.id;
            _editing = null;
            _document.select(node.id);
          }),
          onDragEnd: (_) => setState(() => _dragging = null),
          feedback: Transform.translate(
            offset: const Offset(12, 12),
            child: Material(
              color: _studioInk,
              borderRadius: BorderRadius.circular(4),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
                child: Text(
                  label,
                  style: const TextStyle(color: Colors.white, fontSize: 11),
                ),
              ),
            ),
          ),
          child: Semantics(
            identifier: 'studio-drag-${node.id}',
            child: Tooltip(
              message: _t.docStudioDrag,
              child: MouseRegion(
                cursor: SystemMouseCursors.grab,
                child: SizedBox(
                  key: ValueKey('studio-drag-${node.id}'),
                  width: 24,
                  height: 23,
                  child: const Icon(
                    Icons.drag_indicator,
                    color: Colors.white,
                    size: 15,
                  ),
                ),
              ),
            ),
          ),
        ),
        Padding(
          padding: const EdgeInsetsDirectional.only(end: 6),
          child: Text(
            label,
            style: const TextStyle(fontSize: 10, color: Colors.white),
          ),
        ),
        if (node.kind == StudioKind.text)
          Semantics(
            identifier: 'studio-edit-${node.id}',
            child: IconButton(
              key: ValueKey('studio-edit-${node.id}'),
              tooltip: _t.docStudioEditText,
              constraints: const BoxConstraints.tightFor(width: 26, height: 23),
              padding: EdgeInsets.zero,
              color: Colors.white,
              icon: const Icon(Icons.edit_outlined, size: 14),
              onPressed: () => _startText(node),
            ),
          ),
      ],
    ),
  );

  Widget _canvas() => Semantics(
    label: _t.docStudioCanvas,
    identifier: 'studio-canvas',
    child: ColoredBox(
      color: const Color(0xffe9eef1),
      child: LayoutBuilder(
        builder: (context, constraints) {
          final available = math.max(1.0, constraints.maxWidth - 36);
          final paper = _design.paper;
          final empty = _design.root.children.isEmpty;
          final margins = paper.margins;
          final width = _printView
              ? paper.width * studioPixelsPerMm
              : math.min(_viewport.width, available);
          final padding = _printView
              ? EdgeInsets.fromLTRB(
                  margins.left * studioPixelsPerMm,
                  margins.top * studioPixelsPerMm,
                  margins.right * studioPixelsPerMm,
                  margins.bottom * studioPixelsPerMm,
                )
              : _viewport == StudioViewport.mobile
              ? const EdgeInsets.symmetric(horizontal: 18, vertical: 24)
              : const EdgeInsets.symmetric(horizontal: 32, vertical: 30);
          final sheet = SizedBox(
            key: const ValueKey('studio-paper'),
            width: width,
            child: GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: _deselect,
              child: Material(
                color: Colors.white,
                elevation: 1,
                shadowColor: const Color(0xffa4b7c0),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(_printView ? 0 : 5),
                  side: const BorderSide(color: _studioBorder),
                ),
                child: Padding(
                  padding: padding,
                  child: DecoratedBox(
                    position: DecorationPosition.foreground,
                    decoration: BoxDecoration(
                      border: _printView
                          ? Border.all(color: const Color(0x66849daa))
                          : null,
                    ),
                    child: ConstrainedBox(
                      constraints: BoxConstraints(
                        minHeight: _printView
                            ? paper.contentHeight * studioPixelsPerMm
                            : 460,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (empty) ...[
                            const SizedBox(height: 52),
                            const Icon(
                              Icons.description_outlined,
                              color: _studioAccent,
                              size: 30,
                            ),
                            const SizedBox(height: 12),
                            Text(
                              _t.docStudioEmptyCanvas,
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                fontSize: 16,
                                fontWeight: FontWeight.w600,
                                color: _studioInk,
                              ),
                            ),
                            Padding(
                              padding: const EdgeInsets.symmetric(vertical: 7),
                              child: Text(
                                _t.docStudioEmptyHint,
                                textAlign: TextAlign.center,
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: _studioMuted,
                                ),
                              ),
                            ),
                          ],
                          _children(_design.root),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
          );
          return SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(18, 22, 18, 30),
            child: Column(
              children: [
                if (_printView)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Semantics(
                      identifier: 'studio-paper-canvas-size',
                      child: Text(
                        _t.studioPaperPhysical(
                          studioMm(paper.width),
                          studioMm(paper.height),
                        ),
                        style: const TextStyle(
                          color: _studioMuted,
                          fontSize: 12,
                        ),
                      ),
                    ),
                  ),
                if (_printView)
                  ConstrainedBox(
                    constraints: BoxConstraints(maxWidth: available),
                    child: FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: Alignment.topCenter,
                      child: sheet,
                    ),
                  )
                else
                  sheet,
              ],
            ),
          );
        },
      ),
    ),
  );

  Iterable<Widget> _tree(int parent, int level) sync* {
    for (final id in _design.nodes[parent]!.children) {
      final node = _design.nodes[id]!;
      final headline = node.kind == StudioKind.text
          ? _catalog!.resolveText(node.text)
          : '';
      final selected = id == _design.selection;
      final kind = node.style(_viewport).layout;
      yield Semantics(
        identifier: 'studio-tree-$id',
        selected: selected,
        child: Padding(
          padding: EdgeInsetsDirectional.only(start: 7.0 + 8.0 * level, end: 6),
          child: GestureDetector(
            onSecondaryTapUp: (details) =>
                unawaited(_elementMenu(id, details.globalPosition)),
            child: ListTile(
              key: ValueKey('studio-tree-$id'),
              selected: selected,
              selectedColor: _studioAccent,
              selectedTileColor: _studioSelected,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(4),
              ),
              dense: true,
              minTileHeight: 34,
              minLeadingWidth: 18,
              horizontalTitleGap: 6,
              contentPadding: const EdgeInsets.symmetric(horizontal: 6),
              leading: Icon(_icon(kind), size: 15),
              title: Text(
                _kind(kind),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              subtitle: headline.isEmpty
                  ? null
                  : Text(
                      headline,
                      style: _documentText(size: 11),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
              onTap: () => _select(id),
            ),
          ),
        ),
      );
      yield* _tree(id, level + 1);
    }
  }

  Widget _sidebar(
    String title,
    List<Widget> children, {
    required bool structure,
    String? selection,
  }) => Material(
    color: const Color(0xfffbfcfd),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          color: const Color(0xfff0f5f6),
          child: Padding(
            padding: const EdgeInsetsDirectional.fromSTEB(12, 4, 3, 4),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: const TextStyle(
                          fontWeight: FontWeight.w700,
                          color: _studioInk,
                        ),
                      ),
                      if (selection != null)
                        Text(
                          selection,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            color: _studioAccent,
                            fontSize: 12,
                          ),
                        ),
                    ],
                  ),
                ),
                IconButton(
                  tooltip: structure
                      ? _t.docStudioToggleStructure
                      : _t.docStudioToggleProperties,
                  icon: Icon(
                    structure ? Icons.first_page : Icons.last_page,
                    textDirection: Directionality.of(context),
                  ),
                  onPressed: () => _togglePanel(structure: structure),
                ),
              ],
            ),
          ),
        ),
        const Divider(height: 1, color: _studioBorder),
        Expanded(child: ListView(children: children)),
      ],
    ),
  );

  Widget _number(
    StudioNode node,
    StudioProperty property,
    String label,
    int value,
    int min,
    int max,
  ) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      _propertyHeading(node, property, label, value: '$value'),
      Semantics(
        identifier: 'studio-value-${property.name}',
        child: SizedBox(
          height: 28,
          child: Slider(
            min: min.toDouble(),
            max: max.toDouble(),
            divisions: max - min,
            label: value.toString(),
            value: value.toDouble(),
            onChanged: (value) =>
                _setProperty(node.id, property, value.round()),
          ),
        ),
      ),
    ],
  );

  void _setProperty(int id, StudioProperty property, Object? value) =>
      setState(() {
        if (property == StudioProperty.width && value is int) {
          final pair = _columnPair(id);
          if (pair != null) {
            _document.resizePair(
              pair.first,
              pair.last,
              _viewport,
              pair.first == id ? value : 100 - value,
            );
            return;
          }
        }
        _document.update(
          _design.nodes[id]!.withSetting(_viewport, property, value),
        );
      });

  List<int>? _columnPair(int id) {
    final location = _document.location(id);
    if (location == null) return null;
    final row = _design.nodes[location.parent]!;
    if (row.style(_viewport).layout != StudioKind.row ||
        row.children.length != 2 ||
        !row.children.every((id) => _design.nodes[id]!.kind.isContainer)) {
      return null;
    }
    return row.children;
  }

  Widget _propertyHeading(
    StudioNode node,
    StudioProperty property,
    String label, {
    String? value,
  }) {
    final source = node.source(_viewport, property);
    final local = source == _viewport && source != StudioViewport.desktop;
    return Padding(
      padding: const EdgeInsets.only(top: 7),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label,
                  style: const TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 12,
                    color: _studioInk,
                  ),
                ),
                if (_viewport != StudioViewport.desktop)
                  Text(
                    local
                        ? _t.docStudioLocalValue
                        : _t.docStudioSource(_viewportLabel(source)),
                    style: TextStyle(
                      color: local ? _studioAccent : _studioMuted,
                      fontSize: 10,
                    ),
                  ),
              ],
            ),
          ),
          if (value != null)
            Semantics(
              identifier: 'studio-reading-${property.name}',
              child: Text(
                value,
                style: const TextStyle(fontSize: 12, color: _studioInk),
              ),
            ),
          if (local)
            Semantics(
              identifier: 'studio-reset-${property.name}',
              child: IconButton(
                key: ValueKey('studio-reset-${property.name}'),
                tooltip: _t.docStudioInherit,
                icon: const Icon(Icons.restart_alt, size: 16),
                onPressed: () => _setProperty(node.id, property, null),
              ),
            ),
        ],
      ),
    );
  }

  Widget _properties() {
    final node = _design.nodes[_design.selection];
    if (node == null) {
      return _sidebar(_t.docStudioProperties, [
        Padding(
          padding: const EdgeInsets.all(12),
          child: Text(_t.docStudioEmptyProperties),
        ),
      ], structure: false);
    }

    void update(StudioNode item) => setState(() => _document.update(item));
    final location = _document.location(node.id)!;
    final siblings = _design.nodes[location.parent]!.children;
    final style = node.style(_viewport);
    final pair = _columnPair(node.id);
    final width = pair == null
        ? _weight(node)
        : (100 *
                  _weight(node) /
                  pair
                      .map((id) => _weight(_design.nodes[id]!))
                      .reduce((a, b) => a + b))
              .round();
    return _sidebar(
      _t.docStudioProperties,
      [
        Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  IconButton(
                    tooltip: _t.docStudioMoveUp,
                    icon: const Icon(Icons.arrow_upward),
                    onPressed: location.index == 0
                        ? null
                        : () => _move(node.id, (
                            parent: location.parent,
                            index: location.index - 1,
                          )),
                  ),
                  IconButton(
                    tooltip: _t.docStudioMoveDown,
                    icon: const Icon(Icons.arrow_downward),
                    onPressed: location.index == siblings.length - 1
                        ? null
                        : () => _move(node.id, (
                            parent: location.parent,
                            index: location.index + 2,
                          )),
                  ),
                ],
              ),
              _studioSection('layout', [
                _number(
                  node,
                  StudioProperty.width,
                  _t.docStudioWidth,
                  pair == null ? width : width.clamp(10, 90),
                  10,
                  pair == null ? 100 : 90,
                ),
                if (node.kind.isContainer) ...[
                  _propertyHeading(
                    node,
                    StudioProperty.layout,
                    _t.docStudioLayout,
                  ),
                  Semantics(
                    identifier: 'studio-layout',
                    child: DropdownButton<StudioKind>(
                      key: const ValueKey('studio-layout'),
                      isExpanded: true,
                      isDense: true,
                      value: style.layout,
                      items: [
                        for (final kind in StudioKind.values.where(
                          (kind) => kind.isContainer,
                        ))
                          DropdownMenuItem(
                            value: kind,
                            child: Text(_kind(kind)),
                          ),
                      ],
                      onChanged: (kind) =>
                          _setProperty(node.id, StudioProperty.layout, kind),
                    ),
                  ),
                  _number(
                    node,
                    StudioProperty.gap,
                    _t.docStudioGap,
                    style.gap,
                    0,
                    40,
                  ),
                ],
                Text(_t.docStudioAlignment),
                DropdownButton<StudioAlignment>(
                  isExpanded: true,
                  isDense: true,
                  value: node.alignment,
                  items: [
                    DropdownMenuItem(
                      value: StudioAlignment.start,
                      child: Text(_t.docStudioStart),
                    ),
                    DropdownMenuItem(
                      value: StudioAlignment.center,
                      child: Text(_t.docStudioCenter),
                    ),
                    DropdownMenuItem(
                      value: StudioAlignment.end,
                      child: Text(_t.docStudioEnd),
                    ),
                  ],
                  onChanged: (alignment) =>
                      update(node.copyWith(alignment: alignment)),
                ),
                if (node.kind == StudioKind.text) ...[
                  _number(
                    node,
                    StudioProperty.fontSize,
                    _t.docStudioFont,
                    style.fontSize,
                    10,
                    42,
                  ),
                ],
              ], open: true),
              if (node.kind == StudioKind.image)
                OutlinedButton(
                  onPressed: () =>
                      _choose(_Pick(_PickMode.image, node: node.id)),
                  child: Text(_t.docStudioChooseImage),
                ),
              if (node.kind == StudioKind.table) ...[
                if (node.collection.isNotEmpty)
                  ListTile(
                    dense: true,
                    title: Text(_t.docStudioCollection),
                    subtitle: Text(_group(node.collection)),
                  ),
                for (final id in node.columns)
                  Row(
                    children: [
                      Expanded(child: Text(_field(id))),
                      IconButton(
                        tooltip: _t.docStudioDelete,
                        onPressed: () => update(
                          node.copyWith(columns: [...node.columns]..remove(id)),
                        ),
                        icon: const Icon(Icons.close, size: 16),
                      ),
                    ],
                  ),
                OutlinedButton(
                  onPressed: () =>
                      _choose(_Pick(_PickMode.column, node: node.id)),
                  child: Text(_t.docStudioAddColumn),
                ),
              ],
              ..._designControls(node),
            ],
          ),
        ),
      ],
      structure: false,
      selection: _kind(style.layout),
    );
  }

  bool _fieldAllowed(StudioField field, _Pick pick) {
    final node = _design.nodes[pick.node];
    return switch (pick.mode) {
      _PickMode.add => true,
      _PickMode.text => field.collection == null && !field.isImage,
      _PickMode.image => field.collection == null && field.isImage,
      _PickMode.column =>
        field.collection != null &&
            !field.isImage &&
            !node!.columns.contains(field.id) &&
            (node.columns.isEmpty || node.collection == field.collection),
    };
  }

  Widget _variableGroupHeader({
    required _VariableGroup group,
    required String title,
    required String? subtitle,
    required int count,
    required bool expanded,
    required VoidCallback? toggle,
  }) {
    final (collection, name) = group;
    final key =
        'studio-variable-group-${collection == null ? 'root' : 'row-$collection'}-$name';
    final theme = Theme.of(context);
    final searchResult = toggle == null;
    final countLabel = _t.docStudioVariableGroupCount(count);
    return Semantics(
      key: ValueKey(key),
      identifier: key,
      expanded: expanded,
      button: searchResult ? null : true,
      container: searchResult,
      headingLevel: searchResult ? 3 : null,
      excludeSemantics: searchResult,
      label: searchResult ? [title, ?subtitle, countLabel].join(', ') : null,
      onExpand: expanded ? null : toggle,
      onCollapse: expanded ? toggle : null,
      child: ListTile(
        onTap: toggle,
        dense: true,
        tileColor: expanded
            ? _studioSelected
            : theme.colorScheme.surfaceContainerLow,
        shape: const Border(bottom: BorderSide(color: _studioBorder)),
        title: Text(title, style: theme.textTheme.labelLarge),
        subtitle: subtitle == null ? null : Text(subtitle),
        trailing: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Semantics(
              label: countLabel,
              excludeSemantics: true,
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: theme.colorScheme.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: _studioBorder),
                ),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 2,
                  ),
                  child: Text(
                    MaterialLocalizations.of(context).formatDecimal(count),
                  ),
                ),
              ),
            ),
            const SizedBox(width: 8),
            Icon(expanded ? Icons.expand_less : Icons.expand_more),
          ],
        ),
      ),
    );
  }

  Widget _picker(_Pick pick) {
    final query = _search.text.trim().toLowerCase();
    final searching = query.isNotEmpty;
    final list = <Widget>[];
    if (_variables) {
      final scopeId = _scope!.id;
      final open = _openVariableGroups[scopeId];
      final groups = <_VariableGroup, List<StudioField>>{};
      for (final field in _catalog!.insertableFields) {
        if (!_fieldAllowed(field, pick)) continue;
        final group = (field.collection, field.group);
        if (searching) {
          final metadata = [
            _field(field.id),
            field.description(_persianFields),
            field.id,
            field.groupLabel(_persianFields) ?? _legacyGroupLabel(field.group),
          ].whereType<String>();
          if (!metadata.any((value) => value.toLowerCase().contains(query))) {
            continue;
          }
        }
        groups.putIfAbsent(group, () => []).add(field);
      }
      for (final entry in groups.entries) {
        final (collection, group) = entry.key;
        final scope = collection == null
            ? _t.docStudioDocumentFields
            : _t.docStudioRowFields;
        final expanded = searching || (open?.contains(entry.key) ?? false);
        list.add(
          _variableGroupHeader(
            group: entry.key,
            title: group.isEmpty
                ? scope
                : entry.value.first.groupLabel(_persianFields) ??
                      _legacyGroupLabel(group),
            subtitle: collection != null && group.isNotEmpty ? scope : null,
            count: entry.value.length,
            expanded: expanded,
            toggle: searching
                ? null
                : () => setState(() {
                    final groups = _openVariableGroups.putIfAbsent(
                      scopeId,
                      () => {},
                    );
                    if (!groups.remove(entry.key)) groups.add(entry.key);
                  }),
          ),
        );
        if (!expanded) continue;
        for (final field in entry.value) {
          final description = field.description(_persianFields);
          list.add(
            Semantics(
              identifier: 'studio-field-${field.id}',
              child: ListTile(
                key: ValueKey('studio-field-${field.id}'),
                dense: true,
                leading: Icon(
                  field.isImage ? Icons.image_outlined : Icons.data_object,
                ),
                title: Text(_field(field.id)),
                subtitle: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (description != null) Text(description),
                    Text(
                      field.id,
                      textDirection: TextDirection.ltr,
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
                onTap: () => _applyField(field),
              ),
            ),
          );
        }
      }
    } else {
      for (final kind in StudioKind.values) {
        if (!_kind(kind).toLowerCase().contains(query)) continue;
        list.add(
          Semantics(
            identifier: 'studio-add-${kind.name}',
            child: ListTile(
              key: ValueKey('studio-add-${kind.name}'),
              leading: Icon(_icon(kind)),
              title: Text(_kind(kind)),
              onTap: () => _add(
                pick.slot!,
                StudioNode(
                  0,
                  kind,
                  text: kind == StudioKind.text ? _t.docStudioNewText : '',
                ),
              ),
            ),
          ),
        );
      }
    }
    return Semantics(
      identifier: 'studio-picker',
      child: ColoredBox(
        color: _studioInk.withValues(alpha: .24),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 610),
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: Card(
                color: Colors.white,
                elevation: 8,
                margin: EdgeInsets.zero,
                child: Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.all(12),
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              pick.mode == _PickMode.add
                                  ? _t.docStudioAddHere
                                  : _t.docStudioVariables,
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                          ),
                          IconButton(
                            tooltip: _t.docStudioClose,
                            onPressed: _closePicker,
                            icon: const Icon(Icons.close),
                          ),
                        ],
                      ),
                    ),
                    if (pick.mode == _PickMode.add)
                      SegmentedButton<bool>(
                        segments: [
                          ButtonSegment(
                            value: false,
                            label: Text(_t.docStudioElements),
                          ),
                          ButtonSegment(
                            value: true,
                            label: Text(_t.docStudioVariables),
                          ),
                        ],
                        selected: {_variables},
                        onSelectionChanged: (value) => setState(() {
                          _variables = value.single;
                          _search.clear();
                        }),
                      ),
                    Padding(
                      padding: const EdgeInsets.all(12),
                      child: Semantics(
                        identifier: 'studio-picker-search',
                        child: TextField(
                          key: const ValueKey('studio-picker-search'),
                          focusNode: _searchFocus,
                          controller: _search,
                          decoration: InputDecoration(
                            labelText: _t.docStudioSearch,
                            prefixIcon: const Icon(Icons.search),
                            border: const OutlineInputBorder(),
                          ),
                          onChanged: (_) => setState(() {}),
                        ),
                      ),
                    ),
                    Expanded(
                      child: list.isEmpty
                          ? Center(child: Text(_t.docStudioNoMatches))
                          : ListView(children: list),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final catalog = _catalog;
    final pick = _pick;
    final editor = Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (catalog != null)
          Material(
            color: Colors.white,
            child: IgnorePointer(
              ignoring: pick != null,
              child: ExcludeFocus(
                excluding: pick != null,
                child: TabBar(
                  controller: _tabs,
                  onTap: _selectStudioTab,
                  isScrollable: true,
                  tabAlignment: TabAlignment.start,
                  tabs: [
                    Tab(text: _t.docStudioDesignTab),
                    Tab(text: _t.docStudioHtmlTab),
                  ],
                ),
              ),
            ),
          ),
        if (catalog != null)
          ExcludeFocus(excluding: pick != null, child: _toolbar()),
        if (catalog != null)
          ExcludeFocus(
            excluding: pick != null,
            child: IgnorePointer(
              ignoring: pick != null,
              child: _persistenceToolbar(),
            ),
          ),
        if (catalog != null) const Divider(height: 1, color: _studioBorder),
        if (_pdfBusy || _persistenceLoading) const LinearProgressIndicator(),
        Expanded(
          child: catalog == null
              ? Center(
                  child: _error == null
                      ? const CircularProgressIndicator()
                      : Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(_error!),
                            TextButton(
                              onPressed: () => unawaited(_load(_scope)),
                              child: Text(_t.docStudioRetry),
                            ),
                          ],
                        ),
                )
              : _tabs.index == 1
              ? _htmlEditor()
              : _workspace(pick),
        ),
      ],
    );
    final theme = Theme.of(context);
    return PopScope<void>(
      canPop:
          _allowLeaving ||
          !_persistenceBusy && !_drafts.values.any((draft) => draft.dirty),
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) unawaited(_leaveStudio());
      },
      child: Theme(
        data: theme.copyWith(
          brightness: Brightness.light,
          colorScheme: const ColorScheme.light(
            primary: _studioAccent,
            onPrimary: Colors.white,
            primaryContainer: _studioSelected,
            onPrimaryContainer: _studioInk,
            surface: Colors.white,
            onSurface: _studioInk,
            outline: _studioBorder,
          ),
          textTheme: theme.textTheme.apply(
            bodyColor: _studioInk,
            displayColor: _studioInk,
          ),
          visualDensity: VisualDensity.compact,
          materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
          iconButtonTheme: IconButtonThemeData(
            style: IconButton.styleFrom(
              iconSize: 17,
              minimumSize: const Size(32, 32),
              padding: const EdgeInsets.all(4),
            ),
          ),
        ),
        child: CallbackShortcuts(
          bindings: {
            const SingleActivator(LogicalKeyboardKey.escape): () {
              if (_pick != null) {
                _closePicker();
              } else if (_editing != null) {
                setState(() => _editing = null);
              }
            },
          },
          child: Focus(
            autofocus: true,
            onKeyEvent: _studioKey,
            child: Scaffold(
              backgroundColor: const Color(0xffe9eef1),
              appBar: AppBar(
                title: Text(
                  _t.docStudioTitle,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                toolbarHeight: 46,
                backgroundColor: _studioInk,
                foregroundColor: Colors.white,
              ),
              body: LayoutBuilder(
                builder: (context, size) => size.maxWidth < 520
                    ? Center(child: Text(_t.docStudioDesktopOnly))
                    : ExcludeFocus(
                        excluding: _persistenceBusy,
                        child: IgnorePointer(
                          ignoring: _persistenceBusy,
                          child: editor,
                        ),
                      ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
