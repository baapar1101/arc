import 'dart:ui';

/// `null` = بیرون از چت (صندوق همه جلسات)، `0` = چت جدید، در غیر این صورت id جلسهٔ باز.
int? aiPetSessionIdFromPath(String path) {
  final clean = path.split('?').first;
  final match = RegExp(r'/ai/chat(?:/(\d+))?/?$').firstMatch(clean);
  if (match == null) return null;
  final raw = match.group(1);
  if (raw == null || raw.isEmpty) return 0;
  return int.tryParse(raw) ?? 0;
}

Offset aiPetDefaultOffset({
  required Size viewport,
  required double petSize,
  required TextDirection textDirection,
}) {
  const margin = 24.0;
  const bottomGap = 88.0;
  final maxX = (viewport.width - petSize - margin).clamp(margin, viewport.width);
  final maxY = (viewport.height - petSize - bottomGap).clamp(margin, viewport.height);
  final dx = textDirection == TextDirection.rtl ? margin : maxX;
  return Offset(dx.toDouble(), maxY.toDouble());
}
