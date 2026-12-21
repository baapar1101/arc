import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/models/invoice_line_item.dart';
import 'package:hesabix_ui/utils/invoice_form_auto_save.dart';

void main() {
  test('empty default form is not meaningful', () {
    expect(
      InvoiceFormAutoSave.hasMeaningfulContent({
        'v': 1,
        'lines': [
          {'quantity': 1, 'unit_price': 0},
        ],
      }),
      isFalse,
    );
  });

  test('product line makes the draft meaningful', () {
    expect(
      InvoiceFormAutoSave.hasMeaningfulContent({
        'v': 1,
        'lines': [
          {'product_id': 12, 'quantity': 2, 'unit_price': 1000},
        ],
      }),
      isTrue,
    );
  });

  test('line draft round-trips product and price', () {
    final original = InvoiceLineItem(
      productId: 7,
      productCode: 'P-7',
      productName: 'کالا',
      quantity: 3,
      unitPrice: 25000,
      unitPriceSource: 'manual',
      discountType: 'percent',
      discountValue: 10,
      taxRate: 9,
      warehouseId: 4,
      extraInfo: {'movement': 'out'},
    );
    final restored = InvoiceFormAutoSave.lineFromDraft(
      InvoiceFormAutoSave.lineToDraft(original),
    );
    expect(restored.productId, 7);
    expect(restored.productCode, 'P-7');
    expect(restored.quantity, 3);
    expect(restored.unitPrice, 25000);
    expect(restored.discountValue, 10);
    expect(restored.taxRate, 9);
    expect(restored.warehouseId, 4);
    expect(restored.extraInfo?['movement'], 'out');
  });
}
