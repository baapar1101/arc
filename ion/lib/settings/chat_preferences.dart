import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

const String _enterToSendKey = 'chat_enter_to_send';
const String _busySendModeKey = 'chat_busy_send_mode';

class ChatPreferences extends ChangeNotifier {
  bool _enterToSend = true;
  String _busySendMode = 'queue';

  bool get enterToSend => _enterToSend;
  String get busySendMode => _busySendMode;

  Future<void> load() async {
    final preferences = await SharedPreferences.getInstance();
    _enterToSend = preferences.getBool(_enterToSendKey) ?? true;
    final savedMode = preferences.getString(_busySendModeKey);
    _busySendMode = savedMode == 'steer' ? 'steer' : 'queue';
    notifyListeners();
  }

  Future<void> setBusySendMode(String value) async {
    final next = value == 'steer' ? 'steer' : 'queue';
    if (_busySendMode == next) return;
    _busySendMode = next;
    notifyListeners();
    final preferences = await SharedPreferences.getInstance();
    await preferences.setString(_busySendModeKey, next);
  }

  Future<void> setEnterToSend(bool value) async {
    if (_enterToSend == value) return;
    _enterToSend = value;
    notifyListeners();
    final preferences = await SharedPreferences.getInstance();
    await preferences.setBool(_enterToSendKey, value);
  }
}
