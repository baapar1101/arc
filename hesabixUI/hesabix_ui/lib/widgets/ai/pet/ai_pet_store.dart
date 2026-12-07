import 'package:shared_preferences/shared_preferences.dart';

class AiPetPrefs {
  final bool visible;
  final bool mini;
  final double size;
  final double dx;
  final double dy;
  final bool hasPosition;

  const AiPetPrefs({
    this.visible = true,
    this.mini = false,
    this.size = 128,
    this.dx = 0,
    this.dy = 0,
    this.hasPosition = false,
  });

  AiPetPrefs copyWith({
    bool? visible,
    bool? mini,
    double? size,
    double? dx,
    double? dy,
    bool? hasPosition,
  }) {
    return AiPetPrefs(
      visible: visible ?? this.visible,
      mini: mini ?? this.mini,
      size: size ?? this.size,
      dx: dx ?? this.dx,
      dy: dy ?? this.dy,
      hasPosition: hasPosition ?? this.hasPosition,
    );
  }
}

abstract final class AiPetStore {
  static const _systemEnabledKey = 'ai_pet_system_enabled';

  static String _k(int businessId, String name) => 'ai_pet_${businessId}_$name';

  static Future<bool> loadSystemEnabled() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getBool(_systemEnabledKey) ?? true;
  }

  static Future<void> saveSystemEnabled(bool value) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_systemEnabledKey, value);
  }

  static Future<AiPetPrefs> load(int businessId) async {
    final prefs = await SharedPreferences.getInstance();
    final dx = prefs.getDouble(_k(businessId, 'dx'));
    final dy = prefs.getDouble(_k(businessId, 'dy'));
    return AiPetPrefs(
      visible: prefs.getBool(_k(businessId, 'visible')) ?? true,
      mini: prefs.getBool(_k(businessId, 'mini')) ?? false,
      size: (prefs.getDouble(_k(businessId, 'size')) ?? 128)
          .clamp(88, 196)
          .toDouble(),
      dx: dx ?? 0,
      dy: dy ?? 0,
      hasPosition: dx != null && dy != null,
    );
  }

  static Future<void> save(int businessId, AiPetPrefs value) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_k(businessId, 'visible'), value.visible);
    await prefs.setBool(_k(businessId, 'mini'), value.mini);
    await prefs.setDouble(_k(businessId, 'size'), value.size);
    if (value.hasPosition) {
      await prefs.setDouble(_k(businessId, 'dx'), value.dx);
      await prefs.setDouble(_k(businessId, 'dy'), value.dy);
    }
  }
}
