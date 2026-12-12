#!/usr/bin/env python3
"""Copy existing Pashto translations onto still-English keys with the same EN/FA text."""
from __future__ import annotations

import json
import re
from pathlib import Path

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"
ARABIC = re.compile(r"[\u0600-\u06FF]")
ADMIN = (
    "aAdmin",
    "docStudio",
    "studioDesign",
    "aEmailSettings",
    "opEmail",
    "systemAdmin",
    "systemReport",
    "aSupportBillingStatsAdmin",
    "aDocumentMonetization",
    "aBusinessesListPage",
)


def is_admin(key: str) -> bool:
    return any(key.startswith(p) for p in ADMIN)


def main() -> None:
    with open(L10N / "app_en.arb", encoding="utf-8") as f:
        en = json.load(f)
    with open(L10N / "app_fa.arb", encoding="utf-8") as f:
        fa = json.load(f)
    with open(L10N / "app_ps.arb", encoding="utf-8") as f:
        ps = json.load(f)

    en_map: dict[str, str] = {}
    fa_map: dict[str, str] = {}
    for k, v in ps.items():
        if k.startswith("@") or k not in en or not isinstance(v, str):
            continue
        if not ARABIC.search(v):
            continue
        src = en[k]
        if isinstance(src, str) and src.strip() and src != v:
            en_map.setdefault(src, v)
        if k in fa and isinstance(fa[k], str) and fa[k].strip() and fa[k] != v:
            fa_map.setdefault(fa[k], v)

    filled = 0
    for k, v in list(ps.items()):
        if k.startswith("@") or k not in en or is_admin(k):
            continue
        if not isinstance(v, str) or v != en[k] or not v.strip():
            continue
        hit = en_map.get(en[k])
        if not hit and k in fa and isinstance(fa[k], str):
            hit = fa_map.get(fa[k])
        if hit and hit != v:
            ps[k] = hit
            filled += 1

    (L10N / "app_ps.arb").write_text(
        json.dumps(ps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"filled_from_duplicates": filled, "en_map": len(en_map), "fa_map": len(fa_map)}))


if __name__ == "__main__":
    main()