import 'package:hesabix_ui/core/api_client.dart';
import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:local_auth/local_auth.dart';
import 'package:local_auth_android/local_auth_android.dart';

import '../core/biometric_platform.dart';
export 'biometric_auth_service_stub.dart';
import 'biometric_auth_service_stub.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

BiometricAuthService createBiometricAuthService() => _BiometricAuthServiceIo();

class _BiometricAuthServiceIo implements BiometricAuthService {
  final LocalAuthentication _auth = LocalAuthentication();

  @override
  Future<bool> isAvailable() async {
    if (!supportsBiometricLock) return false;
    try {
      final isDeviceSupported = await _auth.isDeviceSupported();
      if (!isDeviceSupported) return false;

      // Device may support biometrics even when none are enrolled yet.
      final canCheck = await _auth.canCheckBiometrics;
      if (canCheck) {
        final types = await _auth.getAvailableBiometrics();
        if (types.isNotEmpty) return true;
      }

      // Fallback: some OEMs report empty types but still allow BiometricPrompt.
      return isDeviceSupported;
    } on PlatformException catch (e) {
      debugPrint('Biometric isAvailable PlatformException: ${e.code} ${e.message}');
      return false;
    } catch (e) {
      debugPrint('Biometric isAvailable error: $e');
      return false;
    }
  }

  @override
  Future<BiometricAuthResult> authenticate({required String reason}) async {
    if (!supportsBiometricLock) {
      return BiometricAuthResult.fail(
        errorCode: 'unsupported',
        errorMessage: 'Biometric lock is only supported on Android',
      );
    }
    try {
      final ok = await _auth.authenticate(
        localizedReason: reason,
        options: const AuthenticationOptions(
          stickyAuth: true,
          // Allow PIN/pattern as fallback when fingerprint UI is unavailable
          // (still primarily biometric on enrolled devices).
          biometricOnly: false,
          useErrorDialogs: true,
        ),
        authMessages: const <AuthMessages>[
          AndroidAuthMessages(
            signInTitle: _svcL10n().bioAuthBiometricAuthentication,
            cancelButton: _svcL10n().bioAuthCancel,
            biometricHint: _svcL10n().bioAuthPlaceYourFingerOnTheSensor,
            biometricNotRecognized: _svcL10n().bioAuthNotRecognizedTryAgain,
            biometricSuccess: _svcL10n().bioAuthSuccess,
            biometricRequiredTitle: _svcL10n().bioAuthFingerprint,
            deviceCredentialsRequiredTitle: _svcL10n().bioAuthDevicePin,
            deviceCredentialsSetupDescription: _svcL10n().bioAuthEnableTheDevicePinOrFingerprint,
            goToSettingsButton: _svcL10n().bioAuthSettings,
            goToSettingsDescription: _svcL10n().bioAuthBiometricAuthenticationIsNotEnabledIn,
          ),
        ],
      );
      if (ok) return BiometricAuthResult.ok();
      return BiometricAuthResult.fail(
        errorCode: 'failed',
        errorMessage: 'Authentication failed',
        canceled: true,
      );
    } on PlatformException catch (e) {
      debugPrint('Biometric authenticate PlatformException: ${e.code} ${e.message}');
      final canceled = e.code == 'UserCanceled' ||
          e.code == 'Canceled' ||
          e.code == 'userCanceled';
      return BiometricAuthResult.fail(
        errorCode: e.code,
        errorMessage: e.message,
        canceled: canceled,
      );
    } catch (e) {
      debugPrint('Biometric authenticate error: $e');
      return BiometricAuthResult.fail(
        errorCode: 'unknown',
        errorMessage: e.toString(),
      );
    }
  }

  @override
  Future<List<String>> getAvailableBiometricTypes() async {
    if (!supportsBiometricLock) return const [];
    try {
      final types = await _auth.getAvailableBiometrics();
      return types.map((t) => t.name).toList();
    } catch (_) {
      return const [];
    }
  }
}
