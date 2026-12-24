import 'dart:collection';

import 'package:material_ui/material_ui.dart';

/// لنگرهای پایدار ویجت برای هایلایت مربی UI.
/// چند ویجت می‌توانند یک id داشته باشند؛ آخرین نمونهٔ روی صفحه با اندازهٔ واقعی استفاده می‌شود.
class AiUiRegistry {
  AiUiRegistry._();
  static final AiUiRegistry instance = AiUiRegistry._();

  final Map<String, LinkedHashSet<_AiUiAnchorState>> _anchors = {};

  void _register(_AiUiAnchorState state) {
    final id = state.widget.id.trim();
    if (id.isEmpty) return;
    _anchors.putIfAbsent(id, LinkedHashSet.new).add(state);
  }

  void _unregister(_AiUiAnchorState state, {String? id}) {
    final key = (id ?? state.widget.id).trim();
    final set = _anchors[key];
    if (set == null) return;
    set.remove(state);
    if (set.isEmpty) _anchors.remove(key);
  }

  BuildContext? contextFor(String id) {
    final set = _anchors[id.trim()];
    if (set == null) return null;
    for (final state in set.toList().reversed) {
      if (!state.mounted) continue;
      final ctx = state.context;
      final box = ctx.findRenderObject();
      if (box is RenderBox && box.hasSize && box.attached && box.size.width > 4) {
        return ctx;
      }
    }
    for (final state in set.toList().reversed) {
      if (state.mounted) return state.context;
    }
    return null;
  }

  Rect? rectFor(String id) {
    final ctx = contextFor(id);
    if (ctx == null) return null;
    final box = ctx.findRenderObject();
    if (box is! RenderBox || !box.hasSize || !box.attached) return null;
    final origin = box.localToGlobal(Offset.zero);
    return origin & box.size;
  }

  bool isMounted(String id) => contextFor(id) != null;
}

/// لنگر قابل پیدا کردن برای مربی روی صفحه.
class AiUiAnchor extends StatefulWidget {
  final String id;
  final Widget child;

  const AiUiAnchor({
    super.key,
    required this.id,
    required this.child,
  });

  @override
  State<AiUiAnchor> createState() => _AiUiAnchorState();
}

class _AiUiAnchorState extends State<AiUiAnchor> {
  @override
  void initState() {
    super.initState();
    AiUiRegistry.instance._register(this);
  }

  @override
  void didUpdateWidget(covariant AiUiAnchor oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.id != widget.id) {
      AiUiRegistry.instance._unregister(this, id: oldWidget.id);
      AiUiRegistry.instance._register(this);
    }
  }

  @override
  void dispose() {
    AiUiRegistry.instance._unregister(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.child;
}
