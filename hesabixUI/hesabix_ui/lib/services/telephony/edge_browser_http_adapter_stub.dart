import 'package:dio/dio.dart';

// Native Dio honors followRedirects=false. Leave its adapter unchanged.
HttpClientAdapter? createEdgeBrowserHttpAdapter() => null;
