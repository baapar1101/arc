import 'dart:async';
// Keep the same Material API as the existing application until its SDK migration.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/models/business_dashboard_models.dart';
import 'package:hesabix_ui/pages/business/crm/crm_recovery_center_page.dart';
import 'package:hesabix_ui/services/crm_recovery_service.dart';

Map<String, dynamic> record({String source = 'sms', String status = 'processing',
  int id = 12, int? step = 1, bool eligible = true, bool stale = true}) => {
  'source': source, 'enrollment_id': id, 'step_order': step, 'status': status,
  'claimed_at': source == 'unproven_processing' ? null : '2026-12-09T01:00:00Z',
  'stale': stale, 'cancellation_requested': false, 'eligible_for_quarantine': eligible,
};

class FakeAuth extends AuthStore {
  bool owner = true;
  String? session = 'fixture-key';
  int id = 7;
  @override
  String? get apiKey => session;
  @override
  BusinessWithPermission get currentBusiness => BusinessWithPermission(
    id: id, name: 'Fixture', businessType: 'fixture', businessField: 'fixture',
    ownerId: 1, createdAt: '', isOwner: owner, role: 'fixture', permissions: {},
  );
  void revoke() { owner = false; notifyListeners(); }
}

class FakeGateway implements CrmRecoveryGateway {
  int reads = 0;
  int writes = 0;
  bool fail = false;
  bool resolved = false;
  Completer<RecoveryPageData>? deferred;
  @override
  Future<RecoveryPageData> inventory(int businessId, {required String source,
      required String status, Map<String, dynamic>? cursor}) async {
    reads++;
    if (deferred != null) return deferred!.future;
    return RecoveryPageData('draining', [
      RecoveryItem.fromJson(record(status: resolved ? 'review_required' : 'processing',
        eligible: !resolved)),
      RecoveryItem.fromJson(record(source: 'unproven_processing', id: 13, step: null,
        eligible: false, stale: false)),
    ], null);
  }
  @override
  Future<Map<String, dynamic>> lifecycle(int businessId) async =>
      {'state': 'draining', 'processing_enrollments': 1, 'lead_claimed': 0,
        'deal_claimed': 0, 'can_pause': false};
  @override
  Future<void> quarantine(int businessId, RecoveryItem item, {required bool attested}) async {
    expect(businessId, 7);
    expect(item.identity, 'sms:12:1');
    expect(attested, isTrue);
    writes++;
    if (fail) throw StateError('sensitive synthetic server error');
    resolved = true;
  }
}

Widget view(FakeAuth auth, FakeGateway gateway, {bool enabled = true}) =>
    MaterialApp(home: CrmRecoveryCenterPage(businessId: 7, authStore: auth,
      gateway: gateway, researchEnabled: enabled));

void main() {
  test('only eligible claimed/processing records can be quarantined', () {
    final item = RecoveryItem.fromJson(record());
    expect(item.canQuarantine('draining'), isTrue);
    expect(item.canQuarantine('running'), isFalse);
    expect(RecoveryItem.fromJson(record(status: 'review_required')).canQuarantine('draining'), isFalse);
    expect(RecoveryItem.fromJson(record(stale: false)).canQuarantine('draining'), isFalse);
    expect(RecoveryItem.fromJson(record(source: 'unproven_processing', step: null)).canQuarantine('draining'), isFalse);
    expect(() => RecoveryItem.fromJson(record(source: 'invalid')), throwsFormatException);
  });
  test('cursor must reference the final record and never carries extra fields', () {
    final page = {
      'lifecycle_state': 'draining', 'items': [record()], 'has_more': true,
      'next_cursor': {'after_source': 'sms', 'after_enrollment_id': 12,
        'after_step_order': 1, 'unexpected': 'ignored'},
    };
    expect(RecoveryPageData.fromJson(page).nextCursor,
      {'after_source': 'sms', 'after_enrollment_id': 12, 'after_step_order': 1});
    page['next_cursor'] = {'after_source': 'sms', 'after_enrollment_id': 99, 'after_step_order': 1};
    expect(() => RecoveryPageData.fromJson(page), throwsFormatException);
  });
  testWidgets('disabled or nonowner page never requests inventory', (tester) async {
    final auth = FakeAuth();
    final gateway = FakeGateway();
    await tester.pumpWidget(view(auth, gateway, enabled: false));
    await tester.pumpAndSettle();
    expect(gateway.reads, 0);
    auth.revoke();
    await tester.pumpWidget(view(auth, gateway));
    await tester.pumpAndSettle();
    expect(gateway.reads, 0);
  });
  testWidgets('quarantine requires explicit attestation, then refreshes without replay', (tester) async {
    final auth = FakeAuth();
    final gateway = FakeGateway();
    await tester.pumpWidget(view(auth, gateway));
    await tester.pumpAndSettle();
    final action = find.byKey(const ValueKey('quarantine-sms:12:1'));
    await tester.ensureVisible(action);
    await tester.tap(action);
    await tester.pumpAndSettle();
    final confirm = find.byKey(const Key('recovery-confirm'));
    expect(tester.widget<FilledButton>(confirm).onPressed, isNull);
    await tester.tap(find.byKey(const Key('recovery-attestation')));
    await tester.pumpAndSettle();
    await tester.tap(confirm);
    await tester.pumpAndSettle();
    expect(gateway.writes, 1);
    expect(gateway.reads, 2);
    expect(action, findsNothing);
    expect(find.byKey(const ValueKey('quarantine-unproven_processing:13:null')), findsNothing);
  });
  testWidgets('ambiguous write refreshes only and never leaks raw error', (tester) async {
    final auth = FakeAuth();
    final gateway = FakeGateway()..fail = true;
    await tester.pumpWidget(view(auth, gateway));
    await tester.pumpAndSettle();
    final action = find.byKey(const ValueKey('quarantine-sms:12:1'));
    await tester.ensureVisible(action);
    await tester.tap(action);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('recovery-attestation')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('recovery-confirm')));
    await tester.pumpAndSettle();
    expect(gateway.writes, 1);
    expect(gateway.reads, 2);
    expect(find.textContaining('sensitive synthetic'), findsNothing);
  });
  testWidgets('revoked ownership discards an in-flight response', (tester) async {
    final auth = FakeAuth();
    final gateway = FakeGateway()..deferred = Completer<RecoveryPageData>();
    await tester.pumpWidget(view(auth, gateway));
    await tester.pump();
    auth.revoke();
    gateway.deferred!.complete(RecoveryPageData('draining',
      [RecoveryItem.fromJson(record())], null));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('sms:12:1')), findsNothing);
    expect(gateway.writes, 0);
  });
}
