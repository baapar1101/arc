import 'dart:async';

import 'package:ion/auth/auth_session.dart';

Future<void> testExecutable(FutureOr<void> Function() testMain) async {
  AuthSession.debugAvatarLoader = (_) async => null;
  await testMain();
}
