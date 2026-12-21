import 'package:flutter_test/flutter_test.dart';
import 'package:ion/voice/dictation_locale.dart';

void main() {
  test('maps app locale to dictation language', () {
    expect(dictationBcp47('fa'), 'fa-IR');
    expect(dictationBcp47('en'), 'en-US');
  });
}