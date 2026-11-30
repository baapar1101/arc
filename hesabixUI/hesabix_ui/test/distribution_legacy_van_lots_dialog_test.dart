import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/distribution_service.dart';
import 'package:hesabix_ui/widgets/distribution/distribution_legacy_van_lots_dialog.dart';

class _FakeDistributionService extends DistributionService {
  bool approved = false;
  bool remediated = false;

  String get reviewHash => List.filled(64, 'a').join();

  @override
  Future<Map<String, dynamic>> listLegacyVanLots({
    required int businessId,
    required int vanId,
  }) async {
    return {
      'rows': [
        {
          'legacy_row_id': 10,
          'product_id': 3,
          'lot_code': 'BATCH-01',
          'legacy_quantity': '2.000',
          'candidate_ids': [101],
          'status': 'candidate_requires_review',
        },
      ],
    };
  }

  @override
  Future<Map<String, dynamic>> listLegacyVanLotApprovals({
    required int businessId,
    required int vanId,
    int limit = 50,
    int? beforeId,
  }) async {
    return {
      'items': approved
          ? [
              {
                'approval_id': 77,
                'legacy_row_id': 10,
                'native_lot_id': 101,
                'approved_by_user_id': 5,
                'review_hash': reviewHash,
                'evidence_allocation_ids': [51],
                'created_at': '2026-11-30T10:00:00',
              },
            ]
          : <Map<String, dynamic>>[],
    };
  }

  @override
  Future<Map<String, dynamic>> listLegacyVanLotRemediations({
    required int businessId,
    required int vanId,
    int limit = 50,
    int? beforeId,
  }) async {
    return {
      'items': remediated
          ? [
              {
                'remediation_id': 88,
                'legacy_row_id': 10,
                'native_lot_id': 101,
                'applied_by_user_id': 5,
                'created_at': '2026-11-30T10:01:00',
              },
            ]
          : <Map<String, dynamic>>[],
    };
  }

  @override
  Future<Map<String, dynamic>> reviewLegacyVanLot({
    required int businessId,
    required int vanId,
    required int legacyRowId,
  }) async {
    return {
      'review_hash': reviewHash,
      'candidate': {
        'legacy_row_id': 10,
        'product_id': 3,
        'lot_code': 'BATCH-01',
        'legacy_quantity': '2.000',
        'native_quantity': '2.000000',
        'candidate_ids': [101],
        'status': 'candidate_requires_review',
      },
      'posted_warehouse_evidence': [
        {
          'allocation_id': 51,
          'native_lot_id': 101,
          'movement': 'in',
          'document_code': 'GRN-01',
          'document_date': '2026-11-30',
          'quantity_main': '2.000',
        },
      ],
    };
  }

  @override
  Future<Map<String, dynamic>> approveLegacyVanLot({
    required int businessId,
    required int vanId,
    required int legacyRowId,
    required Map<String, dynamic> payload,
  }) async {
    approved = true;
    expect(payload['native_lot_id'], 101);
    expect(payload['review_hash'], reviewHash);
    expect(payload['evidence_allocation_ids'], [51]);
    expect(payload['reason'], 'Signed loading manifest reviewed');
    return {'approval_id': 77};
  }

  @override
  Future<Map<String, dynamic>> remediateLegacyVanLot({
    required int businessId,
    required int vanId,
    required int legacyRowId,
    required int approvalId,
  }) async {
    expect(approvalId, 77);
    remediated = true;
    return {'remediation_id': 88, 'status': 'remediated'};
  }
}

void main() {
  testWidgets('manager can review, approve, and apply a legacy lot identity link', (tester) async {
    final service = _FakeDistributionService();
    await tester.binding.setSurfaceSize(const Size(1200, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    bool? result;

    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('en'),
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(
          body: Builder(
            builder: (context) => Center(
              child: TextButton(
                onPressed: () async {
                  result = await showDistributionLegacyVanLotsDialog(
                    context: context,
                    businessId: 1,
                    vanId: 31,
                    service: service,
                  );
                },
                child: const Text('Open'),
              ),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    expect(find.text('Legacy lot reconciliation'), findsOneWidget);
    expect(find.text('BATCH-01 · Row #10'), findsOneWidget);

    await tester.tap(find.text('Review evidence'));
    await tester.pumpAndSettle();
    expect(find.text('Approve mapping'), findsOneWidget);
    expect(find.text('GRN-01 · 2026-11-30'), findsOneWidget);

    await tester.ensureVisible(find.text('GRN-01 · 2026-11-30'));
    await tester.tap(find.byType(CheckboxListTile).first);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byType(TextField).first);
    await tester.enterText(find.byType(TextField).first, 'Signed loading manifest reviewed');
    await tester.tap(find.text('Approve mapping'));
    await tester.pumpAndSettle();
    expect(service.approved, isTrue);

    await tester.tap(find.text('Review evidence'));
    await tester.pumpAndSettle();
    expect(find.text('Apply approved link'), findsOneWidget);

    await tester.tap(find.text('Apply approved link'));
    await tester.pumpAndSettle();
    expect(find.text('Apply approved identity link?'), findsOneWidget);
    await tester.tap(find.text('Apply'));
    await tester.pumpAndSettle();

    expect(service.remediated, isTrue);
    expect(result, isTrue);
  });
}
