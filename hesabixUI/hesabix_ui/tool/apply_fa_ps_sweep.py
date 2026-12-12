#!/usr/bin/env python3
"""Re-apply FA→PS substitutions to non-admin strings still identical to FA."""
from __future__ import annotations

import json
import re
from pathlib import Path

from apply_fa_to_ps import FA_PS, is_admin, fa_to_ps

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"
PH = re.compile(r"\{[^}]+\}")


def main() -> None:
    with open(L10N / "app_en.arb", encoding="utf-8") as f:
        en = json.load(f)
    with open(L10N / "app_fa.arb", encoding="utf-8") as f:
        fa = json.load(f)
    with open(L10N / "app_ps.arb", encoding="utf-8") as f:
        ps = json.load(f)

    changed = 0
    for k, v in list(ps.items()):
        if k.startswith("@") or is_admin(k) or not isinstance(v, str):
            continue
        src = None
        if k in fa and isinstance(fa[k], str) and v == fa[k]:
            src = fa[k]
        if src is None:
            continue
        new = fa_to_ps(src)
        if k in en and isinstance(en[k], str):
            en_ph = PH.findall(en[k])
            if en_ph and PH.findall(new) != en_ph:
                continue
        if new != v:
            ps[k] = new
            changed += 1

    (L10N / "app_ps.arb").write_text(
        json.dumps(ps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"swept_from_fa_identical": changed}))


if __name__ == "__main__":
    main()