import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/utils/production_invoice_price.dart';

void main() {
  test('finished-good display uses production cost when unit price is blank', () {
    final extra = {
      'movement': 'in',
      'unit_price': 0,
      'cost_price': 143048.75,
      'line_total': 0,
    };

    final unitPrice = productionDisplayUnitPrice(extra);
    expect(unitPrice, 143048.75);
    expect(
      productionDisplayLineTotal(
        extraInfo: extra,
        quantity: 60,
        unitPrice: unitPrice,
      ),
      8582925,
    );
  });

  test('material lines keep a zero unit price', () {
    expect(
      productionDisplayUnitPrice({
        'movement': 'out',
        'unit_price': 0,
        'cost_price': 195000,
      }),
      0,
    );
  });

  test('a manually entered finished-good price is kept', () {
    expect(
      productionDisplayUnitPrice({
        'movement': 'in',
        'unit_price': 150000,
        'cost_price': 143048.75,
      }),
      150000,
    );
  });
}
