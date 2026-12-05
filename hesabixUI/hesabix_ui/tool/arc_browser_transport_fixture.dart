// CI-only entrypoint. No CRM login, real endpoint or microphone.
import 'package:dio/dio.dart';
import 'package:web/web.dart' as web;

import '../lib/services/telephony/edge_browser_http_adapter_web.dart';
import '../lib/services/telephony/edge_softphone_route.dart';
import '../lib/services/telephony/edge_softphone_transport.dart';

void check(bool value) {
  if (!value) throw StateError('fixture assertion failed');
}

Future<void> main() async {
  final body=web.document.body!;
  void phase(String value) => body.setAttribute('data-arc-fixture-phase',value);
  try {
    final edge=Uri.base.queryParameters['edge']!;
    final uri=Uri.parse(edge);
    check(uri.scheme=='https' && uri.host=='localhost' && uri.hasPort);
    final route=EdgeSoftphoneRoute(edge,businessId:201,pbxId:101);
    final transport=EdgeSoftphoneTransport(route:route,apiKey:'fixture',sameContext:()=>true);
    try {
      phase('create');
      final created=await transport.createSession(clientInfo:{'engine':'dart-fixture'});
      final sid=(created['session'] as Map)['session_id'];
      check(sid=='22222222-2222-4222-8222-222222222222');
      phase('heartbeat');
      check((await transport.heartbeat())['session_id']==sid);
      phase('end');
      check((await transport.endSession())['state']=='ended');
    } finally {
      transport.close();
    }
    // Bypass Nginx for a same-origin synthetic redirect: prove the client
    // itself rejects it, even if a proxy fails to intercept a redirect.
    final dio=Dio(BaseOptions(followRedirects:false));
    dio.httpClientAdapter=EdgeBrowserHttpAdapter();
    try {
      phase('omit-cookie');
      final data=await dio.getUri<Map<String,dynamic>>(Uri.base.resolve('/fixture-cookie'));
      check(data.data?['cookie']==false);
      phase('redirect');
      bool denied=false;
      try {
        await dio.postUri(Uri.base.resolve('/redirect'),data:{'fixture':true},
          options:Options(headers:{'Authorization':'ApiKey fixture',
            'Content-Type':'application/json','Accept':'application/json'}));
      } catch (_) {
        denied=true;
      }
      check(denied);
    } finally {
      dio.close(force:true);
    }
    phase('complete');
    body.setAttribute('data-arc-dart-fixture','pass');
  } catch (_) {
    body.setAttribute('data-arc-dart-fixture','fail');
  }
}
