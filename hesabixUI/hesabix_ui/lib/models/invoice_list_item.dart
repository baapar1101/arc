import '../core/date_utils.dart';
import 'invoice_tag_ref.dart';

/// مدل سطر لیست فاکتورها برای استفاده در DataTableWidget
class InvoiceListItem {
  final int id;
  final String code;
  final String documentType;
  final String documentTypeName;
  final DateTime documentDate;
  final DateTime? registeredAt;
  final double? totalAmount;
  final String? currencyCode;
  final String? createdByName;
  final bool isProforma;
  final String? description;
  final String? taxStatus;
  final bool isInstallmentSale;
  final String? counterparty;
  final int? projectId;
  final String? projectName;
  /// برچسب‌های فاکتور
  final List<InvoiceTagRef> tags;
  final String? tagsDisplay;
  // فیلدهای سود
  final double? totalProfit;
  final double? totalProfitPercent;
  final double? grossProfit;
  final double? grossProfitPercent;
  final double? netProfit;
  final double? netProfitPercent;
  // مبلغ پرداخت‌شده و مبلغ باقی‌مانده فاکتور
  final double? paidAmount;
  final double? remainingAmount;

  const InvoiceListItem({
    required this.id,
    required this.code,
    required this.documentType,
    required this.documentTypeName,
    required this.documentDate,
    this.registeredAt,
    this.totalAmount,
    this.currencyCode,
    this.createdByName,
    required this.isProforma,
    this.description,
    this.taxStatus,
    required this.isInstallmentSale,
    this.counterparty,
    this.projectId,
    this.projectName,
    this.tags = const [],
    this.tagsDisplay,
    this.totalProfit,
    this.totalProfitPercent,
    this.grossProfit,
    this.grossProfitPercent,
    this.netProfit,
    this.netProfitPercent,
    this.paidAmount,
    this.remainingAmount,
  });

  factory InvoiceListItem.fromJson(Map<String, dynamic> json) {
    double? _toDouble(dynamic v) {
      if (v == null) return null;
      if (v is num) return v.toDouble();
      return double.tryParse(v.toString());
    }

    return InvoiceListItem(
      id: (json['id'] as num?)?.toInt() ?? 0,
      code: json['code']?.toString() ?? '',
      documentType: json['document_type']?.toString() ?? '',
      documentTypeName: json['document_type_name']?.toString() ?? json['document_type']?.toString() ?? '',
      documentDate: HesabixDateUtils.parseApiDate(
            json['document_date'],
            rawValue: json['document_date_raw'],
          ) ??
          DateTime.now(),
      registeredAt: HesabixDateUtils.parseApiDate(
        json['registered_at'],
        rawValue: json['registered_at_raw'],
      ),
      totalAmount: _toDouble(json['total_amount']),
      currencyCode: json['currency_code']?.toString(),
      createdByName: json['created_by_name']?.toString(),
      isProforma: json['is_proforma'] == true,
      description: json['description']?.toString(),
      taxStatus: json['tax_status']?.toString(),
      isInstallmentSale: json['is_installment_sale'] == true,
      counterparty: json['counterparty']?.toString(),
      projectId: () {
        final raw = json['project_id'];
        if (raw is int) return raw;
        if (raw is num) return raw.round();
        return int.tryParse(raw?.toString() ?? '');
      }(),
      projectName: json['project_name']?.toString(),
      tags: () {
        final raw = json['tags'];
        if (raw is! List) return const <InvoiceTagRef>[];
        return raw
            .whereType<Map<String, dynamic>>()
            .map(InvoiceTagRef.fromJson)
            .toList();
      }(),
      tagsDisplay: json['tags_display']?.toString(),
      totalProfit: _toDouble(json['total_profit']),
      totalProfitPercent: _toDouble(json['total_profit_percent']),
      grossProfit: _toDouble(json['gross_profit']),
      grossProfitPercent: _toDouble(json['gross_profit_percent']),
      netProfit: _toDouble(json['net_profit']),
      netProfitPercent: _toDouble(json['net_profit_percent']),
      paidAmount: _toDouble(json['paid_amount']),
      remainingAmount: _toDouble(json['remaining_amount']),
    );
  }
}


