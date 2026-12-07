#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
device=emulator-5554
package=ir.hsxn.hesabix_ui
activity="$package/.MainActivity"
adb -s "$device" get-state | grep -Fx device
# A fresh emulator is expected. Clear stale fixture markers if installed.
adb -s "$device" shell run-as "$package" rm -rf files/arc_fgs_fixture >/dev/null 2>&1 || true
read_marker() {
  adb -s "$device" shell run-as "$package" cat "files/arc_fgs_fixture/$1" 2>/dev/null | tr -d '\r\n'
}
wait_marker() {
  local marker="$1" seconds="$2" i
  for ((i=0;i<seconds;i++)); do
    if [[ "$(read_marker "$marker" || true)" == 1 ]]; then return 0; fi
    sleep 1
  done
  echo "Missing Android fixture milestone: $marker" >&2
  return 1
}
# File markers come from the real UI lifecycle callback and FGS isolate.
# Do not resume until a newer heartbeat is observed after actual pause.
(
  wait_marker ready 900
  echo 'ARC_ANDROID_HOST_READY'
  adb -s "$device" shell input keyevent KEYCODE_HOME
  if ! wait_marker paused 15; then
    adb -s "$device" shell am start -n "$activity" || true
    exit 1
  fi
  baseline=$(read_marker heartbeat || true)
  [[ "$baseline" =~ ^[0-9]+$ ]] || baseline=0
  for ((j=0;j<25;j++)); do
    sleep 1
    count=$(read_marker heartbeat || true)
    if [[ "$count" =~ ^[0-9]+$ ]] && ((count>baseline)); then
      echo 'ARC_ANDROID_BACKGROUND_HEARTBEAT_VERIFIED'
      adb -s "$device" shell am start -n "$activity"
      wait_marker resumed 15
      wait_marker pass 25
      # Capture the final proof before Flutter removes the debug APK.
      # No acknowledgment until the actual release assertions have passed.
      adb -s "$device" shell "run-as $package sh -c 'printf 1 > files/arc_fgs_fixture/host_ack'"
      echo 'ARC_ANDROID_HOST_FINAL_RECEIPT_VERIFIED'
      exit 0
    fi
  done
  echo 'No fresh FGS heartbeat observed after actual pause' >&2
  adb -s "$device" shell am start -n "$activity" || true
  exit 1
) &
driver=$!
cleanup() {
  kill "$driver" 2>/dev/null || true
  # Marker files can disappear after flutter test cleans up the APK.
  # On failure, print whatever is still available, not a second pass gate.
  if [[ "$1" != 0 ]]; then
    for marker in ready paused heartbeat resumed pass host_ack; do
      printf 'ARC_ANDROID_FIXTURE %s=%s\n' "$marker" "$(read_marker "$marker" || true)"
    done
  fi
}
trap 'cleanup "$?"' EXIT
flutter test integration_test/arc_android_fgs_test.dart -d "$device"
wait "$driver"
# Both the Flutter assertions and the independent host handshake must pass.
echo 'ARC_ANDROID_DEVICE_PASS'
