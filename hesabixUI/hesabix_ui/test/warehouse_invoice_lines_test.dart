import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/utils/warehouse_invoice_lines.dart';

void main() {
  test('extract copies track_inventory from invoice product lines', () {
    final lines = extractWarehouseLinesFromInvoice(
      {
        'product_lines': [
          {
            'id': 11,
            'product_id': 2,
            'product_name': 'Untracked',
            'quantity': 5,
            'track_inventory': false,
          },
        ],
      },
      'receipt',
    );

    expect(lines, hasLength(1));
    expect(lines.first['track_inventory'], isFalse);
    expect(warehouseInvoiceLineTracksInventory(lines.first), isFalse);
  });

  test('missing track_inventory stays trackable for older invoice payloads', () {
    final lines = extractWarehouseLinesFromInvoice(
      {
        'product_lines': [
          {
            'id': 12,
            'product_id': 1,
            'product_name': 'Tracked',
            'quantity': 3,
          },
        ],
      },
      'issue',
    );

    expect(warehouseInvoiceLineTracksInventory(lines.first), isTrue);
    expect(trackableWarehouseInvoiceLines(lines), hasLength(1));
  });

  test('untracked invoice lines are excluded from warehouse remittance lines', () {
    final extracted = extractWarehouseLinesFromInvoice(
      {
        'product_lines': [
          {
            'id': 21,
            'product_id': 1,
            'quantity': 1,
            'track_inventory': true,
          },
          {
            'id': 22,
            'product_id': 2,
            'quantity': 5,
            'track_inventory': false,
          },
        ],
      },
      'receipt',
    );

    final trackable = trackableWarehouseInvoiceLines(extracted);
    expect(trackable, hasLength(1));
    expect(trackable.first['product_id'], 1);
    expect(warehouseInvoiceLinesHaveRemaining(trackable), isTrue);
  });
}
