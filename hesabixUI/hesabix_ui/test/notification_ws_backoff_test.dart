import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/services/notifications_ws_client_stub.dart';

void main() {
  test('websocket reconnect delay grows then caps at 60s', () {
    expect(notificationWsReconnectDelay(0).inMilliseconds, 2000);
    expect(notificationWsReconnectDelay(1).inMilliseconds, 4000);
    expect(notificationWsReconnectDelay(2).inMilliseconds, 8000);
    expect(notificationWsReconnectDelay(5).inMilliseconds, 60000);
    expect(notificationWsReconnectDelay(9).inMilliseconds, 60000);
    expect(notificationWsReconnectDelay(1, jitterMs: 50).inMilliseconds, 4050);
  });
}
