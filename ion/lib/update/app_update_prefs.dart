import 'package:shared_preferences/shared_preferences.dart';

class AppUpdatePrefs {
  static const _skippedKey = 'ion_update_skipped';
  static const _autoCheckKey = 'ion_update_auto_check';

  static Future<bool> isAutoCheckEnabled() async {
    final preferences = await SharedPreferences.getInstance();
    return preferences.getBool(_autoCheckKey) ?? true;
  }

  static Future<void> setAutoCheckEnabled(bool enabled) async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.setBool(_autoCheckKey, enabled);
  }

  static Future<String?> getSkippedVersion() async {
    final preferences = await SharedPreferences.getInstance();
    return preferences.getString(_skippedKey);
  }

  static Future<void> setSkippedVersion(String tag) async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.setString(_skippedKey, tag);
  }

  static Future<void> clearSkippedVersion() async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.remove(_skippedKey);
  }
}
