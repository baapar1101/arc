import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_foreground_task/flutter_foreground_task.dart';

import '../notifications_ws_client.dart';
import '../system_notifications/android_notification_content_builder.dart';
import '../system_notifications/system_notifications_service.dart';
import '../system_notifications/notification_payload_codec.dart';
import '../telephony/softphone_background_presence.dart';
import '../telephony/edge_softphone_route.dart';
import '../telephony/edge_softphone_transport.dart';
import 'edge_background_observer.dart';
import '../telephony/softphone_incoming_notifications.dart';
import '../telephony/softphone_ws_client.dart';

/// Background isolate entry for [FlutterForegroundTask].
@pragma('vm:entry-point')
void hesabixNotificationKeepAliveCallback() {
  FlutterForegroundTask.setTaskHandler(HesabixNotificationKeepAliveTaskHandler());
}

class HesabixNotificationKeepAliveTaskHandler extends TaskHandler {
  NotificationsWsClient? _ws;
  SoftphoneWsClient? _softphoneWs;
  final SystemNotificationsService _sys = createSystemNotificationsService();
  final SoftphoneIncomingNotifications _softphoneNotif = createSoftphoneIncomingNotifications();
  // Default false: if UI process is dead/killed, still show tray notifications.
  bool _uiAttached = false;
  bool _appIsJalali = true;
  String? _apiKey;

  bool _softphoneDesired = false;
  bool _softphoneUiHoldingWs = true;
  int? _softphoneBusinessId;
  String? _softphoneSessionId;
  String? _softphoneMediaTicket;
  String? _softphoneExtension;
  String? _softphoneApiBaseUrl;
  bool _heartbeatBusy = false;
  EdgeBackgroundObserver? _edgeObserver;
  // Never restore this in onStart. A new isolate needs a fresh explicit UI
  // transfer. A cancelled lease cannot be replayed on this isolate.
  final Set<String> _edgeOwnerLeases = {};
  bool _destroyed = false;

  void _startEdgeObserver(Map<String,dynamic> map) {
    final lease = map['lease'];
    final previous = map['previous_session'];
    final business = map['business_id'];
    final key = map['api_key'];
    final config = EdgeSoftphoneConfig.build;
    if (_destroyed || lease is! String || !EdgeSoftphoneRoute.validUuid(lease) ||
        previous is! String || !EdgeSoftphoneRoute.validUuid(previous) ||
        business is! int || !config.allowsBackgroundObserver(business) ||
        key is! String || key.isEmpty || key != _apiKey ||
        _legacySoftphoneAllowed || _heartbeatBusy ||
        _edgeObserver != null || _edgeOwnerLeases.length >= 64 ||
        !_edgeOwnerLeases.add(lease)) return;
    try {
      final route = config.routeFor(business,isWeb:false,isAndroid:true);
      bool current() => !_destroyed && _apiKey == key;
      final observer = EdgeBackgroundObserver(
        transport:EdgeSoftphoneTransport(route:route,apiKey:key,
          sameContext:current,backgroundObserver:true),
        socket:createSoftphoneWsClient(edgeRoute:route,backgroundObserver:true),
        lease:lease,previousSession:previous,apiKey:key,sameContext:current,
        onState:(event) {
          FlutterForegroundTask.sendDataToMain(event);
          if (event['state']=='released' && _edgeObserver?.lease==lease) {
            // Only a confirmed release permits another observer on this isolate.
            _edgeObserver=null;
          }
        });
      _edgeObserver = observer;
      unawaited(observer.start());
    } catch (_) {
      FlutterForegroundTask.sendDataToMain({'type':'softphone_edge_owner_state',
        'lease':lease,'business_id':business,'pbx_id':config.pbxId,'state':'unconfirmed'});
    }
  }

  void _releaseEdgeObserver(Map<String,dynamic> map) {
    final lease = map['lease'];
    if (lease is! String || !EdgeSoftphoneRoute.validUuid(lease)) return;
    final observer = _edgeObserver;
    if (observer == null || observer.lease != lease) {
      // Cancellation before delivery of a start message is a tombstone.
      if (_edgeOwnerLeases.length < 64) _edgeOwnerLeases.add(lease);
      return;
    }
    unawaited(observer.release());
  }

  bool get _legacySoftphoneAllowed =>
      _softphoneDesired && !EdgeSoftphoneConfig.build.blocksLegacyFgs(_softphoneBusinessId);

  static const NotificationIcon _notificationIcon = NotificationIcon(
    metaDataName: 'com.hesabix.notificationIcon',
  );

  @override
  Future<void> onStart(DateTime timestamp, TaskStarter starter) async {
    await _sys.initialize();
    await _softphoneNotif.initialize();
    _apiKey = await FlutterForegroundTask.getData<String>(key: 'apiKey');
    // Prefer false when missing so a restarted FGS does not suppress trays forever.
    _uiAttached = (await FlutterForegroundTask.getData<bool>(key: 'uiAttached')) ?? false;
    _appIsJalali = (await FlutterForegroundTask.getData<bool>(key: 'appIsJalali')) ?? true;
    _softphoneDesired = (await FlutterForegroundTask.getData<bool>(key: 'softphoneDesired')) ?? false;
    _softphoneUiHoldingWs = (await FlutterForegroundTask.getData<bool>(key: 'softphoneUiHoldingWs')) ?? true;
    _softphoneBusinessId = await FlutterForegroundTask.getData<int>(key: 'softphoneBusinessId');
    _softphoneSessionId = await FlutterForegroundTask.getData<String>(key: 'softphoneSessionId');
    _softphoneMediaTicket = await FlutterForegroundTask.getData<String>(key: 'softphoneMediaTicket');
    _softphoneExtension = await FlutterForegroundTask.getData<String>(key: 'softphoneExtension');
    _softphoneApiBaseUrl = await FlutterForegroundTask.getData<String>(key: 'softphoneApiBaseUrl');
    // Edge is foreground-only in this qualification. A saved legacy ticket
    // for this business may never reconnect or create a session after reboot.
    if (EdgeSoftphoneConfig.build.blocksLegacyFgs(_softphoneBusinessId)) {
      _softphoneDesired = false;
      _softphoneSessionId = null;
      _softphoneMediaTicket = null;
      await FlutterForegroundTask.saveData(key: 'softphoneDesired', value: false);
      await FlutterForegroundTask.saveData(key: 'softphoneSessionId', value: '');
      await FlutterForegroundTask.saveData(key: 'softphoneMediaTicket', value: '');
    }
    // After reboot / system restart the UI isolate is gone — FGS must own WS.
    if ('$starter' != 'TaskStarter.developer') {
      _uiAttached = false;
      _softphoneUiHoldingWs = false;
      await FlutterForegroundTask.saveData(key: 'uiAttached', value: false);
      await FlutterForegroundTask.saveData(key: 'softphoneUiHoldingWs', value: false);
    }
    await _refreshKeepAliveNotification(timestamp);
    await _connectWs();
    if (_softphoneDesired) {
      await _httpSoftphoneHeartbeat(allowRecreate: true);
    }
    await _syncSoftphoneWs();
  }

  Future<void> _connectWs() async {
    final key = _apiKey;
    if (key == null || key.isEmpty) return;
    try {
      _ws?.disconnect();
    } catch (_) {}
    _ws = createNotificationsWsClient();
    _ws!.connect(
      apiKey: key,
      onMessage: (msg) async {
        try {
          if ('${msg['type'] ?? ''}' != 'notification') return;
          // Forward to UI isolate (badge / snackbar when attached).
          FlutterForegroundTask.sendDataToMain(msg);

          // Always show content tray from FGS. If the UI process dies without a
          // clean lifecycle update, a stale uiAttached=true must not silence us.
          // Same notification id on the UI fallback path replaces rather than duplicates.
          await _showTray(msg);
        } catch (e, st) {
          debugPrint('KeepAlive notification handling error: $e\n$st');
        }
      },
    );
  }

  Future<void> _syncSoftphoneWs() async {
    if (!_legacySoftphoneAllowed || _softphoneUiHoldingWs) {
      _disconnectSoftphoneWs();
      return;
    }
    final apiKey = _apiKey;
    final sid = _softphoneSessionId;
    final ticket = _softphoneMediaTicket;
    final businessId = _softphoneBusinessId;
    if (apiKey == null || apiKey.isEmpty || sid == null || ticket == null || businessId == null) {
      return;
    }
    if (_softphoneWs?.isConnected == true) return;

    try {
      _softphoneWs?.disconnect();
    } catch (_) {}
    _softphoneWs = createSoftphoneWsClient();
    _softphoneWs!.connect(
      apiKey: apiKey,
      businessId: businessId,
      sessionId: sid,
      mediaTicket: ticket,
      onJson: (msg) {
        final type = '${msg['type'] ?? ''}';
        FlutterForegroundTask.sendDataToMain({...msg, 'softphone': true});
        if (type == 'incoming_ring') {
          unawaited(_onSoftphoneIncomingRing(msg));
        } else if (type == 'bridge.ended' || type == 'bridge.failed') {
          unawaited(_softphoneNotif.cancelIncomingCall());
        }
      },
      onPcm: (_, __) {
        // Presence-only in FGS; media stays on UI SoftphoneEngine after reclaim.
      },
      onError: (e) {
        FlutterForegroundTask.sendDataToMain({
          'type': 'softphone_ws_error',
          'softphone': true,
          'error': '$e',
        });
      },
      onDone: () {
        FlutterForegroundTask.sendDataToMain({
          'type': 'softphone_ws_done',
          'softphone': true,
        });
        // Auto-reconnect presence while desired and UI not holding WS.
        if (_softphoneDesired && !_softphoneUiHoldingWs) {
          Future<void>.delayed(const Duration(seconds: 2), _syncSoftphoneWs);
        }
      },
    );
  }

  void _disconnectSoftphoneWs() {
    try {
      _softphoneWs?.disconnect();
    } catch (_) {}
    _softphoneWs = null;
  }

  Future<void> _onSoftphoneIncomingRing(Map<String, dynamic> msg) async {
    final caller = '${msg['from'] ?? ''}'.trim();
    final ext = '${msg['extension'] ?? _softphoneExtension ?? ''}'.trim();
    final callId = int.tryParse('${msg['call_id'] ?? ''}');
    await _softphoneNotif.showIncomingCall(
      caller: caller.isEmpty ? 'شماره ناشناس' : caller,
      extension: ext.isEmpty ? '—' : ext,
      callId: callId,
      sessionId: _softphoneSessionId,
    );
    try {
      FlutterForegroundTask.launchApp('/');
    } catch (e) {
      debugPrint('Softphone launchApp failed: $e');
    }
  }

  Future<void> _showTray(Map<String, dynamic> msg) async {
    final title = '${msg['title'] ?? 'پیام'}';
    final body = '${msg['body'] ?? ''}';
    final aid = msg['announcement_id'];
    final int? annId = aid is int ? aid : int.tryParse('$aid');
    final payload = NotificationPayloadCodec.fromStringMap(<String, dynamic>{
      ...msg,
      if (annId != null) 'id': annId,
      'title': title,
      'body': body,
    });
    await _sys.showInAppNotification(
      title: title,
      body: body,
      payload: payload,
      playSound: true,
      appIsJalali: _appIsJalali,
      enrichContent: true,
      // Background isolate must not call permission dialogs.
      requestPermission: false,
    );
  }

  Future<void> _refreshKeepAliveNotification([DateTime? now]) async {
    try {
      if (_softphoneDesired) {
        final ext = (_softphoneExtension ?? '').trim();
        await FlutterForegroundTask.updateService(
          notificationTitle: 'Softphone آنلاین',
          notificationText: ext.isEmpty ? 'آماده دریافت تماس' : 'داخلی $ext · آماده دریافت تماس',
          notificationIcon: _notificationIcon,
        );
        return;
      }
      final built = await AndroidNotificationContentBuilder.buildKeepAlive(
        appIsJalali: _appIsJalali,
        now: now ?? DateTime.now(),
      );
      await FlutterForegroundTask.updateService(
        notificationTitle: built.title,
        notificationText: built.body,
        notificationIcon: _notificationIcon,
      );
    } catch (e, st) {
      debugPrint('KeepAlive status notification update error: $e\n$st');
    }
  }

  @override
  void onRepeatEvent(DateTime timestamp) {
    // Refresh personalized clock/date on the persistent FGS notification.
    unawaited(_refreshKeepAliveNotification(timestamp));
    final observer = _edgeObserver;
    if (observer != null) unawaited(observer.heartbeat());
    if (_softphoneDesired) {
      unawaited(_httpSoftphoneHeartbeat(allowRecreate: !_softphoneUiHoldingWs));
    }
  }

  @override
  Future<void> onDestroy(DateTime timestamp, bool isTimeout) async {
    _destroyed = true;
    _edgeObserver?.dispose();
    _edgeObserver = null;
    try {
      _ws?.disconnect();
    } catch (_) {}
    _ws = null;
    _disconnectSoftphoneWs();
  }

  @override
  void onReceiveData(Object data) {
    try {
      Map<String, dynamic>? map;
      if (data is Map) {
        map = Map<String, dynamic>.from(data);
      } else if (data is String) {
        final decoded = jsonDecode(data);
        if (decoded is Map) map = Map<String, dynamic>.from(decoded);
      }
      if (map == null) return;
      final type = '${map['type'] ?? ''}';
      if (type == 'softphoneEdgeObserve') {
        _startEdgeObserver(map);
      } else if (type == 'softphoneEdgeRelease') {
        _releaseEdgeObserver(map);
      } else if (type == 'uiAttached') {
        _uiAttached = map['value'] == true;
        FlutterForegroundTask.saveData(key: 'uiAttached', value: _uiAttached);
      } else if (type == 'apiKey') {
        final key = map['value']?.toString();
        if (key != null && key.isNotEmpty && key != _apiKey) {
          _edgeObserver?.dispose();
          _apiKey = key;
          FlutterForegroundTask.saveData(key: 'apiKey', value: key);
          _connectWs();
        }
      } else if (type == 'appIsJalali') {
        _appIsJalali = map['value'] == true;
        FlutterForegroundTask.saveData(key: 'appIsJalali', value: _appIsJalali);
        unawaited(_refreshKeepAliveNotification());
      } else if (type == 'prefsChanged' || type == 'refreshStatus') {
        unawaited(_refreshKeepAliveNotification());
      } else if (type == 'reconnect') {
        _connectWs();
      } else if (type == 'softphoneEnable') {
        if (_edgeObserver != null) return;
        final requestedBusiness = int.tryParse('${map['businessId']}');
        if (EdgeSoftphoneConfig.build.blocksLegacyFgs(requestedBusiness)) return;
        _softphoneDesired = true;
        _apiKey = '${map['apiKey'] ?? _apiKey ?? ''}';
        _softphoneBusinessId = int.tryParse('${map['businessId']}') ?? _softphoneBusinessId;
        _softphoneSessionId = '${map['sessionId'] ?? ''}';
        _softphoneMediaTicket = '${map['mediaTicket'] ?? ''}';
        _softphoneExtension = '${map['extension'] ?? ''}';
        _softphoneApiBaseUrl = '${map['apiBaseUrl'] ?? ''}';
        _softphoneUiHoldingWs = map['uiHoldingWs'] != false;
        FlutterForegroundTask.saveData(key: 'softphoneDesired', value: true);
        FlutterForegroundTask.saveData(key: 'softphoneUiHoldingWs', value: _softphoneUiHoldingWs);
        if (_apiKey != null) FlutterForegroundTask.saveData(key: 'apiKey', value: _apiKey!);
        if (_softphoneBusinessId != null) {
          FlutterForegroundTask.saveData(key: 'softphoneBusinessId', value: _softphoneBusinessId!);
        }
        FlutterForegroundTask.saveData(key: 'softphoneSessionId', value: _softphoneSessionId ?? '');
        FlutterForegroundTask.saveData(key: 'softphoneMediaTicket', value: _softphoneMediaTicket ?? '');
        FlutterForegroundTask.saveData(key: 'softphoneExtension', value: _softphoneExtension ?? '');
        FlutterForegroundTask.saveData(key: 'softphoneApiBaseUrl', value: _softphoneApiBaseUrl ?? '');
        unawaited(_refreshKeepAliveNotification());
        unawaited(_syncSoftphoneWs());
      } else if (type == 'softphoneUiHoldingWs') {
        _softphoneUiHoldingWs = map['value'] == true;
        FlutterForegroundTask.saveData(key: 'softphoneUiHoldingWs', value: _softphoneUiHoldingWs);
        unawaited(_syncSoftphoneWs());
      } else if (type == 'softphoneDisable') {
        _softphoneDesired = false;
        FlutterForegroundTask.saveData(key: 'softphoneDesired', value: false);
        _disconnectSoftphoneWs();
        unawaited(_softphoneNotif.cancelIncomingCall());
        unawaited(_refreshKeepAliveNotification());
      } else if (type == 'softphoneAnswer') {
        final callId = int.tryParse('${map['call_id'] ?? ''}');
        if (callId != null) unawaited(_httpSoftphoneAnswer(callId));
      } else if (type == 'softphoneDecline') {
        unawaited(_httpSoftphoneHangup());
        unawaited(_softphoneNotif.cancelIncomingCall());
      }
    } catch (e, st) {
      debugPrint('KeepAlive onReceiveData error: $e\n$st');
    }
  }

  Future<void> _httpSoftphoneAnswer(int callId) async {
    if (!_legacySoftphoneAllowed) return;
    final base = (_softphoneApiBaseUrl ?? '').replaceAll(RegExp(r'/+$'), '');
    final apiKey = _apiKey;
    final sid = _softphoneSessionId;
    final businessId = _softphoneBusinessId;
    if (base.isEmpty || apiKey == null || sid == null || businessId == null) return;
    try {
      final uri = Uri.parse('$base/api/v1/telephony/business/$businessId/softphone/calls/$callId/answer');
      final client = HttpClient();
      final req = await client.postUrl(uri);
      req.headers.set(HttpHeaders.contentTypeHeader, 'application/json');
      req.headers.set(HttpHeaders.authorizationHeader, 'ApiKey $apiKey');
      req.add(utf8.encode(jsonEncode({'session_id': sid})));
      final res = await req.close();
      await res.drain<void>();
      client.close(force: true);
      await _softphoneNotif.cancelIncomingCall();
      try {
        FlutterForegroundTask.launchApp('/');
      } catch (_) {}
    } catch (e) {
      debugPrint('FGS softphone answer failed: $e');
    }
  }

  Future<void> _httpSoftphoneHangup() async {
    if (!_legacySoftphoneAllowed) return;
    final base = (_softphoneApiBaseUrl ?? '').replaceAll(RegExp(r'/+$'), '');
    final apiKey = _apiKey;
    final sid = _softphoneSessionId;
    final businessId = _softphoneBusinessId;
    if (base.isEmpty || apiKey == null || sid == null || businessId == null) return;
    try {
      // Best-effort: hangup_media via softphone WS if present.
      _softphoneWs?.sendJson({'type': 'hangup_media', 'reason': 'user_reject', 'session_id': sid});
      final client = HttpClient();
      client.close(force: true);
    } catch (e) {
      debugPrint('FGS softphone decline failed: $e');
    }
  }

  Future<void> _httpSoftphoneHeartbeat({required bool allowRecreate}) async {
    if (_heartbeatBusy || !_legacySoftphoneAllowed) return;
    final sid = _softphoneSessionId;
    if (sid == null || sid.isEmpty) {
      if (allowRecreate) await _httpSoftphoneRecreateSession();
      return;
    }
    final businessId = _softphoneBusinessId;
    if (businessId == null) return;
    _heartbeatBusy = true;
    try {
      final res = await _softphoneHttp(
        'POST',
        '/api/v1/telephony/business/$businessId/softphone/sessions/$sid/heartbeat',
      );
      if (res == null) return;
      if (res.statusCode >= 200 && res.statusCode < 300) {
        final data = unwrapSoftphoneApiData(res.body);
        if (data != null && data['extension'] != null) {
          _softphoneExtension = '${data['extension']}'.trim();
        }
        return;
      }
      if (allowRecreate && isSoftphoneSessionGone(statusCode: res.statusCode, body: res.body)) {
        await _httpSoftphoneRecreateSession();
      }
    } catch (e) {
      debugPrint('FGS softphone heartbeat failed: $e');
    } finally {
      _heartbeatBusy = false;
    }
  }

  Future<void> _httpSoftphoneRecreateSession() async {
    if (!_legacySoftphoneAllowed) return;
    final businessId = _softphoneBusinessId;
    if (businessId == null) return;
    try {
      final res = await _softphoneHttp(
        'POST',
        '/api/v1/telephony/business/$businessId/softphone/sessions',
        body: <String, dynamic>{
          'client_info': <String, dynamic>{
            'platform': 'android',
            'engine': 'softphone_relay_r1',
            'media': 'pcm_ws_v1_live',
            'background': true,
          },
        },
      );
      if (!_legacySoftphoneAllowed || _softphoneBusinessId != businessId ||
          res == null || res.statusCode < 200 || res.statusCode >= 300) return;
      final data = unwrapSoftphoneApiData(res.body);
      if (data == null) return;
      final sid = extractSoftphoneSessionId(data);
      final ticket = extractSoftphoneMediaTicket(data);
      if (sid == null || ticket == null) return;
      _softphoneSessionId = sid;
      _softphoneMediaTicket = ticket;
      final session = data['session'];
      if (session is Map && session['extension'] != null) {
        _softphoneExtension = '${session['extension']}'.trim();
      }
      await FlutterForegroundTask.saveData(key: 'softphoneSessionId', value: sid);
      await FlutterForegroundTask.saveData(key: 'softphoneMediaTicket', value: ticket);
      await FlutterForegroundTask.saveData(key: 'softphoneExtension', value: _softphoneExtension ?? '');
      FlutterForegroundTask.sendDataToMain(<String, dynamic>{
        'type': 'softphone_session_replaced',
        'softphone': true,
        'session_id': sid,
        'media_ticket': ticket,
        'extension': _softphoneExtension,
        if (session is Map) 'session': Map<String, dynamic>.from(session),
      });
      _disconnectSoftphoneWs();
      await _syncSoftphoneWs();
    } catch (e) {
      debugPrint('FGS softphone recreate session failed: $e');
    }
  }

  Future<_SoftphoneHttpResult?> _softphoneHttp(
    String method,
    String path, {
    Object? body,
  }) async {
    final base = (_softphoneApiBaseUrl ?? '').replaceAll(RegExp(r'/+$'), '');
    final apiKey = _apiKey;
    if (!_legacySoftphoneAllowed || base.isEmpty || apiKey == null || apiKey.isEmpty) return null;
    final client = HttpClient();
    try {
      final uri = Uri.parse('$base$path');
      late final HttpClientRequest req;
      switch (method) {
        case 'POST':
          req = await client.postUrl(uri);
          break;
        case 'DELETE':
          req = await client.deleteUrl(uri);
          break;
        default:
          req = await client.getUrl(uri);
      }
      req.headers.set(HttpHeaders.contentTypeHeader, 'application/json');
      req.headers.set(HttpHeaders.authorizationHeader, 'ApiKey $apiKey');
      if (body != null) {
        req.add(utf8.encode(jsonEncode(body)));
      }
      final res = await req.close().timeout(const Duration(seconds: 20));
      final text = await res.transform(utf8.decoder).join();
      Map<String, dynamic>? json;
      if (text.isNotEmpty) {
        try {
          final decoded = jsonDecode(text);
          if (decoded is Map) json = Map<String, dynamic>.from(decoded);
        } catch (_) {}
      }
      return _SoftphoneHttpResult(res.statusCode, json);
    } finally {
      client.close(force: true);
    }
  }
}

class _SoftphoneHttpResult {
  const _SoftphoneHttpResult(this.statusCode, this.body);
  final int statusCode;
  final Map<String, dynamic>? body;
}
