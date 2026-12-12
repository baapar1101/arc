#!/usr/bin/env python3
"""Parallel en→ps translation with placeholder protection and Hesabix glossary."""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from gen_ps_pro_strings import apply_glossary, protect_placeholders, restore_placeholders

SRC = Path("/tmp/pro_missing.json")
OUT = Path(__file__).resolve().parent / "ps_pro_strings.json"
PH_RE = re.compile(r"\{[^}]+\}")


def fetch_ps(text: str) -> str:
    url = (
        "https://api.mymemory.translated.net/get?"
        + urllib.parse.urlencode({"q": text, "langpair": "en|ps"})
    )
    req = urllib.request.Request(url, headers={"User-Agent": "hesabix-ps-l10n/2.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    return data.get("responseData", {}).get("translatedText", text)


def translate_one(en: str) -> str:
    protected, tokens = protect_placeholders(en)
    try:
        raw = fetch_ps(protected)
    except Exception:
        raw = protected
    raw = restore_placeholders(raw, tokens)
    return apply_glossary(raw)


def main() -> None:
    with open(SRC, encoding="utf-8") as f:
        src = json.load(f)
    keys = sorted(src)
    results: dict[str, str] = {}

    def job(key: str) -> tuple[str, str]:
        en = src[key]["en"]
        return key, translate_one(en)

    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(job, k): k for k in keys}
        done = 0
        for fut in as_completed(futs):
            key, ps = fut.result()
            results[key] = ps
            done += 1
            if done % 50 == 0:
                print(f"{done}/{len(keys)}", flush=True)

    bad = [k for k in keys if PH_RE.findall(src[k]["en"]) != PH_RE.findall(results[k])]
    for k in bad:
        en = src[k]["en"]
        parts = re.split(r"(\{[^}]+\})", en)
        fixed = []
        for p in parts:
            if PH_RE.fullmatch(p or ""):
                fixed.append(p)
            elif p:
                fixed.append(translate_one(p))
        results[k] = apply_glossary("".join(fixed))

    bad = [k for k in keys if PH_RE.findall(src[k]["en"]) != PH_RE.findall(results[k])]
    out = {k: results[k] for k in keys}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"count": len(out), "placeholder_mismatches": bad}, ensure_ascii=False))


if __name__ == "__main__":
    main()