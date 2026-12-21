import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/models/customer_model.dart';
import 'package:hesabix_ui/models/invoice_line_item.dart';
import 'package:hesabix_ui/models/quick_sales_parked_sale.dart';
import 'package:hesabix_ui/models/quick_sales_change_resolution.dart';

void main() {
  test('parked-sale storage is isolated by user inside one business', () {
    expect(
      QuickSalesParkedSalesStorage.keyFor(5, 11),
      isNot(QuickSalesParkedSalesStorage.keyFor(5, 12)),
    );
  });

  test('parked-sale storage is isolated by browser-tab scope', () {
    expect(
      QuickSalesParkedSalesStorage.keyFor(12, 3, scope: 'tab-a'),
      isNot(QuickSalesParkedSalesStorage.keyFor(12, 3, scope: 'tab-b')),
    );
  });

  test('parked sale round-trips cart, customer and totals', () {
    final sale = QuickSalesParkedSale(
      id: 'sale-000000000001',
      createdAt: DateTime.utc(2026, 8, 15, 8),
      updatedAt: DateTime.utc(2026, 8, 15, 9),
      customer: const Customer(id: 42, name: 'علی رضایی', phone: '09120000000'),
      cartItems: [
        InvoiceLineItem(
          lineKey: 'line-1',
          productId: 7,
          productCode: 'P-7',
          productName: 'چیپس',
          quantity: 2,
          unitPrice: 15000,
          taxRate: 10,
          warehouseId: 3,
          extraInfo: const {'unit_price_source': 'base'},
        ),
      ],
      warehouseId: 3,
      cashRegisterId: '9',
      documentDate: DateTime.utc(2026, 8, 15),
      documentDescription: 'فروش صندوق',
      globalDiscountType: 'percent',
      globalDiscountValue: '5',
      applyCustomerBalance: true,
      itemCount: 1,
      totalAmount: 33000,
    );

    final parsed = QuickSalesParkedSale.fromJson(sale.toJson());
    expect(parsed.id, 'sale-000000000001');
    expect(parsed.customer?.id, 42);
    expect(parsed.customer?.phone, '09120000000');
    expect(parsed.cartItems, hasLength(1));
    expect(parsed.cartItems.first.productId, 7);
    expect(parsed.cartItems.first.quantity, 2);
    expect(parsed.cartItems.first.warehouseId, 3);
    expect(parsed.cartItems.first.extraInfo?['unit_price_source'], 'base');
    expect(parsed.globalDiscountValue, '5');
    expect(parsed.applyCustomerBalance, isTrue);
    expect(parsed.totalAmount, 33000);
    expect(parsed.isBlank(anonymousCustomerId: 1), isFalse);
  });

  test('blank sale is detected for anonymous customer without items', () {
    final sale = QuickSalesParkedSale(
      id: 'blank',
      createdAt: DateTime.now(),
      updatedAt: DateTime.now(),
      customer: const Customer(id: 1, name: 'ناشناس'),
      documentDate: DateTime.now(),
    );
    expect(sale.isBlank(anonymousCustomerId: 1), isTrue);
    expect(sale.isBlank(anonymousCustomerId: 99), isFalse);
  });

  test('bundle parse rejects wrong version and keeps active id', () {
    expect(
      QuickSalesParkedSalesBundle.tryParse({'version': 2, 'sales': []}),
      isNull,
    );
    final sale = QuickSalesParkedSale(
      id: 'sale-active-0001',
      createdAt: DateTime.now(),
      updatedAt: DateTime.now(),
      documentDate: DateTime.now(),
    );
    final bundle = QuickSalesParkedSalesBundle(
      activeId: sale.id,
      sales: [sale],
    );
    final parsed = QuickSalesParkedSalesBundle.tryParse(bundle.toJson());
    expect(parsed?.activeId, sale.id);
    expect(parsed?.sales, hasLength(1));
  });

  test('invalid stored active id is migrated without losing its basket', () {
    final parsed = QuickSalesParkedSalesBundle.tryParse({
      'version': 1,
      'active_id': 'a',
      'sales': [
        {
          'id': 'a',
          'created_at': DateTime.utc(2026, 10, 31, 8).toIso8601String(),
          'updated_at': DateTime.utc(2026, 10, 31, 9).toIso8601String(),
          'document_date': '2026-10-31',
          'document_description': 'سبد ذخیره‌شده موبایل',
        },
      ],
    });

    expect(parsed, isNotNull);
    expect(parsed!.sales, hasLength(1));
    expect(parsed.activeId, parsed.sales.single.id);
    expect(
      QuickSalesParkedSale.isValidRequestId(parsed.activeId),
      isTrue,
    );
    expect(parsed.activeId, isNot('a'));
    expect(
      parsed.sales.single.documentDescription,
      'سبد ذخیره‌شده موبایل',
    );
  });

  test(
    'completed active sale is replaced by a blank default-customer sale',
    () {
      final now = DateTime.utc(2026, 10, 17);
      const defaultCustomer = Customer(id: 1, name: 'مشتری عمومی');
      final completed = QuickSalesParkedSale(
        id: 'completed',
        createdAt: now,
        updatedAt: now,
        customer: const Customer(id: 42, name: 'زارع'),
        documentDate: now,
        documentDescription: 'فاکتور ثبت‌شده',
      );
      final parked = QuickSalesParkedSale(
        id: 'parked',
        createdAt: now,
        updatedAt: now,
        customer: const Customer(id: 43, name: 'موسوی'),
        documentDate: now,
        documentDescription: 'فروش پارک‌شده',
      );
      final staleBlank = QuickSalesParkedSale(
        id: 'old-blank',
        createdAt: now,
        updatedAt: now,
        customer: defaultCustomer,
        documentDate: now,
      );
      final newBlank = QuickSalesParkedSale(
        id: 'new-blank',
        createdAt: now,
        updatedAt: now,
        customer: defaultCustomer,
        documentDate: now,
      );

      final result =
          QuickSalesParkedSalesBundle(
            activeId: completed.id,
            sales: [completed, parked, staleBlank],
          ).afterCompletedActiveSale(
            blankSale: newBlank,
            anonymousCustomerId: defaultCustomer.id,
          );

      expect(result.activeId, newBlank.id);
      expect(result.sales.map((sale) => sale.id), ['parked', 'new-blank']);
      expect(result.sales.last.customer?.id, defaultCustomer.id);
      expect(
        result.sales.last.isBlank(anonymousCustomerId: defaultCustomer.id),
        isTrue,
      );
    },
  );

  test('parked sale preserves split change resolution', () {
    final sale = QuickSalesParkedSale(
      id: 'change-sale-00001',
      createdAt: DateTime.utc(2026, 10, 14, 8),
      updatedAt: DateTime.utc(2026, 10, 14, 9),
      documentDate: DateTime.utc(2026, 10, 14),
      changeResolution: const QuickSalesChangeResolution(
        overpaymentAmount: 1000000,
        creditAmount: 300000,
        allocations: [
          QuickSalesChangeAllocation(
            id: 'cash-1',
            sourceType: QuickSalesChangeSourceType.cashRegister,
            sourceId: 3,
            sourceName: 'صندوق اصلی',
            amount: 400000,
          ),
          QuickSalesChangeAllocation(
            id: 'bank-1',
            sourceType: QuickSalesChangeSourceType.bank,
            sourceId: 7,
            sourceName: 'بانک سامان',
            amount: 300000,
            commission: 20000,
          ),
        ],
      ),
    );

    final parsed = QuickSalesParkedSale.fromJson(sale.toJson());
    final resolution = parsed.changeResolution;
    expect(resolution, isNotNull);
    expect(resolution!.returnedAmount, 700000);
    expect(resolution.creditAmount, 300000);
    expect(resolution.bankCommission, 20000);
    expect(resolution.isValidFor(1000000, 0.5), isTrue);
  });

  test('failed quick-sale job payload restores cart lines', () {
    final sale = QuickSalesParkedSale.fromInvoiceJobPayload(
      requestId: '8d6b5978-d455-49f1-905a-82bb07051d62',
      payload: {
        'document_date': '2026-12-09',
        'extra_info': {
          'warehouse_id': 9907,
          'totals': {'net': 1150000},
        },
        'lines': [
          {
            'product_id': 808772,
            'quantity': 1,
            'unit_price': 450000,
            'extra_info': {'warehouse_id': 9907, 'unit_price_source': 'base'},
          },
          {
            'product_id': 808954,
            'quantity': 2,
            'unit_price': 350000,
          },
        ],
        'payments': [
          {
            'type': 'cash_register',
            'amount': 500000,
            'cash_register_id': 2589,
            'cash_register_name': 'سامان',
            'transaction_date': '2026-12-09T18:16:33.608',
          },
        ],
      },
    );
    expect(sale, isNotNull);
    expect(sale!.cartItems.length, 2);
    expect(sale.cartItems.first.productId, 808772);
    expect(sale.cartItems.last.quantity, 2);
    expect(sale.warehouseId, 9907);
    expect(sale.payments.single.amount, 500000);
    expect(sale.totalAmount, 1150000);
  });
}
