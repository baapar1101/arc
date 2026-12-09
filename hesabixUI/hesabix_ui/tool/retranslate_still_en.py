#!/usr/bin/env python3
"""Re-translate app_ps.arb strings that are still identical to English."""
from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from gen_ps_pro_strings import apply_glossary, protect_placeholders, restore_placeholders

L10N = Path(__file__).resolve().parents[1] / "lib" / "l10n"
PH_RE = re.compile(r"\{[^}]+\}")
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


def fetch(text: str, pair: str) -> str:
    url = (
        "https://api.mymemory.translated.net/get?"
        + urllib.parse.urlencode({"q": text, "langpair": pair})
    )
    req = urllib.request.Request(url, headers={"User-Agent": "hesabix-ps-quality/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    return data.get("responseData", {}).get("translatedText", text) or text


def translate(en: str, fa: str | None) -> str:
    protected, tokens = protect_placeholders(en)
    raw = protected
    try:
        if fa and fa.strip() and fa != en:
            raw = fetch(protect_placeholders(fa)[0], "fa|ps")
        else:
            raw = fetch(protected, "en|ps")
    except Exception:
        try:
            raw = fetch(protected, "en|ps")
        except Exception:
            raw = protected
    raw = restore_placeholders(raw, tokens)
    out = apply_glossary(raw)
    if PH_RE.findall(en) != PH_RE.findall(out):
        return en
    return out


def candidates(en: dict, fa: dict, ps: dict, limit: int) -> list[str]:
    out = []
    for k, v in ps.items():
        if k.startswith("@") or k not in en:
            continue
        if is_admin(k):
            continue
        if not isinstance(v, str) or v != en[k] or not v.strip():
            continue
        if len(v) < 18:
            continue
        if ARABIC.search(v):
            continue
        out.append(k)
        if len(out) >= limit:
            break
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=400)
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    with open(L10N / "app_en.arb", encoding="utf-8") as f:
        en = json.load(f)
    with open(L10N / "app_fa.arb", encoding="utf-8") as f:
        fa = json.load(f)
    with open(L10N / "app_ps.arb", encoding="utf-8") as f:
        ps = json.load(f)

    keys = candidates(en, fa, ps, args.limit)
    print(f"candidates {len(keys)}", flush=True)
    results: dict[str, str] = {}

    def job(key: str) -> tuple[str, str]:
        return key, translate(en[key], fa.get(key) if isinstance(fa.get(key), str) else None)

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(job, k): k for k in keys}
        done = 0
        for fut in as_completed(futs):
            k, val = fut.result()
            results[k] = val
            done += 1
            if done % 50 == 0:
                print(f"{done}/{len(keys)}", flush=True)

    improved = 0
    for k, val in results.items():
        if val.strip() and val != en[k] and ARABIC.search(val):
            ps[k] = val
            improved += 1

    (L10N / "app_ps.arb").write_text(
        json.dumps(ps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"tried": len(keys), "improved": improved}))


if __name__ == "__main__":
    main()