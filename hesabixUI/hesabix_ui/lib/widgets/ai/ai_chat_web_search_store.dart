import 'package:shared_preferences/shared_preferences.dart';

/// ذخیرهٔ محلی اجازهٔ جستجوی وب برای گفتگوی AI. پیش‌فرض روشن است.
abstract final class AIChatWebSearchStore {
  static const _key = 'ai_chat_web_search_enabled';

  static Future<bool> load() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getBool(_key) ?? true;
  }

  static Future<void> save(bool enabled) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_key, enabled);
  }
}
