#!/usr/bin/env python3
"""Export missing en/fa entries from app_ps.arb for a key predicate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"

PRESETS = {
    "person": lambda k: (
        k.startswith("person") or (k.startswith("per") and not k.startswith("profile"))
    ),
    "warehouse": lambda k: k.startswith("wh") or k.startswith("warehouse"),
    "workflow": lambda k: k.startswith("workflow") or k.startswith("wor"),
    "receipt_payment": lambda k: (
        k.startswith("receipt")
        or k.startswith("payment")
        or (k.startswith("pay") and not k.startswith("payroll"))
    ),
    "quickSales": lambda k: k.startswith("quickSales"),
    "documents": lambda k: k.startswith("doc") and not k.startswith("docStudio"),
    "distribution": lambda k: k.startswith("distribution"),
    "telephony": lambda k: k.startswith("tel"),
    "tax": lambda k: k.startswith("tax"),
    "report": lambda k: k.startswith("report"),
    "fiscal": lambda k: k.startswith("fiscal"),
    "repairShop": lambda k: k.startswith("repairShop"),
    "accounting": lambda k: (
        k.startswith("accounting")
        or k.startswith("ledger")
        or k.startswith("gl")
        or k.startswith("fiscal")
    ),
    "expense_income": lambda k: k.startswith("expense") or k.startswith("income") or k.startswith("expInc"),
    "cash_check": lambda k: k.startswith("cash") or k.startswith("check") or k.startswith("chk"),
    "plugin_market": lambda k: k.startswith("plugin") or k.startswith("marketplace"),
    "support_ticket": lambda k: (
        k.startswith("support") or k.startswith("ticket") or k.startswith("opTkt")
    ),
    "integrations": lambda k: (
        k.startswith("woo")
        or k.startswith("basalam")
        or k.startswith("zohal")
        or k.startswith("procurement")
        or k.startswith("bom")
    ),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("preset", choices=PRESETS)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    pred = PRESETS[args.preset]

    with open(L10N / "app_en.arb", encoding="utf-8") as f:
        en = json.load(f)
    with open(L10N / "app_fa.arb", encoding="utf-8") as f:
        fa = json.load(f)
    with open(L10N / "app_ps.arb", encoding="utf-8") as f:
        ps = json.load(f)

    ps_set = {k for k in ps if not k.startswith("@")}
    out = {}
    for k in en:
        if k.startswith("@") or k in ps_set:
            continue
        if pred(k):
            out[k] = {"en": en[k], "fa": fa.get(k, en[k])}

    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(len(out))


if __name__ == "__main__":
    main()