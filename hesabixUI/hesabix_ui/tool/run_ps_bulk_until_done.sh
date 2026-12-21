#!/usr/bin/env bash
# Repeatedly translate the next 500 missing non-admin keys (offset 0 in sorted missing list).
set -euo pipefail
cd "$(dirname "$0")"
STEP=500
i=0
while true; do
  src="/tmp/ps_next_${i}.json"
  out="ps_next_${i}_strings.json"
  python3 export_ps_bulk.py --out "$src" --offset 0 --limit "$STEP"
  n=$(python3 -c "import json; print(len(json.load(open('$src'))))")
  if [[ "$n" -eq 0 ]]; then
    echo "done: no missing keys" >&2
    break
  fi
  echo "=== batch $i count=$n ===" >&2
  python3 translate_en_ps_batch.py --src "$src" --out "$out"
  python3 merge_ps_strings.py "$out"
  i=$((i + 1))
done
python3 -c "
import json
pk=len([k for k in json.load(open('../lib/l10n/app_ps.arb')) if not k.startswith('@')])
print('final arb keys', pk)
"