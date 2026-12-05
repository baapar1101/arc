#!/usr/bin/env bash
# Build only. Never deploy or obtain Vercel credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ARC_STAGING_SOURCE_SHA:?reviewed full source SHA required}"
: "${ARC_STAGING_UI_ORIGIN:?approved staging UI origin required}"
: "${ARC_STAGING_API_ORIGIN:?approved staging API origin required}"
: "${ARC_STAGING_EDGE_ORIGIN:?approved staging edge origin required}"
: "${ARC_STAGING_BUSINESS_ID:?approved synthetic business required}"
: "${ARC_STAGING_PBX_ID:?approved synthetic PBX required}"
test "$(git rev-parse HEAD)" = "$ARC_STAGING_SOURCE_SHA"
test -z "$(git status --porcelain --untracked-files=no)"
python3 - <<'PY'
import os,re
from urllib.parse import urlsplit
origins=[]
for key in ("UI","API","EDGE"):
    value=os.environ["ARC_STAGING_"+key+"_ORIGIN"]
    uri=urlsplit(value)
    if not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?",value):
        raise SystemExit("Invalid staging origin")
    if not uri.hostname or uri.netloc!=uri.hostname+(f":{uri.port}" if uri.port else ""):
        raise SystemExit("Noncanonical staging origin")
    if uri.port is not None and (not 1<=uri.port<=65535 or uri.port==443):
        raise SystemExit("Noncanonical staging port")
    if uri.hostname=="tamastore.ir" or uri.hostname.endswith(".tamastore.ir") or uri.hostname in {
        "arc-api-black.vercel.app","arc-api-baapar1101s-projects.vercel.app",
        "arc-crm-baapar1101s-projects.vercel.app"}:
        raise SystemExit("Known production/shared alias refused")
    origins.append(value)
if len(set(origins))!=3:
    raise SystemExit("Separate UI, API and edge origins required")
for key in ("BUSINESS","PBX"):
    raw=os.environ["ARC_STAGING_"+key+"_ID"]
    if not re.fullmatch(r"[1-9][0-9]{0,9}",raw) or int(raw)>2147483647:
        raise SystemExit("Invalid staging scope")
PY
flutter pub get
flutter build web --release \
  --dart-define=ARC_STAGING_BUILD=true \
  --dart-define="ARC_STAGING_UI_ORIGIN=$ARC_STAGING_UI_ORIGIN" \
  --dart-define="APP_PUBLIC_URL=$ARC_STAGING_UI_ORIGIN" \
  --dart-define="API_BASE_URL=$ARC_STAGING_API_ORIGIN" \
  --dart-define=ARC_SOFTPHONE_EDGE_ENABLED=true \
  --dart-define="ARC_SOFTPHONE_EDGE_ORIGIN=$ARC_STAGING_EDGE_ORIGIN" \
  --dart-define="ARC_SOFTPHONE_EDGE_BUSINESS_ID=$ARC_STAGING_BUSINESS_ID" \
  --dart-define="ARC_SOFTPHONE_EDGE_PBX_ID=$ARC_STAGING_PBX_ID"
python3 - <<'PY'
import json,os
from pathlib import Path
output=Path("build/web")
assert (output/"index.html").is_file() and (output/"main.dart.js").is_file()
manifest={"schema":"arc-staging-build-v1","source_sha":os.environ["ARC_STAGING_SOURCE_SHA"],
          "target":"staging-preview","production_ready":False}
(output/"arc-release.json").write_text(json.dumps(manifest,sort_keys=True)+"\n")
(output/"vercel.json").write_text(json.dumps({"git":{"deploymentEnabled":False}},indent=2)+"\n")
print("ARC_STAGING_WEB_BUILD_READY (local artifact only)")
PY
