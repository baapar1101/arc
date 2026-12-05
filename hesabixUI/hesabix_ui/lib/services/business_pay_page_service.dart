import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class BusinessPayPageService {
  BusinessPayPageService({ApiClient? apiClient})
      : _api = apiClient ?? ApiClient();

  final ApiClient _api;

  Future<bool> isFeatureEnabled(int businessId) async {
    final response = await _api.get<Map<String, dynamic>>(
      '/api/v1/businesses/$businessId/pay-page/status',
    );
    final data = _data(response.data, _svcL10n().payLnkErrorLoadingPayLinkStatus);
    final value = data['is_enabled'];
    if (value == true || value == 1) return true;
    if (value is String) {
      final s = value.trim().toLowerCase();
      return s == 'true' || s == '1';
    }
    return false;
  }

  Future<Map<String, dynamic>> getSettings(int businessId) async {
    final response = await _api.get<Map<String, dynamic>>(
      '/api/v1/businesses/$businessId/pay-page',
    );
    return _data(response.data, _svcL10n().payLnkErrorLoadingPayLinkSettings);
  }

  Future<Map<String, dynamic>> updateSettings(
    int businessId,
    Map<String, dynamic> payload,
  ) async {
    final response = await _api.put<Map<String, dynamic>>(
      '/api/v1/businesses/$businessId/pay-page',
      data: payload,
    );
    return _data(response.data, _svcL10n().payLnkErrorSavingPayLinkSettings);
  }

  Future<Map<String, dynamic>> createRequest(
    int businessId, {
    double? amount,
    String? name,
    String? mobile,
    String? note,
    bool sendSms = false,
  }) async {
    final response = await _api.post<Map<String, dynamic>>(
      '/api/v1/businesses/$businessId/pay-page/requests',
      data: {
        if (amount != null) 'amount': amount,
        if (name != null && name.trim().isNotEmpty) 'name': name.trim(),
        if (mobile != null && mobile.trim().isNotEmpty) 'mobile': mobile.trim(),
        if (note != null && note.trim().isNotEmpty) 'note': note.trim(),
        'send_sms': sendSms,
      },
    );
    return _data(response.data, _svcL10n().payLnkErrorCreatingThePayLink);
  }

  Future<Map<String, dynamic>> checkUsername(int businessId, String username) async {
    final response = await _api.get<Map<String, dynamic>>(
      '/api/v1/businesses/$businessId/pay-page/username-availability',
      query: {'username': username},
    );
    return _data(response.data, _svcL10n().payLnkErrorCheckingTheUsername);
  }

  Map<String, dynamic> _data(Map<String, dynamic>? body, String fallback) {
    if (body != null && body['success'] == true && body['data'] is Map) {
      return (body['data'] as Map).cast<String, dynamic>();
    }
    throw Exception(body?['message'] ?? fallback);
  }
}
