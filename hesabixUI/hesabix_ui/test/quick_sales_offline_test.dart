import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/models/customer_model.dart';
import 'package:hesabix_ui/services/document_policy_guard.dart';
import 'package:hesabix_ui/services/errors/api_error.dart';
import 'package:hesabix_ui/services/quick_sales_offline_catalog.dart';
import 'package:hesabix_ui/services/quick_sales_offline_failure.dart';
import 'package:hesabix_ui/services/quick_sales_offline_outbox.dart';
import 'package:hesabix_ui/services/quick_sales_offline_sync.dart';
import 'package:pdf/widgets.dart' as pw;

import 'package:hesabix_ui/services/quick_sales_offline_receipt.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late Directory root;

  setUp(() async {
    root = await Directory.systemTemp.createTemp('qs_offline_');
    QuickSalesOfflineCatalog.rootOverride = Directory(
      '${root.path}${Platform.pathSeparator}catalog',
    );
  });

  tearDown(() async {
    QuickSalesOfflineCatalog.rootOverride = null;
    if (await root.exists()) {
      await root.delete(recursive: true);
    }
  });

  QuickSalesOfflineOutbox outbox() => QuickSalesOfflineOutbox(root: root);

  Map<String, dynamic> payload(String requestId) => {
    'invoice_type': 'invoice_sales',
    'extra_info': {'quick_sale': true, 'quick_sale_request_id': requestId},
    'lines': [
      {'product_id': 7, 'quantity': 1},
    ],
  };

  test('queue keeps one file per sale and survives an interrupted send', () async {
    final box = outbox();
    final first = await box.enqueue(
      businessId: 4,
      userId: 9,
      requestId: 'sale-request-0001',
      payload: payload('sale-request-0001'),
      postActions: const {'should_print': true, 'person_id': 3},
    );
    final again = await box.enqueue(
      businessId: 4,
      userId: 9,
      requestId: 'sale-request-0001',
      payload: payload('sale-request-0001'),
      postActions: const {'should_print': true, 'person_id': 3},
    );
    expect(again.localReceiptNo, first.localReceiptNo);
    expect(
      await box.waitingCount(businessId: 4, userId: 9),
      1,
    );

    await box.markSyncing(again);
    await box.requeueInterrupted(businessId: 4, userId: 9);
    final pending = await box.list(
      businessId: 4,
      userId: 9,
      statuses: {QuickSalesOfflineStatus.pending},
    );
    expect(pending, hasLength(1));
    expect(pending.single.requestId, 'sale-request-0001');
  });

  test('outbox is isolated per user and does not resend a synced sale', () async {
    final box = outbox();
    final sale = await box.enqueue(
      businessId: 4,
      userId: 9,
      requestId: 'sale-request-0002',
      payload: payload('sale-request-0002'),
      postActions: const {},
    );
    await box.enqueue(
      businessId: 4,
      userId: 8,
      requestId: 'sale-request-0002',
      payload: payload('sale-request-0002'),
      postActions: const {},
    );
    final synced = await box.markSynced(sale, invoiceId: 15, invoiceCode: 'F-15');
    final replay = await box.enqueue(
      businessId: 4,
      userId: 9,
      requestId: 'sale-request-0002',
      payload: payload('sale-request-0002'),
      postActions: const {},
    );
    expect(replay.status, QuickSalesOfflineStatus.synced);
    expect(replay.invoiceCode, 'F-15');
    expect(synced.invoiceId, 15);
    expect(await box.waitingCount(businessId: 4, userId: 9), 0);
    expect(await box.waitingCount(businessId: 4, userId: 8), 1);
  });

  test('flush posts pending sales once and stops when the network drops', () async {
    final box = outbox();
    await box.enqueue(
      businessId: 2,
      userId: 1,
      requestId: 'sale-request-0003',
      payload: payload('sale-request-0003'),
      postActions: const {'should_print': true},
    );
    await Future<void>.delayed(const Duration(milliseconds: 5));
    await box.enqueue(
      businessId: 2,
      userId: 1,
      requestId: 'sale-request-0004',
      payload: payload('sale-request-0004'),
      postActions: const {},
    );
    await Future<void>.delayed(const Duration(milliseconds: 5));
    await box.enqueue(
      businessId: 2,
      userId: 1,
      requestId: 'sale-request-0006',
      payload: payload('sale-request-0006'),
      postActions: const {},
    );
    final attempted = <String>[];
    final sync = QuickSalesOfflineSync();
    final events = await sync.flush(
      outbox: box,
      businessId: 2,
      userId: 1,
      enqueue: (body) async {
        final requestId = (body['extra_info'] as Map)['quick_sale_request_id'];
        attempted.add('$requestId');
        if (requestId == 'sale-request-0003') {
          return {
            'status': 'completed',
            'invoice_id': 21,
            'invoice_code': 'F-21',
          };
        }
        throw DioException(
          requestOptions: RequestOptions(path: '/quick-sales'),
          type: DioExceptionType.connectionError,
          message: 'connection error',
        );
      },
    );
    expect(attempted, ['sale-request-0003', 'sale-request-0004']);
    expect(events.single.kind, QuickSalesOfflineFlushKind.synced);
    expect(events.single.sale.invoiceCode, 'F-21');
    final pending = await box.list(
      businessId: 2,
      userId: 1,
      statuses: {QuickSalesOfflineStatus.pending},
    );
    expect(
      pending.map((sale) => sale.requestId).toList(),
      ['sale-request-0004', 'sale-request-0006'],
    );
  });

  test('a rejected sale stays for review and is not posted again', () async {
    final box = outbox();
    await box.enqueue(
      businessId: 2,
      userId: 1,
      requestId: 'sale-request-0005',
      payload: payload('sale-request-0005'),
      postActions: const {},
    );
    var calls = 0;
    final sync = QuickSalesOfflineSync();
    final events = await sync.flush(
      outbox: box,
      businessId: 2,
      userId: 1,
      enqueue: (_) async {
        calls++;
        return {
          'status': 'failed',
          'error_code': 'INSUFFICIENT_STOCK',
          'error_message': 'stock',
          'error_details': {
            'shortages': [
              {'product_id': 7},
            ],
          },
        };
      },
    );
    expect(events.single.kind, QuickSalesOfflineFlushKind.needsReview);
    expect(events.single.sale.errorCode, 'INSUFFICIENT_STOCK');
    await sync.flush(
      outbox: box,
      businessId: 2,
      userId: 1,
      enqueue: (_) async {
        calls++;
        return {'status': 'completed'};
      },
    );
    expect(calls, 1);
  });

  test('the newer copy is kept when pending and syncing files both exist', () async {
    final box = outbox();
    const requestId = 'sale-request-0008';
    Future<void> writeCopy({
      required String status,
      required DateTime updatedAt,
    }) async {
      final dir = Directory(
        '${root.path}${Platform.pathSeparator}4${Platform.pathSeparator}u9${Platform.pathSeparator}$status',
      );
      await dir.create(recursive: true);
      await File(
        '${dir.path}${Platform.pathSeparator}$requestId.json',
      ).writeAsString(
        jsonEncode({
          'request_id': requestId,
          'business_id': 4,
          'user_id': 9,
          'payload': payload(requestId),
          'status': status,
          'local_receipt_no': 'L-0001',
          'post_actions': <String, dynamic>{},
          'stock_applied': true,
          'created_at': updatedAt.toIso8601String(),
          'updated_at': updatedAt.toIso8601String(),
        }),
      );
    }

    final older = DateTime.utc(2026, 1, 1, 0, 0, 1);
    final newer = DateTime.utc(2026, 1, 1, 0, 0, 2);
    await writeCopy(status: 'syncing', updatedAt: older);
    await writeCopy(status: 'pending', updatedAt: newer);
    final listed = await box.list(businessId: 4, userId: 9);
    expect(listed.single.status, QuickSalesOfflineStatus.pending);
    expect(
      File(
        '${root.path}${Platform.pathSeparator}4${Platform.pathSeparator}u9${Platform.pathSeparator}pending${Platform.pathSeparator}$requestId.json',
      ).existsSync(),
      isTrue,
    );
    expect(
      File(
        '${root.path}${Platform.pathSeparator}4${Platform.pathSeparator}u9${Platform.pathSeparator}syncing${Platform.pathSeparator}$requestId.json',
      ).existsSync(),
      isFalse,
    );
  });

  test('a json tmp left by a crash becomes the sale file', () async {
    final box = outbox();
    const requestId = 'sale-request-0009';
    final dir = Directory(
      '${root.path}${Platform.pathSeparator}4${Platform.pathSeparator}u9${Platform.pathSeparator}pending',
    );
    await dir.create(recursive: true);
    final updatedAt = DateTime.utc(2026, 1, 2);
    await File(
      '${dir.path}${Platform.pathSeparator}$requestId.json.tmp',
    ).writeAsString(
      jsonEncode({
        'request_id': requestId,
        'business_id': 4,
        'user_id': 9,
        'payload': payload(requestId),
        'status': 'pending',
        'local_receipt_no': 'L-0009',
        'post_actions': <String, dynamic>{},
        'stock_applied': false,
        'created_at': updatedAt.toIso8601String(),
        'updated_at': updatedAt.toIso8601String(),
      }),
    );
    final listed = await box.list(businessId: 4, userId: 9);
    expect(listed.single.localReceiptNo, 'L-0009');
    expect(
      File('${dir.path}${Platform.pathSeparator}$requestId.json').existsSync(),
      isTrue,
    );
  });

  test('a new review error replaces the previous shortage details', () async {
    final box = outbox();
    final sale = await box.enqueue(
      businessId: 2,
      userId: 1,
      requestId: 'sale-request-0010',
      payload: payload('sale-request-0010'),
      postActions: const {},
    );
    final reviewed = await box.markNeedsReview(
      sale,
      errorCode: 'INSUFFICIENT_STOCK',
      errorMessage: 'stock',
      errorDetails: const {
        'shortages': [
          {'product_id': 7},
        ],
      },
    );
    final replaced = await box.markNeedsReview(
      reviewed,
      errorCode: 'OTHER',
      errorMessage: 'changed',
    );
    expect(replaced.errorCode, 'OTHER');
    expect(replaced.errorDetails, isNull);
  });

  test('dismissed and unknown job statuses are not treated as accepted', () async {
    final box = outbox();
    await box.enqueue(
      businessId: 2,
      userId: 1,
      requestId: 'sale-request-0011',
      payload: payload('sale-request-0011'),
      postActions: const {},
    );
    final sync = QuickSalesOfflineSync();
    final dismissed = await sync.flush(
      outbox: box,
      businessId: 2,
      userId: 1,
      enqueue: (_) async => {'status': 'dismissed', 'error_message': 'gone'},
    );
    expect(dismissed.single.kind, QuickSalesOfflineFlushKind.needsReview);
    expect(dismissed.single.sale.errorCode, 'QUICK_SALE_DISMISSED');

    await box.enqueue(
      businessId: 2,
      userId: 1,
      requestId: 'sale-request-0012',
      payload: payload('sale-request-0012'),
      postActions: const {},
    );
    await Future<void>.delayed(const Duration(milliseconds: 5));
    await box.enqueue(
      businessId: 2,
      userId: 1,
      requestId: 'sale-request-0013',
      payload: payload('sale-request-0013'),
      postActions: const {},
    );
    final sent = <String>[];
    final unknown = await sync.flush(
      outbox: box,
      businessId: 2,
      userId: 1,
      enqueue: (body) async {
        sent.add('${(body['extra_info'] as Map)['quick_sale_request_id']}');
        return <String, dynamic>{};
      },
    );
    expect(unknown, isEmpty);
    expect(sent, ['sale-request-0012']);
    final pending = await box.list(
      businessId: 2,
      userId: 1,
      statuses: {QuickSalesOfflineStatus.pending},
    );
    expect(
      pending.map((sale) => sale.requestId),
      containsAll(['sale-request-0012', 'sale-request-0013']),
    );
  });

  test('wrapped api errors keep the nested shortage list', () {
    final info = QuickSalesOfflineFailure.describe(
      DioException(
        requestOptions: RequestOptions(path: '/'),
        error: const ApiErrorDetails(
          code: 'INSUFFICIENT_STOCK',
          message: 'stock',
          details: {
            'code': 'INSUFFICIENT_STOCK',
            'details': {
              'shortages': [
                {'product_id': 7},
              ],
            },
          },
        ),
      ),
    );
    expect(info.code, 'INSUFFICIENT_STOCK');
    expect(info.details?['shortages'], isA<List>());
  });

  test('network failures are retryable and policy denials are not', () {
    expect(
      QuickSalesOfflineFailure.isRetryable(
        DioException(
          requestOptions: RequestOptions(path: '/'),
          type: DioExceptionType.receiveTimeout,
        ),
      ),
      isTrue,
    );
    expect(
      QuickSalesOfflineFailure.isRetryable(
        DioException(
          requestOptions: RequestOptions(path: '/'),
          type: DioExceptionType.badResponse,
          response: Response(
            requestOptions: RequestOptions(path: '/'),
            statusCode: 400,
          ),
        ),
      ),
      isFalse,
    );
    expect(
      QuickSalesOfflineFailure.isRetryable(
        DocumentPolicyException('denied', code: 'NO_FISCAL_YEAR'),
      ),
      isFalse,
    );
  });

  test('catalog search prefers an exact barcode and lowers cached stock', () async {
    await QuickSalesOfflineCatalog.rememberProducts(
      businessId: 3,
      userId: 5,
      products: [
        {'id': 1, 'name': 'شیر', 'code': '100', 'barcode': '111'},
        {'id': 2, 'name': 'نان', 'code': '200', 'barcode': '222'},
      ],
    );
    await QuickSalesOfflineCatalog.rememberStocks(
      businessId: 3,
      userId: 5,
      stocks: const {1: 4, 2: 1},
    );
    await QuickSalesOfflineCatalog.rememberCustomers(
      businessId: 3,
      userId: 5,
      customers: const [Customer(id: 8, name: 'مریم', phone: '09120000000')],
    );
    final found = await QuickSalesOfflineCatalog.searchProducts(
      businessId: 3,
      userId: 5,
      query: '222',
    );
    expect(found.single['name'], 'نان');
    final persian = await QuickSalesOfflineCatalog.searchProducts(
      businessId: 3,
      userId: 5,
      query: '۲۲۲',
    );
    expect(persian.single['name'], 'نان');
    await Future.wait([
      QuickSalesOfflineCatalog.rememberStocks(
        businessId: 3,
        userId: 5,
        stocks: const {1: 9},
      ),
      QuickSalesOfflineCatalog.adjustStock(
        businessId: 3,
        userId: 5,
        productId: 2,
        delta: -1,
      ),
    ]);
    final stocks = await QuickSalesOfflineCatalog.stocks(businessId: 3, userId: 5);
    expect(stocks[1], 9);
    expect(stocks[2], 0);
    final customers = await QuickSalesOfflineCatalog.searchCustomers(
      businessId: 3,
      userId: 5,
      query: '0912',
    );
    expect(customers.single.name, 'مریم');
    expect(
      await QuickSalesOfflineCatalog.searchProducts(
        businessId: 3,
        userId: 6,
        query: '222',
      ),
      isEmpty,
    );
  });

  test('temporary receipt pdf is not empty', () async {
    final fontFile = File('assets/fonts/Vazirmatn-Regular.ttf');
    final boldFile = File('assets/fonts/Vazirmatn-Bold.ttf');
    final regular = pw.Font.ttf(ByteData.sublistView(fontFile.readAsBytesSync()));
    final bold = pw.Font.ttf(ByteData.sublistView(boldFile.readAsBytesSync()));
    final bytes = await buildQuickSalesOfflineReceipt(
      regular: regular,
      bold: bold,
      title: 'رسید موقت',
      localNumberLabel: 'شماره',
      localReceiptNo: 'L-1',
      note: 'موقت',
      customerLabel: 'مشتری',
      customerName: 'علی',
      totalLabel: 'جمع',
      dateLabel: 'تاریخ',
      documentDate: '2026-12-13',
      totalText: '10',
      lines: const [
        QuickSalesOfflineReceiptLine(
          name: 'شیر',
          quantity: 2,
          unitPrice: 5,
          total: 10,
        ),
      ],
      payments: const [
        QuickSalesOfflineReceiptPayment(label: 'صندوق', amount: 10),
      ],
      formatAmount: (value) => '$value',
    );
    expect(bytes.length, greaterThan(500));
  });
}
