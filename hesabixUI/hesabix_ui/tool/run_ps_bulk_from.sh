#!/usr/bin/env bash
# Usage: run_ps_bulk_from.sh <start_offset> <end_offset> [step=500]
set -euo pipefail
cd "$(dirname "$0")"
START="${1:?start offset}"
END="${2:?end offset}"
STEP="${3:-500}"
for ((off=START; off<END; off+=STEP)); do
  idx=$((off / STEP))
  src="/tmp/ps_bulk_${idx}.json"
  out="ps_bulk_${idx}_strings.json"
  echo "=== offset=$off ===" >&2
  python3 export_ps_bulk.py --out "$src" --offset "$off" --limit "$STEP"
  n=$(python3 -c "import json; print(len(json.load(open('$src'))))")
  if [[ "$n" -eq 0 ]]; then
    echo "empty slice, stop" >&2
    break
  fi
  python3 translate_en_ps_batch.py --src "$src" --out "$out"
  python3 merge_ps_strings.py "$out"
done
python3 -c "
import json
pk=len([k for k in json.load(open('../lib/l10n/app_ps.arb')) if not k.startswith('@')])
print('arb keys', pk)
"