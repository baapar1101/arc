import 'dart:async';
import 'dart:js_interop';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:web/web.dart' as web;

HttpClientAdapter? createEdgeBrowserHttpAdapter() => EdgeBrowserHttpAdapter();

/// Dedicated browser Fetch adapter. Never forwards credentials, cookies or
/// request bodies through a redirect. Do not reuse it for the CRM API.
class EdgeBrowserHttpAdapter implements HttpClientAdapter {
  final Set<web.AbortController> _active = {};
  bool _closed = false;

  @override
  Future<ResponseBody> fetch(RequestOptions options,
      Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    final uri = options.uri;
    if (_closed || uri.scheme != 'https' || uri.host.isEmpty ||
        uri.userInfo.isNotEmpty || uri.hasFragment || options.followRedirects ||
        !const ['GET','POST','DELETE'].contains(options.method)) {
      throw StateError('Invalid edge fetch request');
    }
    final controller = web.AbortController();
    _active.add(controller);
    final deadline = Timer(const Duration(seconds:5), () => controller.abort());
    if (cancelFuture != null) {
      unawaited(cancelFuture.then<void>((_) => controller.abort()));
    }
    try {
      final headers=web.Headers();
      for (final entry in options.headers.entries) {
        final name=entry.key.toLowerCase();
        // Dio may compute content-length; the browser owns that header.
        if (name=='content-length') continue;
        if (!const ['authorization','content-type','accept'].contains(name) ||
            entry.value is! String) {
          throw StateError('Unexpected edge request header');
        }
        headers.set(name,entry.value as String);
      }
      final builder=BytesBuilder(copy:false);
      if (requestStream != null) {
        await for (final bytes in requestStream) {
          if (builder.length+bytes.length>4096) throw StateError('Edge request too large');
          builder.add(bytes);
        }
      }
      final body=builder.takeBytes();
      if (_closed || controller.signal.aborted ||
          (options.method!='POST' && body.isNotEmpty)) {
        throw StateError('Edge request cancelled or invalid');
      }
      final init=web.RequestInit(method:options.method,headers:headers,
        mode:'cors',credentials:'omit',redirect:'error',cache:'no-store',
        referrerPolicy:'no-referrer',signal:controller.signal,
        body:body.isEmpty ? null : body.toJS);
      final response=await web.window.fetch(uri.toString().toJS,init).toDart;
      if (_closed || controller.signal.aborted || response.redirected ||
          response.url!=uri.toString()) {
        throw StateError('Unconfirmed edge fetch response');
      }
      final bytes=(await response.arrayBuffer().toDart).toDart.asUint8List();
      if (_closed || controller.signal.aborted || bytes.length>65536) {
        throw StateError('Unconfirmed edge response body');
      }
      return ResponseBody.fromBytes(bytes,response.status,headers:{
        'content-type':[response.headers.get('content-type') ?? 'application/octet-stream'],
      });
    } catch (_) {
      // No raw JS error or secret-bearing RequestOptions in UI logs.
      throw StateError('Edge browser request unconfirmed');
    } finally {
      deadline.cancel();
      _active.remove(controller);
    }
  }

  @override
  void close({bool force=false}) {
    _closed=true;
    for (final controller in _active.toList()) {
      controller.abort();
    }
    _active.clear();
  }
}
