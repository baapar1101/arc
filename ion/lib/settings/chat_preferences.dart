import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

const String _enterToSendKey = 'chat_enter_to_send';

class ChatPreferences extends ChangeNotifier {
  bool _enterToSend = true;

  bool get enterToSend => _enterToSend;

  Future<void> load() async {
    final preferences = await SharedPreferences.getInstance();
    _enterToSend = preferences.getBool(_enterToSendKey) ?? true;
    notifyListeners();
  }

  Future<void> setEnterToSend(bool value) async {
    if (_enterToSend == value) return;
    _enterToSend = value;
    notifyListeners();
    final preferences = await SharedPreferences.getInstance();
    await preferences.setBool(_enterToSendKey, value);
  }
}
