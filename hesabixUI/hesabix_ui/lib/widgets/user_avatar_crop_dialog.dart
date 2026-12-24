import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:material_ui/material_ui.dart';
import 'package:flutter/rendering.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

Future<Uint8List?> showUserAvatarCropDialog(
  BuildContext context,
  Uint8List bytes,
) {
  return showDialog<Uint8List>(
    context: context,
    barrierDismissible: false,
    builder: (context) => UserAvatarCropDialog(bytes: bytes),
  );
}

class UserAvatarCropDialog extends StatefulWidget {
  const UserAvatarCropDialog({super.key, required this.bytes});

  final Uint8List bytes;

  @override
  State<UserAvatarCropDialog> createState() => _UserAvatarCropDialogState();
}

class _UserAvatarCropDialogState extends State<UserAvatarCropDialog> {
  final GlobalKey _cropKey = GlobalKey();
  final TransformationController _transform = TransformationController();
  bool _saving = false;

  @override
  void dispose() {
    _transform.dispose();
    super.dispose();
  }

  Future<void> _confirm() async {
    if (_saving) return;
    setState(() => _saving = true);
    try {
      final boundary =
          _cropKey.currentContext?.findRenderObject() as RenderRepaintBoundary?;
      if (boundary == null) {
        if (mounted) Navigator.of(context).pop();
        return;
      }
      final pixelRatio = 512 / boundary.size.width;
      final image = await boundary.toImage(pixelRatio: pixelRatio);
      final data = await image.toByteData(format: ui.ImageByteFormat.png);
      image.dispose();
      if (!mounted) return;
      Navigator.of(context).pop(data?.buffer.asUint8List());
    } catch (_) {
      if (mounted) {
        setState(() => _saving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final size = MediaQuery.sizeOf(context);
    final cropSize = (size.shortestSide - 48).clamp(220.0, 360.0);

    return Dialog(
      backgroundColor: const Color(0xFF111111),
      insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 420),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                t.avatarCropTitle,
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                t.avatarCropHint,
                textAlign: TextAlign.center,
                style: TextStyle(
                  color: Colors.white.withValues(alpha: 0.72),
                  fontSize: 13,
                ),
              ),
              const SizedBox(height: 16),
              SizedBox(
                width: cropSize,
                height: cropSize,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    RepaintBoundary(
                      key: _cropKey,
                      child: ClipRect(
                        child: InteractiveViewer(
                          transformationController: _transform,
                          minScale: 1,
                          maxScale: 4,
                          child: Image.memory(
                            widget.bytes,
                            fit: BoxFit.cover,
                            width: cropSize,
                            height: cropSize,
                            gaplessPlayback: true,
                          ),
                        ),
                      ),
                    ),
                    const IgnorePointer(child: _CircleCropMask()),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  TextButton(
                    onPressed: _saving ? null : () => Navigator.of(context).pop(),
                    child: Text(
                      t.cancel,
                      style: const TextStyle(color: Colors.white70),
                    ),
                  ),
                  const Spacer(),
                  FilledButton(
                    onPressed: _saving ? null : _confirm,
                    child: _saving
                        ? const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : Text(t.avatarSetPhoto),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CircleCropMask extends StatelessWidget {
  const _CircleCropMask();

  @override
  Widget build(BuildContext context) {
    return CustomPaint(painter: _CircleCropMaskPainter());
  }
}

class _CircleCropMaskPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    final hole = Path()
      ..addOval(Rect.fromCircle(
        center: rect.center,
        radius: size.shortestSide / 2,
      ));
    final overlay = Path.combine(
      PathOperation.difference,
      Path()..addRect(rect),
      hole,
    );
    canvas.drawPath(
      overlay,
      Paint()..color = const Color(0x99000000),
    );
    canvas.drawCircle(
      rect.center,
      size.shortestSide / 2 - 1,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2
        ..color = Colors.white,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
