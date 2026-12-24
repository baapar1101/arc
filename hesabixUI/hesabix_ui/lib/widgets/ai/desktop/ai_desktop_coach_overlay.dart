import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/widgets/ai/desktop/ai_desktop_session.dart';
import 'package:hesabix_ui/widgets/ai/desktop/ai_ui_registry.dart';

/// بنر «هوش مصنوعی با دسکتاپ کار می‌کند» + spotlight و متن راهنما.
class AiDesktopCoachOverlay extends StatelessWidget {
  const AiDesktopCoachOverlay({super.key});

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: AiDesktopSession.instance,
      builder: (context, _) {
        final session = AiDesktopSession.instance;
        if (!session.running && session.highlightId == null) {
          return const SizedBox.shrink();
        }
        return Positioned.fill(
          child: IgnorePointer(
            ignoring: !session.running,
            child: Stack(
              fit: StackFit.expand,
              children: [
                if (session.highlightId != null)
                  _SpotlightLayer(
                    targetId: session.highlightId!,
                    message: session.callout,
                  ),
                if (session.running)
                  Positioned(
                    top: 8,
                    left: 12,
                    right: 12,
                    child: SafeArea(
                      bottom: false,
                      child: _DesktopWorkBanner(
                        onStop: () => session.stopByUser(),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _DesktopWorkBanner extends StatelessWidget {
  final VoidCallback onStop;

  const _DesktopWorkBanner({required this.onStop});

  @override
  Widget build(BuildContext context) {
    final l10n = appL10n();
    final scheme = Theme.of(context).colorScheme;
    return Material(
      elevation: 6,
      color: scheme.inverseSurface,
      borderRadius: BorderRadius.circular(14),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        child: Row(
          children: [
            Icon(Icons.ads_click, color: scheme.inversePrimary, size: 20),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                l10n.aiDesktopWorkingBanner,
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  color: scheme.onInverseSurface,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
            TextButton(
              onPressed: onStop,
              style: TextButton.styleFrom(
                foregroundColor: scheme.error,
                visualDensity: VisualDensity.compact,
              ),
              child: Text(l10n.aiDesktopStop),
            ),
          ],
        ),
      ),
    );
  }
}

class _SpotlightLayer extends StatefulWidget {
  final String targetId;
  final String? message;

  const _SpotlightLayer({
    required this.targetId,
    this.message,
  });

  @override
  State<_SpotlightLayer> createState() => _SpotlightLayerState();
}

class _SpotlightLayerState extends State<_SpotlightLayer> {
  Rect? _rect;
  Timer? _ticker;

  @override
  void initState() {
    super.initState();
    _ticker = Timer.periodic(const Duration(milliseconds: 80), (_) => _syncRect());
    WidgetsBinding.instance.addPostFrameCallback((_) => _syncRect());
  }

  @override
  void didUpdateWidget(covariant _SpotlightLayer oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.targetId != widget.targetId) {
      _rect = null;
      WidgetsBinding.instance.addPostFrameCallback((_) => _syncRect());
    }
  }

  void _syncRect() {
    final next = AiUiRegistry.instance.rectFor(widget.targetId);
    if (next == _rect) return;
    if (!mounted) return;
    setState(() => _rect = next);
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final overlayBox = context.findRenderObject() as RenderBox?;
    final size = MediaQuery.sizeOf(context);
    Rect? local = _rect;
    if (local != null && overlayBox != null && overlayBox.hasSize) {
      final origin = overlayBox.localToGlobal(Offset.zero);
      local = local.shift(Offset(-origin.dx, -origin.dy));
    }
    final calloutWidth = size.width < 300
        ? _clampRange(size.width - 24, 0.0, 260.0)
        : 260.0;
    double? calloutLeft;
    double? calloutTop;
    if (local != null && calloutWidth > 0) {
      final maxLeft = _clampRange(
        size.width - calloutWidth - 12,
        12.0,
        size.width,
      );
      calloutLeft = _clampRange(local.left, 12.0, maxLeft);
      final below = local.bottom + 10;
      final maxTop = _clampRange(size.height - 120, 12.0, size.height);
      calloutTop = below + 80 > size.height
          ? _clampRange(local.top - 88, 12.0, maxTop)
          : _clampRange(below, 12.0, maxTop);
    }
    return Stack(
      children: [
        CustomPaint(
          painter: _HolePainter(
            hole: local,
            color: Colors.black.withValues(alpha: local == null ? 0.18 : 0.45),
            accent: scheme.primary,
          ),
          child: const SizedBox.expand(),
        ),
        if (widget.message != null &&
            widget.message!.trim().isNotEmpty &&
            local != null &&
            calloutLeft != null &&
            calloutTop != null)
          Positioned(
            left: calloutLeft,
            top: calloutTop,
            width: calloutWidth,
            child: Material(
              color: scheme.surface,
              elevation: 8,
              borderRadius: BorderRadius.circular(12),
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text(
                  widget.message!,
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
              ),
            ),
          ),
      ],
    );
  }
}

double _clampRange(double value, double a, double b) {
  final lo = a < b ? a : b;
  final hi = a < b ? b : a;
  return value.clamp(lo, hi);
}

class _HolePainter extends CustomPainter {
  final Rect? hole;
  final Color color;
  final Color accent;

  _HolePainter({
    required this.hole,
    required this.color,
    required this.accent,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final overlay = Path()
      ..fillType = PathFillType.evenOdd
      ..addRect(Offset.zero & size);
    final holeRect = hole;
    if (holeRect != null) {
      final padded = holeRect.inflate(8);
      final rrect = RRect.fromRectAndRadius(padded, const Radius.circular(10));
      overlay.addRRect(rrect);
      canvas.drawPath(overlay, Paint()..color = color);
      canvas.drawRRect(
        rrect,
        Paint()
          ..color = accent
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.4,
      );
    } else {
      canvas.drawRect(Offset.zero & size, Paint()..color = color);
    }
  }

  @override
  bool shouldRepaint(covariant _HolePainter oldDelegate) {
    return oldDelegate.hole != hole ||
        oldDelegate.color != color ||
        oldDelegate.accent != accent;
  }
}
