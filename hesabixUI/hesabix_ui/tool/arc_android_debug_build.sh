#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
log="${1:?absolute build log path required}"
[[ "$log" = /* ]]
mkdir -p "$(dirname "$log")"
if flutter build apk --debug --target integration_test/arc_android_fgs_test.dart --verbose > "$log" 2>&1; then
    test -s build/app/outputs/flutter-apk/app-debug.apk
    echo "ARC_ANDROID_DEBUG_BUILD_READY"
else
    rc=$?
    python3 tool/arc_gradle_diagnostics.py "$log" || tail -n 80 "$log"
    exit "$rc"
fi
