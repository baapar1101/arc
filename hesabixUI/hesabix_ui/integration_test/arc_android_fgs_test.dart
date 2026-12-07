// On-device synthetic FGS lifecycle rehearsal. No customer credentials,
// external network, microphone, notification API or production PBX.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_foreground_task/flutter_foreground_task.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:path_provider/path_provider.dart';
import 'package:hesabix_ui/services/telephony/edge_softphone_route.dart';
import 'package:hesabix_ui/services/telephony/edge_softphone_transport.dart';
import 'package:hesabix_ui/services/telephony/edge_owner_handoff.dart';
import 'package:hesabix_ui/services/telephony/softphone_ws_client.dart';
import 'package:hesabix_ui/services/android_notification_keepalive/edge_background_observer.dart';

const oldSid='11111111-1111-4111-8111-111111111111';
const newSid='22222222-2222-4222-8222-222222222222';
const lease='33333333-3333-4333-8333-333333333333';
const _business=201;
const _pbx=101;

// Debug-only fixture markers in the app's private files directory. The host
// reads them via adb run-as, independently of the test framework's print zone.
void _mark(Directory dir,String name,[String value='1']) {
  File('${dir.path}/$name').writeAsStringSync(value,flush:true);
}

class _FixtureAdapter implements HttpClientAdapter {
  bool created=false;
  bool ended=false;
  int heartbeats=0;
  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? stream,
      Future<void>? cancel) async {
    final path=options.uri.path;
    Map<String,dynamic> data;
    if(options.uri.origin!='https://edge-fixture.invalid') throw StateError('unexpected origin');
    if(options.method=='GET' && path.endsWith('/edge-status')) {
      data={'protocol':'arc-edge-control-v1','business_id':_business,'pbx_id':_pbx,
        'node_id':'fixture-node','runtime_ready':true,'connector_authenticated':true,
        'mutating_control_enabled':true,'session_id':options.uri.queryParameters['session_id'],
        'ws_client_connected':created && !ended,'idle_session_recovery_available':true,
        'android_background_owner_contract':true,'android_background_call_control':false};
    } else if(options.method=='POST' && path.endsWith('/sessions') && !created &&
        options.data['recover_from']==oldSid && options.data['session_owner']=='android_background') {
      created=true;
      data={'session':{'session_id':newSid,'business_id':_business,'pbx_id':_pbx,
        'mode':'relay','state':'creating','media_edge_node':'fixture-node',
        'client_info':{'edge_recovered_from':oldSid,'edge_session_owner':'android_background'}},
        'media_ticket':'fixture-ticket','ws_path':'/ws/telephony/softphone','media_profile':'pcm_ws_v1'};
    } else if(options.method=='POST' && path.endsWith('/$newSid/heartbeat') && created && !ended) {
      heartbeats++;
      data={'session_id':newSid,'business_id':_business,'pbx_id':_pbx,
        'media_edge_node':'fixture-node','state':'registered',
        'client_info':{'edge_session_owner':'android_background'}};
    } else if(options.method=='DELETE' && path.endsWith('/$newSid') && created && !ended) {
      ended=true;
      data={'session_id':newSid,'state':'ended'};
    } else {
      throw StateError('unexpected fixture request');
    }
    return ResponseBody.fromString(jsonEncode({'success':true,'data':data}),200,
      headers:{Headers.contentTypeHeader:[Headers.jsonContentType]});
  }
  @override
  void close({bool force=false}) {}
}

class _FixtureSocket implements SoftphoneWsClient {
  bool connected=false;
  @override
  bool get isConnected=>connected;
  @override
  void connect({required String apiKey,required int businessId,required String sessionId,
    required String mediaTicket,void Function(Map<String,dynamic>)? onJson,
    void Function(List<int>,String)? onPcm,void Function(Object)? onError,void Function()? onDone}) {
    if(sessionId!=newSid || mediaTicket!='fixture-ticket') throw StateError('unexpected socket identity');
    connected=true;
    scheduleMicrotask(() {
      if(connected) onJson?.call({'type':'auth_ok','session_id':newSid,
        'session_owner':'android_background','tunnel_online':true});
    });
  }
  @override
  void disconnect(){connected=false;}
  @override
  void sendJson(Map<String,dynamic> msg)=>throw StateError('unexpected signaling');
  @override
  void sendPcm(String sessionId,List<int> pcm)=>throw StateError('unexpected media');
}

@pragma('vm:entry-point')
void fixtureTaskCallback(){
  FlutterForegroundTask.setTaskHandler(_FixtureHandler());
}
class _FixtureHandler extends TaskHandler {
  EdgeBackgroundObserver? observer;
  _FixtureAdapter? adapter;
  int _lastReportedHeartbeat=0;
  Directory? _markers;
  @override
  Future<void> onStart(DateTime timestamp,TaskStarter starter) async {
    FlutterForegroundTask.sendDataToMain({'fixture':'ready'});
  }
  @override
  void onRepeatEvent(DateTime timestamp){
    unawaited(_repeat());
  }
  Future<void> _repeat() async {
    final current=observer;
    if(current==null) return;
    await current.heartbeat();
    final count=adapter?.heartbeats ?? 0;
    if(current.online && count>_lastReportedHeartbeat) {
      _lastReportedHeartbeat=count;
      final markers=_markers;
      if(markers!=null) _mark(markers,'heartbeat','$count');
      debugPrint('ARC_ANDROID_FGS_HEARTBEAT $count');
    }
  }
  @override
  void onReceiveData(Object data){
    if(data is! Map) return;
    if(data['fixture']=='start' && observer==null) {
      final path=data['markers'];
      if(path is! String || !path.endsWith('/arc_fgs_fixture')) return;
      _markers=Directory(path);
      final route=EdgeSoftphoneRoute('https://edge-fixture.invalid',businessId:_business,pbxId:_pbx);
      final fixture=adapter=_FixtureAdapter();
      observer=EdgeBackgroundObserver(transport:EdgeSoftphoneTransport(route:route,
        apiKey:'fixture-only',sameContext:()=>true,backgroundObserver:true,adapter:fixture),
        socket:_FixtureSocket(),lease:lease,previousSession:oldSid,apiKey:'fixture-only',
        sameContext:()=>true,onState:FlutterForegroundTask.sendDataToMain);
      unawaited(observer!.start());
    } else if(data['fixture']=='release') {
      unawaited(observer?.release() ?? Future<void>.value());
    } else if(data['fixture']=='probe') {
      FlutterForegroundTask.sendDataToMain({'fixture':'probe','online':observer?.online==true,'heartbeats':_lastReportedHeartbeat});
    }
  }
  @override
  Future<void> onDestroy(DateTime timestamp,bool isTimeout) async {
    observer?.dispose();
  }
}

class _Lifecycle with WidgetsBindingObserver {
  _Lifecycle(this.markers);
  final Directory markers;
  bool background=false;
  bool resumed=false;
  bool armed=false;
  @override
  void didChangeAppLifecycleState(AppLifecycleState state){
    if(!armed) return;
    if(state==AppLifecycleState.paused) {
      background=true;
      _mark(markers,'paused');
    }
    if(background && state==AppLifecycleState.resumed) {
      resumed=true;
      _mark(markers,'resumed');
    }
  }
}

Future<void> _until(WidgetTester tester,bool Function() condition,{int seconds=30}) async {
  final deadline=DateTime.now().add(Duration(seconds:seconds));
  while(!condition() && DateTime.now().isBefore(deadline)) {
    await tester.pump(const Duration(milliseconds:100));
    await Future<void>.delayed(const Duration(milliseconds:100));
  }
  expect(condition(),isTrue,reason:'device milestone not reached');
}

void main(){
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets('Android FGS isolate handoff survives Home and resume', (tester) async {
    await tester.pumpWidget(const MaterialApp(home:Scaffold(body:Text('ARC FGS fixture'))));
    final support=await getApplicationSupportDirectory();
    final markers=Directory('${support.path}/arc_fgs_fixture');
    if(markers.existsSync()) markers.deleteSync(recursive:true);
    markers.createSync();
    final lifecycle=_Lifecycle(markers);
    WidgetsBinding.instance.addObserver(lifecycle);
    final handoff=EdgeOwnerHandoff(lease:lease,previousSession:oldSid,businessId:_business,pbxId:_pbx);
    final events=<Map<String,dynamic>>[];
    void receive(Object data) {
      if(data is Map) {
        final event=Map<String,dynamic>.from(data);
        events.add(event);
        handoff.accept(event);
      }
    }
    FlutterForegroundTask.initCommunicationPort();
    FlutterForegroundTask.addTaskDataCallback(receive);
    FlutterForegroundTask.init(androidNotificationOptions:AndroidNotificationOptions(
      channelId:'arc_fixture',channelName:'ARC test',channelImportance:NotificationChannelImportance.LOW),
      iosNotificationOptions:const IOSNotificationOptions(showNotification:false,playSound:false),
      foregroundTaskOptions:ForegroundTaskOptions(eventAction:ForegroundTaskEventAction.repeat(1000),
        autoRunOnBoot:false,autoRunOnMyPackageReplaced:false));
    try {
      await FlutterForegroundTask.startService(serviceTypes:const [ForegroundServiceTypes.dataSync],
        notificationTitle:'ARC fixture',notificationText:'Synthetic ownership test',callback:fixtureTaskCallback);
      await _until(tester,()=>events.any((e)=>e['fixture']=='ready'));
      expect(handoff.beginObserver(),true);
      FlutterForegroundTask.sendDataToTask({'fixture':'start','markers':markers.path});
      await _until(tester,()=>handoff.state=='online');
      // The host CI driver sees this marker then sends HOME and starts the
      // same Activity. The test asserts real lifecycle transitions.
      lifecycle.armed=true;
      _mark(markers,'ready');
      debugPrint('ARC_ANDROID_DEVICE_READY');
      await _until(tester,()=>lifecycle.background && lifecycle.resumed,seconds:60);
      FlutterForegroundTask.sendDataToTask({'fixture':'probe'});
      await _until(tester,()=>events.any((e)=>e['fixture']=='probe' && e['online']==true && (e['heartbeats'] as int)>0));
      handoff.requestReturn();
      expect(handoff.beginRelease(),true);
      FlutterForegroundTask.sendDataToTask({'fixture':'release'});
      await _until(tester,()=>handoff.state=='released');
      expect(handoff.consume(),newSid);
      expect(handoff.consume(),isNull);
      await FlutterForegroundTask.stopService();
      expect(await FlutterForegroundTask.isRunningService,false);
      _mark(markers,'pass');
      // Keep the fixture installed until the host has verified every marker.
      // Flutter test may uninstall it immediately after this test returns.
      await _until(tester,(){
        final ack=File('${markers.path}/host_ack');
        return ack.existsSync() && ack.readAsStringSync()=='1';
      },seconds:30);
      debugPrint('ARC_ANDROID_DEVICE_PASS');
    } finally {
      WidgetsBinding.instance.removeObserver(lifecycle);
      FlutterForegroundTask.removeTaskDataCallback(receive);
      if(await FlutterForegroundTask.isRunningService) await FlutterForegroundTask.stopService();
    }
  });
}
