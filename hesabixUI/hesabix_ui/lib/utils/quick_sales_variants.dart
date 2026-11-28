import '../models/invoice_line_item.dart';

int? quickSaleVariantId(InvoiceLineItem item) =>
    (item.extraInfo?['variant_id'] as num?)?.toInt();

String quickSaleVariantLabel(String name, String? title) =>
    title == null || title.isEmpty ? name : '$name — $title';

String quickSaleCartLabel(InvoiceLineItem item) => quickSaleVariantLabel(
  item.productName ?? 'نامشخص',
  item.extraInfo?['quick_sale_variant_title']?.toString(),
);

String quickSaleLookupLabel(Map<String, dynamic> match) =>
    quickSaleVariantLabel(
      match['name']?.toString() ?? 'نامشخص',
      (match['variant_title'] ?? match['serial'])?.toString(),
    );

List<Map<String, dynamic>> quickSaleVariantAllocations(InvoiceLineItem item) {
  final variantId = quickSaleVariantId(item);
  return [
    if (variantId != null) {'variant_id': variantId, 'quantity': item.quantity},
  ];
}

bool quickSaleSameVariantLine(InvoiceLineItem existing, InvoiceLineItem next) =>
    existing.productId == next.productId &&
    quickSaleVariantId(existing) == quickSaleVariantId(next) &&
    existing.warehouseId == next.warehouseId &&
    existing.unitPrice == next.unitPrice &&
    existing.unitPriceSource == next.unitPriceSource &&
    existing.discountType == next.discountType &&
    existing.discountValue == next.discountValue &&
    existing.taxRate == next.taxRate &&
    existing.description == next.description;
