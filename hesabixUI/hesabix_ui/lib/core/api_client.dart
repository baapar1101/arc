import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:go_router/go_router.dart';

import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../config/app_config.dart';
import '../utils/number_normalizer.dart';
import 'auth_store.dart';
import '../services/errors/api_error.dart';
import 'calendar_controller.dart';
import '../main.dart' show navigatorKey;

AppLocalizations _l10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class ApiClientOptions {
  final Duration connectTimeout;
  final Duration receiveTimeout;
  final Map<String, dynamic> defaultHeaders;

  const ApiClientOptions({
    this.connectTimeout = const Duration(seconds: 30),
    this.receiveTimeout = const Duration(seconds: 30), // timeout 30 ثانیه
    this.defaultHeaders = const <String, dynamic>{'Content-Type': 'application/json'},
  });
}

class ApiClient {
  /// Opt out when the request contains authored text that must round-trip exactly.
  static const preserveRequestText = 'preserveRequestText';

  final Dio _dio;
  static Locale? _currentLocale;
  static AuthStore? _authStore;
  static CalendarController? _calendarController;
  static ValueNotifier<int?>? _fiscalYearId;
  static bool _handlingUnauthorized = false;

  static void setCurrentLocale(Locale locale) {
    _currentLocale = locale;
  }

  /// همان localeای که روی MaterialApp است (و متن خطا وقتی [BuildContext] در دسترس نیست).
  static Locale? get currentLocale => _currentLocale;

  static void bindAuthStore(AuthStore store) {
    _authStore = store;
  }

  static AuthStore? getAuthStore() {
    return _authStore;
  }

  static void bindCalendarController(CalendarController controller) {
    _calendarController = controller;
  }

  static CalendarController? getCalendarController() {
    return _calendarController;
  }

  // Fiscal Year binding (allows UI to update selected fiscal year globally)
  static void bindFiscalYear(ValueNotifier<int?> fiscalYearId) {
    _fiscalYearId = fiscalYearId;
  }

  static int? get boundFiscalYearId => _fiscalYearId?.value;

  ApiClient._(this._dio);

  /// آیا درخواست واقعاً با ApiKey ارسال شده؟
  /// اگر نه، 401 یعنی race/باگ کلاینت است نه سشن نامعتبر — نباید logout کنیم.
  static bool _requestHadApiKey(RequestOptions options) {
    final headers = options.headers;
    final raw = (headers['Authorization'] ?? headers['authorization'])?.toString();
    return raw != null && raw.startsWith('ApiKey ') && raw.length > 'ApiKey '.length;
  }

  /// مدیریت خطاهای نامعتبر بودن سشن یا API key
  static void _handleUnauthorizedError({bool requestHadApiKey = true}) {
    if (!requestHadApiKey) return;
    if (_authStore == null || _handlingUnauthorized) return;

    final currentKey = _authStore!.apiKey;
    if (currentKey == null || currentKey.isEmpty) return;

    _handlingUnauthorized = true;
    
    // حذف API key و اطلاعات ورود
    _authStore!.saveApiKey(null).whenComplete(() {
      _handlingUnauthorized = false;
    });
    
    // هدایت به صفحه ورود
    final context = navigatorKey.currentContext;
    if (context != null) {
      // استفاده از Future.microtask برای جلوگیری از خطا در حین پردازش خطا
      Future.microtask(() {
        try {
          context.go('/login');
        } catch (e) {
          // اگر هدایت با خطا مواجه شد، از Navigator استفاده می‌کنیم
          if (navigatorKey.currentState != null) {
            navigatorKey.currentState!.pushNamedAndRemoveUntil(
              '/login',
              (route) => false,
            );
          }
        }
      });
    }
  }

  factory ApiClient({String? baseUrl, ApiClientOptions options = const ApiClientOptions()}) {
    final resolvedBaseUrl = (baseUrl ?? AppConfig.apiBaseUrl).replaceAll(RegExp(r'/+$'), '');
    final dio = Dio(
      BaseOptions(
        baseUrl: resolvedBaseUrl,
        connectTimeout: options.connectTimeout,
        receiveTimeout: options.receiveTimeout,
        headers: options.defaultHeaders,
        responseType: ResponseType.json,
        followRedirects: false,
        validateStatus: (code) => code != null && code >= 200 && code < 400,
      ),
    );

    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          final lang = _currentLocale?.toLanguageTag();
          if (lang != null && lang.isNotEmpty) {
            options.headers['Accept-Language'] = lang;
          }
          final apiKey = _authStore?.apiKey;
          if (apiKey != null && apiKey.isNotEmpty) {
            options.headers['Authorization'] = 'ApiKey $apiKey';
          }
          final deviceId = _authStore?.deviceId;
          if (deviceId != null && deviceId.isNotEmpty) {
            options.headers['X-Device-Id'] = deviceId;
          }
          final calendarType = _calendarController?.calendarType.value;
          if (calendarType != null && calendarType.isNotEmpty) {
            options.headers['X-Calendar-Type'] = calendarType;
          }
          // Inject Fiscal Year header if provided
          final fyId = _fiscalYearId?.value;
          if (fyId != null && fyId > 0) {
            options.headers['X-Fiscal-Year-ID'] = fyId.toString();
          }
          // Inject X-Business-ID header when request targets a specific business
          try {
            final uri = options.uri;
            final path = uri.path;
            // If current business exists, prefer it
            final currentBusinessId = _authStore?.currentBusiness?.id;
            int? resolvedBusinessId = currentBusinessId;
            // Fallback: detect business_id from URL like /api/v1/business/{id}/...
            if (resolvedBusinessId == null) {
              // Match any occurrence of /business/{id} in the path
              final match = RegExp(r"/business/(\d+)(/|$)").firstMatch(path);
              if (match != null) {
                final idStr = match.group(1);
                if (idStr != null) {
                  resolvedBusinessId = int.tryParse(idStr);
                }
              }
            }
            // Fallback: query parameter business_id or businessId
            if (resolvedBusinessId == null && uri.queryParameters.isNotEmpty) {
              final qp = uri.queryParameters;
              final idStr = qp['business_id'] ?? qp['businessId'];
              if (idStr != null && idStr.isNotEmpty) {
                resolvedBusinessId = int.tryParse(idStr);
              }
            }
            if (resolvedBusinessId != null) {
              options.headers['X-Business-ID'] = resolvedBusinessId.toString();
            }
            // Inject X-Currency header from authStore selection (code preferred)
            final currencyCode = _authStore?.selectedCurrencyCode;
            if (currencyCode != null && currencyCode.isNotEmpty) {
              options.headers['X-Currency'] = currencyCode;
            }
          } catch (_) {
            // ignore header injection failures
          }
          if (options.data != null && options.extra[preserveRequestText] != true) {
            options.data = _normalizeRequestData(options.data);
          }
          if (options.queryParameters.isNotEmpty) {
            options.queryParameters = normalizeQueryParameters(options.queryParameters);
          }
          if (kDebugMode) {
            // ignore: avoid_print
          }
          handler.next(options);
        },
        onResponse: (response, handler) {
          if (kDebugMode) {
            // ignore: avoid_print
          }
          handler.next(response);
        },
        onError: (error, handler) {
          final response = error.response;
          if (response != null) {
            try {
              final data = response.data;
              if (data is Map<String, dynamic>) {
                final success = data['success'];
                final errorObj = data['error'];
                if (success == false && errorObj is Map<String, dynamic>) {
                  final errorCode = errorObj['code'] as String?;
                  final apiError = ApiErrorDetails(
                    code: errorCode,
                    message: errorObj['message'] as String?,
                    details: errorObj,
                  );
                  
                  // بررسی خطاهای نامعتبر بودن سشن یا API key
                  final isUnauthorized = response.statusCode == 401 || 
                                       errorCode == 'UNAUTHORIZED' ||
                                       errorCode == 'INVALID_API_KEY' ||
                                       errorCode == 'INVALID_SESSION';
                  
                  if (isUnauthorized && _authStore != null) {
                    // فقط وقتی خود درخواست ApiKey داشته؛ 401 بدون هدر = race کلاینت
                    _handleUnauthorizedError(
                      requestHadApiKey: _requestHadApiKey(error.requestOptions),
                    );
                  }
                  
                  handler.reject(DioException(
                    requestOptions: error.requestOptions,
                    error: apiError,
                    response: response,
                    type: error.type,
                  ));
                  return;
                }
              }
            } catch (_) {
              // ignore parsing failures
            }
          }
          
          // بررسی status code 401 حتی اگر ساختار خطا متفاوت باشد
          if (response != null &&
              response.statusCode == 401 &&
              _authStore != null) {
            _handleUnauthorizedError(
              requestHadApiKey: _requestHadApiKey(error.requestOptions),
            );
          }
          
          if (kDebugMode) {
            // ignore: avoid_print
          }
          handler.next(error);
        },
      ),
    );

    return ApiClient._(dio);
  }

  Future<Response<T>> get<T>(String path, {Map<String, dynamic>? query, Options? options, CancelToken? cancelToken, ResponseType? responseType}) {
    path = _resolveApiPath(path);
    final requestOptions = options ?? Options();
    if (responseType != null) {
      requestOptions.responseType = responseType;
    }
    return _dio.get<T>(path, queryParameters: query, options: requestOptions, cancelToken: cancelToken);
  }

  Future<Response<T>> post<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? query,
    Options? options,
    CancelToken? cancelToken,
    ResponseType? responseType,
    ProgressCallback? onSendProgress,
  }) {
    path = _resolveApiPath(path);
    final requestOptions = options ?? Options();
    if (responseType != null) {
      requestOptions.responseType = responseType;
    }
    return _dio.post<T>(
      path,
      data: data,
      queryParameters: query,
      options: requestOptions,
      cancelToken: cancelToken,
      onSendProgress: onSendProgress,
    );
  }

  /// URI نهایی برای مسیرهای سفارشی خارج از Dio، مثل streaming در Flutter Web.
  Uri resolveUri(String path, {Map<String, dynamic>? query}) {
    final resolvedPath = _resolveApiPath(path);
    final normalizedQuery = normalizeQueryParameters(query ?? const <String, dynamic>{});
    final base = Uri.parse(_dio.options.baseUrl);
    final rawUri = Uri.parse(resolvedPath);
    final uri = rawUri.hasScheme ? rawUri : base.resolve(resolvedPath);
    if (normalizedQuery.isEmpty) {
      return uri;
    }
    final merged = <String, String>{
      ...uri.queryParameters,
      ...normalizedQuery.map((key, value) => MapEntry(key, value?.toString() ?? '')),
    };
    return uri.replace(queryParameters: merged);
  }

  /// Headerهای لازم برای درخواست‌های سفارشی که از interceptor عبور نمی‌کنند.
  Map<String, String> streamingHeadersFor(Uri uri) {
    final headers = <String, String>{
      ..._dio.options.headers.map((key, value) => MapEntry(key, value.toString())),
      'Accept': 'text/event-stream',
      'Cache-Control': 'no-cache',
    };
    final lang = _currentLocale?.toLanguageTag();
    if (lang != null && lang.isNotEmpty) {
      headers['Accept-Language'] = lang;
    }
    final apiKey = _authStore?.apiKey;
    if (apiKey != null && apiKey.isNotEmpty) {
      headers['Authorization'] = 'ApiKey $apiKey';
    }
    final deviceId = _authStore?.deviceId;
    if (deviceId != null && deviceId.isNotEmpty) {
      headers['X-Device-Id'] = deviceId;
    }
    final calendarType = _calendarController?.calendarType.value;
    if (calendarType != null && calendarType.isNotEmpty) {
      headers['X-Calendar-Type'] = calendarType;
    }
    final fyId = _fiscalYearId?.value;
    if (fyId != null && fyId > 0) {
      headers['X-Fiscal-Year-ID'] = fyId.toString();
    }
    final currentBusinessId = _authStore?.currentBusiness?.id;
    if (currentBusinessId != null) {
      headers['X-Business-ID'] = currentBusinessId.toString();
    } else {
      final idStr = uri.queryParameters['business_id'] ?? uri.queryParameters['businessId'];
      final businessId = idStr == null ? null : int.tryParse(idStr);
      if (businessId != null) {
        headers['X-Business-ID'] = businessId.toString();
      }
    }
    final currencyCode = _authStore?.selectedCurrencyCode;
    if (currencyCode != null && currencyCode.isNotEmpty) {
      headers['X-Currency'] = currencyCode;
    }
    return headers;
  }

  Future<Response<T>> put<T>(String path, {Object? data, Map<String, dynamic>? query, Options? options, CancelToken? cancelToken}) {
    path = _resolveApiPath(path);
    return _dio.put<T>(path, data: data, queryParameters: query, options: options, cancelToken: cancelToken);
  }

  Future<Response<T>> patch<T>(String path, {Object? data, Map<String, dynamic>? query, Options? options, CancelToken? cancelToken}) {
    path = _resolveApiPath(path);
    return _dio.patch<T>(path, data: data, queryParameters: query, options: options, cancelToken: cancelToken);
  }

  Future<Response<T>> delete<T>(String path, {Object? data, Map<String, dynamic>? query, Options? options, CancelToken? cancelToken}) {
    path = _resolveApiPath(path);
    return _dio.delete<T>(path, data: data, queryParameters: query, options: options, cancelToken: cancelToken);
  }

  // Change Password API
  Future<Response<Map<String, dynamic>>> changePassword({
    required String currentPassword,
    required String newPassword,
    required String confirmPassword,
  }) {
    return post<Map<String, dynamic>>(
      '/api/v1/auth/change-password',
      data: {
        'current_password': currentPassword,
        'new_password': newPassword,
        'confirm_password': confirmPassword,
      },
    );
  }

  // Download PDF API
  Future<List<int>> downloadPdf(String path, {Map<String, dynamic>? query, Map<String, dynamic>? data}) async {
    final Response<List<int>> response;
    if (data != null) {
      response = await post<List<int>>(
        path,
        data: data,
        query: query,
        responseType: ResponseType.bytes,
        options: Options(
          headers: {
            'Accept': 'application/pdf',
          },
        ),
      );
    } else {
      response = await get<List<int>>(
        path,
        query: query,
        responseType: ResponseType.bytes,
        options: Options(
          headers: {
            'Accept': 'application/pdf',
          },
        ),
      );
    }

    final raw = response.data;
    if (raw == null || raw.isEmpty) {
      throw StateError(_l10n().apiPdfResponseEmpty);
    }

    final bytes = raw is Uint8List ? raw : Uint8List.fromList(raw);
    final contentType = response.headers.value('content-type')?.toLowerCase() ?? '';
    final looksLikePdf = bytes.length >= 4 &&
        bytes[0] == 0x25 &&
        bytes[1] == 0x50 &&
        bytes[2] == 0x44 &&
        bytes[3] == 0x46;

    if (!looksLikePdf) {
      if (contentType.contains('application/json') || bytes.first == 0x7b) {
        throw StateError(_l10n().apiPdfErrorInsteadOfPdf);
      }
      throw StateError(_l10n().apiPdfFileInvalid);
    }

    return bytes;
  }

  // Download Excel API
  Future<List<int>> downloadExcel(String path, {Map<String, dynamic>? params}) async {
    final response = await post<List<int>>(
      path,
      data: params,
      responseType: ResponseType.bytes,
      options: Options(
        headers: {
          'Accept': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        },
      ),
    );
    return response.data ?? [];
  }
}

// Utilities
String _resolveApiPath(String path) {
  // Absolute URL → leave as is
  if (path.startsWith('http://') || path.startsWith('https://')) {
    return path;
  }
  // Ensure leading slash
  final p = path.startsWith('/') ? path : '/$path';
  // If already versioned, keep
  if (p.startsWith('/api/')) {
    return p;
  }
  // Auto-prefix with api version
  return '/api/v1$p'.replaceAll(RegExp(r'//+'), '/');
}

dynamic _normalizeRequestData(dynamic data) {
  if (data is FormData) {
    _normalizeFormDataFields(data);
    return data;
  }
  if (data is Map || data is List || data is String) {
    return normalizeDynamic(data);
  }
  return data;
}

void _normalizeFormDataFields(FormData formData) {
  final fields = formData.fields;
  for (var i = 0; i < fields.length; i++) {
    final entry = fields[i];
    final normalized = toEnglishDigits(entry.value);
    if (normalized != entry.value) {
      fields[i] = MapEntry(entry.key, normalized);
    }
  }
}

