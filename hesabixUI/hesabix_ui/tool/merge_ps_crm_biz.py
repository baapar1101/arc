"""Merge ps_crm_strings.json and ps_biz_strings.json into app_ps.arb."""
from __future__ import annotations

import json
import re
from pathlib import Path

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"
TOOL = Path(__file__).resolve().parent


def merge() -> None:
    ps_path = L10N / "app_ps.arb"
    en_path = L10N / "app_en.arb"
    with open(en_path, encoding="utf-8") as f:
        en = json.load(f)
    with open(ps_path, encoding="utf-8") as f:
        ps = json.load(f)
    with open(TOOL / "ps_crm_strings.json", encoding="utf-8") as f:
        crm = json.load(f)
    with open(TOOL / "ps_biz_strings.json", encoding="utf-8") as f:
        biz = json.load(f)

    added = 0
    for mapping in (crm, biz):
        for k, v in mapping.items():
            if k.startswith("@"):
                continue
            ps[k] = v
            added += 1
            meta = f"@{k}"
            if meta in en:
                ps[meta] = en[meta]

    locale = ps.get("@@locale", "ps")
    text = ps_path.read_text(encoding="utf-8")
    key_order = re.findall(r'^  "([^@][^"]*)":', text, re.M)
    ordered: dict[str, object] = {"@@locale": locale}
    seen: set[str] = set()
    for k in key_order:
        if k in ps and k not in seen:
            ordered[k] = ps[k]
            seen.add(k)
            ak = f"@{k}"
            if ak in ps and ak not in seen:
                ordered[ak] = ps[ak]
                seen.add(ak)
    for k, v in ps.items():
        if k not in seen:
            ordered[k] = v

    ps_path.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Merged {added} strings; arb keys ~{len([k for k in ordered if not k.startswith('@')])}")


if __name__ == "__main__":
    merge()