#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
device=emulator-5554
adb -s "$device" get-state | grep -Fx device
adb -s "$device" logcat -c
# Wait for the actual FGS isolate to authenticate, send HOME, then require
# a fresh, successful heartbeat while the app remains in the background.
(
  for ((i=0;i<900;i++)); do
    if adb -s "$device" logcat -d -s flutter:I | grep -F 'ARC_ANDROID_DEVICE_READY' >/dev/null; then
      adb -s "$device" shell input keyevent KEYCODE_HOME
      # Take the baseline after HOME so pre-background heartbeats cannot pass.
      sleep 1
      baseline=$(adb -s "$device" logcat -d -s flutter:I | grep -cF 'ARC_ANDROID_FGS_HEARTBEAT' || true)
      for ((j=0;j<20;j++)); do
        sleep 1
        count=$(adb -s "$device" logcat -d -s flutter:I | grep -cF 'ARC_ANDROID_FGS_HEARTBEAT' || true)
        if ((count>baseline)); then
          echo 'ARC_ANDROID_BACKGROUND_HEARTBEAT_VERIFIED'
          adb -s "$device" shell am start -n ir.hsxn.hesabix_ui/.MainActivity
          exit 0
        fi
      done
      echo 'No fresh FGS heartbeat observed after HOME' >&2
      adb -s "$device" shell am start -n ir.hsxn.hesabix_ui/.MainActivity || true
      exit 1
    fi
    sleep 1
  done
  echo 'Device readiness marker not observed' >&2
  exit 1
) &
driver=$!
trap 'kill "$driver" 2>/dev/null || true' EXIT
flutter test integration_test/arc_android_fgs_test.dart -d "$device"
wait "$driver"
adb -s "$device" logcat -d -s flutter:I | grep -F 'ARC_ANDROID_DEVICE_PASS'
