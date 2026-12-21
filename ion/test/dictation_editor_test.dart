import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ion/voice/dictation_editor.dart';

void main() {
  test('partials stay composing until a final commits them', () {
    final editor = DictationEditor()
      ..begin(
        const TextEditingValue(
          text: 'پیش ',
          selection: TextSelection.collapsed(offset: 4),
        ),
      );
    editor.onPartial('سلام');
    expect(editor.text, 'پیش سلام');
    expect(editor.composing, const TextRange(start: 4, end: 8));
    editor.onFinal('سلام');
    expect(editor.text, 'پیش سلام');
    expect(editor.composing, TextRange.empty);
    editor.onPartial('خوبی');
    expect(editor.text, 'پیش سلام خوبی');
    expect(editor.composing, const TextRange(start: 9, end: 13));
    editor.onFinal('خوبی');
    expect(editor.text, 'پیش سلام خوبی');
  });

  test('empty final keeps the last partial instead of wiping it', () {
    final editor = DictationEditor()..begin(TextEditingValue.empty);
    editor.onPartial('نیمه‌کاره');
    editor.onFinal('');
    expect(editor.text, 'نیمه‌کاره');
    expect(editor.composing, TextRange.empty);
  });

  test('a snapshot final replaces the dictation region', () {
    final editor = DictationEditor()..begin(TextEditingValue.empty);
    editor.onFinal('یک');
    editor.onFinal('یک دو');
    expect(editor.text, 'یک دو');
  });

  test('finish commits a hanging partial', () {
    final editor = DictationEditor()..begin(TextEditingValue.empty);
    editor.onPartial('آخر');
    editor.finish();
    expect(editor.text, 'آخر');
    expect(editor.composing, TextRange.empty);
  });

  test('replaces the current selection', () {
    final editor = DictationEditor()
      ..begin(
        const TextEditingValue(
          text: 'abc',
          selection: TextSelection(baseOffset: 1, extentOffset: 2),
        ),
      );
    editor.onFinal('X');
    expect(editor.text, 'a X c');
  });

  test('typed text stays and dictation continues after it', () {
    final editor = DictationEditor()
      ..begin(
        const TextEditingValue(
          text: 'سلام',
          selection: TextSelection.collapsed(offset: 4),
        ),
      );
    editor.onPartial('خوبی');
    expect(editor.text, 'سلام خوبی');
    editor.onFinal('خوبی');
    expect(editor.text, 'سلام خوبی');
  });

  test('dictation inserts at the cursor inside existing text', () {
    final editor = DictationEditor()
      ..begin(
        const TextEditingValue(
          text: 'اول آخر',
          selection: TextSelection.collapsed(offset: 3),
        ),
      );
    editor.onFinal('وسط');
    expect(editor.text, 'اول وسط آخر');
  });
}
