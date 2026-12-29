import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
    FlutterSecureStorage.setMockInitialValues({});
  });

  test('saved API key survives a new AuthStore load', () async {
    final first = AuthStore();
    await first.saveApiKey('session-fixture-key');
    await first.saveAppPermissions(
      {'dashboard': true},
      false,
      userId: 7,
      userName: 'session-user',
    );

    final restored = AuthStore();
    await restored.load();

    expect(restored.apiKey, 'session-fixture-key');
    expect(restored.currentUserId, 7);
    expect(restored.currentUserName, 'session-user');
    expect(restored.appPermissions, {'dashboard': true});
  });

  test('clearing the API key removes the persisted session', () async {
    final store = AuthStore();
    await store.saveApiKey('session-fixture-key');
    await store.saveAppPermissions({'dashboard': true}, false, userId: 7);
    await store.saveApiKey(null);

    final restored = AuthStore();
    await restored.load();

    expect(restored.apiKey, isNull);
    expect(restored.appPermissions, isNull);
  });
}
