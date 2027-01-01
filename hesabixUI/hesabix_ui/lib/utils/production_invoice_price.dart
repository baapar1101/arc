/// Display helpers for production invoice finished-good prices.
library;

num productionLineNumber(dynamic value) {
  if (value is num) return value;
  if (value == null) return 0;
  return num.tryParse(value.toString()) ?? 0;
}

/// Finished goods keep a blank unit price when only [cost_price] was stored.
/// Materials and ordinary invoice lines keep their own unit price.
num productionDisplayUnitPrice(Map<String, dynamic>? extraInfo) {
  final info = extraInfo ?? const <String, dynamic>{};
  final unitPrice = productionLineNumber(info['unit_price']);
  if (unitPrice > 0) return unitPrice;
  if (info['movement']?.toString() != 'in') return unitPrice;
  final costPrice = productionLineNumber(info['cost_price']);
  return costPrice > 0 ? costPrice : unitPrice;
}

num productionDisplayLineTotal({
  required Map<String, dynamic>? extraInfo,
  required num quantity,
  required num unitPrice,
}) {
  final info = extraInfo ?? const <String, dynamic>{};
  final lineTotal = productionLineNumber(info['line_total']);
  if (lineTotal > 0) return lineTotal;
  if (unitPrice <= 0 || quantity <= 0) return lineTotal;
  final discount = productionLineNumber(info['line_discount']);
  final tax = productionLineNumber(info['tax_amount']);
  return quantity * unitPrice - discount + tax;
}
