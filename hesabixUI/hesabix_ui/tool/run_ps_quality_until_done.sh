#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
MAX_ROUNDS="${1:-30}"
LIMIT="${2:-400}"
for ((i=1; i<=MAX_ROUNDS; i++)); do
  echo "=== quality round $i ===" >&2
  json_line=$(python3 retranslate_still_en.py --limit "$LIMIT" | tee /dev/stderr | tail -n 1)
  echo "$json_line"
  improved=$(python3 -c "import json,sys; print(json.loads(sys.argv[1]).get('improved',0))" "$json_line" 2>/dev/null || echo 0)
  tried=$(python3 -c "import json,sys; print(json.loads(sys.argv[1]).get('tried',0))" "$json_line" 2>/dev/null || echo 0)
  if [[ "${tried:-0}" -eq 0 ]]; then
    echo "no remaining long still-english candidates"
    break
  fi
  if [[ "${improved:-0}" -eq 0 ]]; then
    echo "round improved 0; stopping to avoid spinning"
    break
  fi
done
python3 - <<'PY'
import json
from pathlib import Path
l10n=Path('../lib/l10n')
en=json.load(open(l10n/'app_en.arb'))
ps=json.load(open(l10n/'app_ps.arb'))
ADMIN=('aAdmin','docStudio','studioDesign','aEmailSettings','opEmail','systemAdmin','systemReport','aSupportBillingStatsAdmin','aDocumentMonetization','aBusinessesListPage')
ke=set(k for k in en if not k.startswith('@'))
kp=set(k for k in ps if not k.startswith('@'))
same_na=sum(1 for k in kp if k in en and ps[k]==en[k] and not any(k.startswith(p) for p in ADMIN) and isinstance(ps[k],str) and len(str(ps[k]).strip())>=18)
print('final still_en_long_non_admin', same_na, 'ps_keys', len(kp))
PY