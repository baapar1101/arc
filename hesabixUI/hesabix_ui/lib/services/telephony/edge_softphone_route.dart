/// An explicitly provisioned staging route, never inferred from a response
/// body, query string, login origin or existing legacy API base.
class EdgeSoftphoneRoute {
  EdgeSoftphoneRoute(String origin, {required this.businessId, required this.pbxId})
      : origin = _parseOrigin(origin) {
    if (businessId < 1 || pbxId < 1) {
      throw ArgumentError('Invalid media edge scope');
    }
  }

  final Uri origin;
  final int businessId;
  final int pbxId;

  static Uri _parseOrigin(String value) {
    final uri = Uri.tryParse(value);
    if (uri == null || uri.scheme != 'https' || uri.host.isEmpty ||
        uri.userInfo.isNotEmpty || uri.hasQuery || uri.hasFragment ||
        (uri.path.isNotEmpty && uri.path != '/') ||
        value.contains(RegExp(r'[\s\\]')) ||
        !RegExp(r'^https://[^/?#@]+/?$').hasMatch(value)) {
      throw ArgumentError('Media edge requires an explicit HTTPS origin');
    }
    return Uri.parse(uri.origin);
  }

  static bool validUuid(String value) => RegExp(
      r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
      .hasMatch(value);

  String get _base => '/api/v1/telephony/business/$businessId/softphone';
  Uri get status => origin.replace(path: '$_base/edge-status');
  Uri get sessions => origin.replace(path: '$_base/sessions');
  Uri get outbound => origin.replace(path: '$_base/calls');
  Uri get websocket => origin.replace(scheme: 'wss', path: '/ws/telephony/softphone');

  Uri session(String sid, {bool heartbeat = false}) {
    if (!validUuid(sid)) throw ArgumentError('Invalid session identity');
    return origin.replace(path: '$_base/sessions/$sid${heartbeat ? '/heartbeat' : ''}');
  }

  Uri answer(int callId) => _call(callId, 'answer');
  Uri dtmf(int callId) => _call(callId, 'dtmf');
  Uri hangup(int callId) => _call(callId, 'hangup');
  Uri hangupStatus(int callId, String sid, String requestId) {
    if (!validUuid(sid) || !validUuid(requestId)) {
      throw ArgumentError('Invalid hangup status identity');
    }
    return _call(callId, 'hangup-status/$requestId')
        .replace(queryParameters: {'session_id': sid});
  }

  Uri _call(int callId, String action) {
    if (callId < 1 || callId > 2147483647) {
      throw ArgumentError('Invalid call identity');
    }
    return origin.replace(path: '$_base/calls/$callId/$action');
  }
}

/// Build-time scope only. An enabled but incomplete configuration fails
/// closed; it never silently chooses the legacy API for the intended scope.
class EdgeSoftphoneConfig {
  const EdgeSoftphoneConfig({
    required this.enabled, required this.origin,
    required this.businessId, required this.pbxId,
    this.androidForegroundEnabled = false,
    this.androidBackgroundObserverEnabled = false,
  });

  static const build = EdgeSoftphoneConfig(
    enabled: bool.fromEnvironment('ARC_SOFTPHONE_EDGE_ENABLED'),
    origin: String.fromEnvironment('ARC_SOFTPHONE_EDGE_ORIGIN'),
    businessId: int.fromEnvironment('ARC_SOFTPHONE_EDGE_BUSINESS_ID'),
    pbxId: int.fromEnvironment('ARC_SOFTPHONE_EDGE_PBX_ID'),
    androidForegroundEnabled: bool.fromEnvironment('ARC_SOFTPHONE_EDGE_ANDROID_FOREGROUND'),
    androidBackgroundObserverEnabled: bool.fromEnvironment('ARC_SOFTPHONE_EDGE_ANDROID_BACKGROUND_OBSERVER'),
  );
  final bool enabled;
  final String origin;
  final int businessId;
  final int pbxId;
  final bool androidForegroundEnabled;
  final bool androidBackgroundObserverEnabled;

  bool allowsBackgroundObserver(int business) =>
      enabled && androidForegroundEnabled && androidBackgroundObserverEnabled &&
      businessId == business && business > 0 && pbxId > 0;

  bool applies(int business) => enabled && (businessId < 1 || businessId == business);

  /// Legacy FGS is never allowed to own an Edge-scoped session, including
  /// when Android foreground qualification is disabled or scope is invalid.
  bool blocksLegacyFgs(int? business) =>
      enabled && (business == null || business < 1 || applies(business));

  EdgeSoftphoneRoute routeFor(int business, {required bool isWeb, bool isAndroid = false}) {
    if (!applies(business) || (!isWeb && !(isAndroid && androidForegroundEnabled)) ||
        business != businessId || pbxId < 1) {
      throw StateError('Edge rehearsal requires an explicit supported foreground scope');
    }
    return EdgeSoftphoneRoute(origin, businessId: business, pbxId: pbxId);
  }
}
