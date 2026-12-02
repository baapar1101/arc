#!/bin/bash
set -euo pipefail
# No production configuration: a new, private config dir and loopback only.
work="$(mktemp -d)"
pid=""
cleanup() {
  if [[ -n "$pid" ]]; then
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  fi
  rm -rf "$work"
}
trap cleanup EXIT
mkdir -p "$work/etc" "$work/run" "$work/log" "$work/spool" "$work/db" "$work/cache" "$work/keys" "$work/varlib"
moddir="$(cat /arc-asterisk-module-dir)"
datadir="$(cat /arc-asterisk-data-dir)"
test -d "$moddir"
# Check readability under the actual unprivileged runtime UID.
test -r "$datadir/documentation/core-en_US.xml"
test -s "$datadir/documentation/core-en_US.xml"
printf 'Asterisk data directory: %s\n' "$datadir"
printf 'Asterisk module directory: %s\n' "$moddir"
for module in res_timing_timerfd res_audiosocket app_audiosocket app_echo app_userevent pbx_config codec_ulaw codec_alaw bridge_simple func_logic; do
  test -f "$moddir/$module.so" || { echo "Missing required module: $module" >&2; exit 1; }
done
cat >"$work/asterisk.conf" <<EOF
[directories]
astetcdir => $work/etc
astmoddir => $moddir
astvarlibdir => $work/varlib
astcachedir => $work/cache
astdbdir => $work/db
astkeydir => $work/keys
astdatadir => $datadir
astagidir => /usr/share/asterisk/agi-bin
astspooldir => $work/spool
astrundir => $work/run
astlogdir => $work/log
[options]
nocolor = yes
verbose = 0
; Locally administered EID for this network-none test instance only.
entityid = 02:00:00:00:00:01
EOF
cat >"$work/etc/stasis.conf" <<'EOF'
[threadpool]
initial_size=5
max_size=20
idle_timeout_sec=20
[declined_message_types]
EOF
cat >"$work/etc/modules.conf" <<'EOF'
[modules]
autoload=no
load=res_timing_timerfd.so
load=res_audiosocket.so
load=app_audiosocket.so
load=app_echo.so
load=app_userevent.so
load=func_logic.so
load=pbx_config.so
load=codec_ulaw.so
load=codec_alaw.so
load=bridge_simple.so
EOF
cat >"$work/etc/manager.conf" <<'EOF'
[general]
enabled=yes
webenabled=no
bindaddr=127.0.0.1
port=5038
[arc-ci]
secret=arc-loopback-disposable
deny=0.0.0.0/0.0.0.0
permit=127.0.0.1/255.255.255.255
read=system,call,reporting,user,originate,command
write=system,call,originate,command
EOF
cat >"$work/etc/logger.conf" <<'EOF'
[logfiles]
console => notice,warning,error
EOF
# Use the repository's actual relay context unchanged, including UserEvent.
cp /arc/relay.conf "$work/etc/extensions.conf"
cat >>"$work/etc/extensions.conf" <<'EOF'

[arc-ci-echo]
exten => 100,1,Answer()
 same => n,Echo()
 same => n,Hangup()

[arc-ci-inbound]
exten => 500,1,Answer()
 same => n,UserEvent(HesabixInboundSoftphone,Extension: 500)
 same => n,Wait(45)
 same => n,Hangup()
EOF
asterisk -V
asterisk -f -C "$work/asterisk.conf" >"$work/pbx.log" 2>&1 &
pid=$!
# Require actual CLI readiness and the loaded applications, not just file
# presence. Fail early with PBX logs if the restricted module set cannot boot.
ready=0
for attempt in $(seq 1 50); do
  if ! kill -0 "$pid" 2>/dev/null; then break; fi
  if asterisk -C "$work/asterisk.conf" -rx 'core show application AudioSocket' >"$work/ready.log" 2>&1 &&
     grep -Eq 'AudioSocket|audiosocket' "$work/ready.log" &&
     ! grep -Ei 'not registered|not found|unable|no such' "$work/ready.log" >/dev/null &&
     asterisk -C "$work/asterisk.conf" -rx 'dialplan show s@hesabix-softphone-relay' | grep -q 'AudioSocket'; then
    ready=1
    break
  fi
  sleep .2
done
if [[ "$ready" != 1 ]]; then
  cat "$work/ready.log" 2>/dev/null || true
  tail -n 80 "$work/pbx.log" >&2
  exit 1
fi
asterisk -C "$work/asterisk.conf" -rx 'module show like audiosocket'
case "${1:-component}" in
  component) cmd=(python3 /arc/rehearsal/test_real_asterisk.py) ;;
  e2e) cmd=(/arc/venv/bin/python /arc/rehearsal/test_real_asterisk_e2e.py) ;;
  *) echo "Unknown isolated test mode" >&2; exit 2 ;;
esac
if ! timeout 100s "${cmd[@]}"; then
  tail -n 80 "$work/pbx.log" >&2
  exit 1
fi
