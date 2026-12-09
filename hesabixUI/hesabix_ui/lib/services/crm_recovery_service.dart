// Research-only frontend contract. No production route or retry policy.
import 'package:dio/dio.dart';
import '../core/api_client.dart';

const recoverySources = [
  'all', 'notification', 'sms', 'lead_outbox', 'deal_outbox',
  'unproven_processing',
];

class RecoveryItem {
  final String source;
  final int enrollmentId;
  final int? stepOrder;
  final String status;
  final DateTime? claimedAt;
  final bool stale;
  final bool cancellationRequested;
  final bool eligible;
  const RecoveryItem({
    required this.source, required this.enrollmentId, required this.stepOrder,
    required this.status, required this.claimedAt, required this.stale,
    required this.cancellationRequested, required this.eligible,
  });

  factory RecoveryItem.fromJson(Map<String, dynamic> json) {
    final source = json['source'];
    final id = json['enrollment_id'];
    final step = json['step_order'];
    final status = json['status'];
    final timestamp = json['claimed_at'];
    if (source is! String || source == 'all' || !recoverySources.contains(source) ||
        id is! int || id <= 0 || id > 2147483647 ||
        (source == 'unproven_processing' ? step != null : step is! int || step <= 0 || step > 2147483647) ||
        !['processing', 'claimed', 'review_required'].contains(status) ||
        json['stale'] is! bool || json['cancellation_requested'] is! bool ||
        json['eligible_for_quarantine'] is! bool ||
        (source == 'unproven_processing' ? timestamp != null : timestamp is! String)) {
      throw const FormatException('Invalid recovery record');
    }
    final claimed = timestamp == null ? null : DateTime.parse(timestamp as String);
    if (claimed != null && !claimed.isUtc) {
      throw const FormatException('Invalid recovery timestamp');
    }
    return RecoveryItem(source: source, enrollmentId: id, stepOrder: step as int?,
      status: status as String, claimedAt: claimed, stale: json['stale'] == true,
      cancellationRequested: json['cancellation_requested'] == true,
      eligible: json['eligible_for_quarantine'] == true);
  }

  String get identity => '$source:$enrollmentId:$stepOrder';
  bool canQuarantine(String lifecycle) =>
      lifecycle == 'draining' && eligible && stale && stepOrder != null &&
      source != 'unproven_processing' &&
      ((['notification', 'sms'].contains(source) && status == 'processing') ||
       (['lead_outbox', 'deal_outbox'].contains(source) && status == 'claimed'));
}

class RecoveryPageData {
  final String lifecycle;
  final List<RecoveryItem> items;
  final Map<String, dynamic>? nextCursor;
  const RecoveryPageData(this.lifecycle, this.items, this.nextCursor);

  factory RecoveryPageData.fromJson(Map<String, dynamic> json) {
    final state = json['lifecycle_state'];
    final raw = json['items'];
    final more = json['has_more'];
    final cursor = json['next_cursor'];
    if (!['disabled', 'admission_enabled', 'running', 'draining', 'paused'].contains(state) ||
        raw is! List || raw.length > 100 || more is! bool ||
        (more ? cursor is! Map || raw.isEmpty : cursor != null)) {
      throw const FormatException('Invalid recovery page');
    }
    final items = raw.map((e) => RecoveryItem.fromJson(Map<String, dynamic>.from(e as Map))).toList();
    Map<String, dynamic>? next;
    if (more) {
      final last = items.last;
      if (cursor['after_source'] != last.source ||
          cursor['after_enrollment_id'] != last.enrollmentId ||
          cursor['after_step_order'] != (last.stepOrder ?? 0)) {
        throw const FormatException('Invalid recovery cursor');
      }
      next = {'after_source': last.source, 'after_enrollment_id': last.enrollmentId,
        'after_step_order': last.stepOrder ?? 0};
    }
    return RecoveryPageData(state as String, List.unmodifiable(items), next);
  }
}

abstract class CrmRecoveryGateway {
  Future<RecoveryPageData> inventory(int businessId, {required String source,
    required String status, Map<String, dynamic>? cursor});
  Future<Map<String, dynamic>> lifecycle(int businessId);
  Future<void> quarantine(int businessId, RecoveryItem item, {required bool attested});
}

class CrmRecoveryService implements CrmRecoveryGateway {
  final ApiClient client;
  CrmRecoveryService(this.client);

  String _path(int id) {
    if (id <= 0 || id > 2147483647) throw ArgumentError('Invalid business ID');
    return '/api/v1/crm/businesses/$id/automation/lifecycle';
  }

  Map<String, dynamic> _data(Response<dynamic> response) {
    final raw = response.data;
    if (response.statusCode != 200 || raw is! Map || raw['data'] is! Map ||
        raw['success'] == false) {
      throw const FormatException('Invalid recovery response');
    }
    return Map<String, dynamic>.from(raw['data'] as Map);
  }

  @override
  Future<RecoveryPageData> inventory(int businessId, {required String source,
      required String status, Map<String, dynamic>? cursor}) async {
    final response = await client.get<dynamic>('${_path(businessId)}/recovery',
      query: {'source': source, 'status': status, 'limit': 50, ...?cursor});
    return RecoveryPageData.fromJson(_data(response));
  }

  @override
  Future<Map<String, dynamic>> lifecycle(int businessId) async =>
      _data(await client.get<dynamic>(_path(businessId)));

  @override
  Future<void> quarantine(int businessId, RecoveryItem item, {required bool attested}) async {
    if (!attested || !item.canQuarantine('draining')) throw StateError('Claim not eligible');
    final outbox = item.source == 'lead_outbox' || item.source == 'deal_outbox';
    final response = await client.post<dynamic>(
      '${_path(businessId)}/${outbox ? 'claims' : 'processing'}/quarantine',
      data: {'enrollment_id': item.enrollmentId, 'step_order': item.stepOrder,
        'worker_stopped_attested': true,
        if (outbox) 'entity_type': item.source == 'lead_outbox' ? 'lead' : 'deal'});
    final data = _data(response);
    if (data['status'] != 'review_required' || data['enrollment_id'] != item.enrollmentId ||
        data['step_order'] != item.stepOrder || data['delivery_confirmed'] != false ||
        data['replay_authorized'] != false ||
        (!outbox && data['quota_refunded'] != false)) {
      throw const FormatException('Unconfirmed quarantine response');
    }
  }
}

String recoveryErrorMessage(Object error) {
  final code = error is DioException ? error.response?.statusCode : null;
  return switch (code) {
    401 => 'ابتدا وارد حساب کاربری شوید.',
    403 => 'دسترسی فقط برای مالک کسب‌وکار مجاز است.',
    409 => 'وضعیت تغییر کرده یا عملیات مجاز نیست. فهرست را تازه کنید.',
    422 => 'درخواست نامعتبر است.',
    _ => 'وضعیت سرویس مشخص نیست. فهرست را تازه کنید؛ درخواست را خودکار تکرار نکنید.',
  };
}
