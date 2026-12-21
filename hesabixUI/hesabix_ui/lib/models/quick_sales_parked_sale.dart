import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

import '../core/date_utils.dart';
import 'customer_model.dart';
import 'invoice_line_item.dart';
import 'invoice_transaction.dart';
import 'quick_sales_change_resolution.dart';

/// یک فروش باز در صندوق فروش سریع (Park / Hold).
///
/// سبد فعال در state صفحه است؛ این مدل برای سبدهای دیگر و برای ماندگاری محلی است.
class QuickSalesParkedSale {
  static final RegExp _requestIdPattern = RegExp(
    r'^[A-Za-z0-9._:-]{16,160}$',
  );

  final String id;
  final DateTime createdAt;
  final DateTime updatedAt;
  final Customer? customer;
  final List<InvoiceLineItem> cartItems;
  final List<InvoiceTransaction> payments;
  final bool cashFollowsTotal;
  final bool applyCustomerBalance;
  final String? cashRegisterId;
  final int? warehouseId;
  final DateTime documentDate;
  final String documentDescription;
  final String globalDiscountType;
  final String globalDiscountValue;
  final bool autoCreatePaymentDocument;
  final bool shareOnlinePaymentEnabled;
  final int? shareGatewayId;
  final bool shareSendSms;
  final bool shareSendEmail;
  final bool shareViaNativeShare;
  final int shareExpiryHours;
  final int itemCount;
  final num totalAmount;
  final QuickSalesChangeResolution? changeResolution;

  const QuickSalesParkedSale({
    required this.id,
    required this.createdAt,
    required this.updatedAt,
    this.customer,
    this.cartItems = const [],
    this.payments = const [],
    this.cashFollowsTotal = true,
    this.applyCustomerBalance = false,
    this.cashRegisterId,
    this.warehouseId,
    required this.documentDate,
    this.documentDescription = '',
    this.globalDiscountType = 'percent',
    this.globalDiscountValue = '',
    this.autoCreatePaymentDocument = true,
    this.shareOnlinePaymentEnabled = true,
    this.shareGatewayId,
    this.shareSendSms = true,
    this.shareSendEmail = false,
    this.shareViaNativeShare = true,
    this.shareExpiryHours = 168,
    this.itemCount = 0,
    this.totalAmount = 0,
    this.changeResolution,
  });

  static String newId() => const Uuid().v4();

  /// Keeps locally persisted sale IDs compatible with the quick-sales API.
  static bool isValidRequestId(Object? value) {
    final requestId = value?.toString().trim() ?? '';
    return _requestIdPattern.hasMatch(requestId);
  }

  /// Migrates a missing or legacy local ID without dropping the saved basket.
  static String normalizeRequestId(Object? value) {
    final requestId = value?.toString().trim() ?? '';
    return isValidRequestId(requestId) ? requestId : newId();
  }

  bool isBlank({int? anonymousCustomerId}) {
    final isAnon =
        customer == null ||
        (anonymousCustomerId != null && customer!.id == anonymousCustomerId);
    return cartItems.isEmpty &&
        isAnon &&
        documentDescription.trim().isEmpty &&
        globalDiscountValue.trim().isEmpty &&
        !_hasCustomPayments;
  }

  bool get _hasCustomPayments {
    if (payments.isEmpty) return false;
    if (cashFollowsTotal &&
        payments.length == 1 &&
        payments.first.type == TransactionType.cashRegister) {
      return false;
    }
    return true;
  }

  QuickSalesParkedSale copyWith({
    DateTime? updatedAt,
    Customer? customer,
    List<InvoiceLineItem>? cartItems,
    List<InvoiceTransaction>? payments,
    bool? cashFollowsTotal,
    bool? applyCustomerBalance,
    String? cashRegisterId,
    int? warehouseId,
    DateTime? documentDate,
    String? documentDescription,
    String? globalDiscountType,
    String? globalDiscountValue,
    bool? autoCreatePaymentDocument,
    bool? shareOnlinePaymentEnabled,
    int? shareGatewayId,
    bool? shareSendSms,
    bool? shareSendEmail,
    bool? shareViaNativeShare,
    int? shareExpiryHours,
    int? itemCount,
    num? totalAmount,
    QuickSalesChangeResolution? changeResolution,
    bool clearChangeResolution = false,
  }) {
    return QuickSalesParkedSale(
      id: id,
      createdAt: createdAt,
      updatedAt: updatedAt ?? this.updatedAt,
      customer: customer ?? this.customer,
      cartItems: cartItems ?? this.cartItems,
      payments: payments ?? this.payments,
      cashFollowsTotal: cashFollowsTotal ?? this.cashFollowsTotal,
      applyCustomerBalance: applyCustomerBalance ?? this.applyCustomerBalance,
      cashRegisterId: cashRegisterId ?? this.cashRegisterId,
      warehouseId: warehouseId ?? this.warehouseId,
      documentDate: documentDate ?? this.documentDate,
      documentDescription: documentDescription ?? this.documentDescription,
      globalDiscountType: globalDiscountType ?? this.globalDiscountType,
      globalDiscountValue: globalDiscountValue ?? this.globalDiscountValue,
      autoCreatePaymentDocument:
          autoCreatePaymentDocument ?? this.autoCreatePaymentDocument,
      shareOnlinePaymentEnabled:
          shareOnlinePaymentEnabled ?? this.shareOnlinePaymentEnabled,
      shareGatewayId: shareGatewayId ?? this.shareGatewayId,
      shareSendSms: shareSendSms ?? this.shareSendSms,
      shareSendEmail: shareSendEmail ?? this.shareSendEmail,
      shareViaNativeShare: shareViaNativeShare ?? this.shareViaNativeShare,
      shareExpiryHours: shareExpiryHours ?? this.shareExpiryHours,
      itemCount: itemCount ?? this.itemCount,
      totalAmount: totalAmount ?? this.totalAmount,
      changeResolution: clearChangeResolution
          ? null
          : changeResolution ?? this.changeResolution,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'created_at': createdAt.toIso8601String(),
      'updated_at': updatedAt.toIso8601String(),
      'customer': customer?.toJson(),
      'cart_items': cartItems.map(encodeLine).toList(),
      'payments': payments.map((p) => p.toJson()).toList(),
      'cash_follows_total': cashFollowsTotal,
      'apply_customer_balance': applyCustomerBalance,
      'cash_register_id': cashRegisterId,
      'warehouse_id': warehouseId,
      'document_date': documentDate.toIso8601String(),
      'document_description': documentDescription,
      'global_discount_type': globalDiscountType,
      'global_discount_value': globalDiscountValue,
      'auto_create_payment_document': autoCreatePaymentDocument,
      'share_online_payment_enabled': shareOnlinePaymentEnabled,
      'share_gateway_id': shareGatewayId,
      'share_send_sms': shareSendSms,
      'share_send_email': shareSendEmail,
      'share_via_native_share': shareViaNativeShare,
      'share_expiry_hours': shareExpiryHours,
      'item_count': itemCount,
      'total_amount': totalAmount,
      if (changeResolution != null)
        'change_resolution': changeResolution!.toJson(),
    };
  }

  factory QuickSalesParkedSale.fromJson(Map<String, dynamic> json) {
    final itemsRaw = json['cart_items'];
    final items = <InvoiceLineItem>[];
    if (itemsRaw is List) {
      for (final raw in itemsRaw) {
        if (raw is Map) {
          items.add(decodeLine(Map<String, dynamic>.from(raw)));
        }
      }
    }

    final payments = <InvoiceTransaction>[];
    final paymentsRaw = json['payments'];
    if (paymentsRaw is List) {
      for (final raw in paymentsRaw) {
        if (raw is Map) {
          try {
            payments.add(
              InvoiceTransaction.fromJson(Map<String, dynamic>.from(raw)),
            );
          } catch (_) {}
        }
      }
    } else {
      final paymentRaw = json['payment'];
      if (paymentRaw is Map) {
        try {
          payments.add(
            InvoiceTransaction.fromJson(Map<String, dynamic>.from(paymentRaw)),
          );
        } catch (_) {}
      }
    }

    return QuickSalesParkedSale(
      id: normalizeRequestId(json['id']),
      createdAt:
          DateTime.tryParse(json['created_at']?.toString() ?? '') ??
          DateTime.now(),
      updatedAt:
          DateTime.tryParse(json['updated_at']?.toString() ?? '') ??
          DateTime.now(),
      customer: _customerFromJson(json['customer']),
      cartItems: items,
      payments: payments,
      cashFollowsTotal:
          json['cash_follows_total'] != false && (payments.length <= 1),
      applyCustomerBalance: json['apply_customer_balance'] == true,
      cashRegisterId: json['cash_register_id']?.toString(),
      warehouseId: _asInt(json['warehouse_id']),
      documentDate:
          HesabixDateUtils.parseApiDate(
            json['document_date'],
            rawValue: json['document_date_raw'],
          ) ??
          DateTime.now(),
      documentDescription: json['document_description']?.toString() ?? '',
      globalDiscountType: json['global_discount_type']?.toString() ?? 'percent',
      globalDiscountValue: json['global_discount_value']?.toString() ?? '',
      autoCreatePaymentDocument: json['auto_create_payment_document'] != false,
      shareOnlinePaymentEnabled: json['share_online_payment_enabled'] != false,
      shareGatewayId: _asInt(json['share_gateway_id']),
      shareSendSms: json['share_send_sms'] == true,
      shareSendEmail: json['share_send_email'] == true,
      shareViaNativeShare: json['share_via_native_share'] != false,
      shareExpiryHours: _asInt(json['share_expiry_hours']) ?? 168,
      itemCount: _asInt(json['item_count']) ?? items.length,
      totalAmount: _asNum(json['total_amount']) ?? 0,
      changeResolution: json['change_resolution'] is Map
          ? QuickSalesChangeResolution.fromJson(
              Map<String, dynamic>.from(json['change_resolution'] as Map),
            )
          : null,
    );
  }

  /// بازسازی سبد محلی از payload جاب فروش سریع که روی سرور ناموفق مانده است.
  static QuickSalesParkedSale? fromInvoiceJobPayload({
    required String requestId,
    required Map<String, dynamic> payload,
  }) {
    final linesRaw = payload['lines'];
    if (linesRaw is! List || linesRaw.isEmpty) return null;

    final extra = payload['extra_info'] is Map
        ? Map<String, dynamic>.from(payload['extra_info'] as Map)
        : <String, dynamic>{};
    final items = <InvoiceLineItem>[];
    num total = 0;
    for (final raw in linesRaw) {
      if (raw is! Map) continue;
      final line = Map<String, dynamic>.from(raw);
      final lineExtra = line['extra_info'] is Map
          ? Map<String, dynamic>.from(line['extra_info'] as Map)
          : <String, dynamic>{};
      final qty = _asNum(line['quantity']) ?? 1;
      final price = _asNum(line['unit_price']) ?? _asNum(lineExtra['unit_price']) ?? 0;
      final warehouseId =
          _asInt(line['warehouse_id']) ??
          _asInt(lineExtra['warehouse_id']) ??
          _asInt(extra['warehouse_id']);
      items.add(
        InvoiceLineItem(
          productId: _asInt(line['product_id']),
          productName: line['product_name']?.toString() ??
              lineExtra['product_name']?.toString(),
          productCode: line['product_code']?.toString() ??
              lineExtra['product_code']?.toString(),
          quantity: qty,
          unitPrice: price,
          unitPriceSource:
              line['unit_price_source']?.toString() ??
              lineExtra['unit_price_source']?.toString() ??
              'base',
          discountType:
              line['discount_type']?.toString() ??
              lineExtra['discount_type']?.toString() ??
              'amount',
          discountValue:
              _asNum(line['discount_value']) ??
              _asNum(lineExtra['discount_value']) ??
              0,
          taxRate: _asNum(line['tax_rate']) ?? _asNum(lineExtra['tax_rate']) ?? 0,
          warehouseId: warehouseId,
          extraInfo: lineExtra.isEmpty ? null : lineExtra,
          trackInventory: line['track_inventory'] == true ||
              lineExtra['inventory_tracked'] == true,
        ),
      );
      total += qty * price;
    }
    if (items.isEmpty) return null;

    final payments = <InvoiceTransaction>[];
    final paymentsRaw = payload['payments'];
    if (paymentsRaw is List) {
      for (final raw in paymentsRaw) {
        if (raw is! Map) continue;
        final row = Map<String, dynamic>.from(raw);
        final amount = _asNum(row['amount']);
        if (amount == null) continue;
        final type =
            TransactionType.fromValue(row['type']?.toString() ?? '') ??
            TransactionType.cashRegister;
        payments.add(
          InvoiceTransaction(
            id: const Uuid().v4(),
            type: type,
            cashRegisterId: row['cash_register_id']?.toString(),
            cashRegisterName: row['cash_register_name']?.toString(),
            bankId: row['bank_id']?.toString(),
            bankName: row['bank_name']?.toString(),
            pettyCashId: row['petty_cash_id']?.toString(),
            pettyCashName: row['petty_cash_name']?.toString(),
            amount: amount,
            transactionDate:
                DateTime.tryParse(row['transaction_date']?.toString() ?? '') ??
                DateTime.now(),
          ),
        );
      }
    }

    final totals = extra['totals'];
    final net = totals is Map ? (_asNum(totals['net']) ?? total) : total;
    return QuickSalesParkedSale(
      id: normalizeRequestId(requestId),
      createdAt: DateTime.now(),
      updatedAt: DateTime.now(),
      cartItems: items,
      payments: payments,
      cashFollowsTotal: payments.length <= 1,
      warehouseId: _asInt(extra['warehouse_id']),
      documentDate:
          HesabixDateUtils.parseApiDate(payload['document_date']) ??
          DateTime.now(),
      autoCreatePaymentDocument: extra['auto_create_payment_document'] != false,
      itemCount: items.length,
      totalAmount: net,
    );
  }

  static InvoiceLineItem cloneLine(InvoiceLineItem item) =>
      decodeLine(encodeLine(item));

  static Map<String, dynamic> encodeLine(InvoiceLineItem item) {
    final map = <String, dynamic>{
      'line_key': item.lineKey,
      'product_id': item.productId,
      'product_code': item.productCode,
      'product_name': item.productName,
      'main_unit': item.mainUnit,
      'secondary_unit': item.secondaryUnit,
      'unit_conversion_factor': item.unitConversionFactor,
      'selected_unit': item.selectedUnit,
      'quantity': item.quantity,
      'unit_price_source': item.unitPriceSource,
      'unit_price': item.unitPrice,
      'base_sales_price_main_unit': item.baseSalesPriceMainUnit,
      'base_purchase_price_main_unit': item.basePurchasePriceMainUnit,
      'sales_price_fx_main_unit': item.salesPriceFxMainUnit,
      'purchase_price_fx_main_unit': item.purchasePriceFxMainUnit,
      'price_fx_currency_id': item.priceFxCurrencyId,
      'discount_type': item.discountType,
      'discount_value': item.discountValue,
      'tax_rate': item.taxRate,
      'min_order_qty': item.minOrderQty,
      'track_inventory': item.trackInventory,
      'warehouse_id': item.warehouseId,
      'description': item.description,
      'selected_instance_ids': item.selectedInstanceIds,
      'extra_info': item.extraInfo,
    };
    return Map<String, dynamic>.from(_jsonSafe(map) as Map? ?? map);
  }

  static InvoiceLineItem decodeLine(Map<String, dynamic> json) {
    final extraRaw = json['extra_info'];
    Map<String, dynamic>? extra;
    if (extraRaw is Map) {
      extra = Map<String, dynamic>.from(extraRaw);
    }
    final instanceRaw = json['selected_instance_ids'];
    List<int>? instances;
    if (instanceRaw is List) {
      instances = instanceRaw.map(_asInt).whereType<int>().toList();
    }
    return InvoiceLineItem(
      lineKey: json['line_key']?.toString(),
      productId: _asInt(json['product_id']),
      productCode: json['product_code']?.toString(),
      productName: json['product_name']?.toString(),
      mainUnit: json['main_unit']?.toString(),
      secondaryUnit: json['secondary_unit']?.toString(),
      unitConversionFactor: _asNum(json['unit_conversion_factor']),
      selectedUnit: json['selected_unit']?.toString(),
      quantity: _asNum(json['quantity']) ?? 1,
      unitPriceSource: json['unit_price_source']?.toString() ?? 'base',
      unitPrice: _asNum(json['unit_price']) ?? 0,
      discountType: json['discount_type']?.toString() ?? 'percent',
      discountValue: _asNum(json['discount_value']) ?? 0,
      taxRate: _asNum(json['tax_rate']) ?? 0,
      baseSalesPriceMainUnit: _asNum(json['base_sales_price_main_unit']),
      basePurchasePriceMainUnit: _asNum(json['base_purchase_price_main_unit']),
      salesPriceFxMainUnit: _asNum(json['sales_price_fx_main_unit']),
      purchasePriceFxMainUnit: _asNum(json['purchase_price_fx_main_unit']),
      priceFxCurrencyId: _asInt(json['price_fx_currency_id']),
      minOrderQty: _asInt(json['min_order_qty']),
      trackInventory: json['track_inventory'] == true,
      warehouseId: _asInt(json['warehouse_id']),
      description: json['description']?.toString(),
      selectedInstanceIds: instances,
      extraInfo: extra,
    );
  }
}

class QuickSalesParkedSalesBundle {
  static const int version = 1;

  final String activeId;
  final List<QuickSalesParkedSale> sales;

  const QuickSalesParkedSalesBundle({
    required this.activeId,
    required this.sales,
  });

  /// فروش ثبت‌شده را می‌بندد، فروش‌های پارک‌شدهٔ واقعی را نگه می‌دارد و
  /// یک فروش خالی تازه را فعال می‌کند.
  QuickSalesParkedSalesBundle afterCompletedActiveSale({
    required QuickSalesParkedSale blankSale,
    int? anonymousCustomerId,
  }) {
    final remainingSales =
        sales
            .where(
              (sale) =>
                  sale.id != activeId &&
                  !sale.isBlank(anonymousCustomerId: anonymousCustomerId),
            )
            .toList()
          ..add(blankSale);
    return QuickSalesParkedSalesBundle(
      activeId: blankSale.id,
      sales: remainingSales,
    );
  }

  Map<String, dynamic> toJson() => {
    'version': version,
    'active_id': activeId,
    'sales': sales.map((s) => s.toJson()).toList(),
  };

  static QuickSalesParkedSalesBundle? tryParse(Object? decoded) {
    if (decoded is! Map) return null;
    final json = Map<String, dynamic>.from(decoded);
    if (_asInt(json['version']) != version) return null;
    final rawSales = json['sales'];
    if (rawSales is! List || rawSales.isEmpty) return null;
    final storedActiveId = json['active_id']?.toString();
    final sales = <QuickSalesParkedSale>[];
    String? migratedActiveId;
    for (final raw in rawSales) {
      if (raw is Map) {
        final rawSale = Map<String, dynamic>.from(raw);
        final storedSaleId = rawSale['id']?.toString();
        final sale = QuickSalesParkedSale.fromJson(rawSale);
        sales.add(sale);
        if (migratedActiveId == null && storedSaleId == storedActiveId) {
          migratedActiveId = sale.id;
        }
      }
    }
    if (sales.isEmpty) return null;
    var activeId = migratedActiveId ?? storedActiveId ?? sales.first.id;
    if (!sales.any((s) => s.id == activeId)) {
      activeId = sales.first.id;
    }
    return QuickSalesParkedSalesBundle(activeId: activeId, sales: sales);
  }
}

class QuickSalesParkedSalesStorage {
  static const prefix = 'quick_sales_parked_sales_';

  static String keyFor(int businessId, int userId, {String? scope}) {
    final base = '$prefix${businessId}_user_$userId';
    final cleanScope = scope?.trim();
    return cleanScope == null || cleanScope.isEmpty
        ? base
        : '${base}_scope_$cleanScope';
  }

  static Future<QuickSalesParkedSalesBundle?> load(
    int businessId,
    int userId, {
    String? scope,
  }) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(keyFor(businessId, userId, scope: scope));
      if (raw == null || raw.isEmpty) return null;
      return QuickSalesParkedSalesBundle.tryParse(jsonDecode(raw));
    } catch (_) {
      return null;
    }
  }

  static Future<bool> save(
    int businessId,
    int userId,
    QuickSalesParkedSalesBundle bundle, {
    String? scope,
  }) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      return await prefs.setString(
        keyFor(businessId, userId, scope: scope),
        jsonEncode(bundle.toJson()),
      );
    } catch (_) {
      return false;
    }
  }
}

int? _asInt(dynamic v) {
  if (v == null) return null;
  if (v is int) return v;
  if (v is num) return v.toInt();
  return int.tryParse(v.toString());
}

num? _asNum(dynamic v) {
  if (v == null) return null;
  if (v is num) return v;
  return num.tryParse(v.toString());
}

Customer? _customerFromJson(dynamic raw) {
  if (raw is! Map) return null;
  final json = Map<String, dynamic>.from(raw);
  final id = _asInt(json['id']);
  final name = json['name']?.toString().trim() ?? '';
  if (id == null || name.isEmpty) return null;
  return Customer(
    id: id,
    name: name,
    code: json['code']?.toString(),
    phone: json['phone']?.toString(),
    email: json['email']?.toString(),
    address: json['address']?.toString(),
    isActive: json['is_active'] != false,
  );
}

dynamic _jsonSafe(dynamic value) {
  try {
    return jsonDecode(jsonEncode(value));
  } catch (_) {
    return null;
  }
}
