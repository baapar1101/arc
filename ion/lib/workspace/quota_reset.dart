class QuotaResetParts {
  const QuotaResetParts({
    required this.days,
    required this.hours,
    required this.minutes,
  });

  final int days;
  final int hours;
  final int minutes;
}

DateTime? parseQuotaResetAt(String raw) {
  final text = raw.trim();
  if (text.isEmpty) return null;
  return DateTime.tryParse(text);
}

DateTime _asUtc(DateTime value) => value.isUtc ? value : value.toUtc();

QuotaResetParts? quotaResetParts(String resetAt, {DateTime? now}) {
  final end = parseQuotaResetAt(resetAt);
  if (end == null) return null;
  final current = now ?? DateTime.now();
  var delta = _asUtc(end).difference(_asUtc(current));
  if (delta.isNegative) {
    return const QuotaResetParts(days: 0, hours: 0, minutes: 0);
  }
  final days = delta.inDays;
  delta -= Duration(days: days);
  final hours = delta.inHours;
  delta -= Duration(hours: hours);
  var minutes = delta.inMinutes;
  if (days == 0 && hours == 0 && minutes < 1) minutes = 1;
  return QuotaResetParts(days: days, hours: hours, minutes: minutes);
}
