#!/usr/bin/env python3
"""Export a slice of missing non-admin UI keys for batch translation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"

ADMIN_PREFIXES = (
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


def is_admin_ui(key: str) -> bool:
    return any(key.startswith(p) for p in ADMIN_PREFIXES)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--limit", type=int, default=500)
    args = ap.parse_args()

    with open(L10N / "app_en.arb", encoding="utf-8") as f:
        en = json.load(f)
    with open(L10N / "app_fa.arb", encoding="utf-8") as f:
        fa = json.load(f)
    with open(L10N / "app_ps.arb", encoding="utf-8") as f:
        ps = json.load(f)

    ps_set = {k for k in ps if not k.startswith("@")}
    missing = sorted(
        k
        for k in en
        if not k.startswith("@") and k not in ps_set and not is_admin_ui(k)
    )
    slice_keys = missing[args.offset : args.offset + args.limit]
    out = {k: {"en": en[k], "fa": fa.get(k, en[k])} for k in slice_keys}
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"total_missing={len(missing)} slice={len(out)} offset={args.offset}")


if __name__ == "__main__":
    main()