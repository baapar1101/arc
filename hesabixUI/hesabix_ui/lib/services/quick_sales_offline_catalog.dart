import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';

import '../models/customer_model.dart';
import '../utils/number_normalizer.dart';

/// بسته خواندنی صندوق برای وقتی اینترنت قبل از اسکن قطع شده است.
/// قیمت فروش داخل payload فاکتور فریز می‌شود؛ این بسته فقط برای پیدا کردن
/// کالا، مشتری، تنظیمات و دکمه‌های پرداخت است.
class QuickSalesOfflineCatalog {
  QuickSalesOfflineCatalog._();

  static Directory? rootOverride;
  static const _maxProducts = 1500;
  static const _maxCustomers = 200;
  static Future<void> _writes = Future<void>.value();

  static bool get isSupported => !kIsWeb;

  static Future<T> _exclusive<T>(Future<T> Function() action) {
    final result = _writes.then((_) => action());
    _writes = result.then((_) {}, onError: (Object _, StackTrace _) {});
    return result;
  }

  static Future<void> saveCore({
    required int businessId,
    required int userId,
    required Map<String, dynamic> settings,
    required Map<String, dynamic> anonymousCustomer,
  }) {
    return _exclusive(() async {
      final pack = await _load(businessId, userId) ?? <String, dynamic>{};
      pack['settings'] = settings;
      pack['anonymous_customer'] = anonymousCustomer;
      await _save(businessId, userId, pack);
    });
  }

  static Future<void> rememberProducts({
    required int businessId,
    required int userId,
    required List<Map<String, dynamic>> products,
    bool pinned = false,
  }) {
    return _exclusive(() async {
      if (products.isEmpty) return;
      final pack = await _load(businessId, userId) ?? <String, dynamic>{};
      final merged = _mergeById(
        _maps(pack['products']),
        products,
        _productId,
        _maxProducts,
      );
      pack['products'] = merged;
      if (pinned) {
        pack['pinned_products'] = products;
      }
      await _save(businessId, userId, pack);
    });
  }

  static Future<void> rememberCustomers({
    required int businessId,
    required int userId,
    required List<Customer> customers,
  }) {
    return _exclusive(() async {
      if (customers.isEmpty) return;
      final pack = await _load(businessId, userId) ?? <String, dynamic>{};
      pack['customers'] = _mergeById(
        _maps(pack['customers']),
        customers.map((customer) => customer.toJson()).toList(),
        (row) => (row['id'] as num?)?.toInt(),
        _maxCustomers,
      );
      await _save(businessId, userId, pack);
    });
  }

  static Future<void> savePaymentButtons({
    required int businessId,
    required int userId,
    required List<Map<String, dynamic>> buttons,
  }) {
    return _exclusive(() async {
      final pack = await _load(businessId, userId) ?? <String, dynamic>{};
      pack['payment_buttons'] = buttons;
      await _save(businessId, userId, pack);
    });
  }

  static Future<void> rememberStocks({
    required int businessId,
    required int userId,
    required Map<int, num> stocks,
  }) {
    return _exclusive(() async {
      if (stocks.isEmpty) return;
      final pack = await _load(businessId, userId) ?? <String, dynamic>{};
      final current = _stockMap(pack['stocks']);
      stocks.forEach((id, qty) => current['$id'] = qty);
      pack['stocks'] = current;
      await _save(businessId, userId, pack);
    });
  }

  static Future<void> adjustStock({
    required int businessId,
    required int userId,
    required int productId,
    required num delta,
  }) {
    return _exclusive(() async {
      final pack = await _load(businessId, userId);
      if (pack == null) return;
      final stocks = _stockMap(pack['stocks']);
      final key = '$productId';
      final current = stocks[key];
      if (current is! num) return;
      final next = current + delta;
      stocks[key] = next < 0 ? 0 : next;
      pack['stocks'] = stocks;
      await _save(businessId, userId, pack);
    });
  }

  static Future<Map<String, dynamic>?> load({
    required int businessId,
    required int userId,
  }) {
    return _exclusive(() => _load(businessId, userId));
  }

  static Future<List<Map<String, dynamic>>> searchProducts({
    required int businessId,
    required int userId,
    required String query,
    int limit = 20,
  }) {
    return _exclusive(() async {
    final pack = await _load(businessId, userId);
    if (pack == null) return const [];
    final needle = toEnglishDigits(query.trim()).toLowerCase();
    if (needle.isEmpty) return const [];
    final stocks = _stockMap(pack['stocks']);
    final matches = <Map<String, dynamic>>[];
    for (final product in _maps(pack['products'])) {
      if (!_productMatches(product, needle)) continue;
      final copy = Map<String, dynamic>.from(product);
      final id = _productId(copy);
      final stock = id == null ? null : stocks['$id'];
      if (stock is num) copy['sellable_quantity'] = stock;
      matches.add(copy);
    }
    matches.sort((a, b) {
      final aExact = _exactCode(a, needle);
      final bExact = _exactCode(b, needle);
      if (aExact == bExact) return 0;
      return aExact ? -1 : 1;
    });
    if (matches.length <= limit) return matches;
    return matches.take(limit).toList();
    });
  }

  static Future<List<Customer>> searchCustomers({
    required int businessId,
    required int userId,
    required String query,
  }) {
    return _exclusive(() async {
      final pack = await _load(businessId, userId);
      if (pack == null) return const [];
      final needle = toEnglishDigits(query.trim()).toLowerCase();
      final customers = <Customer>[];
      for (final row in _maps(pack['customers'])) {
        final customer = _customerFrom(row);
        if (customer == null) continue;
        if (needle.isEmpty ||
            toEnglishDigits(customer.name).toLowerCase().contains(needle) ||
            toEnglishDigits(customer.code ?? '').toLowerCase().contains(needle) ||
            toEnglishDigits(customer.phone ?? '').contains(needle)) {
          customers.add(customer);
        }
      }
      return customers;
    });
  }

  static Future<List<Map<String, dynamic>>> paymentButtons({
    required int businessId,
    required int userId,
  }) {
    return _exclusive(() async {
      final pack = await _load(businessId, userId);
      if (pack == null) return const [];
      return _maps(pack['payment_buttons']);
    });
  }

  static Future<List<Map<String, dynamic>>> pinnedProducts({
    required int businessId,
    required int userId,
  }) {
    return _exclusive(() async {
      final pack = await _load(businessId, userId);
      if (pack == null) return const [];
      return _maps(pack['pinned_products']);
    });
  }

  static Future<Map<int, num>> stocks({
    required int businessId,
    required int userId,
  }) {
    return _exclusive(() async {
      final pack = await _load(businessId, userId);
      if (pack == null) return const {};
      final raw = _stockMap(pack['stocks']);
      final parsed = <int, num>{};
      raw.forEach((key, value) {
        final id = int.tryParse(key);
        if (id != null && value is num) parsed[id] = value;
      });
      return parsed;
    });
  }

  static bool _productMatches(Map<String, dynamic> product, String needle) {
    final fields = <String>[
      product['name']?.toString() ?? '',
      product['code']?.toString() ?? '',
      product['barcode']?.toString() ?? '',
      product['product_code']?.toString() ?? '',
    ];
    final barcodes = product['general_barcodes'];
    if (barcodes is List) {
      fields.addAll(barcodes.map((item) => item.toString()));
    } else if (barcodes != null) {
      fields.add(barcodes.toString());
    }
    return fields.any(
      (field) => toEnglishDigits(field).toLowerCase().contains(needle),
    );
  }

  static bool _exactCode(Map<String, dynamic> product, String needle) {
    final code = toEnglishDigits(
      (product['code'] ?? product['barcode'] ?? '').toString(),
    ).toLowerCase();
    return code == needle;
  }

  static int? _productId(Map<String, dynamic> product) {
    final raw = product['id'] ?? product['product_id'];
    if (raw is int) return raw;
    if (raw is num) return raw.toInt();
    return int.tryParse('${raw ?? ''}');
  }

  static Customer? _customerFrom(Map<String, dynamic> row) {
    final id = (row['id'] as num?)?.toInt();
    final name = row['name']?.toString().trim() ?? '';
    if (id == null || name.isEmpty) return null;
    return Customer(
      id: id,
      name: name,
      code: row['code']?.toString(),
      phone: row['phone']?.toString(),
      email: row['email']?.toString(),
      address: row['address']?.toString(),
      isActive: row['is_active'] != false,
    );
  }

  static List<Map<String, dynamic>> _mergeById(
    List<Map<String, dynamic>> current,
    List<Map<String, dynamic>> incoming,
    int? Function(Map<String, dynamic>) idOf,
    int max,
  ) {
    final byId = <int, Map<String, dynamic>>{};
    final order = <int>[];
    void take(Map<String, dynamic> row) {
      final id = idOf(row);
      if (id == null) return;
      if (!byId.containsKey(id)) order.add(id);
      byId[id] = row;
    }
    for (final row in incoming) {
      take(row);
    }
    for (final row in current) {
      take(row);
    }
    return order.take(max).map((id) => byId[id]!).toList();
  }

  static List<Map<String, dynamic>> _maps(Object? raw) {
    if (raw is! List) return <Map<String, dynamic>>[];
    return raw.whereType<Map>().map((row) => Map<String, dynamic>.from(row)).toList();
  }

  static Map<String, dynamic> _stockMap(Object? raw) {
    if (raw is! Map) return <String, dynamic>{};
    return Map<String, dynamic>.from(raw);
  }

  static Future<Map<String, dynamic>?> _load(int businessId, int userId) async {
    final file = await _file(businessId, userId);
    final tmp = File('${file.path}.tmp');
    if (await tmp.exists() && !await file.exists()) {
      try {
        await tmp.rename(file.path);
      } catch (_) {}
    }
    if (!await file.exists()) return null;
    try {
      final decoded = jsonDecode(await file.readAsString());
      if (decoded is Map) return Map<String, dynamic>.from(decoded);
    } catch (_) {}
    return null;
  }

  static Future<void> _save(
    int businessId,
    int userId,
    Map<String, dynamic> pack,
  ) async {
    try {
      pack['saved_at'] = DateTime.now().toIso8601String();
      final encoded = jsonEncode(pack);
      final file = await _file(businessId, userId);
      await file.parent.create(recursive: true);
      final tmp = File('${file.path}.tmp');
      await tmp.writeAsString(encoded, flush: true);
      if (await file.exists()) await file.delete();
      await tmp.rename(file.path);
    } catch (_) {}
  }

  static Future<File> _file(int businessId, int userId) async {
    final root = rootOverride ??
        Directory(
          _join(
            (await getApplicationSupportDirectory()).path,
            'quick_sales_offline_catalog',
          ),
        );
    return File(
      _join(_join(_join(root.path, '$businessId'), 'u$userId'), 'pack.json'),
    );
  }

  static String _join(String a, String b) => '$a${Platform.pathSeparator}$b';
}
