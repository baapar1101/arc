/// سیاست نمایش و ثبت پیشنهادهای جست‌وجوی کالا در فیلدهای واکنش‌گرا.
///
/// منوی پیشنهاد فقط پس از ورود متن باز می‌شود. در فروش سریع، Enter پیشنهاد
/// انتخاب‌شده با صفحه‌کلید یا جست‌وجوی متن فعلی را ثبت می‌کند.
bool shouldShowProductSearchSuggestions(String input) =>
    input.trim().isNotEmpty;

enum QuickSalesProductSearchSubmitAction {
  selectSuggestion,
  searchField,
  waitForSuggestionSelection,
}

QuickSalesProductSearchSubmitAction resolveQuickSalesProductSearchSubmitAction({
  required String input,
  required String loadedQuery,
  required int suggestionCount,
  required bool navigatedByKeyboard,
}) {
  final normalizedInput = input.trim();
  if (normalizedInput.isEmpty) {
    return QuickSalesProductSearchSubmitAction.waitForSuggestionSelection;
  }

  final suggestionsBelongToInput =
      suggestionCount > 0 && loadedQuery.trim() == normalizedInput;
  if (suggestionsBelongToInput && navigatedByKeyboard) {
    return QuickSalesProductSearchSubmitAction.selectSuggestion;
  }

  return QuickSalesProductSearchSubmitAction.searchField;
}
