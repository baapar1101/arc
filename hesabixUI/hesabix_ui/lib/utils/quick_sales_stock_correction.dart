const quickSalesStockShortageCodes = {
  'INSUFFICIENT_STOCK',
  'VARIANT_INSUFFICIENT_STOCK',
};

List<Map<String, dynamic>> quickSalesStockShortages(
  Object? code,
  Object? details,
) {
  if (!quickSalesStockShortageCodes.contains(code) || details is! Map) {
    return const [];
  }
  final rows = details['shortages'];
  return rows is List
      ? rows
            .whereType<Map>()
            .map((row) => Map<String, dynamic>.from(row))
            .toList()
      : const [];
}

String quickSalesShortageLabel(Map<String, dynamic> item) {
  final product = item['product_name'] ?? 'کالا';
  final variant = item['variant_title'] ?? item['variant_id'];
  return variant == null ? '$product' : '$product — $variant';
}
