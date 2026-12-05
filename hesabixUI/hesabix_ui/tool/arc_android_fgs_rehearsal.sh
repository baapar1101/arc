#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
adb logcat -c
# Device permission is granted by the test runner only after APK install.
# Use a host-side bounded driver; no real API endpoint or credentials.
(
  for ((i=0;i<900;i++)); do
    if adb logcat -d -s flutter:I | grep -F 'ARC_ANDROID_DEVICE_READY' >/dev/null; then
      adb shell input keyevent KEYCODE_HOME
      sleep 3
      adb shell am start -n ir.hsxn.hesabix_ui/.MainActivity
      exit 0
    fi
    sleep 1
  done
  echo "Device readiness marker not observed" >&2
  exit 1
) &
driver=$!
trap 'kill "$driver" 2>/dev/null || true' EXIT
flutter test integration_test/arc_android_fgs_test.dart -d emulator-5554
wait "$driver"
adb logcat -d -s flutter:I | grep -F 'ARC_ANDROID_DEVICE_PASS'
