import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:ion/auth/arc_auth_api.dart';
import 'package:shared_preferences/shared_preferences.dart';

const String _apiKeyPreference = 'ion_api_key';
const String _userNamePreference = 'ion_user_name';
const String _deviceIdPreference = 'ion_device_id';

class AuthSession extends ChangeNotifier {
  String? _apiKey;
  String _displayName = '';
  String _deviceId = '';
  Uint8List? _avatarBytes;

  /// در تست ویجت، واکشی شبکه را قطع می‌کند تا منو روی حرف اول بماند.
  @visibleForTesting
  static Future<Uint8List?> Function(String apiKey)? debugAvatarLoader;

  String? get apiKey => _apiKey;
  String get displayName => _displayName;
  String get deviceId => _deviceId;
  Uint8List? get avatarBytes => _avatarBytes;
  bool get isSignedIn => _apiKey != null && _apiKey!.isNotEmpty;

  Future<void> load() async {
    final preferences = await SharedPreferences.getInstance();
    _apiKey = preferences.getString(_apiKeyPreference);
    _displayName = preferences.getString(_userNamePreference) ?? '';
    _deviceId = preferences.getString(_deviceIdPreference) ?? '';
    if (_deviceId.isEmpty) {
      _deviceId = _newDeviceId();
      await preferences.setString(_deviceIdPreference, _deviceId);
    }
    notifyListeners();
  }

  Future<void> signIn({
    required String apiKey,
    required String displayName,
  }) async {
    final preferences = await SharedPreferences.getInstance();
    _apiKey = apiKey;
    _displayName = displayName;
    await preferences.setString(_apiKeyPreference, apiKey);
    await preferences.setString(_userNamePreference, displayName);
    notifyListeners();
  }

  Future<void> refreshAvatar({
    required String languageCode,
    ArcAuthApi? api,
  }) async {
    final key = _apiKey;
    if (key == null || key.isEmpty) {
      if (_avatarBytes != null) {
        _avatarBytes = null;
        notifyListeners();
      }
      return;
    }
    final loader = debugAvatarLoader;
    final bytes = loader != null
        ? await loader(key)
        : await (api ?? ArcAuthApi()).fetchAvatar(
            apiKey: key,
            languageCode: languageCode,
          );
    _avatarBytes = (bytes == null || bytes.isEmpty) ? null : bytes;
    notifyListeners();
  }

  Future<void> signOut() async {
    final preferences = await SharedPreferences.getInstance();
    _apiKey = null;
    _displayName = '';
    _avatarBytes = null;
    await preferences.remove(_apiKeyPreference);
    await preferences.remove(_userNamePreference);
    notifyListeners();
  }
}

String _newDeviceId() {
  final random = Random.secure();
  final stamp = DateTime.now().microsecondsSinceEpoch.toRadixString(16);
  final salt = random.nextInt(1 << 32).toRadixString(16);
  final id = 'ion-$stamp-$salt';
  return id.length <= 100 ? id : id.substring(0, 100);
}
