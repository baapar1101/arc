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

/// جلسهٔ باز را از هاست چت می‌خواند، نه فقط از URL.
int? aiPetFollowSessionId({
  required int? pathSessionId,
  required bool chatVisible,
  int? hostSessionId,
}) {
  if (chatVisible) {
    if (hostSessionId != null && hostSessionId > 0) return hostSessionId;
    if (pathSessionId != null && pathSessionId > 0) return pathSessionId;
    return 0;
  }
  return pathSessionId;
}

/// سؤال مستقیم جلسهٔ تازه می‌سازد مگر اینکه پت همان گفت‌وگوی باز را follow کند.
int? aiPetComposeSessionId(int? followSessionId) {
  if (followSessionId != null && followSessionId > 0) return followSessionId;
  return null;
}

double aiPetDisplayedSize({required bool mini, required double size}) {
  return mini ? 72.0 : size;
}

Offset aiPetDefaultOffset({
  required Size viewport,
  required double petSize,
  required TextDirection textDirection,
  double bottomInset = 0,
}) {
  const margin = 24.0;
  final bottomGap = 88.0 + bottomInset;
  final maxX = (viewport.width - petSize - margin).clamp(margin, viewport.width);
  final maxY = (viewport.height - petSize - bottomGap).clamp(margin, viewport.height);
  final dx = textDirection == TextDirection.rtl ? margin : maxX;
  return Offset(dx.toDouble(), maxY.toDouble());
}

Offset aiPetClampOffset({
  required Offset offset,
  required Size viewport,
  required double petSize,
  double margin = 8,
}) {
  final maxX = (viewport.width - petSize - margin).clamp(0, viewport.width);
  final maxY = (viewport.height - petSize - margin).clamp(0, viewport.height);
  return Offset(
    offset.dx.clamp(0, maxX).toDouble(),
    offset.dy.clamp(0, maxY).toDouble(),
  );
}
