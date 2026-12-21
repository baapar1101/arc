import 'package:flutter/services.dart';

/// Maps streaming dictation events onto one text field, the way an Android IME
/// uses composing text for partials and commit for finals.
class DictationEditor {
  String before = '';
  String after = '';
  String committed = '';
  String hypothesis = '';

  String get _spoken {
    if (committed.isEmpty) return hypothesis;
    if (hypothesis.isEmpty) return committed;
    return _join(committed, hypothesis);
  }

  String get text {
    final spoken = _spoken;
    final left = _needsSpace(before, spoken) ? '$before ' : before;
    final right = _needsSpace(spoken, after) ? ' $after' : after;
    return '$left$spoken$right';
  }

  int get cursor => before.length + _gapBefore + _spoken.length;

  TextRange get composing {
    if (hypothesis.isEmpty) return TextRange.empty;
    final spoken = _spoken;
    final start =
        before.length + _gapBefore + spoken.length - hypothesis.length;
    return TextRange(start: start, end: start + hypothesis.length);
  }

  TextEditingValue get value => TextEditingValue(
    text: text,
    selection: TextSelection.collapsed(offset: cursor),
    composing: composing,
  );

  int get _gapBefore => _needsSpace(before, _spoken) ? 1 : 0;

  void begin(TextEditingValue current) {
    final sel = current.selection;
    final start = sel.isValid
        ? sel.start.clamp(0, current.text.length)
        : current.text.length;
    final end = sel.isValid ? sel.end.clamp(0, current.text.length) : start;
    final from = start <= end ? start : end;
    final to = start <= end ? end : start;
    before = current.text.substring(0, from);
    after = current.text.substring(to);
    committed = '';
    hypothesis = '';
  }

  void onPartial(String text) {
    hypothesis = text;
  }

  void onFinal(String text) {
    if (text.isEmpty) {
      if (hypothesis.isNotEmpty) {
        committed = _join(committed, hypothesis);
        hypothesis = '';
      }
      return;
    }
    if (committed.isNotEmpty && text.startsWith(committed)) {
      committed = text;
      hypothesis = '';
      return;
    }
    committed = _join(committed, text);
    hypothesis = '';
  }

  void finish() {
    if (hypothesis.isNotEmpty) {
      committed = _join(committed, hypothesis);
      hypothesis = '';
    }
  }

  static bool _needsSpace(String left, String right) {
    if (left.isEmpty || right.isEmpty) return false;
    if (left.trimRight().length != left.length) return false;
    if (right.trimLeft().length != right.length) return false;
    return true;
  }

  static String _join(String a, String b) {
    if (a.isEmpty) return b;
    if (b.isEmpty) return a;
    if (a.endsWith(' ') || b.startsWith(' ')) return '$a$b';
    return '$a $b';
  }
}
