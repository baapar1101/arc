import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/services/telephony/edge_softphone_route.dart';
import 'package:hesabix_ui/services/telephony/edge_owner_handoff.dart';
import 'package:hesabix_ui/services/telephony/edge_softphone_transport.dart';
import 'package:hesabix_ui/services/telephony/softphone_ws_client.dart';
import 'package:hesabix_ui/services/android_notification_keepalive/edge_background_observer.dart';

const sid = '11111111-1111-4111-8111-111111111111';
const cid = '22222222-2222-4222-8222-222222222222';
const requestId = '33333333-3333-4333-8333-333333333333';

class SyntheticAdapter implements HttpClientAdapter {
  final requests = <RequestOptions>[];
  bool created = false;
  bool wrongScope = false;
  bool failDigit = false;
  bool wrongHeartbeat = false;
  bool terminalDigit = false;
  bool lostHangup = false;
  bool wrongHangupStatus = false;
  bool recordedHangup = false;
  bool recoveryAvailable = true;
  bool wrongRecovery = false;
  bool lostRecovery = false;
  bool backgroundContract = true;
  bool wrongOwner = false;
  bool background = false;
  Completer<void>? heartbeatGate;
  Completer<void>? creationGate;
  bool lostRelease = false;

  @override
  Future<ResponseBody> fetch(RequestOptions options,
      Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    requests.add(options);
    Map<String, dynamic> data;
    final path = options.uri.path;
    if (path.endsWith('/edge-status')) {
      data = {
        'protocol': 'arc-edge-control-v1',
        'business_id': 201, 'pbx_id': wrongScope ? 999 : 101,
        'node_id': 'ci-edge', 'runtime_ready': true,
        'connector_authenticated': true, 'mutating_control_enabled': true,
        'ws_client_connected': created,
        'idle_session_recovery_available': recoveryAvailable,
        'android_background_owner_contract': backgroundContract,
        'android_background_call_control': false,
        'session_id': options.uri.queryParameters['session_id'],
      };
    } else if (path.endsWith('/hangup')) {
      if (lostHangup) {
        throw DioException(requestOptions: options, type: DioExceptionType.receiveTimeout);
      }
      data = {'session_id':sid,'command_id':cid,'command_status':'pending',
        'call_id':301,'accepted':true,'call_end_confirmed':false};
    } else if (path.contains('/hangup-status/')) {
      data = {'protocol':'arc-edge-hangup-status-v1','business_id':201,
        'pbx_id':wrongHangupStatus ? 102 : 101,'session_id':sid,'call_id':301,
        'request_id':requestId,'command_id':cid,'dispatch_status':'acked',
        'ami_confirmed':true,'call_end_recorded':recordedHangup,
        'call_end_confirmed':false,'session_ended':recordedHangup};
    } else if (path.endsWith('/sessions')) {
      await creationGate?.future;
      created = true;
      final recovery = (options.data as Map)['recover_from'];
      background = (options.data as Map)['session_owner'] == 'android_background';
      if (recovery != null && lostRecovery) {
        throw DioException(requestOptions: options,type:DioExceptionType.receiveTimeout);
      }
      data = {'session': {'session_id': recovery != null && wrongRecovery ? recovery : sid,
        'client_info': {if (recovery != null) 'edge_recovered_from': recovery,
          'edge_session_owner': background && !wrongOwner ? 'android_background' : 'foreground'},
        'business_id': 201, 'pbx_id': 101,
        'mode': 'relay', 'state': 'creating', 'media_edge_node': 'ci-edge'},
        'media_ticket': 'synthetic-ticket', 'ws_path': '/ws/telephony/softphone',
        'media_profile': 'pcm_ws_v1'};
    } else if (path.endsWith('/heartbeat')) {
      await heartbeatGate?.future;
      data = {'session_id': sid, 'business_id': 201,
        'pbx_id': wrongHeartbeat ? 102 : 101,
        'media_edge_node': 'ci-edge', 'state': 'registered',
        'client_info': {'edge_session_owner': background ? 'android_background' : 'foreground'}};
    } else if (options.method == 'DELETE') {
      if (lostRelease) {
        throw DioException(requestOptions:options,type:DioExceptionType.receiveTimeout);
      }
      data = {'session_id': sid, 'state': 'ended'};
    } else {
      if (failDigit && path.endsWith('/dtmf')) {
        throw DioException(requestOptions: options, type: DioExceptionType.receiveTimeout);
      }
      data = {'session_id': sid, 'command_id': cid,
        'command_status': terminalDigit && path.endsWith('/dtmf') ? 'failed' : 'pending'};
    }
    return ResponseBody.fromString(jsonEncode({'success': true, 'data': data}),
        200, headers: {Headers.contentTypeHeader: [Headers.jsonContentType]});
  }

  @override
  void close({bool force = false}) {}
}

class ObserverSocket implements SoftphoneWsClient {
  bool connected = false;
  int connects = 0;
  void Function(Map<String,dynamic>)? json;
  void Function()? done;
  @override
  bool get isConnected => connected;
  @override
  void connect({required String apiKey,required int businessId,
      required String sessionId,required String mediaTicket,
      void Function(Map<String,dynamic>)? onJson,
      void Function(List<int>,String)? onPcm,void Function(Object)? onError,
      void Function()? onDone}) {
    connects++;
    json = onJson;
    done = onDone;
  }
  void authenticate() {
    connected=true;
    json?.call({'type':'auth_ok','session_id':sid,
      'session_owner':'android_background','tunnel_online':true});
  }
  @override
  void disconnect() { connected=false; }
  @override
  void sendJson(Map<String,dynamic> msg) => throw StateError('unexpected signaling');
  @override
  void sendPcm(String sessionId,List<int> pcm) => throw StateError('unexpected audio');
}

void main() {
  test('handoff binds release to the confirmed owner and consumes exactly once', () {
    final handoff=EdgeOwnerHandoff(lease:cid,previousSession:requestId,businessId:201,pbxId:101);
    Map<String,dynamic> event(String state,{String session=sid,String lease=cid,int pbx=101}) =>
        {'type':'softphone_edge_owner_state','lease':lease,'business_id':201,
          'pbx_id':pbx,'state':state,'session_id':session};
    expect(handoff.beginObserver(),true);
    handoff.requestReturn();
    expect(handoff.beginRelease(),false);
    expect(handoff.accept(event('released')),false);
    expect(handoff.accept(event('online',lease:requestId)),false);
    expect(handoff.accept(event('online',session:requestId)),false);
    expect(handoff.accept(event('online',pbx:102)),false);
    expect(handoff.accept(event('online')),true);
    expect(handoff.beginRelease(),true);
    expect(handoff.accept(event('released',session:cid)),false);
    expect(handoff.accept(event('released')),true);
    final wrongBusiness=EdgeSoftphoneRoute('https://edge.example.invalid',
        businessId:202,pbxId:101);
    final wrongPbx=EdgeSoftphoneRoute('https://edge.example.invalid',
        businessId:201,pbxId:102);
    final correct=EdgeSoftphoneRoute('https://edge.example.invalid',
        businessId:201,pbxId:101);
    expect(handoff.consumeForRegistration(wrongBusiness),isNull);
    expect(handoff.consumeForRegistration(wrongPbx),isNull);
    expect(handoff.state,'released');
    expect(handoff.consumeForRegistration(correct),sid);
    expect(handoff.consumeForRegistration(correct),isNull);
    expect(handoff.accept(event('online')),false);
  });

  test('unconfirmed ownership never resumes, even with a late release receipt', () {
    final handoff=EdgeOwnerHandoff(lease:cid,previousSession:requestId,businessId:201,pbxId:101);
    handoff.beginObserver();
    handoff.requestReturn();
    handoff.fail();
    expect(handoff.accept({'type':'softphone_edge_owner_state','lease':cid,'business_id':201,
      'pbx_id':101,'state':'released','session_id':sid}),false);
    expect(handoff.consume(),isNull);
  });

  test('build scope fails closed and does not enable native or other businesses', () {
    const config = EdgeSoftphoneConfig(enabled:true,origin:'https://edge.example.invalid',
        businessId:201,pbxId:101);
    expect(config.applies(201), isTrue);
    expect(config.applies(202), isFalse);
    expect(config.routeFor(201,isWeb:true).pbxId,101);
    expect(() => config.routeFor(201,isWeb:false), throwsStateError);
    expect(() => config.routeFor(202,isWeb:true), throwsStateError);
    const invalid = EdgeSoftphoneConfig(enabled:true,origin:'',businessId:0,pbxId:0);
    expect(invalid.applies(201), isTrue);
    expect(() => invalid.routeFor(201,isWeb:true), throwsStateError);
    const disabled = EdgeSoftphoneConfig(enabled:false,origin:'',businessId:0,pbxId:0);
    expect(disabled.applies(201), isFalse);
    expect(config.blocksLegacyFgs(201),isTrue);
    expect(config.blocksLegacyFgs(null),isTrue);
    expect(config.blocksLegacyFgs(202),isFalse);
    expect(disabled.blocksLegacyFgs(201),isFalse);
    expect(() => config.routeFor(201,isWeb:false,isAndroid:true),throwsStateError);
    const android = EdgeSoftphoneConfig(enabled:true,origin:'https://edge.example.invalid',
        businessId:201,pbxId:101,androidForegroundEnabled:true);
    expect(android.routeFor(201,isWeb:false,isAndroid:true).pbxId,101);
    expect(android.blocksLegacyFgs(201),isTrue);
    expect(() => android.routeFor(201,isWeb:false),throwsStateError);
  });

  EdgeSoftphoneRoute route() => EdgeSoftphoneRoute('https://edge.example.invalid:8443',
      businessId: 201, pbxId: 101);
  test('HTTPS and WSS pinned to the same explicit scope and origin', () {
    final r = route();
    expect(r.websocket.toString(), 'wss://edge.example.invalid:8443/ws/telephony/softphone');
    expect(r.dtmf(5).path, '/api/v1/telephony/business/201/softphone/calls/5/dtmf');
    for (final value in ['http://edge.example.invalid', 'https://user@edge.example.invalid',
      'https://edge.example.invalid/path', 'https://edge.example.invalid?x=1',
      'https://edge.example.invalid#fragment', '//edge.example.invalid', '']) {
      expect(() => EdgeSoftphoneRoute(value,businessId:201,pbxId:101), throwsArgumentError);
    }
    expect(() => r.session('../bad'), throwsArgumentError);
    expect(() => r.answer(0), throwsArgumentError);
  });

  test('scoped session, strict request body, no fallback or automatic retry', () async {
    final adapter = SyntheticAdapter();
    var current = true;
    final client = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
      sameContext:()=>current,adapter:adapter);
    await client.createSession();
    await client.dial('100',requestId:requestId);
    await client.answer(301,requestId:requestId);
    await client.dtmf(301,'5',requestId:requestId);
    final digit = adapter.requests.last;
    expect(digit.data, {'session_id':sid,'digit':'5','request_id':requestId});
    expect(digit.headers['Authorization'], 'ApiKey ci-key');
    expect(adapter.requests.every((r)=>r.uri.origin==route().origin.origin), isTrue);
    expect(adapter.requests.every((r)=>!r.followRedirects), isTrue);
    adapter.failDigit = true;
    final count = adapter.requests.length;
    await expectLater(client.dtmf(301,'6'), throwsStateError);
    expect(adapter.requests.length, count+2); // one status GET and one POST
    current = false;
    await expectLater(client.heartbeat(), throwsStateError);
    expect(adapter.requests.length, count+2);
    client.close();
  });

  test('heartbeat rejects a replaced scope and terminal command is not accepted', () async {
    final adapter = SyntheticAdapter();
    final client = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
      sameContext:()=>true,adapter:adapter);
    await client.createSession();
    expect((await client.heartbeat())['state'], 'registered');
    adapter.wrongHeartbeat = true;
    await expectLater(client.heartbeat(), throwsStateError);
    adapter.terminalDigit = true;
    final count = adapter.requests.length;
    await expectLater(client.dtmf(301,'5'), throwsStateError);
    expect(adapter.requests.length, count+2);
    final ended = await client.endSession();
    expect(ended['state'], 'ended');
    await expectLater(client.status(), throwsStateError);
  });

  test('lost hangup POST is observed only via GET using original UUID', () async {
    final adapter = SyntheticAdapter()..lostHangup = true;
    var current = true;
    final client = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
        sameContext:()=>current,adapter:adapter);
    await client.createSession();
    await expectLater(client.hangup(301,requestId:requestId),throwsStateError);
    final count = adapter.requests.length;
    await expectLater(client.hangup(301,requestId:requestId),throwsStateError);
    await expectLater(client.hangup(301,requestId:cid),throwsStateError);
    expect(adapter.requests.length,count);
    final status = await client.hangupStatus(301,requestId:requestId);
    expect(status['ami_confirmed'],true);
    expect(status['call_end_recorded'],false);
    expect(status['call_end_confirmed'],false);
    expect(adapter.requests.last.method,'GET');
    expect(adapter.requests.last.uri.queryParameters,{'session_id':sid});
    adapter.recordedHangup=true;
    expect((await client.hangupStatus(301,requestId:requestId))['call_end_recorded'],true);
    adapter.wrongHangupStatus=true;
    await expectLater(client.hangupStatus(301,requestId:requestId),throwsStateError);
    current=false;
    final last=adapter.requests.length;
    await expectLater(client.hangupStatus(301,requestId:requestId),throwsStateError);
    expect(adapter.requests.length,last);
    expect(adapter.requests.where((r)=>r.method=='POST' && r.uri.path.endsWith('/hangup')).length,1);
    client.close();
  });

  test('idle recovery requires capability and a new session identity, never retries POST', () async {
    final adapter = SyntheticAdapter();
    final client = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
      sameContext:()=>true,adapter:adapter);
    final created = await client.createSession(recoverFrom:requestId);
    expect(created['session']['session_id'],sid);
    expect(adapter.requests.last.data['recover_from'],requestId);
    client.close();
    for (final failing in [
      SyntheticAdapter()..recoveryAvailable=false,
      SyntheticAdapter()..wrongRecovery=true,
      SyntheticAdapter()..lostRecovery=true,
    ]) {
      final failed = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
        sameContext:()=>true,adapter:failing);
      await expectLater(failed.createSession(recoverFrom:requestId),throwsStateError);
      final count = failing.requests.length;
      await expectLater(failed.createSession(recoverFrom:requestId),throwsStateError);
      expect(failing.requests.length,count);
      expect(failing.requests.where((r)=>r.method=='POST').length,
        failing.recoveryAvailable ? 1 : 0);
      failed.close();
    }
  });

  test('background owner is presence only and never posts call commands', () async {
    final adapter = SyntheticAdapter();
    final client = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
      sameContext:()=>true,adapter:adapter,backgroundObserver:true);
    await expectLater(client.createSession(),throwsStateError);
    expect(adapter.requests,isEmpty);
    final data = await client.createSession(recoverFrom:requestId);
    expect(data['session']['client_info']['edge_session_owner'],'android_background');
    expect(adapter.requests.last.data['session_owner'],'android_background');
    expect((await client.heartbeat())['state'],'registered');
    final count = adapter.requests.length;
    await expectLater(client.dial('100'),throwsStateError);
    await expectLater(client.answer(301),throwsStateError);
    await expectLater(client.dtmf(301,'5'),throwsStateError);
    await expectLater(client.hangup(301,requestId:requestId),throwsStateError);
    expect(adapter.requests.length,count);
    await client.endSession();
    for (final bad in [SyntheticAdapter()..backgroundContract=false,
        SyntheticAdapter()..wrongOwner=true]) {
      final failed = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
        sameContext:()=>true,adapter:bad,backgroundObserver:true);
      await expectLater(failed.createSession(recoverFrom:requestId),throwsStateError);
      expect(bad.requests.where((r)=>r.method=='POST').length,bad.backgroundContract ? 1 : 0);
      failed.close();
    }
  });

  test('observer lifecycle is single-use and releases only after confirmed DELETE', () async {
    final adapter = SyntheticAdapter();
    final socket = ObserverSocket();
    final events = <Map<String,dynamic>>[];
    final client = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
        sameContext:()=>true,adapter:adapter,backgroundObserver:true);
    final observer = EdgeBackgroundObserver(transport:client,socket:socket,
        lease:cid,previousSession:requestId,apiKey:'ci-key',sameContext:()=>true,
        onState:events.add);
    await observer.start();
    expect(events.last['state'],'authenticating');
    expect(socket.connects,1);
    socket.authenticate();
    expect(observer.online,true);
    await observer.heartbeat();
    await observer.release();
    expect(events.last['state'],'released');
    expect(events.last['session_id'],sid);
    expect(adapter.requests.last.method,'DELETE');
    final count=adapter.requests.length;
    await observer.start();
    await observer.heartbeat();
    await observer.release();
    expect(adapter.requests.length,count);
    observer.dispose();
  });

  test('observer cancellation before authentication never claims release or reconnects', () async {
    final adapter = SyntheticAdapter();
    final socket = ObserverSocket();
    final events = <Map<String,dynamic>>[];
    final observer = EdgeBackgroundObserver(
        transport:EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
          sameContext:()=>true,adapter:adapter,backgroundObserver:true),
        socket:socket,lease:cid,previousSession:requestId,apiKey:'ci-key',
        sameContext:()=>true,onState:events.add);
    await observer.start();
    await observer.release();
    expect(events.last['state'],'unconfirmed');
    socket.authenticate(); // late callback cannot resurrect the owner
    expect(observer.online,false);
    await observer.start();
    expect(socket.connects,1);
    expect(adapter.requests.where((r)=>r.method=='DELETE'),isEmpty);
    expect(events.every((e)=>e['state']!='released'),true);
    observer.dispose();
  });

  test('release waits for a single in-flight heartbeat; duplicate release does not replay', () async {
    final adapter=SyntheticAdapter()..heartbeatGate=Completer<void>();
    final socket=ObserverSocket();
    final events=<Map<String,dynamic>>[];
    final observer=EdgeBackgroundObserver(transport:EdgeSoftphoneTransport(
        route:route(),apiKey:'ci-key',sameContext:()=>true,adapter:adapter,backgroundObserver:true),
        socket:socket,lease:cid,previousSession:requestId,apiKey:'ci-key',
        sameContext:()=>true,onState:events.add);
    await observer.start();
    socket.authenticate();
    final pending=observer.heartbeat();
    await Future<void>.delayed(Duration.zero);
    await observer.release();
    await observer.release();
    expect(adapter.requests.where((r)=>r.method=='DELETE'),isEmpty);
    adapter.heartbeatGate!.complete();
    await pending;
    for(var i=0;i<20 && events.last['state']!='released';i++) {
      await Future<void>.delayed(const Duration(milliseconds:5));
    }
    expect(events.last['state'],'released');
    expect(adapter.requests.where((r)=>r.method=='DELETE').length,1);
    observer.dispose();
  });

  test('lost release acknowledgement is terminal; no second DELETE', () async {
    final adapter=SyntheticAdapter()..lostRelease=true;
    final socket=ObserverSocket();
    final events=<Map<String,dynamic>>[];
    final observer=EdgeBackgroundObserver(transport:EdgeSoftphoneTransport(
        route:route(),apiKey:'ci-key',sameContext:()=>true,adapter:adapter,backgroundObserver:true),
        socket:socket,lease:cid,previousSession:requestId,apiKey:'ci-key',
        sameContext:()=>true,onState:events.add);
    await observer.start();
    socket.authenticate();
    await observer.release();
    expect(events.last['state'],'unconfirmed');
    await observer.release();
    expect(adapter.requests.where((r)=>r.method=='DELETE').length,1);
    expect(events.any((e)=>e['state']=='released'),false);
    observer.dispose();
  });

  test('isolate disposal during creation cannot authenticate a late ticket', () async {
    final adapter=SyntheticAdapter()..creationGate=Completer<void>();
    final socket=ObserverSocket();
    final events=<Map<String,dynamic>>[];
    final observer=EdgeBackgroundObserver(transport:EdgeSoftphoneTransport(
        route:route(),apiKey:'ci-key',sameContext:()=>true,adapter:adapter,backgroundObserver:true),
        socket:socket,lease:cid,previousSession:requestId,apiKey:'ci-key',
        sameContext:()=>true,onState:events.add);
    final starting=observer.start();
    for(var i=0;i<20 && !adapter.requests.any((r)=>r.method=='POST');i++) {
      await Future<void>.delayed(const Duration(milliseconds:5));
    }
    expect(adapter.requests.where((r)=>r.method=='POST').length,1);
    observer.dispose();
    adapter.creationGate!.complete();
    await starting;
    expect(socket.connects,0);
    expect(events.last['state'],'unconfirmed');
  });

  test('wrong PBX status fails before any creation; no replacement', () async {
    final adapter = SyntheticAdapter()..wrongScope = true;
    final client = EdgeSoftphoneTransport(route:route(),apiKey:'ci-key',
      sameContext:()=>true,adapter:adapter);
    await expectLater(client.createSession(), throwsStateError);
    expect(adapter.requests.length, 1);
    expect(adapter.requests.single.method, 'GET');
    adapter.wrongScope=false;
    await expectLater(client.createSession(), throwsStateError);
    expect(adapter.requests.length, 1);
    client.close();
  });
}
