import 'package:hesabix_ui/core/api_client.dart';

class SystemReportsService {
  SystemReportsService(this._api);

  final ApiClient _api;

  Future<Map<String, dynamic>> _dataOf(
    String path, {
    Map<String, dynamic>? query,
  }) async {
    final res = await _api.get<Map<String, dynamic>>(path, query: query);
    final body = res.data;
    final data = body?['data'];
    if (data is Map<String, dynamic>) return data;
    if (data is Map) return Map<String, dynamic>.from(data);
    return <String, dynamic>{};
  }

  Future<Map<String, dynamic>> usersSummary() =>
      _dataOf('/api/v1/users/stats/summary');

  Future<Map<String, dynamic>> onlineUsers({
    int windowMinutes = 5,
    bool includeUsers = false,
    int limit = 40,
    int skip = 0,
  }) => _dataOf(
    '/api/v1/users/stats/online',
    query: {
      'window_minutes': windowMinutes,
      if (includeUsers) 'include_users': true,
      if (includeUsers) 'limit': limit,
      if (includeUsers) 'skip': skip,
    },
  );

  Future<Map<String, dynamic>> signupsTimeline({
    required String startDate,
    required String endDate,
    required String granularity,
  }) => _dataOf(
    '/api/v1/users/stats/signups-timeline',
    query: {
      'start_date': startDate,
      'end_date': endDate,
      'granularity': granularity,
    },
  );

  Future<Map<String, dynamic>> operationsHome() =>
      _dataOf('/api/v1/admin/operations/home');

  Future<Map<String, dynamic>> storageReport({
    int limit = 40,
    int skip = 0,
    String? search,
  }) => _dataOf(
    '/api/v1/admin/operations/reports/storage',
    query: {
      'limit': limit,
      'skip': skip,
      if (search != null && search.isNotEmpty) 'search': search,
    },
  );

  Future<Map<String, dynamic>> inactiveBusinesses({
    int days = 90,
    int limit = 40,
    int skip = 0,
    String? search,
  }) => _dataOf(
    '/api/v1/admin/operations/reports/inactive-businesses',
    query: {
      'days': days,
      'limit': limit,
      'skip': skip,
      if (search != null && search.isNotEmpty) 'search': search,
    },
  );

  Future<Map<String, dynamic>> failedLogins({
    int hours = 24,
    int limit = 40,
    int skip = 0,
    String? search,
  }) => _dataOf(
    '/api/v1/admin/operations/reports/failed-logins',
    query: {
      'hours': hours,
      'limit': limit,
      'skip': skip,
      if (search != null && search.isNotEmpty) 'search': search,
    },
  );

  Future<Map<String, dynamic>> supportStats({
    String? dateFrom,
    String? dateTo,
  }) => _dataOf(
    '/api/v1/admin/support-billing/stats',
    query: {
      if (dateFrom != null && dateFrom.isNotEmpty) 'date_from': dateFrom,
      if (dateTo != null && dateTo.isNotEmpty) 'date_to': dateTo,
    },
  );
}
