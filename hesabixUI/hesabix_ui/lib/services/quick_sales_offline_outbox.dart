import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';

/// صف ماندگار فروش سریع برای ویندوز و اندروید.
///
/// هر فروش یک فایل JSON است و با نوشتن موقت و rename ذخیره می‌شود تا قطع
/// برنامه وسط ثبت، بقیه صف را خراب نکند. شناسه فروش همان
/// `quick_sale_request_id` است و ارسال دوباره را سرور تکرار نمی‌کند.
class QuickSalesOfflineStatus {
  static const pending = 'pending';
  static const syncing = 'syncing';
  static const accepted = 'accepted';
  static const needsReview = 'needs_review';
  static const synced = 'synced';

  static const all = <String>{
    pending,
    syncing,
    accepted,
    needsReview,
    synced,
  };

  static const waiting = <String>{pending, syncing, accepted, needsReview};

  static int rank(String status) => switch (status) {
    synced => 5,
    accepted => 4,
    needsReview => 3,
    pending => 2,
    syncing => 1,
    _ => 0,
  };
}

class QuickSalesOfflineSale {
  final String requestId;
  final int businessId;
  final int userId;
  final Map<String, dynamic> payload;
  final String status;
  final String localReceiptNo;
  final int? invoiceId;
  final String? invoiceCode;
  final String? errorCode;
  final String? errorMessage;
  final Map<String, dynamic>? errorDetails;
  final Map<String, dynamic> postActions;
  final bool stockApplied;
  final DateTime createdAt;
  final DateTime updatedAt;

  const QuickSalesOfflineSale({
    required this.requestId,
    required this.businessId,
    required this.userId,
    required this.payload,
    required this.status,
    required this.localReceiptNo,
    required this.invoiceId,
    required this.invoiceCode,
    required this.errorCode,
    required this.errorMessage,
    required this.errorDetails,
    required this.postActions,
    required this.stockApplied,
    required this.createdAt,
    required this.updatedAt,
  });

  bool get shouldPrint => postActions['should_print'] == true;
  bool get shouldShare => postActions['should_share'] == true;

  int get personId => (postActions['person_id'] as num?)?.toInt() ?? 0;

  num get totalAmount {
    final value = postActions['total_amount'];
    if (value is num) return value;
    return num.tryParse('$value') ?? 0;
  }

  Map<String, dynamic> toJson() => {
    'request_id': requestId,
    'business_id': businessId,
    'user_id': userId,
    'payload': payload,
    'status': status,
    'local_receipt_no': localReceiptNo,
    'invoice_id': invoiceId,
    'invoice_code': invoiceCode,
    'error_code': errorCode,
    'error_message': errorMessage,
    'error_details': errorDetails,
    'post_actions': postActions,
    'stock_applied': stockApplied,
    'created_at': createdAt.toIso8601String(),
    'updated_at': updatedAt.toIso8601String(),
  };

  static QuickSalesOfflineSale? tryParse(Object? raw) {
    if (raw is! Map) return null;
    final json = Map<String, dynamic>.from(raw);
    final requestId = json['request_id']?.toString().trim() ?? '';
    final status = json['status']?.toString() ?? '';
    if (requestId.isEmpty || !QuickSalesOfflineStatus.all.contains(status)) {
      return null;
    }
    final payload = json['payload'];
    final actions = json['post_actions'];
    final details = json['error_details'];
    final createdAt = DateTime.tryParse('${json['created_at']}') ?? DateTime.now();
    final updatedAt = DateTime.tryParse('${json['updated_at']}') ?? createdAt;
    return QuickSalesOfflineSale(
      requestId: requestId,
      businessId: (json['business_id'] as num?)?.toInt() ?? 0,
      userId: (json['user_id'] as num?)?.toInt() ?? 0,
      payload: payload is Map ? Map<String, dynamic>.from(payload) : <String, dynamic>{},
      status: status,
      localReceiptNo: json['local_receipt_no']?.toString() ?? requestId,
      invoiceId: (json['invoice_id'] as num?)?.toInt(),
      invoiceCode: json['invoice_code']?.toString(),
      errorCode: json['error_code']?.toString(),
      errorMessage: json['error_message']?.toString(),
      errorDetails: details is Map ? Map<String, dynamic>.from(details) : null,
      postActions: actions is Map ? Map<String, dynamic>.from(actions) : <String, dynamic>{},
      stockApplied: json['stock_applied'] == true,
      createdAt: createdAt,
      updatedAt: updatedAt,
    );
  }
}

class QuickSalesOfflineOutbox {
  QuickSalesOfflineOutbox({Directory? root}) : _rootOverride = root;

  final Directory? _rootOverride;
  static const _syncedKeep = Duration(hours: 36);

  static bool get isSupported => !kIsWeb;

  Future<Directory> _root() async {
    final override = _rootOverride;
    if (override != null) return override;
    final base = await getApplicationSupportDirectory();
    return Directory(_join(base.path, 'quick_sales_outbox'));
  }

  Future<QuickSalesOfflineSale?> find({
    required int businessId,
    required int userId,
    required String requestId,
  }) async {
    final sales = await list(businessId: businessId, userId: userId);
    for (final sale in sales) {
      if (sale.requestId == requestId) return sale;
    }
    return null;
  }

  Future<List<QuickSalesOfflineSale>> list({
    required int businessId,
    required int userId,
    Set<String>? statuses,
  }) async {
    final dir = await _userDir(businessId, userId);
    if (!await dir.exists()) return const [];
    await _recoverIncompleteWrites(dir);
    final found = <String, ({File file, QuickSalesOfflineSale sale})>{};
    final copies = <String, List<({File file, QuickSalesOfflineSale sale})>>{};
    final now = DateTime.now();
    for (final status in QuickSalesOfflineStatus.all) {
      final statusDir = Directory(_join(dir.path, status));
      if (!await statusDir.exists()) continue;
      await for (final entity in statusDir.list()) {
        if (entity is! File || !entity.path.endsWith('.json')) continue;
        QuickSalesOfflineSale? sale;
        try {
          sale = QuickSalesOfflineSale.tryParse(jsonDecode(await entity.readAsString()));
        } catch (_) {
          sale = null;
        }
        if (sale == null) continue;
        if (sale.status == QuickSalesOfflineStatus.synced &&
            now.difference(sale.updatedAt) > _syncedKeep) {
          await _deleteQuiet(entity);
          continue;
        }
        final copy = (file: entity, sale: sale);
        final previous = found[sale.requestId];
        if (previous == null || _prefer(sale, previous.sale)) {
          found[sale.requestId] = copy;
        }
        copies.putIfAbsent(sale.requestId, () => []).add(copy);
      }
    }
    for (final entry in copies.entries) {
      final keeper = found[entry.key];
      if (keeper == null) continue;
      for (final copy in entry.value) {
        if (copy.file.path == keeper.file.path) continue;
        final older = keeper.sale.updatedAt.isAfter(copy.sale.updatedAt);
        final tie = keeper.sale.updatedAt.isAtSameMomentAs(copy.sale.updatedAt) &&
            QuickSalesOfflineStatus.rank(keeper.sale.status) >
                QuickSalesOfflineStatus.rank(copy.sale.status);
        if (older || tie) await _deleteQuiet(copy.file);
      }
    }
    final sales = found.values.map((copy) => copy.sale).toList()
      ..sort((a, b) => a.createdAt.compareTo(b.createdAt));
    if (statuses == null) return sales;
    return sales.where((sale) => statuses.contains(sale.status)).toList();
  }

  Future<int> waitingCount({
    required int businessId,
    required int userId,
  }) async {
    final sales = await list(
      businessId: businessId,
      userId: userId,
      statuses: QuickSalesOfflineStatus.waiting,
    );
    return sales.length;
  }

  /// فروش‌هایی که سرور هنوز ندیده را pending می‌کند.
  /// اگر همان شناسه قبلاً پذیرفته یا ثبت شده باشد، همان رکورد برمی‌گردد.
  Future<QuickSalesOfflineSale> enqueue({
    required int businessId,
    required int userId,
    required String requestId,
    required Map<String, dynamic> payload,
    required Map<String, dynamic> postActions,
  }) async {
    final existing = await find(
      businessId: businessId,
      userId: userId,
      requestId: requestId,
    );
    if (existing != null &&
        (existing.status == QuickSalesOfflineStatus.synced ||
            existing.status == QuickSalesOfflineStatus.accepted)) {
      return existing;
    }
    final now = DateTime.now();
    final sale = QuickSalesOfflineSale(
      requestId: requestId,
      businessId: businessId,
      userId: userId,
      payload: _deepMap(payload),
      status: QuickSalesOfflineStatus.pending,
      localReceiptNo: existing?.localReceiptNo ?? await _nextReceiptNo(businessId, userId),
      invoiceId: null,
      invoiceCode: null,
      errorCode: null,
      errorMessage: null,
      errorDetails: null,
      postActions: _deepMap(postActions),
      stockApplied: existing?.stockApplied ?? false,
      createdAt: existing?.createdAt ?? now,
      updatedAt: now,
    );
    await _writeReplacing(sale);
    return sale;
  }

  Future<void> markStockApplied(QuickSalesOfflineSale sale) {
    return _writeReplacing(_copy(sale, stockApplied: true));
  }

  Future<QuickSalesOfflineSale> markSyncing(QuickSalesOfflineSale sale) {
    return _transition(sale, QuickSalesOfflineStatus.syncing);
  }

  Future<QuickSalesOfflineSale> markPending(QuickSalesOfflineSale sale) {
    return _transition(
      sale,
      QuickSalesOfflineStatus.pending,
      clearError: true,
    );
  }

  Future<QuickSalesOfflineSale> markAccepted(QuickSalesOfflineSale sale) {
    return _transition(
      sale,
      QuickSalesOfflineStatus.accepted,
      clearError: true,
    );
  }

  Future<QuickSalesOfflineSale> markSynced(
    QuickSalesOfflineSale sale, {
    int? invoiceId,
    String? invoiceCode,
  }) {
    return _transition(
      sale,
      QuickSalesOfflineStatus.synced,
      invoiceId: invoiceId ?? sale.invoiceId,
      invoiceCode: invoiceCode ?? sale.invoiceCode,
      clearError: true,
    );
  }

  Future<QuickSalesOfflineSale> markNeedsReview(
    QuickSalesOfflineSale sale, {
    String? errorCode,
    String? errorMessage,
    Map<String, dynamic>? errorDetails,
  }) {
    return _transition(
      sale,
      QuickSalesOfflineStatus.needsReview,
      errorCode: errorCode,
      errorMessage: errorMessage,
      errorDetails: errorDetails,
      replaceError: true,
    );
  }

  Future<QuickSalesOfflineSale> mergePostActions(
    QuickSalesOfflineSale sale,
    Map<String, dynamic> updates,
  ) {
    return _writeReplacing(
      _copy(
        sale,
        postActions: {...sale.postActions, ...updates},
      ),
    );
  }

  /// ارسال ناتمام بعد از بسته شدن برنامه دوباره در صف می‌ماند.
  Future<void> requeueInterrupted({
    required int businessId,
    required int userId,
  }) async {
    final interrupted = await list(
      businessId: businessId,
      userId: userId,
      statuses: {QuickSalesOfflineStatus.syncing},
    );
    for (final sale in interrupted) {
      await markPending(sale);
    }
  }

  Future<void> dismiss({
    required int businessId,
    required int userId,
    required String requestId,
  }) async {
    final dir = await _userDir(businessId, userId);
    for (final status in QuickSalesOfflineStatus.all) {
      final file = File(_join(_join(dir.path, status), _fileName(requestId)));
      await _deleteQuiet(file);
    }
  }

  Future<QuickSalesOfflineSale> _transition(
    QuickSalesOfflineSale sale,
    String status, {
    int? invoiceId,
    String? invoiceCode,
    String? errorCode,
    String? errorMessage,
    Map<String, dynamic>? errorDetails,
    bool clearError = false,
    bool replaceError = false,
  }) {
    return _writeReplacing(
      _copy(
        sale,
        status: status,
        invoiceId: invoiceId,
        invoiceCode: invoiceCode,
        errorCode: clearError ? null : errorCode,
        errorMessage: clearError ? null : errorMessage,
        errorDetails: clearError ? null : errorDetails,
        clearError: clearError,
        replaceError: replaceError,
      ),
    );
  }

  QuickSalesOfflineSale _copy(
    QuickSalesOfflineSale sale, {
    String? status,
    int? invoiceId,
    String? invoiceCode,
    String? errorCode,
    String? errorMessage,
    Map<String, dynamic>? errorDetails,
    Map<String, dynamic>? postActions,
    bool? stockApplied,
    bool clearError = false,
    bool replaceError = false,
  }) {
    return QuickSalesOfflineSale(
      requestId: sale.requestId,
      businessId: sale.businessId,
      userId: sale.userId,
      payload: sale.payload,
      status: status ?? sale.status,
      localReceiptNo: sale.localReceiptNo,
      invoiceId: invoiceId ?? sale.invoiceId,
      invoiceCode: invoiceCode ?? sale.invoiceCode,
      errorCode: clearError
          ? null
          : (replaceError ? errorCode : (errorCode ?? sale.errorCode)),
      errorMessage: clearError
          ? null
          : (replaceError ? errorMessage : (errorMessage ?? sale.errorMessage)),
      errorDetails: clearError
          ? null
          : (replaceError ? errorDetails : (errorDetails ?? sale.errorDetails)),
      postActions: postActions ?? sale.postActions,
      stockApplied: stockApplied ?? sale.stockApplied,
      createdAt: sale.createdAt,
      updatedAt: DateTime.now(),
    );
  }

  bool _prefer(QuickSalesOfflineSale candidate, QuickSalesOfflineSale current) {
    if (candidate.updatedAt.isAfter(current.updatedAt)) return true;
    if (current.updatedAt.isAfter(candidate.updatedAt)) return false;
    return QuickSalesOfflineStatus.rank(candidate.status) >
        QuickSalesOfflineStatus.rank(current.status);
  }

  Map<String, dynamic> _deepMap(Map<String, dynamic> value) {
    final decoded = jsonDecode(jsonEncode(value));
    if (decoded is Map) return Map<String, dynamic>.from(decoded);
    return Map<String, dynamic>.from(value);
  }

  Future<void> _recoverIncompleteWrites(Directory dir) async {
    await for (final entity in dir.list(recursive: true)) {
      if (entity is! File || !entity.path.endsWith('.json.tmp')) continue;
      final dest = File(entity.path.substring(0, entity.path.length - 4));
      try {
        if (!await dest.exists()) {
          await entity.rename(dest.path);
        }
      } catch (_) {}
    }
  }

  Future<QuickSalesOfflineSale> _writeReplacing(QuickSalesOfflineSale sale) async {
    final dir = await _userDir(sale.businessId, sale.userId);
    final targetDir = Directory(_join(dir.path, sale.status));
    await targetDir.create(recursive: true);
    final target = File(_join(targetDir.path, _fileName(sale.requestId)));
    await _writeAtomic(target, jsonEncode(sale.toJson()));
    for (final status in QuickSalesOfflineStatus.all) {
      if (status == sale.status) continue;
      await _deleteQuiet(File(_join(_join(dir.path, status), _fileName(sale.requestId))));
    }
    return sale;
  }

  Future<String> _nextReceiptNo(int businessId, int userId) async {
    final dir = await _userDir(businessId, userId);
    await dir.create(recursive: true);
    final file = File(_join(dir.path, 'receipt_seq.txt'));
    var next = 1;
    if (await file.exists()) {
      next = (int.tryParse((await file.readAsString()).trim()) ?? 0) + 1;
    }
    await _writeAtomic(file, '$next');
    final now = DateTime.now();
    final day =
        '${now.year}${now.month.toString().padLeft(2, '0')}${now.day.toString().padLeft(2, '0')}';
    return 'L-$day-${next.toString().padLeft(4, '0')}';
  }

  Future<Directory> _userDir(int businessId, int userId) async {
    final root = await _root();
    return Directory(_join(_join(root.path, '$businessId'), 'u$userId'));
  }

  Future<void> _writeAtomic(File file, String contents) async {
    await file.parent.create(recursive: true);
    final tmp = File('${file.path}.tmp');
    await tmp.writeAsString(contents, flush: true);
    if (await file.exists()) {
      await file.delete();
    }
    await tmp.rename(file.path);
  }

  Future<void> _deleteQuiet(File file) async {
    try {
      if (await file.exists()) await file.delete();
    } catch (_) {}
  }

  String _fileName(String requestId) {
    final safe = requestId.replaceAll(RegExp(r'[^A-Za-z0-9._-]'), '_');
    return '$safe.json';
  }

  String _join(String a, String b) => '$a${Platform.pathSeparator}$b';
}
