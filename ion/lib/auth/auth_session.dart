import 'dart:math';

import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

const String _apiKeyPreference = 'ion_api_key';
const String _userNamePreference = 'ion_user_name';
const String _deviceIdPreference = 'ion_device_id';

class AuthSession extends ChangeNotifier {
  String? _apiKey;
  String _displayName = '';
  String _deviceId = '';

  String? get apiKey => _apiKey;
  String get displayName => _displayName;
  String get deviceId => _deviceId;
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

  Future<void> signOut() async {
    final preferences = await SharedPreferences.getInstance();
    _apiKey = null;
    _displayName = '';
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
