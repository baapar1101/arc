import 'package:dio/dio.dart';

import 'edge_softphone_route.dart';
import 'edge_browser_http_adapter_stub.dart'
    if (dart.library.js_interop) 'edge_browser_http_adapter_web.dart';
import 'telephony_command_request.dart';

/// Explicit rehearsal transport. A dedicated Dio instance never inherits
/// CRM interceptors, credentials, normalizers or the legacy retry path.
/// Construct only from trusted deployment configuration and a pinned login.
/// Used by foreground clients and the explicitly scoped background observer.
class EdgeSoftphoneTransport {
  EdgeSoftphoneTransport({
    required this.route,
    required String apiKey,
    required bool Function() sameContext,
    this.backgroundObserver = false,
    HttpClientAdapter? adapter,
  }) : _key = apiKey, _sameContext = sameContext, _dio = Dio(BaseOptions(
          connectTimeout: const Duration(seconds: 5),
          receiveTimeout: const Duration(seconds: 5),
          sendTimeout: const Duration(seconds: 5),
          followRedirects: false,
          validateStatus: (status) => status == 200,
          responseType: ResponseType.json,
        )) {
    if (apiKey.isEmpty || apiKey.length > 512 ||
        !RegExp(r'^[!-~]+$').hasMatch(apiKey)) {
      throw ArgumentError('Invalid edge credential');
    }
    // Browser XHR can follow redirects despite Dio.followRedirects=false.
    // Use native Fetch redirect:error before any credential-bearing request.
    final dedicated = adapter ?? createEdgeBrowserHttpAdapter();
    if (dedicated != null) _dio.httpClientAdapter = dedicated;
  }

  final EdgeSoftphoneRoute route;
  final bool backgroundObserver;
  String get sessionOwner => backgroundObserver ? 'android_background' : 'foreground';
  final String _key;
  final bool Function() _sameContext;
  final Dio _dio;
  String? _node;
  String? _session;
  bool _closed = false;
  bool _creating = false;
  final Map<int, String> _hangupAttempts = {};

  void _current() {
    if (_closed || !_sameContext()) {
      throw StateError('Edge login context changed');
    }
  }

  Future<Map<String, dynamic>> _request(String method, Uri uri,
      {Map<String, dynamic>? body}) async {
    _current();
    if (uri.origin != route.origin.origin) {
      throw StateError('Unexpected edge origin');
    }
    try {
      final response = await _dio.requestUri<Map<String, dynamic>>(uri,
        data: body,
        options: Options(method: method, headers: {
          'Authorization': 'ApiKey $_key',
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        }));
      _current();
      final envelope = response.data;
      if (response.statusCode != 200 || response.realUri != uri ||
          envelope?['success'] != true || envelope?['data'] is! Map<String, dynamic>) {
        throw StateError('Unconfirmed edge response');
      }
      return Map<String, dynamic>.from(envelope!['data'] as Map);
    } on DioException catch (error) {
      // Never pass a Dio exception containing credential-bearing headers to
      // UI logs; no automatic retry, even on a lost response.
      throw StateError('Edge request unconfirmed (HTTP ${error.response?.statusCode ?? 'transport'})');
    }
  }

  Future<Map<String, dynamic>> status({bool requireSocket = false}) async {
    final sid = _session;
    if (requireSocket && sid == null) throw StateError('No edge session');
    final data = await _request('GET', sid == null ? route.status :
        route.status.replace(queryParameters: {'session_id': sid}));
    final node = data['node_id'];
    if (data['protocol'] != 'arc-edge-control-v1' ||
        data['business_id'] != route.businessId || data['pbx_id'] != route.pbxId ||
        data['runtime_ready'] != true || data['connector_authenticated'] != true ||
        data['mutating_control_enabled'] != true || node is! String || node.isEmpty ||
        (_node != null && _node != node) || data['session_id'] != sid ||
        (requireSocket && data['ws_client_connected'] != true)) {
      throw StateError('Edge scope or readiness not confirmed');
    }
    _node = node;
    return data;
  }

  Future<Map<String, dynamic>> createSession({
    Map<String, dynamic> clientInfo = const {},
    String? recoverFrom,
  }) async {
    _current();
    // An ambiguous creation cannot be retried or replaced on this transport.
    if (_creating || _session != null) throw StateError('Edge session already attempted');
    if (recoverFrom != null && !EdgeSoftphoneRoute.validUuid(recoverFrom)) {
      throw ArgumentError('Invalid prior session identity');
    }
    if (backgroundObserver && recoverFrom == null) {
      throw StateError('Background observer requires a terminal idle session');
    }
    _creating = true;
    final readiness = await status();
    if (backgroundObserver &&
        (readiness['android_background_owner_contract'] != true ||
         readiness['android_background_call_control'] != false)) {
      throw StateError('Background observer contract unavailable');
    }
    if (recoverFrom != null && readiness['idle_session_recovery_available'] != true) {
      throw StateError('Idle session recovery unavailable');
    }
    final result = await _request('POST', route.sessions,
        body: {'mode': 'relay', 'client_info': clientInfo,
          if (recoverFrom != null) 'recover_from': recoverFrom,
          if (backgroundObserver) 'session_owner': sessionOwner});
    final session = result['session'];
    final ticket = result['media_ticket'];
    if (session is! Map || session['business_id'] != route.businessId ||
        session['pbx_id'] != route.pbxId || session['media_edge_node'] != _node ||
        session['mode'] != 'relay' || session['state'] != 'creating' ||
        session['session_id'] is! String ||
        !EdgeSoftphoneRoute.validUuid(session['session_id'] as String) ||
        (recoverFrom != null && (session['session_id'] == recoverFrom ||
            session['client_info'] is! Map ||
            (session['client_info'] as Map)['edge_recovered_from'] != recoverFrom)) ||
        (backgroundObserver && (session['client_info'] is! Map ||
            (session['client_info'] as Map)['edge_session_owner'] != sessionOwner)) ||
        (!backgroundObserver && session['client_info'] is Map &&
            ((session['client_info'] as Map)['edge_session_owner'] ?? 'foreground') != sessionOwner) ||
        ticket is! String || ticket.isEmpty ||
        result['ws_path'] != route.websocket.path || result['media_profile'] != 'pcm_ws_v1') {
      throw StateError('Unconfirmed edge session');
    }
    _session = session['session_id'] as String;
    return result;
  }

  String _requireSession() {
    _current();
    final sid = _session;
    if (sid == null) throw StateError('No edge session');
    return sid;
  }

  Future<Map<String, dynamic>> heartbeat() async {
    final sid = _requireSession();
    final result = await _request('POST', route.session(sid, heartbeat: true), body: {});
    if (result['session_id'] != sid || result['business_id'] != route.businessId ||
        result['pbx_id'] != route.pbxId || result['media_edge_node'] != _node ||
        !const ['registered', 'ringing', 'in_call'].contains(result['state']) ||
        (backgroundObserver && (result['state'] != 'registered' ||
            result['call_id'] != null || result['client_info'] is! Map ||
            (result['client_info'] as Map)['edge_session_owner'] != sessionOwner))) {
      throw StateError('Unconfirmed edge heartbeat');
    }
    return result;
  }

  Future<Map<String, dynamic>> endSession() async {
    final sid = _requireSession();
    final result = await _request('DELETE', route.session(sid));
    if (result['session_id'] != sid || result['state'] != 'ended') {
      throw StateError('Unconfirmed edge end');
    }
    close();
    return result;
  }

  Future<Map<String, dynamic>> _command(Uri uri, Map<String, dynamic> intent,
      String? requestId) async {
    if (backgroundObserver) throw StateError('Background call control denied');
    final sid = _requireSession();
    if (requestId != null && !EdgeSoftphoneRoute.validUuid(requestId)) {
      throw ArgumentError('Invalid request identity');
    }
    final command = TelephonyCommandRequest(
        {'session_id': sid, ...intent}, requestId: requestId);
    await status(requireSocket: true);
    final result = await _request('POST', uri, body: command.body);
    if (result['session_id'] != sid || result['command_id'] is! String ||
        !EdgeSoftphoneRoute.validUuid(result['command_id'] as String) ||
        !const ['pending', 'sent', 'acked'].contains(result['command_status'])) {
      throw StateError('Unconfirmed edge command');
    }
    return result; // reservation, not confirmation of a physical call
  }

  Future<Map<String, dynamic>> dial(String destination, {String? requestId}) {
    if (!RegExp(r'^\+?[0-9]{1,32}$').hasMatch(destination)) {
      throw ArgumentError('Invalid destination');
    }
    return _command(route.outbound, {'destination': destination}, requestId);
  }

  Future<Map<String, dynamic>> answer(int callId, {String? requestId}) =>
      _command(route.answer(callId), {}, requestId);

  Future<Map<String, dynamic>> dtmf(int callId, String digit, {String? requestId}) {
    if (digit.length != 1 || !'0123456789*#ABCD'.contains(digit)) {
      throw ArgumentError('Invalid DTMF digit');
    }
    return _command(route.dtmf(callId), {'digit': digit}, requestId);
  }

  /// One POST per call, including if status preflight or POST is uncertain.
  /// Subsequent observation uses the original request UUID, not another POST.
  Future<Map<String, dynamic>> hangup(int callId, {required String requestId}) async {
    if (backgroundObserver) throw StateError('Background call control denied');
    _requireSession();
    final uri = route.hangup(callId);
    if (!EdgeSoftphoneRoute.validUuid(requestId) || _hangupAttempts.containsKey(callId)) {
      throw StateError('Hangup already attempted or invalid request identity');
    }
    _hangupAttempts[callId] = requestId;
    final result = await _command(uri, {}, requestId);
    if (result['call_id'] != callId || result['accepted'] != true ||
        result['call_end_confirmed'] != false) {
      throw StateError('Unconfirmed hangup reservation');
    }
    return result;
  }

  Future<Map<String, dynamic>> hangupStatus(int callId, {required String requestId}) async {
    final sid = _requireSession();
    if (_hangupAttempts[callId] != requestId) {
      throw StateError('Unknown hangup request identity');
    }
    final result = await _request('GET', route.hangupStatus(callId, sid, requestId));
    if (result['protocol'] != 'arc-edge-hangup-status-v1' ||
        result['business_id'] != route.businessId || result['pbx_id'] != route.pbxId ||
        result['session_id'] != sid || result['call_id'] != callId ||
        result['request_id'] != requestId || result['command_id'] is! String ||
        !EdgeSoftphoneRoute.validUuid(result['command_id'] as String) ||
        !const ['pending','sent','acked','failed','expired','delivery_uncertain','unknown']
            .contains(result['dispatch_status']) ||
        result['ami_confirmed'] is! bool || result['call_end_recorded'] is! bool ||
        result['session_ended'] is! bool || result['call_end_confirmed'] != false) {
      throw StateError('Unconfirmed hangup status identity');
    }
    return result;
  }

  void close() {
    _closed = true;
    _dio.close(force: true);
  }
}
