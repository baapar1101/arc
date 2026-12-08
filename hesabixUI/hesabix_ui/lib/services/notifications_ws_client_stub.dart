abstract class NotificationsWsClient {
  void connect({required String apiKey, void Function(Map<String, dynamic>)? onMessage});
  void disconnect();
}

/// Exponential backoff for notification WebSocket reconnects.
/// Attempt 0 → ~2s, then 4s, 8s, 16s, 32s, capped at 60s.
Duration notificationWsReconnectDelay(int attempt, {int jitterMs = 0}) {
  final shift = attempt.clamp(0, 5);
  final baseMs = 2000 * (1 << shift);
  final bounded = baseMs > 60000 ? 60000 : baseMs;
  final jitter = jitterMs < 0 ? 0 : jitterMs;
  return Duration(milliseconds: bounded + jitter);
}

NotificationsWsClient createNotificationsWsClient() => _NoopWsClient();

class _NoopWsClient implements NotificationsWsClient {
  @override
  void connect({required String apiKey, void Function(Map<String, dynamic>)? onMessage}) {}
  @override
  void disconnect() {}
}


