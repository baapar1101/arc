#!/bin/bash
set -euo pipefail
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
umask 077
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=ARC Asterisk CI CA' -keyout "$work/ca.key" -out "$work/ca.crt" >/dev/null 2>&1
openssl req -newkey rsa:2048 -nodes -subj '/CN=127.0.0.1' -keyout "$work/server.key" -out "$work/server.csr" >/dev/null 2>&1
printf 'subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n' >"$work/ext"
openssl x509 -req -in "$work/server.csr" -CA "$work/ca.crt" -CAkey "$work/ca.key" -CAcreateserial -days 1 -extfile "$work/ext" -out "$work/server.crt" >/dev/null 2>&1
rm "$work/ca.key"
export ARC_REDIS_TLS_CI=1 ARC_REAL_ASTERISK_E2E=1
export ARC_REDIS_SSL_ROOT_CERT="$work/ca.crt" ARC_MEDIA_WSS_CERT="$work/server.crt" ARC_MEDIA_WSS_KEY="$work/server.key"
export ARC_CACHE_REDIS_URL='rediss://default:local-ci-only@127.0.0.1:16379/0'
export ARC_QUEUE_REDIS_URL='rediss://default:local-ci-only@127.0.0.1:16380/0'
export ARC_MEDIA_REDIS_URL='rediss://default:local-ci-only@127.0.0.1:16381/0'
export API_KEY_PEPPER='arc-disposable-ci-pepper-not-production'
# Only the dedicated media Redis is used by this test.
redis-server --bind 127.0.0.1 --port 0 --tls-port 16381 --tls-cert-file "$work/server.crt" --tls-key-file "$work/server.key" --tls-ca-cert-file "$work/ca.crt" --tls-auth-clients no --requirepass local-ci-only --maxmemory-policy noeviction --save '' --appendonly no --dir "$work" >"$work/redis.log" 2>&1 &
pid=$!
if ! /bin/bash /arc/rehearsal/run.sh e2e; then
  tail -n 50 "$work/redis.log" >&2
  exit 1
fi
