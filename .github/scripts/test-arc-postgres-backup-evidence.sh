#!/usr/bin/env bash
set -euo pipefail
guard="$(dirname "$0")/arc-postgres-backup-evidence.sh"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
digest="$(printf '%064d' 1)"
count=0
check() {
  local expected="$1" operation="$2" snapshot="$3" restore="$4" receipt="$5" actual
  if OPERATION="$operation" SNAPSHOT="$snapshot" RESTORE_BRANCH="$restore" RECEIPT_SHA="$receipt" GITHUB_STEP_SUMMARY="$tmp/summary" bash "$guard" > "$tmp/out" 2>&1; then
    actual=accept
  else
    actual=reject
  fi
  if [[ "$actual" != "$expected" ]]; then
    echo "Unexpected result in synthetic case $((count+1))" >&2
    exit 1
  fi
  count=$((count+1))
}
check accept bootstrap snap-fixture-000001 br-fixture-000001 "$digest"
check accept migrate snap-fixture-000002 br-fixture-000002 "$digest"
check reject migrate snap-quiet-hat-bc2d27m5 br-fixture-000002 "$digest"
check reject migrate snap-fixture-000002 br-late-surf-bc7fvhyx "$digest"
check reject bootstrap snap-fixture-000001 br-calm-hall-bc5gmmtt "$digest"
check reject migrate snap-fixture-000002 br-calm-hall-bc5gmmtt "$digest"
check reject bootstrap "" br-fixture-000001 "$digest"
check reject migrate snap-fixture-000002 "" "$digest"
check reject migrate snap-fixture-000002 br-fixture-000002 ""
check reject migrate snap-fixture-000002 br-fixture-000002 invalid
check reject bootstrap 'snap-;malformed' br-fixture-000001 "$digest"
check reject inspect snap-fixture-000001 br-fixture-000001 "$digest"
echo "ARC_POSTGRES_BACKUP_EVIDENCE_SYNTHETIC_TESTS=$count"
