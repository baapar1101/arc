#!/usr/bin/env python3
"""Cheap glossary pass on app_ps.arb strings that are still identical to English."""
from __future__ import annotations

import json
from pathlib import Path

from gen_ps_pro_strings import apply_glossary

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"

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
    with open(L10N / "app_ps.arb", encoding="utf-8") as f:
        ps = json.load(f)

    changed = 0
    for k, v in list(ps.items()):
        if k.startswith("@") or k not in en:
            continue
        if is_admin(k):
            continue
        if not isinstance(v, str) or v != en[k]:
            continue
        if not v.strip():
            continue
        new = apply_glossary(v)
        if new != v:
            ps[k] = new
            changed += 1

    (L10N / "app_ps.arb").write_text(
        json.dumps(ps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"glossary-updated {changed} still-english strings")


if __name__ == "__main__":
    main()