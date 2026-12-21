#!/usr/bin/env python3
"""Restore Flutter placeholder names in app_ps.arb from app_en.arb."""
from __future__ import annotations

import json
import re
from pathlib import Path

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"
PH = re.compile(r"\{[^}]+\}")


def main() -> None:
    en_path = L10N / "app_en.arb"
    ps_path = L10N / "app_ps.arb"
    with open(en_path, encoding="utf-8") as f:
        en = json.load(f)
    with open(ps_path, encoding="utf-8") as f:
        ps = json.load(f)

    fixed = 0
    for k, v in list(ps.items()):
        if k.startswith("@") or k not in en:
            continue
        if not isinstance(v, str) or not isinstance(en[k], str):
            continue
        en_ph = PH.findall(en[k])
        ps_ph = PH.findall(v)
        if en_ph == ps_ph:
            continue
        # Replace placeholders in order of appearance.
        parts = PH.split(v)
        rebuilt = parts[0]
        for i, ph in enumerate(en_ph):
            rebuilt += ph
            if i + 1 < len(parts):
                rebuilt += parts[i + 1]
        # If EN has more placeholders than PS fragments, append remaining.
        if len(en_ph) > max(len(parts) - 1, 0):
            for ph in en_ph[max(len(parts) - 1, 0) :]:
                rebuilt += ph
        ps[k] = rebuilt
        fixed += 1

    ps_path.write_text(json.dumps(ps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"fixed {fixed} placeholder strings")


if __name__ == "__main__":
    main()