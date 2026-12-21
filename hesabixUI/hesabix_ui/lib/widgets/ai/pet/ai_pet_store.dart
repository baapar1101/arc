import 'package:shared_preferences/shared_preferences.dart';

class AiPetPrefs {
  final bool visible;
  final bool mini;
  final double size;
  final double dx;
  final double dy;
  final bool hasPosition;
  final bool teaserDismissed;

  const AiPetPrefs({
    this.visible = false,
    this.mini = false,
    this.size = 96,
    this.dx = 0,
    this.dy = 0,
    this.hasPosition = false,
    this.teaserDismissed = false,
  });

  AiPetPrefs copyWith({
    bool? visible,
    bool? mini,
    double? size,
    double? dx,
    double? dy,
    bool? hasPosition,
    bool? teaserDismissed,
  }) {
    return AiPetPrefs(
      visible: visible ?? this.visible,
      mini: mini ?? this.mini,
      size: size ?? this.size,
      dx: dx ?? this.dx,
      dy: dy ?? this.dy,
      hasPosition: hasPosition ?? this.hasPosition,
      teaserDismissed: teaserDismissed ?? this.teaserDismissed,
    );
  }
}

abstract final class AiPetStore {
  static const _systemEnabledKey = 'ai_pet_system_enabled';
  static const minSize = 72.0;
  static const maxSize = 160.0;
  static const defaultSize = 96.0;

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
      visible: prefs.getBool(_k(businessId, 'opt_in')) ?? false,
      mini: prefs.getBool(_k(businessId, 'mini')) ?? false,
      size: (prefs.getDouble(_k(businessId, 'size')) ?? defaultSize)
          .clamp(minSize, maxSize)
          .toDouble(),
      dx: dx ?? 0,
      dy: dy ?? 0,
      hasPosition: dx != null && dy != null,
      teaserDismissed: prefs.getBool(_k(businessId, 'teaser_dismissed')) ?? false,
    );
  }

  static Future<void> save(int businessId, AiPetPrefs value) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_k(businessId, 'opt_in'), value.visible);
    await prefs.remove(_k(businessId, 'visible'));
    await prefs.setBool(_k(businessId, 'mini'), value.mini);
    await prefs.setDouble(_k(businessId, 'size'), value.size);
    await prefs.setBool(
      _k(businessId, 'teaser_dismissed'),
      value.teaserDismissed,
    );
    if (value.hasPosition) {
      await prefs.setDouble(_k(businessId, 'dx'), value.dx);
      await prefs.setDouble(_k(businessId, 'dy'), value.dy);
    } else {
      await prefs.remove(_k(businessId, 'dx'));
      await prefs.remove(_k(businessId, 'dy'));
    }
  }
}
