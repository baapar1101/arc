import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/utils/product_search_overlay_policy.dart';

void main() {
  group('product search suggestion visibility', () {
    test('does not show suggestions for an empty or whitespace-only field', () {
      expect(shouldShowProductSearchSuggestions(''), isFalse);
      expect(shouldShowProductSearchSuggestions('   '), isFalse);
    });

    test('shows suggestions after the user types a query', () {
      expect(shouldShowProductSearchSuggestions('کالا'), isTrue);
      expect(shouldShowProductSearchSuggestions('  626015  '), isTrue);
    });
  });

  group('quick sales Enter behavior', () {
    test('searches the field when fast barcode suggestions are not loaded', () {
      expect(
        resolveQuickSalesProductSearchSubmitAction(
          input: '6260151234567',
          loadedQuery: '',
          suggestionCount: 0,
          navigatedByKeyboard: false,
        ),
        QuickSalesProductSearchSubmitAction.searchField,
      );
    });

    test(
      'rapid scanner Enter ignores the highlighted row for a previous query',
      () {
        expect(
          resolveQuickSalesProductSearchSubmitAction(
            input: '6260151234567',
            loadedQuery: '626015123456',
            suggestionCount: 3,
            navigatedByKeyboard: true,
          ),
          QuickSalesProductSearchSubmitAction.searchField,
        );
      },
    );

    test('commits the highlighted row after keyboard navigation', () {
      expect(
        resolveQuickSalesProductSearchSubmitAction(
          input: 'شیر',
          loadedQuery: 'شیر',
          suggestionCount: 4,
          navigatedByKeyboard: true,
        ),
        QuickSalesProductSearchSubmitAction.selectSuggestion,
      );
    });

    test('checks exact matches even with a single current suggestion', () {
      expect(
        resolveQuickSalesProductSearchSubmitAction(
          input: 'شیر کم چرب',
          loadedQuery: 'شیر کم چرب',
          suggestionCount: 1,
          navigatedByKeyboard: false,
        ),
        QuickSalesProductSearchSubmitAction.searchField,
      );
    });

    test('checks exact matches when several suggestions are visible', () {
      expect(
        resolveQuickSalesProductSearchSubmitAction(
          input: 'شیر',
          loadedQuery: 'شیر',
          suggestionCount: 4,
          navigatedByKeyboard: false,
        ),
        QuickSalesProductSearchSubmitAction.searchField,
      );
    });

    test('does not select suggestions from stale search results', () {
      expect(
        resolveQuickSalesProductSearchSubmitAction(
          input: 'شیر کم چرب',
          loadedQuery: 'شیر',
          suggestionCount: 4,
          navigatedByKeyboard: true,
        ),
        QuickSalesProductSearchSubmitAction.searchField,
      );
    });

    test('ignores Enter with an empty search field', () {
      expect(
        resolveQuickSalesProductSearchSubmitAction(
          input: '   ',
          loadedQuery: '',
          suggestionCount: 0,
          navigatedByKeyboard: false,
        ),
        QuickSalesProductSearchSubmitAction.waitForSuggestionSelection,
      );
    });
  });
}
