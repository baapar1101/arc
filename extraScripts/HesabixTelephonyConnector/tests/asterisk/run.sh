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
mkdir -p "$work/etc" "$work/run" "$work/log" "$work/spool" "$work/db"
cat >"$work/asterisk.conf" <<EOF
[directories]
astetcdir => $work/etc
astmoddir => /usr/lib/asterisk/modules
astvarlibdir => /var/lib/asterisk
astdbdir => $work/db
astkeydir => /var/lib/asterisk
astdatadir => /var/lib/asterisk
astagidir => /usr/share/asterisk/agi-bin
astspooldir => $work/spool
astrundir => $work/run
astlogdir => $work/log
[options]
nocolor = yes
verbose = 0
EOF
cat >"$work/etc/modules.conf" <<'EOF'
[modules]
autoload=no
load=res_timing_timerfd.so
load=res_audiosocket.so
load=app_audiosocket.so
load=app_echo.so
load=app_userevent.so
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
console => warning,error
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
# The Python runner polls AMI and fails if required real modules aren't loaded.
if ! timeout 100s python3 /arc/rehearsal/test_real_asterisk.py; then
  tail -n 80 "$work/pbx.log" >&2
  exit 1
fi
