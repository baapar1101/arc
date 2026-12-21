import 'package:flutter_test/flutter_test.dart';
import 'package:ion/workspace/quota_reset.dart';

void main() {
  test('formats a reset that is more than one day away', () {
    final now = DateTime.utc(2026, 12, 19, 10, 0);
    final reset = DateTime.utc(2026, 12, 21, 17, 20);
    final parts = quotaResetParts(reset.toIso8601String(), now: now);
    expect(parts, isNotNull);
    expect(parts!.days, 2);
    expect(parts.hours, 7);
    expect(parts.minutes, 20);
  });

  test('formats a reset that is only hours away', () {
    final now = DateTime.utc(2026, 12, 19, 10, 0);
    final reset = DateTime.utc(2026, 12, 19, 17, 20);
    final parts = quotaResetParts(reset.toIso8601String(), now: now);
    expect(parts, isNotNull);
    expect(parts!.days, 0);
    expect(parts.hours, 7);
    expect(parts.minutes, 20);
  });

  test('accepts an offset timestamp against utc now', () {
    final now = DateTime.utc(2026, 12, 19, 10, 0);
    final parts = quotaResetParts('2026-12-19T17:20:00+03:30', now: now);
    expect(parts, isNotNull);
    expect(parts!.days, 0);
    expect(parts.hours, 3);
    expect(parts.minutes, 50);
  });
}
