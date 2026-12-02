#!/bin/bash
# Build-time only: package installation and module discovery.
set -euo pipefail
printf '#!/bin/sh\nexit 101\n' >/usr/sbin/policy-rc.d
chmod 755 /usr/sbin/policy-rc.d
apt-get update
apt-get install -y --no-install-recommends asterisk asterisk-modules python3 ca-certificates
dpkg-query -W asterisk asterisk-modules
# Use the package inventory rather than an assumed architecture-specific path.
mapfile -t candidates < <(dpkg-query -L asterisk-modules asterisk | awk '/\/app_audiosocket[.]so$/ { print }' | sort -u)
if [[ "${#candidates[@]}" != 1 ]]; then
  echo "Expected exactly one packaged app_audiosocket module" >&2
  dpkg-query -L asterisk-modules asterisk | grep -i audiosocket >&2 || true
  exit 1
fi
moddir="$(dirname "${candidates[0]}")"
for name in app_audiosocket res_audiosocket app_echo app_userevent pbx_config func_logic res_timing_timerfd codec_ulaw codec_alaw bridge_simple; do
  if [[ ! -f "$moddir/$name.so" ]]; then
    echo "Missing required installed Asterisk module: $name" >&2
    exit 1
  fi
done
printf '%s\n' "$moddir" >/arc-asterisk-module-dir
printf 'Verified module directory: %s\n' "$moddir"
# Asterisk's core XML is required during Stasis initialization; it is
# packaged under /usr/share on Ubuntu, not necessarily the upstream default.
mapfile -t docs < <(dpkg-query -L asterisk | awk '/\/documentation\/core-en_US[.]xml$/ { print }' | sort -u)
if [[ "${#docs[@]}" != 1 ]]; then
  echo "Expected exactly one packaged Asterisk core XML file" >&2
  exit 1
fi
datadir="$(dirname "$(dirname "${docs[0]}")")"
test -s "$datadir/documentation/core-en_US.xml"
printf '%s\n' "$datadir" >/arc-asterisk-data-dir
printf 'Verified core XML directory: %s/documentation\n' "$datadir"
rm -rf /var/lib/apt/lists/*
