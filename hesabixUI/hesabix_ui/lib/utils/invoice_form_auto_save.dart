import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/account_model.dart';
import '../models/customer_model.dart';
import '../models/invoice_line_item.dart';
import '../models/invoice_transaction.dart';
import '../models/person_model.dart';
import '../widgets/invoice/invoice_adjustments_form.dart';

/// ذخیرهٔ محلی پیش‌نویس فرم فاکتور (مثل انبارگردانی) تا با بستن صفحه از بین نرود.
class InvoiceFormAutoSave {
  static const int schemaVersion = 1;
  static const Duration autoSaveInterval = Duration(seconds: 3);

  static String newInvoiceKey(int businessId) =>
      'invoice_form_draft_${businessId}_new';

  static String editInvoiceKey(int businessId, int invoiceId) =>
      'invoice_form_draft_${businessId}_edit_$invoiceId';

  static Future<void> persist(String key, Map<String, dynamic> payload) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(key, jsonEncode(payload));
    } catch (_) {}
  }

  static Future<Map<String, dynamic>?> load(String key) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(key);
      if (raw == null || raw.isEmpty) return null;
      final decoded = jsonDecode(raw);
      if (decoded is! Map) return null;
      final map = Map<String, dynamic>.from(decoded);
      final ver = map['v'];
      if (ver is! int || ver != schemaVersion) return null;
      return map;
    } catch (_) {
      return null;
    }
  }

  static Future<void> clear(String key) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.remove(key);
    } catch (_) {}
  }

  static bool hasMeaningfulContent(Map<String, dynamic> payload) {
    final lines = payload['lines'];
    if (lines is List) {
      for (final raw in lines) {
        if (raw is! Map) continue;
        if (raw['product_id'] != null) return true;
        final name = (raw['product_name'] ?? '').toString().trim();
        if (name.isNotEmpty) return true;
        final qty = _asNum(raw['quantity']) ?? 0;
        final price = _asNum(raw['unit_price']) ?? 0;
        if (qty > 1 || price > 0) return true;
      }
    }
    if (payload['customer'] is Map) return true;
    if (payload['supplier'] is Map) return true;
    if (payload['seller'] is Map) return true;
    final title = (payload['title'] ?? '').toString().trim();
    if (title.isNotEmpty) return true;
    final txs = payload['transactions'];
    if (txs is List && txs.isNotEmpty) return true;
    final adjs = payload['adjustments'];
    if (adjs is List && adjs.isNotEmpty) return true;
    return false;
  }

  /// `true` = ادامه، `false` = شروع جدید، `null` = پیش‌نویس نبود.
  static Future<bool?> promptRestoreIfNeeded({
    required BuildContext context,
    required String storageKey,
  }) async {
    final decoded = await load(storageKey);
    if (decoded == null || !hasMeaningfulContent(decoded)) return null;
    if (!context.mounted) return null;

    final savedAt = decoded['saved_at'] as String?;
    final t = appL10n();
    final subtitle = savedAt == null
        ? t.invDraftYouCanContinueTheSameInvoice
        : t.invDraftLastAutosaveP0YouCanContinue(savedAt);

    final choice = await showDialog<String>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: Text(t.invDraftUnfinishedInvoice),
        content: Text(subtitle),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop('discard'),
            child: Text(t.invDraftStartNew),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop('resume'),
            child: Text(t.authContinue),
          ),
        ],
      ),
    );

    if (choice == 'discard') {
      await clear(storageKey);
      return false;
    }
    if (choice == 'resume') return true;
    return null;
  }

  static Map<String, dynamic> lineToDraft(InvoiceLineItem e) {
    return <String, dynamic>{
      'line_key': e.lineKey,
      'product_id': e.productId,
      'product_code': e.productCode,
      'product_name': e.productName,
      'main_unit': e.mainUnit,
      'secondary_unit': e.secondaryUnit,
      'unit_conversion_factor': e.unitConversionFactor,
      'selected_unit': e.selectedUnit,
      'quantity': e.quantity,
      'unit_price_source': e.unitPriceSource,
      'unit_price': e.unitPrice,
      'base_sales_price_main_unit': e.baseSalesPriceMainUnit,
      'base_purchase_price_main_unit': e.basePurchasePriceMainUnit,
      'sales_price_fx_main_unit': e.salesPriceFxMainUnit,
      'purchase_price_fx_main_unit': e.purchasePriceFxMainUnit,
      'price_fx_currency_id': e.priceFxCurrencyId,
      'discount_type': e.discountType,
      'discount_value': e.discountValue,
      'tax_rate': e.taxRate,
      'min_order_qty': e.minOrderQty,
      'track_inventory': e.trackInventory,
      'warehouse_id': e.warehouseId,
      'description': e.description,
      'selected_instance_ids': e.selectedInstanceIds,
      'extra_info': e.extraInfo,
    };
  }

  static InvoiceLineItem lineFromDraft(Map<String, dynamic> m) {
    List<int>? instanceIds;
    final rawIds = m['selected_instance_ids'];
    if (rawIds is List) {
      instanceIds = rawIds
          .map((e) => e is int ? e : int.tryParse(e.toString()))
          .whereType<int>()
          .toList();
      if (instanceIds.isEmpty) instanceIds = null;
    }
    Map<String, dynamic>? extra;
    final rawExtra = m['extra_info'];
    if (rawExtra is Map) {
      extra = Map<String, dynamic>.from(rawExtra);
    }
    return InvoiceLineItem(
      lineKey: (m['line_key'] as String?)?.trim().isNotEmpty == true
          ? m['line_key'] as String
          : null,
      productId: _asInt(m['product_id']),
      productCode: m['product_code']?.toString(),
      productName: m['product_name']?.toString(),
      mainUnit: m['main_unit']?.toString(),
      secondaryUnit: m['secondary_unit']?.toString(),
      unitConversionFactor: _asNum(m['unit_conversion_factor']),
      selectedUnit: m['selected_unit']?.toString(),
      quantity: _asNum(m['quantity']) ?? 1,
      unitPriceSource: (m['unit_price_source']?.toString().isNotEmpty == true)
          ? m['unit_price_source'].toString()
          : 'manual',
      unitPrice: _asNum(m['unit_price']) ?? 0,
      baseSalesPriceMainUnit: _asNum(m['base_sales_price_main_unit']),
      basePurchasePriceMainUnit: _asNum(m['base_purchase_price_main_unit']),
      salesPriceFxMainUnit: _asNum(m['sales_price_fx_main_unit']),
      purchasePriceFxMainUnit: _asNum(m['purchase_price_fx_main_unit']),
      priceFxCurrencyId: _asInt(m['price_fx_currency_id']),
      discountType: (m['discount_type']?.toString().isNotEmpty == true)
          ? m['discount_type'].toString()
          : 'percent',
      discountValue: _asNum(m['discount_value']) ?? 0,
      taxRate: _asNum(m['tax_rate']) ?? 0,
      minOrderQty: _asInt(m['min_order_qty']),
      trackInventory: m['track_inventory'] == true,
      warehouseId: _asInt(m['warehouse_id']),
      description: m['description']?.toString(),
      selectedInstanceIds: instanceIds,
      extraInfo: extra,
    );
  }

  static List<InvoiceLineItem> linesFromDraft(dynamic raw) {
    if (raw is! List) return const [];
    final out = <InvoiceLineItem>[];
    for (final entry in raw) {
      if (entry is Map) {
        out.add(lineFromDraft(Map<String, dynamic>.from(entry)));
      }
    }
    return out;
  }

  static Customer? customerFromDraft(dynamic raw) {
    if (raw is! Map) return null;
    try {
      return Customer.fromJson(Map<String, dynamic>.from(raw));
    } catch (_) {
      final id = _asInt(raw['id']);
      final name = (raw['name'] ?? '').toString();
      if (id == null || name.isEmpty) return null;
      return Customer(id: id, name: name);
    }
  }

  static Person? personFromDraft(dynamic raw) {
    if (raw is! Map) return null;
    final map = Map<String, dynamic>.from(raw);
    try {
      return Person.fromJson(map);
    } catch (_) {
      final id = _asInt(map['id']);
      final name = (map['alias_name'] ?? map['name'] ?? '').toString();
      if (id == null || name.isEmpty) return null;
      final now = DateTime.now();
      return Person(
        id: id,
        businessId: _asInt(map['business_id']) ?? 0,
        aliasName: name,
        personTypes: const [],
        createdAt: now,
        updatedAt: now,
      );
    }
  }

  static List<InvoiceTransaction> transactionsFromDraft(dynamic raw) {
    if (raw is! List) return const [];
    final out = <InvoiceTransaction>[];
    for (final entry in raw) {
      if (entry is! Map) continue;
      try {
        out.add(
          InvoiceTransaction.fromJson(Map<String, dynamic>.from(entry)),
        );
      } catch (_) {}
    }
    return out;
  }

  static Map<String, dynamic> adjustmentToDraft(InvoiceAdjustmentFormRow r) {
    return <String, dynamic>{
      'kind': r.kind,
      'amount': r.amountController.text,
      'tax_rate': r.taxRateController.text,
      'description': r.descriptionController.text,
      if (r.account != null) 'account': r.account!.toJson(),
    };
  }

  static List<InvoiceAdjustmentFormRow> adjustmentsFromDraft(dynamic raw) {
    if (raw is! List) return const [];
    final out = <InvoiceAdjustmentFormRow>[];
    for (final entry in raw) {
      if (entry is! Map) continue;
      final m = Map<String, dynamic>.from(entry);
      Account? account;
      final accRaw = m['account'];
      if (accRaw is Map) {
        try {
          account = Account.fromJson(Map<String, dynamic>.from(accRaw));
        } catch (_) {}
      }
      final amountText = (m['amount'] ?? '').toString();
      final taxText = (m['tax_rate'] ?? '').toString();
      final desc = (m['description'] ?? '').toString();
      final row = InvoiceAdjustmentFormRow.fromSavedMap(
        {
          'kind': m['kind'],
          if (amountText.isNotEmpty)
            'amount': num.tryParse(amountText.replaceAll(',', '')) ?? amountText,
          if (taxText.isNotEmpty)
            'tax_rate': num.tryParse(taxText.replaceAll(',', '')) ?? taxText,
          if (desc.isNotEmpty) 'description': desc,
        },
        account: account,
      );
      if (row.amountController.text.isEmpty && amountText.isNotEmpty) {
        row.amountController.text = amountText;
      }
      if (row.taxRateController.text.isEmpty && taxText.isNotEmpty) {
        row.taxRateController.text = taxText;
      }
      out.add(row);
    }
    return out;
  }

  static DateTime? dateFromDraft(dynamic raw) {
    if (raw == null) return null;
    final s = raw.toString();
    if (s.isEmpty) return null;
    return DateTime.tryParse(s) ?? DateTime.tryParse(s.split('T').first);
  }

  static int? _asInt(dynamic v) {
    if (v == null) return null;
    if (v is int) return v;
    if (v is num) return v.toInt();
    return int.tryParse(v.toString());
  }

  static num? _asNum(dynamic v) {
    if (v == null) return null;
    if (v is num) return v;
    return num.tryParse(v.toString().replaceAll(',', ''));
  }
}
