import 'dart:async';

import '../telephony/edge_softphone_route.dart';
import '../telephony/edge_softphone_transport.dart';
import '../telephony/softphone_ws_client.dart';

/// Presence-only owner. One in-memory attempt per controller lifetime.
/// No credentials, lease or ticket persisted. An ambiguous result is terminal;
/// the UI must not treat a missing acknowledgement as an idle session.
class EdgeBackgroundObserver {
  EdgeBackgroundObserver({
    required this.transport,
    required this.socket,
    required this.lease,
    required this.previousSession,
    required this.apiKey,
    required this.sameContext,
    required this.onState,
  }) {
    if (!transport.backgroundObserver || !EdgeSoftphoneRoute.validUuid(lease) ||
        !EdgeSoftphoneRoute.validUuid(previousSession)) {
      throw ArgumentError('Invalid background owner');
    }
  }

  final EdgeSoftphoneTransport transport;
  final SoftphoneWsClient socket;
  final String lease;
  final String previousSession;
  final String apiKey;
  final bool Function() sameContext;
  final void Function(Map<String, dynamic>) onState;
  String? _sid;
  String _state = 'new';
  bool _busy = false;
  bool _disposed = false;
  Timer? _authDeadline;
  Timer? _leaseDeadline;
  bool _releaseRequested = false;

  bool get _current => !_disposed && sameContext();
  bool get online => _state == 'online' && _current && socket.isConnected;

  void _report(String state, {String? releasedSession}) {
    _state = state;
    onState({'type':'softphone_edge_owner_state','lease':lease,
      'business_id':transport.route.businessId,'pbx_id':transport.route.pbxId,
      'state':state, if (releasedSession != null) 'session_id':releasedSession});
  }

  void _uncertain() {
    if (_disposed || _state == 'released' || _state == 'unconfirmed') return;
    _authDeadline?.cancel();
    _leaseDeadline?.cancel();
    _state = 'unconfirmed';
    socket.disconnect();
    transport.close();
    _report('unconfirmed');
  }

  Future<void> start() async {
    if (_state != 'new') return;
    if (!_current) { _uncertain(); return; }
    _report('creating');
    // Bound an orphaned observer even when UI or its cancellation disappears.
    _leaseDeadline=Timer(const Duration(minutes:10),_uncertain);
    try {
      final result = await transport.createSession(recoverFrom:previousSession,
          clientInfo:const {'platform':'android','engine':'arc-edge-observer'});
      if (!_current || _state != 'creating') return;
      _sid = (result['session'] as Map)['session_id'] as String;
      _report('authenticating');
      _authDeadline = Timer(const Duration(seconds:10),_uncertain);
      socket.connect(apiKey:apiKey,businessId:transport.route.businessId,
          sessionId:_sid!,mediaTicket:result['media_ticket'] as String,
          onJson:(msg) {
            if (!_current || _state != 'authenticating') return;
            if (msg['type'] == 'auth_ok') {
              if (msg['session_id'] != _sid ||
                  msg['session_owner'] != 'android_background' ||
                  msg['tunnel_online'] != true || !socket.isConnected) {
                _uncertain(); return;
              }
              _authDeadline?.cancel();
              _report('online',releasedSession:_sid);
            }
          },
          onPcm:(_,__) => _uncertain(),
          onError:(_) { if (_state != 'releasing') _uncertain(); },
          onDone:() { if (_state != 'releasing') _uncertain(); });
    } catch (_) {
      _uncertain();
    }
  }

  Future<void> heartbeat() async {
    if (_state=='online' && !online) {
      _uncertain();
      return;
    }
    if (!online || _busy || _releaseRequested) return;
    _busy = true;
    try {
      await transport.heartbeat();
      if (!_current) _uncertain();
    } catch (_) {
      _uncertain();
    } finally {
      _busy = false;
      if (_releaseRequested && online) unawaited(release());
    }
  }

  Future<void> release() async {
    if (_state == 'released' || _state == 'unconfirmed' || _state == 'releasing') return;
    if (!online || _sid == null) { _uncertain(); return; }
    _releaseRequested=true;
    if (_busy) return;
    _report('releasing');
    try {
      final result = await transport.endSession();
      if (!_current || _state != 'releasing' || result['session_id'] != _sid) {
        _uncertain(); return;
      }
      _state = 'released';
      _leaseDeadline?.cancel();
      socket.disconnect();
      _report('released',releasedSession:_sid);
    } catch (_) {
      _uncertain();
    }
  }

  void dispose() {
    _uncertain();
    _disposed = true;
    _authDeadline?.cancel();
    _leaseDeadline?.cancel();
    socket.disconnect();
    transport.close();
  }
}
