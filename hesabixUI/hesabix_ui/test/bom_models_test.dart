import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/models/bom_models.dart';

void main() {
  test('BomItem keeps product name and code from the API payload', () {
    final item = BomItem.fromJson({
      'line_no': 1,
      'component_product_id': 12,
      'component_product_name': 'آرد',
      'component_product_code': 'P-12',
      'component_product_main_unit': 'کیلوگرم',
      'component_product_secondary_unit': 'گرم',
      'qty_per': 2,
    });

    expect(item.componentProductName, 'آرد');
    expect(item.componentProductCode, 'P-12');
    expect(item.componentProductMainUnit, 'کیلوگرم');
    expect(
      bomEditorSelectedProduct(
        productId: item.componentProductId,
        name: item.componentProductName,
        code: item.componentProductCode,
        mainUnit: item.componentProductMainUnit,
        secondaryUnit: item.componentProductSecondaryUnit,
      ),
      {
        'id': 12,
        'name': 'آرد',
        'code': 'P-12',
        'main_unit': 'کیلوگرم',
        'secondary_unit': 'گرم',
      },
    );
  });

  test('BomOutput keeps product name when reopening a saved formula', () {
    final output = BomOutput.fromJson({
      'line_no': 1,
      'output_product_id': 7,
      'output_product_name': 'نان',
      'output_product_code': 'P-7',
      'output_product_main_unit': 'عدد',
      'ratio': 1,
    });

    expect(output.outputProductName, 'نان');
    expect(output.mainUnit, 'عدد');
    expect(
      bomEditorSelectedProduct(
        productId: output.outputProductId,
        name: output.outputProductName,
        code: output.outputProductCode,
        mainUnit: output.mainUnit,
      ),
      {
        'id': 7,
        'name': 'نان',
        'code': 'P-7',
        'main_unit': 'عدد',
      },
    );
  });

  test('saved formula lines without a name still keep the product id for lookup', () {
    expect(
      bomEditorSelectedProduct(productId: 15),
      {'id': 15},
    );
    expect(bomEditorSelectedProduct(productId: -1), isNull);
  });

  test('BomExplosionItem reads unit cost from the explosion payload', () {
    final item = BomExplosionItem.fromJson({
      'component_product_id': 12,
      'required_qty': 3,
      'unit_cost': 1500,
    });

    expect(item.unitCost, 1500);
  });
}
