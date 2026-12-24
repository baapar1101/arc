import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';

class UserAvatar extends StatelessWidget {
  const UserAvatar({
    super.key,
    required this.radius,
    this.bytes,
    this.fallback,
    this.backgroundColor,
    this.foregroundColor,
  });

  final double radius;
  final Uint8List? bytes;
  final Widget? fallback;
  final Color? backgroundColor;
  final Color? foregroundColor;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final photo = bytes;
    if (photo != null && photo.isNotEmpty) {
      return CircleAvatar(
        radius: radius,
        backgroundColor: backgroundColor ?? cs.surfaceContainerHighest,
        backgroundImage: MemoryImage(photo),
      );
    }
    return CircleAvatar(
      radius: radius,
      backgroundColor: backgroundColor ?? cs.surfaceContainerHighest,
      foregroundColor: foregroundColor ?? cs.onSurface,
      child: fallback,
    );
  }
}
