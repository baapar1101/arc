import 'dart:async';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../config/app_config.dart';
import '../../config/brand_config.dart';
import '../../core/android_notification_keepalive_platform.dart';
import '../../core/auth_store.dart';
import '../../core/windows_update_platform.dart';
import '../../utils/error_extractor.dart';
import '../android_notification_keepalive/android_notification_keepalive_service.dart';
import '../errors/api_error.dart';
import '../windows_desktop/windows_desktop_shell.dart';
import 'edge_softphone_route.dart';
import 'edge_owner_handoff.dart';
import 'edge_softphone_transport.dart';
import 'softphone_android_launch.dart';
import 'softphone_background_presence.dart';
import 'softphone_incoming_notifications.dart';
import 'softphone_pcm_media.dart';
import 'softphone_ringtone.dart';
import 'softphone_ws_client.dart';
import 'telephony_api.dart';
import 'telephony_command_request.dart';
import 'telephony_l10n.dart';

enum SoftphoneConnectionState {
  idle,
  connecting,
  registered,
  ringing,
  inCall,
  reconnecting,
  error,
  ended,
}

/// موتور Softphone Relay — کنترل‌پلن + PCM واقعی (میکروفون/پخش).
///
/// اندروید: با Foreground Service زنده می‌ماند؛ heartbeat REST داخل FGS است و
/// بعد از بوت اگر قبلاً آنلاین بوده دوباره وصل می‌شود.
/// ویندوز: بستن پنجره به سینی سیستم می‌رود، WS زنده می‌ماند و تماس ورودی
/// ناتیفیکیشن + جلو آمدن پنجره دارد.
class SoftphoneEngine extends ChangeNotifier with WidgetsBindingObserver {
  SoftphoneEngine({
    required this.businessId,
    required this.authStore,
    TelephonyApi? api,
    EdgeSoftphoneConfig edgeConfig = EdgeSoftphoneConfig.build,
  }) : _api = api ?? TelephonyApi(), _edgeConfig = edgeConfig {
    WidgetsBinding.instance.addObserver(this);
    if (supportsSoftphoneIncomingNotifications && !usesEdgeRehearsal) {
      unawaited(_incomingNotif.initialize(onAction: _onIncomingNotificationAction));
    }
    if (usesEdgeRehearsal) {
      authStore.addListener(_edgeAuthChanged);
      if (supportsAndroidNotificationKeepAlive &&
          _edgeConfig.allowsBackgroundObserver(businessId)) {
        _keepAlive.setOnSoftphoneMessage(_onEdgeOwnerState);
      }
    } else if (supportsAndroidNotificationKeepAlive) {
      _keepAlive.setOnSoftphoneMessage(_onFgsSoftphoneMessage);
    }
    if (supportsWindowsDesktopUpdate) {
      WindowsDesktopShell.install();
      WindowsDesktopShell.onTrayShow = () async {
        await _onAppResumed();
      };
      WindowsDesktopShell.onIncomingClicked = () async {
        await _onAppResumed();
      };
      WindowsDesktopShell.onTrayExit = () async {
        await unregister();
        await WindowsDesktopShell.quit();
      };
    }
    if (!usesEdgeRehearsal) unawaited(_restoreAndroidPresence());
  }

  final int businessId;
  final AuthStore authStore;
  final TelephonyApi _api;
  final EdgeSoftphoneConfig _edgeConfig;
  bool get usesEdgeRehearsal => _edgeConfig.applies(businessId);
  EdgeSoftphoneTransport? _edgeTransport;
  String? _edgeKey;
  bool _edgeRegistering = false;
  bool _edgeCommandBusy = false;
  bool _edgeEnding = false;
  bool _edgeHeartbeatBusy = false;
  bool _edgeDialPending = false;
  bool _edgeRecoveryAttempted = false;
  bool _edgeCallAttempted = false;
  bool _edgeIdleRecoveryEligible = false;
  int? _edgeAnswerReserved;
  int _edgeEventVersion = 0;
  bool _edgeAndroidForeground = true;
  int _edgeLifecycleEpoch = 0;
  EdgeOwnerHandoff? _edgeHandoff;
  Timer? _edgeOwnerDeadline;

  String? get edgeOwnerState => _edgeHandoff?.state;
  bool get _edgeCanRegister => !supportsAndroidNotificationKeepAlive ||
      _edgeAndroidForeground;
  final SoftphoneIncomingNotifications _incomingNotif = createSoftphoneIncomingNotifications();
  final AndroidNotificationKeepAliveService _keepAlive = createAndroidNotificationKeepAliveService();

  SoftphoneWsClient? _ws;
  SoftphonePcmMedia? _media;
  SoftphoneRingtone? _ringtone;
  Timer? _heartbeat;
  Timer? _silenceFallback;
  Timer? _reconnectTimer;
  bool _micLive = false;
  bool _hangupPending = false;
  bool _disposed = false;
  int? _hangupCallId;
  String? _hangupSessionId;
  String? _hangupCommandId;
  String? _hangupRequestId;
  String? _hangupObservation;
  String? _activeBridgeId;
  String? get hangupObservation =>
      _hangupCallId == activeCallId && _hangupSessionId == sessionId
          ? _hangupObservation
          : null;
  static const _durableHangup = bool.fromEnvironment('ARC_TELEPHONY_DURABLE_HANGUP');
  bool _wantOnline = false;
  bool _uiHoldingWs = true;
  int _reconnectAttempt = 0;
  final BytesBuilder _outPcmBuf = BytesBuilder(copy: false);
  static const int _pcmFrameBytes = 320; // 20ms @ 8kHz mono PCM16
  DateTime? _lastMicFrameAt;

  SoftphoneConnectionState state = SoftphoneConnectionState.idle;
  String? error;
  String? sessionId;
  String? mediaTicket;
  String? mediaProfile;
  Map<String, dynamic>? session;
  Map<String, dynamic>? health;
  Map<String, dynamic>? activeCall;
  bool muted = false;
  bool bridgeActive = false;
  bool mediaReady = false;
  int incomingPcmFrames = 0;
  int outgoingPcmFrames = 0;

  bool get isReady =>
      state == SoftphoneConnectionState.registered ||
      state == SoftphoneConnectionState.ringing ||
      state == SoftphoneConnectionState.inCall;

  /// Close-to-tray / FGS should keep the session when the operator is online.
  bool get wantsBackgroundPresence =>
      !usesEdgeRehearsal && _wantOnline && sessionId != null && sessionId!.isNotEmpty;

  String get statusDetail {
    final parts = <String>[];
    final t = telephonyL10n();
    if (_edgeHandoff != null) parts.add('Edge owner: ${_edgeHandoff!.state}');
    if (mediaReady) parts.add(t.telephonyAudioReady);
    if (_micLive) parts.add(t.telephonyMicrophone);
    if (bridgeActive) parts.add(t.telephonyBridgeActive);
    if (muted) parts.add(t.telephonyMute);
    return parts.isEmpty ? '—' : parts.join(' · ');
  }

  Future<Map<String, dynamic>> refreshHealth() async {
    if (usesEdgeRehearsal) {
      final key = authStore.apiKey;
      if (key == null || !_edgeLoginCurrent(key)) {
        throw StateError('Edge login is not current');
      }
      final temporary = _edgeTransport == null;
      final client = _edgeTransport ?? EdgeSoftphoneTransport(
        route: _edgeConfig.routeFor(businessId, isWeb: kIsWeb,
            isAndroid: supportsAndroidNotificationKeepAlive),
        apiKey: key, sameContext: () => _edgeLoginCurrent(key),
      );
      try {
        final result = await client.status();
        if (!_edgeLoginCurrent(key)) throw StateError('Edge login changed');
        health = {...result, 'ok': true, 'endpoint_mode': 'relay',
          'extension': session?['extension'],
          'tunnel': {'online': result['connector_authenticated'] == true}};
        notifyListeners();
        return health!;
      } finally {
        if (temporary) client.close();
      }
    }
    health = await _api.softphoneHealth(businessId);
    notifyListeners();
    return health!;
  }

  Future<void> register({String? mode}) async {
    if (usesEdgeRehearsal) {
      await _registerEdge(mode);
      return;
    }
    final apiKey = authStore.apiKey;
    if (apiKey == null || apiKey.isEmpty) {
      error = telephonyL10n().telephonyApiKeyMissing;
      state = SoftphoneConnectionState.error;
      notifyListeners();
      return;
    }
    state = SoftphoneConnectionState.connecting;
    error = null;
    notifyListeners();

    try {
      await Permission.microphone.request();
    } catch (_) {}

    try {
      _media ??= createSoftphonePcmMedia(sampleRate: 8000, numChannels: 1);
      try {
        await _media!.start();
        mediaReady = true;
      } catch (e) {
        // Signaling must still connect; live audio retries on bridge.active.
        mediaReady = false;
        error = telephonyL10n().telephonyMediaFailed('$e');
      }

      final created = await _api.createSoftphoneSession(businessId, {
        if (mode != null) 'mode': mode,
        'client_info': {
          'platform': kIsWeb ? 'web' : defaultTargetPlatform.name,
          'engine': 'softphone_relay_r1',
          'media': 'pcm_ws_v1_live',
        },
      });
      session = created['session'] is Map ? Map<String, dynamic>.from(created['session'] as Map) : null;
      sessionId = '${session?['session_id'] ?? created['session_id'] ?? ''}';
      mediaTicket = '${created['media_ticket'] ?? ''}';
      mediaProfile = '${created['media_profile'] ?? 'pcm_ws_v1'}';
      health = created['health'] is Map ? Map<String, dynamic>.from(created['health'] as Map) : health;

      if (sessionId == null || sessionId!.isEmpty || mediaTicket == null || mediaTicket!.isEmpty) {
        throw StateError(telephonyL10n().telephonyIncompleteSession);
      }

      _ws?.disconnect();
      _ws = createSoftphoneWsClient();
      _uiHoldingWs = true;
      _wantOnline = true;
      _ws!.connect(
        apiKey: apiKey,
        businessId: businessId,
        sessionId: sessionId!,
        mediaTicket: mediaTicket!,
        onJson: _onWsJson,
        onPcm: _onWsPcm,
        onError: (e) {
          error = _friendlyError(e);
          state = SoftphoneConnectionState.reconnecting;
          notifyListeners();
          _scheduleReconnect();
        },
        onDone: () {
          if (state != SoftphoneConnectionState.ended && state != SoftphoneConnectionState.idle) {
            state = SoftphoneConnectionState.reconnecting;
            notifyListeners();
            if (_wantOnline && _uiHoldingWs) {
              _scheduleReconnect();
            }
          }
        },
      );

      _heartbeat?.cancel();
      _heartbeat = Timer.periodic(const Duration(seconds: 45), (_) async {
        await _runHeartbeat();
      });

      await _enableAndroidPresence(uiHoldingWs: true);
      await _enableWindowsPresence();
      unawaited(_consumePendingIncomingAction());
    } catch (e) {
      error = _friendlyError(e);
      state = SoftphoneConnectionState.error;
      mediaReady = false;
      notifyListeners();
    }
  }


  bool _edgeLoginCurrent(String key) => !_disposed &&
      authStore.apiKey == key && authStore.currentBusiness?.id == businessId;

  bool _edgeSessionCurrent(EdgeSoftphoneTransport client) =>
      identical(_edgeTransport, client) && _edgeKey != null &&
      _edgeLoginCurrent(_edgeKey!);

  bool _edgeSocketCurrent(EdgeSoftphoneTransport client, SoftphoneWsClient socket) =>
      _edgeSessionCurrent(client) && _wantOnline && !_edgeEnding &&
      identical(_ws, socket);

  void _edgeAuthChanged() {
    final key = _edgeKey;
    if (key != null && !_edgeLoginCurrent(key)) {
      _edgeTransport?.close();
      final handoff=_edgeHandoff;
      if (handoff != null) {
        _failEdgeHandoff(handoff,'Edge login or business changed');
      } else {
        _edgeFail('Edge login or business changed');
      }
    }
  }

  void _edgeFail(String message, {bool socketLoss = false}) {
    if (_disposed) return;
    // Only an authenticated idle socket loss may qualify for fresh recovery.
    // The server independently checks the terminal DB session and call history.
    _edgeIdleRecoveryEligible = socketLoss &&
        state == SoftphoneConnectionState.registered && activeCall == null &&
        !_edgeCallAttempted && !_edgeCommandBusy && !_edgeRecoveryAttempted;
    _wantOnline = false;
    _heartbeat?.cancel();
    _heartbeat = null;
    _reconnectTimer?.cancel();
    _ws?.disconnect();
    _ws = null;
    bridgeActive = false;
    _activeBridgeId = null;
    _edgeEventVersion++;
    unawaited(_stopRingtone());
    unawaited(_stopLiveMedia());
    error = message;
    // Keep call/session identity visible. Disconnect is not PBX termination.
    state = SoftphoneConnectionState.error;
    notifyListeners();
  }

  Future<void> _registerEdge(String? mode) async {
    final handoff=_edgeHandoff;
    final returning=handoff != null && handoff.state=='released' &&
        !handoff.discard && _edgeKey != null && _edgeLoginCurrent(_edgeKey!);
    final prior = _edgeTransport;
    final recovering = prior != null && _edgeIdleRecoveryEligible &&
        !_edgeRecoveryAttempted && !_edgeCallAttempted && !_wantOnline &&
        state == SoftphoneConnectionState.error && sessionId != null &&
        activeCall == null && _edgeSessionCurrent(prior);
    if (_disposed || !_edgeCanRegister || _edgeRegistering || _edgeEnding || _edgeCommandBusy ||
        _edgeHeartbeatBusy || (prior != null && !recovering) || activeCall != null ||
        (handoff != null && !returning)) {
      // Explicit reconciliation is required after any uncertain reservation
      // or known call whose physical end has not been established.
      if (!_disposed) {
        error = 'Existing edge session or call requires reconciliation';
        notifyListeners();
      }
      return;
    }
    String? previousSid = recovering ? sessionId : null;
    final previousTicket = recovering ? mediaTicket : null;
    EdgeSoftphoneTransport? returnCandidate;
    bool returnDispatched = false;
    if (recovering) {
      _edgeRecoveryAttempted = true;
      _edgeIdleRecoveryEligible = false;
    }
    final epoch = _edgeLifecycleEpoch;
    _edgeRegistering = true;
    state = SoftphoneConnectionState.connecting;
    error = null;
    notifyListeners();
    try {
      if (mode != null && mode != 'relay') throw StateError('Edge relay only');
      final key = authStore.apiKey;
      if (key == null || !_edgeLoginCurrent(key)) throw StateError('Edge login is not current');
      final route = _edgeConfig.routeFor(businessId, isWeb: kIsWeb,
            isAndroid: supportsAndroidNotificationKeepAlive);
      final client = EdgeSoftphoneTransport(route: route, apiKey: key,
          sameContext: () => _edgeLoginCurrent(key));
      if (returning) returnCandidate = client;
      if (recovering) prior.close();
      _edgeTransport = client;
      _edgeKey = key;
      bool currentRegistration() => _edgeSessionCurrent(client) && !_edgeEnding &&
          _edgeCanRegister && epoch == _edgeLifecycleEpoch &&
          (!returning || returnDispatched ||
              (identical(_edgeHandoff, handoff) && handoff.state == 'released' &&
                  !handoff.discard));
      if (!currentRegistration()) return;
      try {
        await Permission.microphone.request();
      } catch (_) {}
      if (!currentRegistration()) return;
      _media ??= createSoftphonePcmMedia(sampleRate: 8000, numChannels: 1);
      try {
        await _media!.start();
        mediaReady = true;
      } catch (_) {
        mediaReady = false;
      }
      if (!currentRegistration()) {
        try { await _media?.stop(); } catch (_) {}
        return;
      }
      if (returning) {
        // Consume only immediately before the first attempt, with the
        // candidate transport already bound. No await between consumption
        // and dispatch. Once attempted, an uncertain result stays fenced.
        previousSid = handoff.consumeForRegistration(route);
        if (previousSid == null) {
          throw StateError('Released ownership receipt unavailable');
        }
        returnDispatched = true;
        _edgeHandoff = null;
        _edgeRecoveryAttempted = true;
      }
      final created = await client.createSession(recoverFrom: previousSid, clientInfo: {
        'platform': kIsWeb ? 'web' : 'android', 'engine': 'arc-edge-rehearsal', 'media': 'pcm_ws_v1_live',
      });
      if (!currentRegistration()) {
        // Do not authenticate a late response after backgrounding. The
        // creating reservation has a short TTL; never silently replace it.
        return;
      }
      if (recovering && created['media_ticket'] == previousTicket) {
        throw StateError('Recovered ticket was reused');
      }
      session = Map<String, dynamic>.from(created['session'] as Map);
      sessionId = session!['session_id'] as String;
      mediaTicket = created['media_ticket'] as String;
      mediaProfile = created['media_profile'] as String;
      health = {...Map<String, dynamic>.from(created['health'] as Map? ?? {}),
        'endpoint_mode': 'relay', 'extension': session!['extension'],
        'tunnel': {'online': true}};
      final socket = createSoftphoneWsClient(edgeRoute: route);
      _ws = socket;
      _wantOnline = true;
      _uiHoldingWs = true;
      socket.connect(apiKey: key, businessId: businessId, sessionId: sessionId!,
        mediaTicket: mediaTicket!,
        onJson: (msg) {
          if (_edgeSocketCurrent(client, socket)) _onEdgeJson(msg);
        },
        onPcm: (pcm, sid) {
          if (_edgeSocketCurrent(client, socket) && bridgeActive && sid == sessionId) {
            _onWsPcm(pcm, sid);
          }
        },
        onError: (_) {
          if (_edgeSocketCurrent(client, socket)) {
            _edgeFail('Edge socket failed; idle recovery requires explicit registration', socketLoss: true);
          }
        },
        onDone: () {
          if (_edgeSocketCurrent(client, socket)) {
            _edgeFail('Edge socket closed; call state unconfirmed', socketLoss: true);
          }
        });
      // No socket/ticket handoff, replay or legacy reconnect. Require auth_ok
      // before any action, including heartbeat.
      _heartbeat = Timer.periodic(const Duration(seconds: 45), (_) => unawaited(_runHeartbeat()));
      Future<void>.delayed(const Duration(seconds: 10), () {
        if (_edgeSocketCurrent(client, socket) && !socket.isConnected) {
          _edgeFail('Edge socket authentication timed out');
        }
      });
    } catch (_) {
      _edgeFail('Edge registration unconfirmed; no automatic retry');
    } finally {
      if (returning && !returnDispatched) {
        // No request was sent. Preserve the receipt, unless auth/lifecycle
        // invalidated it, and remove only this unused candidate transport.
        returnCandidate?.close();
        if (returnCandidate != null && identical(_edgeTransport, returnCandidate)) {
          _edgeTransport = null;
          try { await _media?.stop(); } catch (_) {}
          _media = null;
          mediaReady = false;
        }
        if (!_disposed && state == SoftphoneConnectionState.connecting) {
          _edgeFail('Edge return not dispatched; explicit registration required');
        }
      }
      _edgeRegistering = false;
    }
  }

  void _onEdgeJson(Map<String, dynamic> msg) {
    final type = msg['type'];
    final id = msg['call_id'];
    if (type == 'auth_ok') {
      if (msg['session_id'] != sessionId || msg['tunnel_online'] != true ||
          state != SoftphoneConnectionState.connecting) {
        _edgeFail('Unexpected edge authentication');
        return;
      }
      _edgeRecoveryAttempted = false;
      _edgeIdleRecoveryEligible = false;
      _edgeCallAttempted = false;
      _onWsJson(msg);
      return;
    }
    if (type == 'incoming_ring') {
      // Never guess a call ID from the legacy call list or overwrite a call.
      if (state != SoftphoneConnectionState.registered || _edgeCommandBusy ||
          id is! int || id < 1 || activeCall != null) return;
      _edgeEventVersion++;
      _onWsJson(msg);
      return;
    }
    if (type == 'bridge.starting' || type == 'bridge.active') {
      final bridge = msg['bridge_id'];
      if (id is! int || id < 1 || bridge is! String ||
          !EdgeSoftphoneRoute.validUuid(bridge) ||
          (activeCallId != id && !(_edgeDialPending && activeCallId == null)) ||
          (_activeBridgeId != null && _activeBridgeId != bridge)) return;
      if (type == 'bridge.starting') return; // not physical confirmation
      activeCall = {...?activeCall, 'id': id, 'status': 'answered'};
      _edgeEventVersion++;
      _onWsJson(msg);
      return;
    }
    if (type == 'bridge.media_detached' || type == 'bridge.ended' || type == 'bridge.failed') {
      if (_activeBridgeId == null || msg['bridge_id'] != _activeBridgeId ||
          (id != null && id != activeCallId)) return;
      _edgeEventVersion++;
      // The media event is not proof of terminal PBX call state.
      _edgeFail('Edge media ended or detached; PBX call state unconfirmed');
      return;
    }
    if (type == 'mute_ok') _onWsJson(msg);
  }

  EdgeSoftphoneTransport _requireEdgeCommand() {
    final client = _edgeTransport;
    final socket = _ws;
    if (client == null || socket == null || !socket.isConnected ||
        !_edgeSocketCurrent(client, socket) || _edgeCommandBusy || _edgeHeartbeatBusy) {
      throw StateError('Edge command unavailable');
    }
    return client;
  }

  Future<void> _edgeCall(String? destination, int? answerId) async {
    final client = _requireEdgeCommand();
    if (destination != null ? state != SoftphoneConnectionState.registered || activeCall != null
        : state != SoftphoneConnectionState.ringing || activeCallId != answerId ||
          bridgeActive || _edgeAnswerReserved != null) {
      throw StateError('Unexpected edge call state');
    }
    _edgeCommandBusy = true;
    _edgeCallAttempted = true;
    _edgeDialPending = destination != null;
    if (answerId != null) _edgeAnswerReserved = answerId;
    final socket = _ws!;
    final version = _edgeEventVersion;
    try {
      final result = destination != null ? await client.dial(destination) : await client.answer(answerId!);
      if (!_edgeSocketCurrent(client, socket)) return;
      final raw = result['call'];
      final id = raw is Map ? raw['id'] : null;
      if (raw is! Map || id is! int || id < 1 ||
          (answerId != null && id != answerId) ||
          (activeCallId != null && activeCallId != id)) {
        _edgeFail('Edge call identity unconfirmed');
        return;
      }
      if (bridgeActive && activeCallId == id) {
        activeCall = {...Map<String, dynamic>.from(raw), ...?activeCall};
      } else if (_edgeEventVersion == version) {
        activeCall = {...Map<String, dynamic>.from(raw), 'status': 'ringing'};
        state = SoftphoneConnectionState.ringing;
        if (destination != null) unawaited(_startRingtone());
      }
      // A queued answer is not an answered call; only bridge.active moves to inCall.
      notifyListeners();
    } catch (_) {
      if (_edgeSocketCurrent(client, socket)) _edgeFail('Edge call reservation unconfirmed');
      rethrow;
    } finally {
      _edgeDialPending = false;
      _edgeCommandBusy = false;
    }
  }

  Future<void> _hangupEdge() async {
    if (_disposed || _edgeEnding || _edgeRegistering || _edgeCommandBusy ||
        _edgeHeartbeatBusy || _hangupPending) return;
    final client = _edgeTransport;
    final callId = activeCallId;
    final sid = sessionId;
    if (client == null || callId == null || sid == null || !_edgeSessionCurrent(client)) {
      error = 'Edge hangup requires the original call/session';
      notifyListeners();
      return;
    }
    final sameAttempt = _hangupCallId == callId && _hangupSessionId == sid &&
        _hangupRequestId != null;
    if (!sameAttempt) {
      if (!bridgeActive || state != SoftphoneConnectionState.inCall ||
          _ws?.isConnected != true || !_wantOnline) {
        error = 'Edge hangup requires an active SIP bridge; no legacy command sent';
        notifyListeners();
        return;
      }
      _hangupCallId = callId;
      _hangupSessionId = sid;
      _hangupCommandId = null;
      _hangupRequestId = TelephonyCommandRequest(const {}).requestId;
    }
    final requestId = _hangupRequestId!;
    bool current() => _edgeSessionCurrent(client) && !_edgeEnding &&
        sessionId == sid && activeCallId == callId &&
        _hangupRequestId == requestId;
    _hangupPending = true;
    _edgeCommandBusy = true;
    try {
      if (!sameAttempt) {
        _hangupObservation = 'submitting';
        notifyListeners();
        try {
          final result = await client.hangup(callId, requestId: requestId);
          if (!current()) return;
          _hangupCommandId = result['command_id'] as String;
          _hangupObservation = result['command_status'] as String;
          notifyListeners();
        } catch (_) {
          if (!current()) return;
          _hangupObservation = 'submission_unconfirmed';
          notifyListeners();
        }
      }
      // A lost POST response is not a reason to repeat the mutation.
      // Keep reading even after media/WSS loss, but never after login change.
      for (var attempt = 0; attempt < 6 && current(); attempt++) {
        try {
          final result = await client.hangupStatus(callId, requestId: requestId);
          if (!current()) return;
          final commandId = result['command_id'] as String;
          if (_hangupCommandId != null && _hangupCommandId != commandId) {
            throw StateError('Hangup command identity changed');
          }
          _hangupCommandId = commandId;
          final dispatch = result['dispatch_status'] as String;
          final recorded = result['call_end_recorded'] == true;
          _hangupObservation = recorded ? 'call_end_recorded' :
              (result['ami_confirmed'] == true ? 'ami_confirmed' : dispatch);
          notifyListeners();
          // A terminal DB record is useful but not independent physical proof.
          // Preserve the call for reconciliation; no synthetic end event.
          if (recorded || const ['failed','expired','delivery_uncertain'].contains(dispatch)) {
            break;
          }
        } catch (_) {
          if (!current()) return;
          _hangupObservation = 'status_unconfirmed';
          notifyListeners();
        }
        if (attempt < 5) await Future<void>.delayed(const Duration(seconds: 2));
      }
    } finally {
      _edgeCommandBusy = false;
      _hangupPending = false;
      if (current()) notifyListeners();
    }
  }

  Future<void> _unregisterEdge() async {
    if (_edgeRegistering) {
      if (!_disposed) {
        error = 'Edge registration in progress';
        notifyListeners();
      }
      return;
    }
    final handoff=_edgeHandoff;
    if (handoff != null) {
      if (handoff.state=='released') {
        _edgeHandoff=null;
        _edgeKey=null;
        error=null;
        state=SoftphoneConnectionState.idle;
        notifyListeners();
      } else if (handoff.state!='unconfirmed') {
        handoff.requestReturn(discard:true);
        await _releaseEdgeOwner(handoff);
      }
      return;
    }
    if (_edgeRegistering || _edgeEnding || _edgeCommandBusy) {
      if (!_disposed) {
        error = 'Edge operation in progress';
        notifyListeners();
      }
      return;
    }
    _edgeEnding = true;
    _wantOnline = false;
    _heartbeat?.cancel();
    _heartbeat = null;
    _ws?.disconnect();
    _ws = null;
    bridgeActive = false;
    _activeBridgeId = null;
    _edgeEventVersion++;
    await _stopRingtone();
    await _stopLiveMedia();
    try {
      await _media?.stop();
    } catch (_) {}
    _media = null;
    mediaReady = false;
    final client = _edgeTransport;
    try {
      if (client != null) {
        // If creation had an uncertain result there may be no known session;
        // do not replace it or silently fall back to the old server.
        if (sessionId == null) throw StateError('Unconfirmed edge session');
        await client.endSession();
      }
      if (_disposed) return;
      _edgeTransport = null;
      _edgeKey = null;
      _edgeAnswerReserved = null;
      _edgeIdleRecoveryEligible = false;
      _edgeRecoveryAttempted = false;
      _edgeCallAttempted = false;
      sessionId = null;
      mediaTicket = null;
      session = null;
      // Do not assert that ending the media session ended the PBX call.
      if (activeCall != null) {
        error = 'Edge media session ended; PBX call state unconfirmed';
        state = SoftphoneConnectionState.error;
      } else {
        error = null;
        state = SoftphoneConnectionState.idle;
      }
      notifyListeners();
    } catch (_) {
      _edgeFail('Edge session end unconfirmed; no replacement');
    } finally {
      _edgeEnding = false;
    }
  }

  void _onWsJson(Map<String, dynamic> msg) {
    final type = '${msg['type'] ?? ''}';
    switch (type) {
      case 'auth_ok':
        state = SoftphoneConnectionState.registered;
        error = null;
        notifyListeners();
        break;
      case 'incoming_ring':
        state = SoftphoneConnectionState.ringing;
        final incomingId = msg['call_id'];
        activeCall = {
          ...?activeCall,
          if (incomingId != null) 'id': incomingId,
          'from': msg['from'] ?? activeCall?['from'],
          'extension': msg['extension'] ?? activeCall?['extension'],
          'channel': msg['channel'] ?? activeCall?['channel'],
          'person': msg['person'] ?? activeCall?['person'],
          'lead': msg['lead'] ?? activeCall?['lead'],
          'person_name': msg['person_name'] ?? activeCall?['person_name'],
          'lead_name': msg['lead_name'] ?? activeCall?['lead_name'],
          'party_name': msg['party_name'] ?? activeCall?['party_name'],
          'ambiguous': msg['ambiguous'] ?? activeCall?['ambiguous'],
          'status': 'ringing',
          'direction': 'inbound',
        };
        unawaited(_startRingtone());
        unawaited(_showIncomingNotification());
        unawaited(softphoneLaunchAppToForeground());
        if (int.tryParse('${activeCall?['id'] ?? ''}') == null) {
          unawaited(_resolveIncomingCallId());
        }
        notifyListeners();
        break;
      case 'bridge.starting':
        _activeBridgeId = msg['bridge_id']?.toString();
        unawaited(_stopRingtone());
        bridgeActive = false;
        state = SoftphoneConnectionState.inCall;
        if (msg['call_id'] != null) {
          activeCall = {...?activeCall, 'id': msg['call_id'], 'status': 'answered'};
        }
        notifyListeners();
        break;
      case 'bridge.active':
        _activeBridgeId = msg['bridge_id']?.toString();
        unawaited(_stopRingtone());
        bridgeActive = true;
        state = SoftphoneConnectionState.inCall;
        unawaited(_startLiveMedia());
        notifyListeners();
        break;
      case 'bridge.media_detached':
        if (msg['call_id'] == activeCallId &&
            _activeBridgeId != null &&
            msg['bridge_id'] == _activeBridgeId) {
          _activeBridgeId = null;
          bridgeActive = false;
          unawaited(_stopLiveMedia());
          // Media detachment is not confirmation that the call has ended.
          notifyListeners();
        }
        break;
      case 'bridge.ended':
      case 'bridge.failed':
        _activeBridgeId = null;
        unawaited(_stopRingtone());
        unawaited(_incomingNotif.cancelIncomingCall());
        bridgeActive = false;
        unawaited(_stopLiveMedia());
        if (state == SoftphoneConnectionState.inCall || state == SoftphoneConnectionState.ringing) {
          state = SoftphoneConnectionState.registered;
        }
        activeCall = null;
        notifyListeners();
        break;
      case 'mute_ok':
        muted = msg['muted'] == true;
        notifyListeners();
        break;
    }
  }

  void _onWsPcm(List<int> pcm, String sid) {
    incomingPcmFrames += 1;
    if (!muted) {
      _media?.playPcm(pcm);
    }
    if (incomingPcmFrames % 50 == 0) notifyListeners();
  }

  Future<void> _startLiveMedia() async {
    _silenceFallback?.cancel();
    final media = _media;
    final sid = sessionId;
    final ws = _ws;
    if (media == null || sid == null || ws == null) return;

    try {
      if (!media.isReady) {
        await media.start();
        mediaReady = true;
      }
      if (!muted && !media.isMicActive) {
        await media.startMic((Uint8List chunk) {
          if (!bridgeActive || muted) return;
          if (!_ws!.isConnected) return;
          _lastMicFrameAt = DateTime.now();
          _emitOutgoingPcm(sid, chunk);
        });
        _micLive = true;
      }
    } catch (e) {
      // اگر میکروفون بالا نیامد، سکوت بفرست تا پل Asterisk قطع نشود
      error = telephonyL10n().telephonyMicFallback('$e');
      _startSilenceFallback();
      notifyListeners();
      return;
    }

    // اگر فریم میکروفون دیر رسید، برای چند ثانیه اول سکوت هم بفرست تا AudioSocket زنده بماند
    _startSilenceFallback(onlyWhenNoMicFrames: true);
    notifyListeners();
  }

  void _emitOutgoingPcm(String sid, List<int> chunk) {
    if (chunk.isEmpty) return;
    _outPcmBuf.add(chunk);
    var data = _outPcmBuf.toBytes();
    _outPcmBuf.clear();
    var offset = 0;
    while (offset + _pcmFrameBytes <= data.length) {
      final frame = data.sublist(offset, offset + _pcmFrameBytes);
      _ws?.sendPcm(sid, frame);
      outgoingPcmFrames += 1;
      offset += _pcmFrameBytes;
    }
    if (offset < data.length) {
      _outPcmBuf.add(data.sublist(offset));
    }
    if (outgoingPcmFrames % 50 == 0) notifyListeners();
  }

  void _startSilenceFallback({bool onlyWhenNoMicFrames = false}) {
    _silenceFallback?.cancel();
    final silence = List<int>.filled(_pcmFrameBytes, 0); // 20ms @ 8kHz
    _silenceFallback = Timer.periodic(const Duration(milliseconds: 20), (_) {
      if (!bridgeActive || muted) return;
      final sid = sessionId;
      final ws = _ws;
      if (sid == null || ws == null || !ws.isConnected) return;
      if (onlyWhenNoMicFrames && _micLive) {
        final last = _lastMicFrameAt;
        if (last != null && DateTime.now().difference(last).inMilliseconds < 80) {
          return;
        }
      }
      ws.sendPcm(sid, silence);
      outgoingPcmFrames += 1;
    });
  }

  Future<void> _stopLiveMedia() async {
    _silenceFallback?.cancel();
    _silenceFallback = null;
    _outPcmBuf.clear();
    _lastMicFrameAt = null;
    try {
      await _media?.stopMic();
    } catch (_) {}
    _micLive = false;
  }

  Future<void> dial(String destination, {int? personId, int? leadId}) async {
    if (usesEdgeRehearsal) {
      if (personId != null || leadId != null) throw StateError('Edge CRM call metadata not supported');
      await _edgeCall(destination, null);
      return;
    }
    final sid = sessionId;
    if (sid == null) throw StateError(telephonyL10n().telephonyGoOnlineFirst);
    if (!isReady || _ws == null || !_ws!.isConnected) {
      throw StateError(telephonyL10n().telephonyChannelNotConnected);
    }
    final result = await _api.softphoneOutboundCall(businessId, {
      'session_id': sid,
      'destination': destination,
      if (personId != null) 'person_id': personId,
      if (leadId != null) 'lead_id': leadId,
    });
    activeCall = result['call'] is Map ? Map<String, dynamic>.from(result['call'] as Map) : null;
    state = SoftphoneConnectionState.ringing;
    notifyListeners();
    unawaited(_startRingtone());
  }

  Future<void> answer(int callId) async {
    if (usesEdgeRehearsal) {
      await _edgeCall(null, callId);
      return;
    }
    final sid = sessionId;
    if (sid == null) throw StateError(telephonyL10n().telephonyNoSession);
    if (_ws == null || !_ws!.isConnected) {
      // ممکن است WS در FGS باشد — اول reclaim کن
      await _reclaimSoftphoneWsFromFgs();
      if (_ws == null || !_ws!.isConnected) {
        throw StateError(telephonyL10n().telephonyChannelNotConnected);
      }
    }
    await _stopRingtone();
    await _incomingNotif.cancelIncomingCall();
    final result = await _api.softphoneAnswerCall(businessId, callId, {'session_id': sid});
    activeCall = result['call'] is Map ? Map<String, dynamic>.from(result['call'] as Map) : {'id': callId};
    state = SoftphoneConnectionState.inCall;
    notifyListeners();
  }

  Future<void> rejectIncoming() => hangup();

  Future<void> hangup() async {
    if (usesEdgeRehearsal) {
      await _hangupEdge();
      return;
    }
    if (_hangupPending) return;
    _hangupPending = true;
    final callId = activeCallId;
    final sid = sessionId;
    final originalCall = activeCall;
    // A ringing inbound call may not yet be bound to this media session.
    final inboundUnanswered = originalCall?['direction'] == 'inbound' &&
        originalCall?['status'] == 'ringing' && !bridgeActive;
    try {
      if (_durableHangup && callId != null) {
        final sameAttempt = _hangupCallId == callId && _hangupSessionId == sid;
        if (!sameAttempt) {
          _hangupCallId = callId;
          _hangupSessionId = sid;
          _hangupCommandId = null;
          _hangupRequestId = TelephonyCommandRequest(const {}).requestId;
        }
        final key = authStore.apiKey;
        bool current() => !_disposed && _wantOnline &&
            sessionId == sid && activeCallId == callId &&
            authStore.apiKey == key;
        try {
          if (_hangupCommandId == null) {
            // A repeat tap after ambiguous submission uses the same UUID.
            // A known command is observed with GET, never submitted again.
            final result = await _api.controlCall(
              businessId,
              callId,
              action: 'hangup',
              requestId: _hangupRequestId,
              extra: {
                if (sid != null && !inboundUnanswered) 'session_id': sid,
              },
            );
            if (!current()) return;
            final id = result['command_id'];
            if (id is! String || id.isEmpty) {
              throw StateError('Hangup command identity missing');
            }
            _hangupCommandId = id;
          }
          final commandId = _hangupCommandId!;
          _hangupObservation = 'pending';
          notifyListeners();
          // Bounded read-only observation; never infer call completion from
          // acceptance or a single recorded terminal event.
          for (var attempt = 0; attempt < 6 && current(); attempt++) {
            final result = await _api.hangupStatus(businessId, callId, commandId);
            if (!current()) return;
            if (result['command_id'] != commandId || result['call_id'] != callId) {
              throw StateError('Hangup status identity mismatch');
            }
            _hangupObservation = result['dispatch_status']?.toString();
            notifyListeners();
            if (result['call_end_recorded'] == true ||
                const ['failed', 'expired', 'delivery_uncertain', 'acked']
                    .contains(_hangupObservation)) {
              break;
            }
            if (attempt < 5) {
              await Future<void>.delayed(const Duration(seconds: 2));
            }
          }
        } catch (e) {
          if (current()) {
            error = _friendlyError(e);
            notifyListeners();
          }
        }
        // Keep the current call visible; this branch never synthesizes an
        // end event or sends a second PBX command through the media tunnel.
        return;
      } else {
        // Legacy compatibility, or a bridge without a known call ID.
        // The server resolves its current bridge; no raw AMI channel hints.
        _ws?.sendJson({
          'type': 'hangup_media',
          'reason': 'user_hangup',
          if (sid != null) 'session_id': sid,
          if (callId != null) 'call_id': callId,
        });
        if (callId != null) {
          try {
            await _api.controlCall(
              businessId,
              callId,
              action: 'hangup',
              extra: {
                if (sid != null && !inboundUnanswered) 'session_id': sid,
              },
            );
          } catch (_) {}
        }
      }
      // Do not tear down a different call/session that arrived during I/O.
      if (sessionId != sid ||
          (callId != null ? activeCallId != callId : !identical(activeCall, originalCall))) {
        return;
      }
      await _stopRingtone();
      await _incomingNotif.cancelIncomingCall();
      bridgeActive = false;
      _outPcmBuf.clear();
      _lastMicFrameAt = null;
      await _stopLiveMedia();
      activeCall = null;
      state = SoftphoneConnectionState.registered;
      notifyListeners();
    } finally {
      _hangupPending = false;
    }
  }

  String get incomingCallerNumber {
    final from = '${activeCall?['from'] ?? activeCall?['peer_number'] ?? activeCall?['from_number_normalized'] ?? ''}'.trim();
    if (from.isNotEmpty && from != 'null') return from;
    return '';
  }

  String get incomingCallerDisplay {
    final t = telephonyL10n();
    final call = activeCall ?? const <String, dynamic>{};
    if (call['ambiguous'] == true) return t.telephonyAmbiguousCaller;
    for (final key in ['party_name', 'person_name', 'lead_name']) {
      final v = '${call[key] ?? ''}'.trim();
      if (v.isNotEmpty && v != 'null') return v;
    }
    final person = call['person'];
    if (person is Map) {
      final v = '${person['name'] ?? ''}'.trim();
      if (v.isNotEmpty && v != 'null') return v;
    }
    final lead = call['lead'];
    if (lead is Map) {
      final v = '${lead['name'] ?? ''}'.trim();
      if (v.isNotEmpty && v != 'null') return v;
    }
    final from = incomingCallerNumber;
    if (from.isNotEmpty) return from;
    return t.telephonyUnknownNumber;
  }

  int? get activeCallId => int.tryParse('${activeCall?['id'] ?? ''}');

  Future<void> _startRingtone() async {
    try {
      _ringtone ??= createSoftphoneRingtone();
      await _ringtone!.start();
    } catch (_) {}
  }

  Future<void> _stopRingtone() async {
    try {
      await _ringtone?.stop();
    } catch (_) {}
  }

  Future<void> _resolveIncomingCallId() async {
    if (usesEdgeRehearsal) return;
    try {
      final res = await _api.listCalls(
        businessId,
        direction: 'inbound',
        status: 'ringing',
        limit: 5,
      );
      final items = res['items'];
      if (items is! List || items.isEmpty) return;
      final ext = '${session?['extension'] ?? health?['extension'] ?? ''}'.trim();
      Map<String, dynamic>? match;
      for (final raw in items) {
        if (raw is! Map) continue;
        final m = Map<String, dynamic>.from(raw);
        final callExt = '${m['extension'] ?? ''}'.trim();
        if (ext.isEmpty || callExt == ext || callExt.isEmpty) {
          match = m;
          break;
        }
      }
      match ??= Map<String, dynamic>.from(items.first as Map);
      final id = match['id'];
      if (id == null) return;
      if (state != SoftphoneConnectionState.ringing) return;
      activeCall = {
        ...?activeCall,
        'id': id,
        'from': activeCall?['from'] ?? match['from_number'] ?? match['from_number_raw'],
        'status': 'ringing',
        'direction': 'inbound',
      };
      notifyListeners();
    } catch (_) {}
  }

  Future<void> setMuted(bool value) async {
    muted = value;
    _ws?.sendJson({'type': 'mute', 'muted': value});
    if (value) {
      await _media?.stopMic();
      _micLive = false;
    } else if (bridgeActive) {
      await _startLiveMedia();
    }
    notifyListeners();
  }

  Future<void> sendDtmf(String digit) async {
    if (usesEdgeRehearsal) {
      final client = _requireEdgeCommand();
      final id = activeCallId;
      if (id == null || !bridgeActive || state != SoftphoneConnectionState.inCall ||
          (_hangupCallId == id && _hangupSessionId == sessionId && _hangupRequestId != null)) {
        throw StateError('No active edge bridge');
      }
      final socket = _ws!;
      _edgeCommandBusy = true;
      try {
        await client.dtmf(id, digit);
      } catch (_) {
        if (_edgeSocketCurrent(client, socket)) {
          error = 'Edge DTMF reservation unconfirmed; no automatic retry';
          notifyListeners();
        }
        rethrow;
      } finally {
        _edgeCommandBusy = false;
      }
      return;
    }
    final callId = int.tryParse('${activeCall?['id'] ?? ''}');
    final sid = sessionId;
    if (callId == null || sid == null) return;
    // REST is the sole command enqueue path. Sending the same digit over
    // WebSocket as well previously created a second independent command.
    await _api.softphoneDtmf(
      businessId,
      callId,
      {'digit': digit, 'session_id': sid},
    );
  }

  Future<void> unregister() async {
    if (usesEdgeRehearsal) {
      await _unregisterEdge();
      return;
    }
    _wantOnline = false;
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
    _heartbeat?.cancel();
    _heartbeat = null;
    await _stopRingtone();
    await _incomingNotif.cancelIncomingCall();
    await _stopLiveMedia();
    final sid = sessionId;
    _ws?.disconnect();
    _ws = null;
    try {
      await _media?.stop();
    } catch (_) {}
    _media = null;
    mediaReady = false;
    if (supportsAndroidNotificationKeepAlive) {
      await _keepAlive.disableSoftphonePresence(stopIfOnlySoftphone: true);
    }
    await _disableWindowsPresence();
    if (sid != null) {
      try {
        await _api.endSoftphoneSession(businessId, sid);
      } catch (_) {}
    }
    sessionId = null;
    mediaTicket = null;
    session = null;
    activeCall = null;
    bridgeActive = false;
    state = SoftphoneConnectionState.ended;
    notifyListeners();
    state = SoftphoneConnectionState.idle;
    notifyListeners();
  }


  bool _handoffCurrent(EdgeOwnerHandoff handoff) =>
      !_disposed && identical(_edgeHandoff,handoff) &&
      _edgeKey != null && _edgeLoginCurrent(_edgeKey!) &&
      handoff.state!='unconfirmed';

  void _edgeOwnerTimeout(EdgeOwnerHandoff handoff) {
    _edgeOwnerDeadline?.cancel();
    _edgeOwnerDeadline=Timer(const Duration(seconds:35),() {
      if (_handoffCurrent(handoff) && handoff.state!='released') {
        _failEdgeHandoff(handoff,'Android ownership confirmation timed out');
      }
    });
  }

  Future<void> _cancelEdgeOwner(String lease) async {
    try { await _keepAlive.releaseEdgeObserver(lease); } catch (_) {}
  }

  void _failEdgeHandoff(EdgeOwnerHandoff handoff,String message) {
    if (!identical(_edgeHandoff,handoff) || _disposed) return;
    handoff.fail();
    _edgeOwnerDeadline?.cancel();
    _edgeEnding=false;
    _edgeTransport?.close();
    _edgeFail(message);
    // A cancel is not a release receipt. Retain the uncertain lease and
    // block new registration even if a delayed event arrives later.
    unawaited(_cancelEdgeOwner(handoff.lease));
  }

  bool _beginEdgeHandoff() {
    final client=_edgeTransport;
    final sid=sessionId;
    final key=_edgeKey;
    if (!_edgeConfig.allowsBackgroundObserver(businessId) ||
        _edgeHandoff!=null || client==null || sid==null || key==null ||
        !_edgeSessionCurrent(client) || !_wantOnline || _ws?.isConnected!=true ||
        state!=SoftphoneConnectionState.registered || activeCall!=null || bridgeActive ||
        _edgeCallAttempted || _edgeRegistering || _edgeEnding || _edgeCommandBusy ||
        _edgeHeartbeatBusy || _hangupPending) return false;
    final handoff=EdgeOwnerHandoff(lease:TelephonyCommandRequest(const {}).requestId,
        previousSession:sid,businessId:businessId,pbxId:client.route.pbxId);
    _edgeHandoff=handoff;
    _edgeEnding=true;
    _wantOnline=false;
    _edgeIdleRecoveryEligible=false;
    _heartbeat?.cancel();
    _heartbeat=null;
    state=SoftphoneConnectionState.connecting;
    error=null;
    _edgeOwnerTimeout(handoff);
    notifyListeners();
    unawaited(_transferEdgeOwner(handoff,client,key));
    return true;
  }

  Future<void> _transferEdgeOwner(EdgeOwnerHandoff handoff,
      EdgeSoftphoneTransport client,String key) async {
    try {
      // Never launch FGS from a background callback. Reuse an already running
      // notification service; if missing, leave ownership unconfirmed.
      if (!await _keepAlive.isRunning()) throw StateError('FGS unavailable');
      if (!_handoffCurrent(handoff)) return;
      await _stopLiveMedia();
      await _media?.stop();
      _media=null;
      mediaReady=false;
      if (!_handoffCurrent(handoff)) return;
      // The old socket is closed by the Gateway after its durable DELETE.
      // A callback from this socket is already fenced by _edgeEnding.
      await client.endSession();
      if (!_handoffCurrent(handoff)) return;
      _ws?.disconnect();
      _ws=null;
      _edgeTransport=null;
      sessionId=null;
      mediaTicket=null;
      session=null;
      _edgeEnding=false;
      if (!handoff.beginObserver()) throw StateError('Unexpected owner state');
      _edgeOwnerTimeout(handoff);
      final delivered=await _keepAlive.requestEdgeObserver(
        businessId:businessId,lease:handoff.lease,previousSession:handoff.previousSession,
        apiKey:key,stillCurrent:()=>_handoffCurrent(handoff) && handoff.state=='waiting_observer');
      if (!_handoffCurrent(handoff)) return;
      if (!delivered) throw StateError('Observer message not delivered');
    } catch (_) {
      if (_handoffCurrent(handoff)) {
        _failEdgeHandoff(handoff,'Android ownership transfer unconfirmed');
      }
    }
  }

  void _onEdgeOwnerState(Map<String,dynamic> event) {
    final handoff=_edgeHandoff;
    if (handoff==null || !_handoffCurrent(handoff) || !handoff.accept(event)) return;
    if (handoff.state=='unconfirmed') {
      _failEdgeHandoff(handoff,'Android observer ownership unconfirmed');
      return;
    }
    if (handoff.state=='online') {
      _edgeOwnerDeadline?.cancel();
      // Observer is not a callable/registered softphone.
      state=SoftphoneConnectionState.idle;
      notifyListeners();
      if (_edgeAndroidForeground || handoff.returnRequested) {
        handoff.requestReturn();
        unawaited(_releaseEdgeOwner(handoff));
      }
    } else if (handoff.state=='released') {
      _edgeOwnerDeadline?.cancel();
      state=SoftphoneConnectionState.idle;
      error=null;
      if (handoff.discard) {
        _edgeHandoff=null;
        _edgeKey=null;
      }
      // An explicit Register consumes the released session exactly once.
      notifyListeners();
    }
  }

  Future<void> _releaseEdgeOwner(EdgeOwnerHandoff handoff) async {
    if (!_handoffCurrent(handoff) || !handoff.beginRelease()) return;
    _edgeOwnerTimeout(handoff);
    state=SoftphoneConnectionState.connecting;
    notifyListeners();
    try {
      if (!await _keepAlive.releaseEdgeObserver(handoff.lease) &&
          _handoffCurrent(handoff) && handoff.state=='releasing') {
        _failEdgeHandoff(handoff,'Android observer release not delivered');
      }
    } catch (_) {
      if (_handoffCurrent(handoff) && handoff.state=='releasing') {
        _failEdgeHandoff(handoff,'Android observer release unconfirmed');
      }
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (usesEdgeRehearsal) {
      if (supportsAndroidNotificationKeepAlive) {
        if (state == AppLifecycleState.resumed) {
          _edgeAndroidForeground = true;
          final handoff=_edgeHandoff;
          if (handoff!=null && _handoffCurrent(handoff)) {
            handoff.requestReturn();
            unawaited(_releaseEdgeOwner(handoff));
          }
        } else if (state == AppLifecycleState.paused ||
            state == AppLifecycleState.hidden || state == AppLifecycleState.detached) {
          if (_edgeAndroidForeground) {
            _edgeAndroidForeground = false;
            ++_edgeLifecycleEpoch;
            if (_wantOnline || _edgeRegistering) {
              if (state==AppLifecycleState.detached || !_beginEdgeHandoff()) {
                _edgeFail('Android background handoff unavailable; call state unconfirmed',
                    socketLoss: _wantOnline && !_edgeRegistering);
              }
            }
          }
        }
      }
      return;
    }
    if (!_wantOnline) return;
    switch (state) {
      case AppLifecycleState.resumed:
        unawaited(_onAppResumed());
        break;
      case AppLifecycleState.inactive:
        break;
      case AppLifecycleState.paused:
        // فقط FGS را زنده نگه دار؛ WS را در UI نگه می‌داریم (جلوگیری از handoff روی نوتیفیکیشن شید)
        unawaited(_enableAndroidPresence(uiHoldingWs: true));
        break;
      case AppLifecycleState.hidden:
      case AppLifecycleState.detached:
        if (supportsAndroidNotificationKeepAlive) {
          unawaited(_onAppBackgrounded(forceHandoff: true));
        }
        break;
    }
  }

  Future<void> _onAppResumed() async {
    if (usesEdgeRehearsal) return;
    await _keepAlive.updateUiAttached(true);
    await _restoreAndroidPresence();
    await _reclaimSoftphoneWsFromFgs();
    await _consumePendingIncomingAction();
  }

  Future<void> _restoreAndroidPresence() async {
    if (usesEdgeRehearsal) return;
    if (!supportsAndroidNotificationKeepAlive) return;
    if (sessionId != null && sessionId!.isNotEmpty && mediaTicket != null && mediaTicket!.isNotEmpty) {
      return;
    }
    final snap = await _keepAlive.loadSoftphonePresence();
    if (snap == null) return;
    final snapBusinessId = int.tryParse('${snap['businessId'] ?? ''}');
    if (snapBusinessId != null && snapBusinessId != businessId) return;
    final sid = '${snap['sessionId'] ?? ''}'.trim();
    final ticket = '${snap['mediaTicket'] ?? ''}'.trim();
    if (sid.isEmpty || ticket.isEmpty) return;
    sessionId = sid;
    mediaTicket = ticket;
    _wantOnline = true;
    if (state == SoftphoneConnectionState.idle || state == SoftphoneConnectionState.ended) {
      state = SoftphoneConnectionState.reconnecting;
    }
    notifyListeners();
    _heartbeat?.cancel();
    _heartbeat = Timer.periodic(const Duration(seconds: 45), (_) async {
      await _runHeartbeat();
    });
    await _enableAndroidPresence(uiHoldingWs: true);
    await _reclaimSoftphoneWsFromFgs();
  }

  Future<void> _onAppBackgrounded({bool forceHandoff = false}) async {
    if (usesEdgeRehearsal) return;
    await _keepAlive.updateUiAttached(false);
    // در حین مکالمه/زنگ WS را در UI نگه دار تا PCM قطع نشود
    if (!forceHandoff &&
        (state == SoftphoneConnectionState.inCall || state == SoftphoneConnectionState.ringing)) {
      await _enableAndroidPresence(uiHoldingWs: true);
      return;
    }
    // انتقال حضور Softphone به FGS تا بعد از بستن UI هم زنگ برسد
    _uiHoldingWs = false;
    await _enableAndroidPresence(uiHoldingWs: false);
    // بستن WS لوکال تا FGS همان session را بگیرد (handoff)
    try {
      _ws?.disconnect();
    } catch (_) {}
    _ws = null;
  }

  Future<void> _enableAndroidPresence({required bool uiHoldingWs}) async {
    if (usesEdgeRehearsal) return;
    if (!supportsAndroidNotificationKeepAlive) return;
    final apiKey = authStore.apiKey;
    final sid = sessionId;
    final ticket = mediaTicket;
    if (apiKey == null || sid == null || ticket == null) return;
    final ext = '${session?['extension'] ?? health?['extension'] ?? ''}'.trim();
    _uiHoldingWs = uiHoldingWs;
    await _keepAlive.enableSoftphonePresence(
      apiKey: apiKey,
      businessId: businessId,
      sessionId: sid,
      mediaTicket: ticket,
      extension: ext,
      apiBaseUrl: AppConfig.apiBaseUrl,
      uiHoldingWs: uiHoldingWs,
    );
  }

  Future<void> _reclaimSoftphoneWsFromFgs() async {
    if (usesEdgeRehearsal || !_wantOnline) return;
    final apiKey = authStore.apiKey;
    final sid = sessionId;
    final ticket = mediaTicket;
    if (apiKey == null || sid == null || ticket == null) return;
    if (_ws?.isConnected == true) {
      await _keepAlive.setSoftphoneUiHoldingWs(true);
      _uiHoldingWs = true;
      return;
    }
    _uiHoldingWs = true;
    await _keepAlive.setSoftphoneUiHoldingWs(true);
    _ws?.disconnect();
    _ws = createSoftphoneWsClient();
    _ws!.connect(
      apiKey: apiKey,
      businessId: businessId,
      sessionId: sid,
      mediaTicket: ticket,
      onJson: _onWsJson,
      onPcm: _onWsPcm,
      onError: (e) {
        error = _friendlyError(e);
        state = SoftphoneConnectionState.reconnecting;
        notifyListeners();
        _scheduleReconnect();
      },
      onDone: () {
        if (_wantOnline && _uiHoldingWs && state != SoftphoneConnectionState.idle) {
          state = SoftphoneConnectionState.reconnecting;
          notifyListeners();
          _scheduleReconnect();
        }
      },
    );
  }

  void _scheduleReconnect() {
    if (usesEdgeRehearsal) return;
    if (!_wantOnline || !_uiHoldingWs) return;
    _reconnectTimer?.cancel();
    final delaySec = (1 << _reconnectAttempt.clamp(0, 4)).clamp(1, 16);
    _reconnectAttempt += 1;
    _reconnectTimer = Timer(Duration(seconds: delaySec), () async {
      if (!_wantOnline || !_uiHoldingWs) return;
      try {
        if (sessionId != null && mediaTicket != null && authStore.apiKey != null) {
          await _reclaimSoftphoneWsFromFgs();
          _reconnectAttempt = 0;
        } else {
          await register();
          _reconnectAttempt = 0;
        }
      } catch (_) {
        _scheduleReconnect();
      }
    });
  }

  Future<void> _showIncomingNotification() async {
    final ext = '${activeCall?['extension'] ?? session?['extension'] ?? health?['extension'] ?? ''}'.trim();
    final extension = ext.isEmpty ? '—' : ext;
    if (supportsSoftphoneIncomingNotifications && !usesEdgeRehearsal) {
      await _incomingNotif.showIncomingCall(
        caller: incomingCallerDisplay,
        extension: extension,
        callId: activeCallId,
        sessionId: sessionId,
      );
    }
    if (supportsWindowsDesktopUpdate) {
      await WindowsDesktopShell.showIncomingCall(
        title: telephonyL10n().telephonyIncomingExt(extension),
        body: incomingCallerDisplay.isEmpty ? telephonyL10n().telephonyUnknownNumber : incomingCallerDisplay,
      );
    }
  }

  String get windowsTrayTooltip {
    final ext = '${session?['extension'] ?? health?['extension'] ?? ''}'.trim();
    return ext.isEmpty ? telephonyL10n().telephonySoftphoneOnlineTooltip : telephonyL10n().telephonySoftphoneExt(ext);
  }

  Future<void> _enableWindowsPresence() async {
    if (!supportsWindowsDesktopUpdate) return;
    await WindowsDesktopShell.setTray(
      visible: true,
      tooltip: windowsTrayTooltip,
      showLabel: telephonyL10n().branded(telephonyL10n().telephonyShowHesabix),
      exitLabel: telephonyL10n().telephonyExit,
    );
  }

  Future<void> _disableWindowsPresence() async {
    if (!supportsWindowsDesktopUpdate) return;
    await WindowsDesktopShell.setTray(visible: false);
  }

  Future<void> _runHeartbeat() async {
    if (usesEdgeRehearsal) {
      final client = _edgeTransport;
      final socket = _ws;
      if (client == null || socket == null || !socket.isConnected ||
          !_edgeSocketCurrent(client, socket) || _edgeHeartbeatBusy || _edgeCommandBusy) return;
      _edgeHeartbeatBusy = true;
      try {
        final value = await client.heartbeat();
        if (_edgeSocketCurrent(client, socket)) session = value;
      } catch (_) {
        if (_edgeSocketCurrent(client, socket)) _edgeFail('Edge heartbeat unconfirmed');
      } finally {
        _edgeHeartbeatBusy = false;
      }
      return;
    }
    final sid = sessionId;
    if (sid == null || !_wantOnline) return;
    try {
      session = await _api.softphoneHeartbeat(businessId, sid);
    } catch (e) {
      if (_wantOnline && isSoftphoneSessionGoneCode(_apiErrorCode(e))) {
        try {
          await register();
        } catch (_) {}
      }
    }
  }

  String? _apiErrorCode(Object error) {
    if (error is DioException && error.error is ApiErrorDetails) {
      return (error.error as ApiErrorDetails).code;
    }
    if (error is ApiErrorDetails) return error.code;
    return null;
  }

  String _friendlyError(Object error) {
    final msg = ErrorExtractor.userMessage(error);
    final lower = msg.toLowerCase();
    if (lower.contains('bad response') || lower.contains('dioexception')) {
      final code = _apiErrorCode(error);
      if (isSoftphoneSessionGoneCode(code)) {
        return telephonyL10n().telephonyGoOnlineFirst;
      }
      return telephonyL10n().telephonyChannelNotConnected;
    }
    return msg;
  }

  void _onIncomingNotificationAction(Map<String, dynamic> action) {
    unawaited(_handleIncomingAction(action));
  }

  Future<void> _consumePendingIncomingAction() async {
    final pending = await _incomingNotif.consumePendingAction();
    if (pending != null) {
      await _handleIncomingAction(pending);
    }
  }

  Future<void> _handleIncomingAction(Map<String, dynamic> action) async {
    if (usesEdgeRehearsal) return;
    final kind = '${action['kind'] ?? ''}';
    if (kind != 'softphone_incoming') return;
    final act = '${action['action'] ?? ''}';
    final callId = int.tryParse('${action['call_id'] ?? activeCall?['id'] ?? ''}');
    await softphoneLaunchAppToForeground();
    await _restoreAndroidPresence();
    await _reclaimSoftphoneWsFromFgs();
    if (act == softphoneActionDecline) {
      try {
        await rejectIncoming();
      } catch (_) {}
      return;
    }
    // answer or notification body tap
    if (callId != null) {
      try {
        if (state == SoftphoneConnectionState.ringing || act == softphoneActionAnswer) {
          await answer(callId);
        }
      } catch (e) {
        error = _friendlyError(e);
        notifyListeners();
      }
    } else {
      unawaited(_resolveIncomingCallId().then((_) async {
        final id = activeCallId;
        if (id != null && act == softphoneActionAnswer) {
          try {
            await answer(id);
          } catch (_) {}
        }
      }));
    }
  }

  void _onFgsSoftphoneMessage(Map<String, dynamic> msg) {
    if (usesEdgeRehearsal) return;
    final type = '${msg['type'] ?? ''}';
    if (type == 'softphone_session_replaced') {
      final sid = '${msg['session_id'] ?? ''}'.trim();
      final ticket = '${msg['media_ticket'] ?? ''}'.trim();
      if (sid.isEmpty || ticket.isEmpty) return;
      sessionId = sid;
      mediaTicket = ticket;
      if (msg['session'] is Map) {
        session = Map<String, dynamic>.from(msg['session'] as Map);
      }
      notifyListeners();
      if (_wantOnline && _uiHoldingWs) {
        unawaited(_reclaimSoftphoneWsFromFgs());
      }
      return;
    }
    if (type == 'incoming_ring' || type.startsWith('bridge.') || type == 'auth_ok') {
      // وقتی UI WS ندارد، رویدادهای FGS را اعمال کن
      if (_ws == null || _ws?.isConnected != true) {
        _onWsJson(msg);
      } else if (type == 'incoming_ring') {
        // UI هنوز WS دارد؛ فقط اگر هنوز ringing نشده
        if (state != SoftphoneConnectionState.ringing) {
          _onWsJson(msg);
        }
      }
    }
  }

  @override
  void dispose() {
    _disposed = true;
    if (usesEdgeRehearsal) {
      authStore.removeListener(_edgeAuthChanged);
      _edgeOwnerDeadline?.cancel();
      _keepAlive.setOnSoftphoneMessage(null);
      final handoff=_edgeHandoff;
      if (handoff != null && handoff.state!='released') {
        handoff.fail();
        unawaited(_cancelEdgeOwner(handoff.lease));
      }
      _edgeTransport?.close();
    }
    WidgetsBinding.instance.removeObserver(this);
    _wantOnline = false;
    _reconnectTimer?.cancel();
    _heartbeat?.cancel();
    _silenceFallback?.cancel();
    unawaited(_stopRingtone());
    unawaited(_incomingNotif.cancelIncomingCall());
    _ws?.disconnect();
    unawaited(_media?.stop() ?? Future.value());
    if (supportsWindowsDesktopUpdate) {
      WindowsDesktopShell.onTrayShow = null;
      WindowsDesktopShell.onIncomingClicked = null;
      WindowsDesktopShell.onTrayExit = null;
    }
    super.dispose();
  }
}

/// نگه‌دارنده سراسری Engine برای Phone Bar و صفحه Softphone.
class SoftphoneEngineStore {
  SoftphoneEngineStore._();
  static final SoftphoneEngineStore instance = SoftphoneEngineStore._();

  SoftphoneEngine? _engine;
  int? _businessId;

  SoftphoneEngine obtain({required int businessId, required AuthStore authStore}) {
    if (_engine != null && _businessId == businessId &&
        identical(_engine!.authStore, authStore)) return _engine!;
    _engine?.dispose();
    _engine = SoftphoneEngine(businessId: businessId, authStore: authStore);
    _businessId = businessId;
    return _engine!;
  }

  SoftphoneEngine? get engine => _engine;

  Future<void> disposeForBusiness(int businessId) async {
    if (_businessId != businessId) return;
    await _engine?.unregister();
    _engine?.dispose();
    _engine = null;
    _businessId = null;
  }
}
