import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../core/api_client.dart';

class AdminSystemSettingsService {
  final ApiClient _api;
  AdminSystemSettingsService(this._api);

  Future<Map<String, dynamic>> getNotificationsConfig() async {
    final res = await _api.get<Map<String, dynamic>>('/api/v1/admin/system-settings/notifications');
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> putNotificationsConfig(Map<String, dynamic> data) async {
    final res = await _api.put<Map<String, dynamic>>('/api/v1/admin/system-settings/notifications', data: data);
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> registerTelegramWebhook({bool dropPendingUpdates = false}) async {
    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/notifications/telegram/webhook',
      query: {'drop_pending_updates': dropPendingUpdates},
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> registerBaleWebhook({bool dropPendingUpdates = false}) async {
    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/notifications/bale/webhook',
      query: {'drop_pending_updates': dropPendingUpdates},
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> getSystemConfiguration() async {
    final res = await _api.get<Map<String, dynamic>>('/api/v1/admin/system-settings/configuration');
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  /// گزارش رویدادهای امنیت احراز هویت / کپچا (بازه زمانی اخیر).
  Future<Map<String, dynamic>> getAuthSecurityReport({int hours = 24, int limit = 80}) async {
    final res = await _api.get<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/auth-security-report',
      query: {'hours': hours.toString(), 'limit': limit.toString()},
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> testSupportAutoReply({
    String? source,
    String? model,
  }) async {
    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/support-auto-reply/test',
      data: {
        if (source != null) 'support_ticket_reply_source': source,
        if (model != null) 'support_ticket_reply_model': model,
      },
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> updateSystemConfiguration(Map<String, dynamic> data) async {
    final res = await _api.put<Map<String, dynamic>>('/api/v1/admin/system-settings/configuration', data: data);
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> getRedisConfiguration() async {
    final res = await _api.get<Map<String, dynamic>>('/api/v1/admin/system-settings/redis');
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> updateRedisConfiguration(Map<String, dynamic> data) async {
    final res = await _api.put<Map<String, dynamic>>('/api/v1/admin/system-settings/redis', data: data);
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> testRedisConnection() async {
    final res = await _api.post<Map<String, dynamic>>('/api/v1/admin/system-settings/redis/test');
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> getNotificationSmsPricing() async {
    final res = await _api.get<Map<String, dynamic>>('/api/v1/admin/system-settings/notification-sms-pricing');
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> setNotificationSmsPricing({
    double? pricePerSms,
    Map<String, double>? eventTypePrices,
  }) async {
    final data = <String, dynamic>{};
    if (pricePerSms != null) {
      data['price_per_sms'] = pricePerSms;
    }
    if (eventTypePrices != null) {
      data['event_type_prices'] = eventTypePrices;
    }
    final res = await _api.put<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/notification-sms-pricing',
      data: data,
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> startDatabaseBackup({String? storageConfigId}) async {
    final delivery = (storageConfigId == null || storageConfigId.isEmpty) ? 'local' : 'storage';
    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/database-backup',
      data: {
        if (storageConfigId != null && storageConfigId.isNotEmpty) 'storage_config_id': storageConfigId,
      },
      query: {'delivery': delivery, 'compress': 'true'},
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<List<Map<String, dynamic>>> listDatabaseBackups() async {
    final res = await _api.get<Map<String, dynamic>>('/api/v1/admin/system-settings/database-backups');
    final items = res.data?['data']?['items'];
    if (items is! List) return const [];
    return items.whereType<Map>().map((item) => Map<String, dynamic>.from(item)).toList();
  }

  Future<Uint8List> downloadStoredDatabaseBackup(String backupId) async {
    final res = await _api.get<List<int>>(
      '/api/v1/admin/system-settings/database-backups/$backupId/download',
      responseType: ResponseType.bytes,
      options: Options(
        headers: {'Accept': 'application/octet-stream'},
        receiveTimeout: const Duration(minutes: 30),
      ),
    );
    return Uint8List.fromList(res.data ?? const <int>[]);
  }

  Future<void> deleteDatabaseBackup(String backupId) async {
    await _api.delete('/api/v1/admin/system-settings/database-backups/$backupId');
  }

  Future<Map<String, dynamic>> getDatabaseBackupSchedule() async {
    final res = await _api.get<Map<String, dynamic>>('/api/v1/admin/system-settings/database-backup/schedule');
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> saveDatabaseBackupSchedule(Map<String, dynamic> payload) async {
    final res = await _api.put<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/database-backup/schedule',
      data: payload,
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  /// ایجاد بکاپ دیتابیس و دانلود مستقیم. برگرداندن بایت‌های فایل.
  Future<Uint8List> createDatabaseBackupDownload({bool compress = true}) async {
    final res = await _api.post<List<int>>(
      '/api/v1/admin/system-settings/database-backup',
      data: {},
      query: {'delivery': 'download', 'compress': compress.toString()},
      responseType: ResponseType.bytes,
      options: Options(
        headers: {'Accept': 'application/octet-stream'},
        receiveTimeout: const Duration(minutes: 10),
      ),
    );
    final data = res.data ?? const <int>[];
    return Uint8List.fromList(data);
  }

  /// ارسال بکاپ دیتابیس به ایمیل.
  Future<Map<String, dynamic>> createDatabaseBackupEmail({
    required String email,
    bool compress = true,
  }) async {
    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/database-backup',
      data: {'email': email},
      query: {'delivery': 'email', 'compress': compress.toString()},
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  /// ارسال بکاپ دیتابیس به FTP.
  Future<Map<String, dynamic>> createDatabaseBackupFtp({
    required String storageConfigId,
    bool compress = true,
  }) async {
    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/database-backup',
      data: {'storage_config_id': storageConfigId},
      query: {'delivery': 'ftp', 'compress': compress.toString()},
    );
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }

  /// ریستور دیتابیس از فایل بکاپ. برگرداندن job_id برای پیگیری وضعیت.
  Future<String> startDatabaseRestore({
    required List<int> fileBytes,
    required String filename,
    required String confirmation,
  }) async {
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(
        fileBytes,
        filename: filename,
      ),
    });

    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/admin/system-settings/database-restore',
      data: formData,
      query: {'confirmation': confirmation},
      options: Options(
        headers: {'Content-Type': 'multipart/form-data'},
        receiveTimeout: const Duration(seconds: 10),
      ),
    );

    final data = res.data?['data'] as Map?;
    final jobId = data?['job_id'] as String?;
    if (jobId == null || jobId.isEmpty) {
      throw Exception('job_id دریافت نشد');
    }
    return jobId;
  }

  /// دریافت وضعیت job ریستور دیتابیس.
  Future<Map<String, dynamic>> getJobStatus(String jobId) async {
    final res = await _api.get<Map<String, dynamic>>('/api/v1/jobs/$jobId');
    return Map<String, dynamic>.from(res.data?['data'] as Map? ?? const {});
  }
}


