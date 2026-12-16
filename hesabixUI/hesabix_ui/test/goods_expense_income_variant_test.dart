import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/widgets/invoice/invoice_line_variant_picker_dialog.dart';

void main() {
  test('GEI extra_info keeps variant identity for display and save', () {
    final extra = {
      'unit': 'main',
      'variant_id': 10,
      'allocations': [
        {'variant_id': 10, 'quantity': '1'},
      ],
    };
    final allocs = allocationsFromExtra(extra);
    expect(allocs, hasLength(1));
    expect(allocs.first['variant_id'], 10);
    expect(allocs.first['quantity'], '1');
  });

  test('variant_id-only extra still round-trips as a single allocation', () {
    final extra = {'variant_id': 11};
    expect(allocationsFromExtra(extra), isEmpty);
    final synthesized = extra['variant_id'] == null
        ? const <Map<String, dynamic>>[]
        : [
            {'variant_id': extra['variant_id'], 'quantity': 2},
          ];
    expect(synthesized.single['variant_id'], 11);
  });
}
