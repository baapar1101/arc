#!/bin/bash
set -euo pipefail
# No production configuration: a new, private config dir and loopback only.
work="$(mktemp -d)"
pid=""
peer_pid=""
cleanup() {
  if [[ -n "$peer_pid" ]]; then
    kill "$peer_pid" 2>/dev/null || true
    wait "$peer_pid" 2>/dev/null || true
  fi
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
# Two independent PBX processes, with a real loopback SIP/RTP hop.
for module in app_dial app_senddtmf res_sorcery_config res_sorcery_memory res_sorcery_astdb res_pjproject res_pjsip res_pjsip_session res_pjsip_pubsub res_pjsip_sdp_rtp res_pjsip_endpoint_identifier_user res_pjsip_caller_id res_rtp_asterisk chan_pjsip; do
  test -f "$moddir/$module.so" || { echo "Missing SIP module: $module" >&2; exit 1; }
  # A required module must actually load; file presence is insufficient.
  printf 'require=%s.so\n' "$module" >>"$work/etc/modules.conf"
done
sed -i 's/read=system,call,reporting,user,originate,command/read=system,call,reporting,user,originate,command,dtmf/' "$work/etc/manager.conf"
printf '[startup]\n' >"$work/etc/pjproject.conf"
cat >"$work/etc/pjsip.conf" <<'EOF'
[arc-transport]
type=transport
protocol=udp
bind=127.0.0.1:5060

[arc-peer]
type=endpoint
transport=arc-transport
context=arc-ci-inbound
disallow=all
allow=ulaw
aors=arc-peer
from_user=arc-edge
direct_media=no
dtmf_mode=rfc4733
timers=no
allow_subscribe=no

[arc-peer]
type=aor
contact=sip:900@127.0.0.1:5062
EOF
cat >"$work/etc/rtp.conf" <<'EOF'
[general]
rtpstart=10000
rtpend=10099
strictrtp=no
EOF
cat >>"$work/etc/extensions.conf" <<'EOF'

[arc-ci-direct]
exten => 900,1,UserEvent(HesabixOutboundDialReady,AudioUUID: ${HSX_UUID})
 same => n,Dial(PJSIP/arc-peer,20)
 same => n,Hangup()
EOF
peer="$work/peer"
mkdir -p "$peer"/{etc,run,log,spool,db,cache,keys,varlib}
sed "s|$work/|$peer/|g" "$work/asterisk.conf" >"$peer/asterisk.conf"
cp "$work/etc/"{modules,stasis,logger,pjproject}.conf "$peer/etc/"
sed -i 's/entityid = 02:00:00:00:00:01/entityid = 02:00:00:00:00:02/' "$peer/asterisk.conf"
sed 's/port=5038/port=5039/' "$work/etc/manager.conf" >"$peer/etc/manager.conf"
cat >"$peer/etc/pjsip.conf" <<'EOF'
[arc-transport]
type=transport
protocol=udp
bind=127.0.0.1:5062

[arc-edge]
type=endpoint
transport=arc-transport
context=arc-ci-peer
disallow=all
allow=ulaw
aors=arc-edge
from_user=arc-peer
direct_media=no
dtmf_mode=rfc4733
timers=no
allow_subscribe=no

[arc-edge]
type=aor
contact=sip:500@127.0.0.1:5060
EOF
cat >"$peer/etc/rtp.conf" <<'EOF'
[general]
rtpstart=11000
rtpend=11099
strictrtp=no
EOF
cat >"$peer/etc/extensions.conf" <<'EOF'
[arc-ci-peer]
exten => 900,1,Answer()
 same => n,Wait(45)
 same => n,Hangup()
EOF
asterisk -f -C "$peer/asterisk.conf" >"$peer/pbx.log" 2>&1 &
peer_pid=$!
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
  tail -n 100 "$work/pbx.log" "$peer/pbx.log" >&2
  exit 1
fi
asterisk -C "$work/asterisk.conf" -rx 'module show like audiosocket'
for attempt in $(seq 1 50); do
  if ! kill -0 "$pid" 2>/dev/null || ! kill -0 "$peer_pid" 2>/dev/null; then break; fi
  if asterisk -C "$work/asterisk.conf" -rx 'module show like chan_pjsip.so' | grep -Eq '^chan_pjsip\.so.*Running' &&
     asterisk -C "$peer/asterisk.conf" -rx 'module show like chan_pjsip.so' | grep -Eq '^chan_pjsip\.so.*Running' &&
     asterisk -C "$work/asterisk.conf" -rx 'module show like res_rtp_asterisk.so' | grep -Eq '^res_rtp_asterisk\.so.*Running' &&
     asterisk -C "$peer/asterisk.conf" -rx 'module show like res_rtp_asterisk.so' | grep -Eq '^res_rtp_asterisk\.so.*Running' &&
     asterisk -C "$work/asterisk.conf" -rx 'pjsip show endpoint arc-peer' | grep -q 'Endpoint:.*arc-peer' &&
     asterisk -C "$peer/asterisk.conf" -rx 'pjsip show endpoint arc-edge' | grep -q 'Endpoint:.*arc-edge'; then
    sip_ready=1
    break
  fi
  sleep .2
done
if [[ "${sip_ready:-0}" != 1 ]]; then
  tail -n 100 "$work/pbx.log" "$peer/pbx.log" >&2
  exit 1
fi
# PlayDTMF is registered by app_senddtmf, not by AMI core.
if ! asterisk -C "$work/asterisk.conf" -rx 'manager show command PlayDTMF' | grep -qi '^[[:space:]]*Action: PlayDTMF'; then
  tail -n 100 "$work/pbx.log" >&2
  exit 1
fi
if ! timeout 100s python3 /arc/rehearsal/test_real_asterisk_dtmf.py; then
  tail -n 100 "$work/pbx.log" "$peer/pbx.log" >&2
  exit 1
fi
