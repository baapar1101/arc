import 'dart:convert';
import 'dart:js_interop';

import 'package:flutter/widgets.dart';
import 'package:web/web.dart' as web;

class StudioHtmlFrame extends StatefulWidget {
  const StudioHtmlFrame({
    super.key,
    required this.html,
    required this.title,
    required this.viewport,
    required this.scale,
    required this.interactive,
    required this.revision,
    required this.selected,
    required this.onEdit,
    this.readOnlyScroll = false,
  });

  final String html, title;
  final Size viewport;
  final double scale;
  final bool interactive;
  final bool readOnlyScroll;
  final String revision;
  final int? selected;
  final ValueChanged<Map<String, dynamic>> onEdit;

  @override
  State<StudioHtmlFrame> createState() => _StudioHtmlFrameState();
}

class _StudioHtmlFrameState extends State<StudioHtmlFrame> {
  web.HTMLIFrameElement? _frame;
  web.ResizeObserver? _attachmentObserver;
  late final _messages = _onMessage.toJS;
  double _scrollX = 0, _scrollY = 0;

  @override
  void initState() {
    super.initState();
    web.window.addEventListener('message', _messages);
  }

  @override
  void dispose() {
    _attachmentObserver?.disconnect();
    web.window.removeEventListener('message', _messages);
    super.dispose();
  }

  void _sendSelection({bool restoreScroll = false}) {
    _frame?.contentWindow?.postMessage(
      {
        'revision': widget.revision,
        'selected': widget.selected,
        if (restoreScroll) 'scrollX': _scrollX,
        if (restoreScroll) 'scrollY': _scrollY,
      }.jsify(),
      '*'.toJS,
    );
  }

  void _onMessage(web.MessageEvent event) {
    final frame = _frame?.contentWindow;
    final value = event.data;
    // Compare the opaque WindowProxy without invoking an equality method.
    if (frame == null ||
        !identical(event.source, frame) ||
        event.origin != 'null' ||
        value == null ||
        !value.isA<JSString>()) {
      return;
    }
    final raw = (value as JSString).toDart;
    if (raw.length > 1000000) return;
    final Object? message;
    try {
      message = jsonDecode(raw);
    } on FormatException {
      return;
    }
    if (message is! Map<String, dynamic> ||
        message['revision'] != widget.revision) {
      return;
    }
    if (message['action'] == 'ready') {
      _sendSelection(restoreScroll: true);
    } else if (widget.interactive) {
      final x = message['scrollX'];
      final y = message['scrollY'];
      if (x is num && y is num && x.isFinite && y.isFinite) {
        _scrollX = x.toDouble();
        _scrollY = y.toDouble();
      }
      widget.onEdit(message);
    }
  }

  @override
  void didUpdateWidget(covariant StudioHtmlFrame oldWidget) {
    super.didUpdateWidget(oldWidget);
    final frame = _frame;
    if (frame == null) return;
    if (oldWidget.title != widget.title) frame.title = widget.title;
    if (oldWidget.html != widget.html) {
      frame.srcdoc = widget.html.toJS;
    } else if (oldWidget.selected != widget.selected) {
      _sendSelection();
    }
    _updateFrameLayout(frame);
  }

  void _updateFrameLayout(web.HTMLIFrameElement frame) {
    frame.style
      ..width = '${widget.viewport.width}px'
      ..height = '${widget.viewport.height}px'
      ..transform = 'scale(${widget.scale})'
      ..pointerEvents = widget.interactive || widget.readOnlyScroll
          ? 'auto'
          : 'none';
  }

  void _anchorPlatformView(web.HTMLDivElement viewport) {
    _attachmentObserver?.disconnect();
    _attachmentObserver = web.ResizeObserver(
      (JSArray<web.ResizeObserverEntry> _, web.ResizeObserver observer) {
        final wrapper = viewport.parentElement;
        final slot = wrapper?.assignedSlot?.parentElement;
        // Flutter adds a physical transform to the slot. Anchor that transform
        // at zero so the RTL page shell cannot also right-align the slot.
        if (slot?.localName != 'flt-platform-view-slot') return;
        (slot as web.HTMLElement).style
          ..left = '0px'
          ..top = '0px';
        observer.disconnect();
        _attachmentObserver = null;
      }.toJS,
    )..observe(viewport);
  }

  @override
  Widget build(BuildContext context) => HtmlElementView.fromTagName(
    tagName: 'div',
    onElementCreated: (element) {
      if (!mounted) return;
      final viewport = element as web.HTMLDivElement;
      // Scale only the iframe. A Flutter transform on the platform view can
      // move its DOM hit area outside the space allocated by the layout.
      viewport.style
        ..width = '100%'
        ..height = '100%'
        ..overflow = 'hidden';
      final frame = web.HTMLIFrameElement()
        ..setAttribute('sandbox', widget.readOnlyScroll ? '' : 'allow-scripts')
        ..setAttribute('referrerpolicy', 'no-referrer')
        ..title = widget.title
        ..style.display = 'block'
        ..style.border = '0'
        ..style.transformOrigin = 'top left'
        ..style.backgroundColor = 'white'
        ..srcdoc = widget.html.toJS;
      _frame = frame;
      _updateFrameLayout(frame);
      viewport.appendChild(frame);
      _anchorPlatformView(viewport);
    },
  );
}
