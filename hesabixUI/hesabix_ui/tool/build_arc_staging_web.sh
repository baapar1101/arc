#!/usr/bin/env bash
# Build only. Never deploy or obtain Vercel credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ARC_STAGING_SOURCE_SHA:?reviewed full source SHA required}"
: "${ARC_STAGING_UI_ORIGIN:?approved staging UI origin required}"
: "${ARC_STAGING_API_ORIGIN:?approved staging API origin required}"
if [[ "$(git rev-parse HEAD)" != "$ARC_STAGING_SOURCE_SHA" ]]; then
  echo "ARC_STAGING_BUILD_SOURCE_MISMATCH" >&2
  exit 1
fi
dirty="$(git status --porcelain --untracked-files=no)"
if [[ -n "$dirty" ]]; then
  echo "ARC_STAGING_BUILD_TRACKED_CHECKOUT_DIRTY" >&2
  printf '%s\n' "$dirty" >&2
  exit 1
fi
# Validate the same origin/profile rules as the final artifact before Flutter.
python3 - <<'PY'
import re, os, sys
sys.path.insert(0, "tool")
from arc_staging_web_artifact import approved_origins, staging_profile
approved_origins()
if staging_profile() == "full":
    for key in ("BUSINESS", "PBX"):
        raw = os.environ.get("ARC_STAGING_" + key + "_ID", "")
        if not re.fullmatch(r"[1-9][0-9]{0,9}", raw) or int(raw) > 2147483647:
            raise SystemExit("Invalid staging scope")
PY
edge_defines=(--dart-define=ARC_SOFTPHONE_EDGE_ENABLED=false)
if [[ "${ARC_STAGING_PROFILE:-full}" == full ]]; then
  edge_defines=(--dart-define=ARC_SOFTPHONE_EDGE_ENABLED=true
    "--dart-define=ARC_SOFTPHONE_EDGE_ORIGIN=$ARC_STAGING_EDGE_ORIGIN"
    "--dart-define=ARC_SOFTPHONE_EDGE_BUSINESS_ID=$ARC_STAGING_BUSINESS_ID"
    "--dart-define=ARC_SOFTPHONE_EDGE_PBX_ID=$ARC_STAGING_PBX_ID")
fi
flutter pub get
flutter build web --release \
  --dart-define=ARC_STAGING_BUILD=true \
  --dart-define="ARC_STAGING_UI_ORIGIN=$ARC_STAGING_UI_ORIGIN" \
  --dart-define="APP_PUBLIC_URL=$ARC_STAGING_UI_ORIGIN" \
  --dart-define="API_BASE_URL=$ARC_STAGING_API_ORIGIN" \
  "${edge_defines[@]}"
python3 tool/arc_staging_web_artifact.py finalize build/web --sha "$ARC_STAGING_SOURCE_SHA"
echo "ARC_STAGING_WEB_BUILD_READY (local artifact only)"
