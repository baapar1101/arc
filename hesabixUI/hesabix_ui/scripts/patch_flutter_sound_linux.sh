#!/usr/bin/env bash
# flutter_sound 9.30 Linux only ships a taudio stub. Replace it with the
# Hesabix PulseAudio backend so player/recorder method channels work.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
patch="$root/third_party/flutter_sound_linux_patch/linux"

pkg=""
if [[ -f "$root/.dart_tool/package_config.json" ]]; then
  pkg="$(python3 - <<'PY' "$root/.dart_tool/package_config.json"
import json, sys, urllib.parse, pathlib
cfg = json.load(open(sys.argv[1]))
for p in cfg["packages"]:
    if p["name"] == "flutter_sound":
        uri = p["rootUri"]
        if uri.startswith("file:"):
            print(urllib.parse.unquote(urllib.parse.urlparse(uri).path))
        else:
            print(pathlib.Path(sys.argv[1]).parent.joinpath(uri).resolve())
        break
PY
)"
fi

if [[ -z "$pkg" || ! -d "$pkg/linux" ]]; then
  echo "[warn] flutter_sound linux plugin not found; skip patch" >&2
  exit 0
fi

lock="$root/pubspec.lock"
if [[ -f "$lock" ]]; then
  ver="$(python3 - <<'PY' "$lock"
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"flutter_sound:\n(?:.*\n){0,8}?\s+version:\s+\"([^\"]+)\"", text)
print(m.group(1) if m else "")
PY
)"
  if [[ -n "$ver" ]]; then
    python3 - "$ver" <<'PY'
import sys
ver = sys.argv[1]
parts = [int(x) for x in ver.split(".")[:3]]
while len(parts) < 3:
    parts.append(0)
num = tuple(parts)
if num < (9, 29, 0):
    raise SystemExit(0)
if num >= (10, 0, 0):
    raise SystemExit("flutter_sound %s is outside the verified Linux patch range" % ver)
PY
  fi
fi

apply() {
  local dest="$1"
  mkdir -p "$dest/include/flutter_sound"
  cp "$patch/CMakeLists.txt" "$dest/CMakeLists.txt"
  cp "$patch/flutter_sound_plugin.cc" "$dest/flutter_sound_plugin.cc"
  cp "$patch/include/flutter_sound/flutter_sound_plugin.h" \
    "$dest/include/flutter_sound/flutter_sound_plugin.h"
}

apply "$pkg/linux"
symlink="$root/linux/flutter/ephemeral/.plugin_symlinks/flutter_sound/linux"
if [[ -d "$symlink" ]]; then
  apply "$symlink"
fi
echo "[step] Applied flutter_sound Linux PulseAudio backend"
