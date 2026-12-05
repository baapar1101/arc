import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import '../../config/app_config.dart';
import 'softphone_ws_client_stub.dart';
import 'edge_softphone_route.dart';

export 'softphone_ws_client_stub.dart';

class IoSoftphoneWsClient implements SoftphoneWsClient {
  IoSoftphoneWsClient({this.edgeRoute, this.backgroundObserver = false});
  final EdgeSoftphoneRoute? edgeRoute;
  final bool backgroundObserver;
  String? _sessionId;
  int _generation = 0;
  WebSocket? _socket;
  bool _connected = false;
  void Function(Map<String, dynamic>)? _onJson;
  void Function(List<int>, String)? _onPcm;

  @override
  bool get isConnected => _connected && _socket != null;

  @override
  void connect({
    required String apiKey,
    required int businessId,
    required String sessionId,
    required String mediaTicket,
    void Function(Map<String, dynamic> msg)? onJson,
    void Function(List<int> pcm, String sessionId)? onPcm,
    void Function(Object error)? onError,
    void Function()? onDone,
  }) async {
    final generation = ++_generation;
    final edge = edgeRoute;
    if ((backgroundObserver && edge == null) ||
        (edge != null && (edge.businessId != businessId ||
        !EdgeSoftphoneRoute.validUuid(sessionId)))) {
      disconnect();
      onError?.call(StateError('Invalid edge socket scope'));
      return;
    }
    _sessionId = sessionId;
    _onJson = onJson;
    _onPcm = onPcm;
    try {
      final old = _socket;
      _socket = null;
      await old?.close();
    } catch (_) {}
    if (generation != _generation) return;
    _socket = null;
    _connected = false;
    final apiBase = AppConfig.apiBaseUrl.replaceAll(RegExp(r'/+$'), '');
    final wsBase = apiBase.startsWith('https://')
        ? apiBase.replaceFirst('https://', 'wss://')
        : apiBase.replaceFirst('http://', 'ws://');
    final url = edge?.websocket.toString() ?? '$wsBase/ws/telephony/softphone';
    try {
      final socket = await WebSocket.connect(url);
      if (generation != _generation) {
        await socket.close();
        return;
      }
      _socket = socket;
      socket.add(jsonEncode({
        'type': 'auth',
        'api_key': apiKey,
        'business_id': businessId,
        'session_id': sessionId,
        'media_ticket': mediaTicket,
        if (backgroundObserver) 'session_owner': 'android_background',
      }));
      socket.listen((dynamic data) {
        if (generation != _generation || !identical(_socket, socket)) return;
        if (data is List<int>) {
          _handleBinary(Uint8List.fromList(data));
          return;
        }
        if (data is String) {
          try {
            final msg = jsonDecode(data) as Map<String, dynamic>;
            final type = '${msg['type'] ?? ''}';
            if (type == 'auth_ok') {
              if (edge != null && (msg['session_id'] != sessionId ||
                  (msg['session_owner'] ?? 'foreground') !=
                      (backgroundObserver ? 'android_background' : 'foreground'))) {
                disconnect();
                onError?.call(StateError('Unexpected edge session'));
                return;
              }
              _connected = true;
            }
            if ((edge == null || _connected) &&
                (!backgroundObserver || const ['auth_ok','pong'].contains(type))) _onJson?.call(msg);
          } catch (_) {}
        }
      }, onDone: () {
        if (generation != _generation) return;
        _connected = false;
        _socket = null;
        onDone?.call();
      }, onError: (Object e) {
        if (generation != _generation) return;
        _connected = false;
        onError?.call(e);
      });
    } catch (e) {
      if (generation != _generation) return;
      _connected = false;
      onError?.call(e);
    }
  }

  void _handleBinary(Uint8List blob) {
    if (backgroundObserver || blob.length < 44) return;
    if (blob[0] != 0x48 || blob[1] != 0x53 || blob[2] != 0x58 || blob[3] != 0x4D) return;
    final pcmLen = (blob[6] << 8) | blob[7];
    final sid = String.fromCharCodes(blob.sublist(8, 44)).trim();
    final end = 44 + pcmLen;
    if (blob.length < end) return;
    if (edgeRoute != null && (!_connected || sid != _sessionId ||
        blob[4] != 2 || blob[5] != 0 || end != blob.length || pcmLen == 0 ||
        pcmLen > 1920 || pcmLen.isOdd)) return;
    _onPcm?.call(blob.sublist(44, end), sid);
  }

  @override
  void sendJson(Map<String, dynamic> msg) {
    // Edge digits and call mutations use REST, not legacy JSON dispatch.
    if (backgroundObserver && msg['type'] != 'ping') return;
    if (edgeRoute != null && (!_connected || !const ['ping', 'mute'].contains(msg['type']))) return;
    try {
      _socket?.add(jsonEncode(msg));
    } catch (_) {}
  }

  @override
  void sendPcm(String sessionId, List<int> pcm) {
    if (backgroundObserver) return;
    if (edgeRoute != null && (!_connected || sessionId != _sessionId ||
        pcm.isEmpty || pcm.length > 1920 || pcm.length.isOdd)) return;
    final sid = utf8.encode(sessionId.padRight(36).substring(0, 36));
    final header = BytesBuilder();
    header.add([0x48, 0x53, 0x58, 0x4D, 1, 0]);
    header.add([(pcm.length >> 8) & 0xFF, pcm.length & 0xFF]);
    header.add(sid);
    header.add(pcm);
    try {
      _socket?.add(header.toBytes());
    } catch (_) {}
  }

  @override
  void disconnect() {
    ++_generation;
    _sessionId = null;
    _connected = false;
    try {
      _socket?.close();
    } catch (_) {}
    _socket = null;
  }
}

SoftphoneWsClient createSoftphoneWsClient({EdgeSoftphoneRoute? edgeRoute,
    bool backgroundObserver = false}) =>
    IoSoftphoneWsClient(edgeRoute: edgeRoute, backgroundObserver: backgroundObserver);
