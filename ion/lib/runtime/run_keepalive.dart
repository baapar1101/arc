import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:permission_handler/permission_handler.dart';

/// Keeps the Android process alive while an Ion run is in progress.
class RunKeepAlive {
  const RunKeepAlive();

  Future<void> start({required String title, required String body}) async {}

  Future<void> stop() async {}
}

class DeviceRunKeepAlive extends RunKeepAlive {
  DeviceRunKeepAlive({MethodChannel? channel})
    : _channel = channel ?? const MethodChannel('ir.hesabix.ion/run_keepalive');

  final MethodChannel _channel;
  static bool _askedBattery = false;
  bool _running = false;

  static bool get _android =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  @override
  Future<void> start({required String title, required String body}) async {
    if (!_android) return;
    _running = true;
    try {
      await Permission.notification.request();
    } catch (_) {}
    try {
      await _channel.invokeMethod<void>('start', {
        'title': title,
        'body': body,
      });
    } catch (_) {}
    if (_askedBattery) return;
    _askedBattery = true;
    try {
      final ignoring =
          await _channel.invokeMethod<bool>('isIgnoringBatteryOptimizations') ??
          true;
      if (!ignoring) {
        await Permission.ignoreBatteryOptimizations.request();
      }
    } catch (_) {}
  }

  @override
  Future<void> stop() async {
    if (!_android || !_running) return;
    _running = false;
    try {
      await _channel.invokeMethod<void>('stop');
    } catch (_) {}
  }
}
