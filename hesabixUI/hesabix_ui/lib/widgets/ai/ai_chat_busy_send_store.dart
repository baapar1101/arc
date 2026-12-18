import 'package:shared_preferences/shared_preferences.dart';

/// رفتار ارسال پیام وقتی پاسخ قبلی هنوز تمام نشده است.
abstract final class AIChatBusySendStore {
  static const queue = 'queue';
  static const steer = 'steer';
  static const _key = 'ai_chat_busy_send_mode';

  static String normalize(String? value) => value == steer ? steer : queue;

  static Future<String> load() async {
    final prefs = await SharedPreferences.getInstance();
    return normalize(prefs.getString(_key));
  }

  static Future<void> save(String mode) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key, normalize(mode));
  }
}
