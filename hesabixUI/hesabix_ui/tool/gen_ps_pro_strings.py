#!/usr/bin/env python3
"""Generate ps_pro_strings.json from /tmp/pro_missing.json via MyMemory (en→ps) with glossary fixes."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SRC = Path("/tmp/pro_missing.json")
OUT = Path(__file__).resolve().parent / "ps_pro_strings.json"
CHECKPOINT = Path("/tmp/ps_pro_checkpoint.json")

PH_RE = re.compile(r"\{[^}]+\}")

# Prefer Hesabix Afghan Pashto UI terms (align with ps_biz / ps_crm / app_ps.arb).
GLOSSARY_SUBS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"Products/Services", re.I), "توکي/خدمات"),
    (re.compile(r"Products & services", re.I), "توکي او خدمات"),
    (re.compile(r"Products and services", re.I), "توکي او خدمات"),
    (re.compile(r"\bProducts\b"), "توکي"),
    (re.compile(r"\bProduct\b"), "توکی"),
    (re.compile(r"\bproduct\b"), "توکی"),
    (re.compile(r"\bWarehouses\b"), "ګدامونه"),
    (re.compile(r"\bWarehouse\b"), "ګدام"),
    (re.compile(r"\bwarehouse\b"), "ګدام"),
    (re.compile(r"\bStock\b"), "موجودي"),
    (re.compile(r"\bstock\b"), "موجودي"),
    (re.compile(r"\bInventory\b"), "موجودي"),
    (re.compile(r"\binventory\b"), "موجودي"),
    (re.compile(r"\bInvoice\b"), "فاکتور"),
    (re.compile(r"\binvoice\b"), "فاکتور"),
    (re.compile(r"\bPurchase\b"), "پیرود"),
    (re.compile(r"\bpurchase\b"), "پیرود"),
    (re.compile(r"\bSale\b"), "پلور"),
    (re.compile(r"\bsale\b"), "پلور"),
    (re.compile(r"\bSales\b"), "پلور"),
    (re.compile(r"\bsales\b"), "پلور"),
    (re.compile(r"\bSupplier\b"), "عرضه کوونکی"),
    (re.compile(r"\bsupplier\b"), "عرضه کوونکی"),
    (re.compile(r"\bSuppliers\b"), "عرضه کوونکی"),
    (re.compile(r"\bsuppliers\b"), "عرضه کوونکی"),
    (re.compile(r"\bOrder\b"), "امر"),
    (re.compile(r"\border\b"), "امر"),
    (re.compile(r"\bOrders\b"), "امرونه"),
    (re.compile(r"\borders\b"), "امرونه"),
    (re.compile(r"\bQuantity\b"), "مقدار"),
    (re.compile(r"\bquantity\b"), "مقدار"),
    (re.compile(r"\bBudget\b"), "بودیجه"),
    (re.compile(r"\bbudget\b"), "بودیجه"),
    (re.compile(r"\bProject\b"), "پروژه"),
    (re.compile(r"\bproject\b"), "پروژه"),
    (re.compile(r"\bProjects\b"), "پروژې"),
    (re.compile(r"\bprojects\b"), "پروژې"),
    (re.compile(r"\bProduction\b"), "تولید"),
    (re.compile(r"\bproduction\b"), "تولید"),
    (re.compile(r"\bProcurement\b"), "تدارکات"),
    (re.compile(r"\bprocurement\b"), "تدارکات"),
    (re.compile(r"\bLoading\b"), "په بارولو کې"),
    (re.compile(r"\bloading\b"), "په بارولو کې"),
    (re.compile(r"\bError\b"), "تېروتنه"),
    (re.compile(r"\berror\b"), "تېروتنه"),
    (re.compile(r"\bFailed to\b", re.I), "ناکام شو چې"),
    (re.compile(r"\bCould not\b", re.I), "ونه شو"),
    (re.compile(r"\bPlease\b"), "مهرباني وکړئ"),
    (re.compile(r"\bRequired\b"), "اړین"),
    (re.compile(r"\brequired\b"), "اړین"),
    (re.compile(r"\bInvalid\b"), "ناسم"),
    (re.compile(r"\binvalid\b"), "ناسم"),
    (re.compile(r"\bSettings\b"), "تنظیمات"),
    (re.compile(r"\bsettings\b"), "تنظیمات"),
    (re.compile(r"\bConfirm\b"), "تایید"),
    (re.compile(r"\bDelete\b"), "ړنګول"),
    (re.compile(r"\bSave\b"), "ساتل"),
    (re.compile(r"\bCancel\b"), "پرېښودل"),
    (re.compile(r"\bSelect\b"), "وټاکئ"),
    (re.compile(r"\bAmount\b"), "مبلغ"),
    (re.compile(r"\bDate\b"), "نېټه"),
    (re.compile(r"\bStatus\b"), "حالت"),
    (re.compile(r"\bBusiness\b"), "سوداګرۍ"),
    (re.compile(r"\bbusiness\b"), "سوداګرۍ"),
    (re.compile(r"\bCustomer\b"), "پیرودونکی"),
    (re.compile(r"\bPerson\b"), "شخص"),
    (re.compile(r"\bPeople\b"), "اشخاص"),
    (re.compile(r"\bDocument\b"), "لاسوند"),
    (re.compile(r"\bDocuments\b"), "لاسوندونه"),
    (re.compile(r"\bReport\b"), "راپور"),
    (re.compile(r"\bReports\b"), "راپورونه"),
    (re.compile(r"\bPayment\b"), "تادیه"),
    (re.compile(r"\bPayments\b"), "تادیات"),
    (re.compile(r"\bReceipt\b"), "رسید"),
    (re.compile(r"\bTransfer\b"), "لیږد"),
    (re.compile(r"\bWorkflow\b"), "ورک‌فلو"),
    (re.compile(r"\bAccount\b"), "حساب"),
    (re.compile(r"\bAccounts\b"), "حسابونه"),
    (re.compile(r"\bFiscal year\b", re.I), "مالیه کال"),
    (re.compile(r"\bTax\b"), "مالیه"),
    (re.compile(r"\btax\b"), "مالیه"),
    (re.compile(r"\bFailed to\b", re.I), "ناکام شو چې"),
    (re.compile(r"\bCould not\b", re.I), "ونه شو"),
    (re.compile(r"\bPlease\b"), "مهرباني وکړئ"),
    (re.compile(r"\bRequired\b"), "اړین"),
    (re.compile(r"\brequired\b"), "اړین"),
    (re.compile(r"\bInvalid\b"), "ناسم"),
    (re.compile(r"\binvalid\b"), "ناسم"),
    (re.compile(r"\bSettings\b"), "تنظیمات"),
    (re.compile(r"\bsettings\b"), "تنظیمات"),
    (re.compile(r"\bConfirm\b"), "تایید"),
    (re.compile(r"\bDelete\b"), "ړنګول"),
    (re.compile(r"\bSave\b"), "ساتل"),
    (re.compile(r"\bCancel\b"), "پرېښودل"),
    (re.compile(r"\bSelect\b"), "وټاکئ"),
    (re.compile(r"\bAmount\b"), "مبلغ"),
    (re.compile(r"\bDate\b"), "نېټه"),
    (re.compile(r"\bStatus\b"), "حالت"),
    (re.compile(r"\bBusiness\b"), "سوداګرۍ"),
    (re.compile(r"\bbusiness\b"), "سوداګرۍ"),
    (re.compile(r"\bCustomer\b"), "پیرودونکی"),
    (re.compile(r"\bPerson\b"), "شخص"),
    (re.compile(r"\bPeople\b"), "اشخاص"),
    (re.compile(r"\bDocument\b"), "لاسوند"),
    (re.compile(r"\bDocuments\b"), "لاسوندونه"),
    (re.compile(r"\bReport\b"), "راپور"),
    (re.compile(r"\bReports\b"), "راپورونه"),
    (re.compile(r"\bPayment\b"), "تادیه"),
    (re.compile(r"\bPayments\b"), "تادیات"),
    (re.compile(r"\bReceipt\b"), "رسید"),
    (re.compile(r"\bTransfer\b"), "لیږد"),
    (re.compile(r"\bWorkflow\b"), "ورک‌فلو"),
    (re.compile(r"\bAccount\b"), "حساب"),
    (re.compile(r"\bAccounts\b"), "حسابونه"),
    (re.compile(r"\bFiscal year\b", re.I), "مالیه کال"),
    (re.compile(r"\bTax\b"), "مالیه"),
    (re.compile(r"\btax\b"), "مالیه"),
    (re.compile(r"\bExcel\b"), "اکسل"),
    (re.compile(r"Hesabix"), "Hesabix"),
    (re.compile(r"ذخیره"), "موجودي"),
    (re.compile(r"انبار"), "ګدام"),
    (re.compile(r"کالا"), "توکی"),
]


def protect_placeholders(text: str) -> tuple[str, list[str]]:
    placeholders = PH_RE.findall(text)
    out = text
    tokens: list[str] = []
    for i, ph in enumerate(placeholders):
        tok = f"⟦PH{i}⟧"
        tokens.append(ph)
        out = out.replace(ph, tok, 1)
    return out, tokens


def restore_placeholders(text: str, tokens: list[str]) -> str:
    out = text
    for i, ph in enumerate(tokens):
        tok = f"⟦PH{i}⟧"
        out = out.replace(tok, ph)
        out = out.replace(tok.lower(), ph)
    return out


def apply_glossary(ps: str) -> str:
    """Apply glossary outside Flutter placeholders so {error} stays {error}."""
    protected, tokens = protect_placeholders(ps)
    for pat, repl in GLOSSARY_SUBS:
        protected = pat.sub(repl, protected)
    return restore_placeholders(protected, tokens)


def fetch_ps(en: str, retries: int = 4) -> str:
    q = urllib.parse.quote(en)
    url = f"https://api.mymemory.translated.net/get?q={q}&langpair=en|ps"
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hesabix-ps-l10n/1.0"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode())
            tr = data.get("responseData", {}).get("translatedText", "")
            if tr and tr.upper() != en.upper():
                return tr
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"translate failed for {en!r}: {last_err}")


def translate_en(en: str) -> str:
    protected, tokens = protect_placeholders(en)
    raw = fetch_ps(protected)
    raw = restore_placeholders(raw, tokens)
    return apply_glossary(raw)


def validate_placeholders(en: str, ps: str) -> bool:
    return PH_RE.findall(en) == PH_RE.findall(ps)


def main() -> None:
    with open(SRC, encoding="utf-8") as f:
        src = json.load(f)

    done: dict[str, str] = {}
    if CHECKPOINT.exists():
        with open(CHECKPOINT, encoding="utf-8") as f:
            done = json.load(f)

    keys = sorted(src.keys())
    for i, key in enumerate(keys):
        if key in done:
            continue
        en = src[key]["en"]
        try:
            ps = translate_en(en)
        except Exception:
            # Fallback: use fa as rough guide with glossary on Latin fragments
            fa = src[key].get("fa", en)
            ps = apply_glossary(fa)
        done[key] = ps
        if (i + 1) % 25 == 0:
            CHECKPOINT.write_text(json.dumps(done, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"progress {len(done)}/{len(keys)}", flush=True)
        time.sleep(0.35)

    if len(done) != len(keys):
        missing = set(keys) - set(done)
        raise SystemExit(f"missing keys: {len(missing)}")

    bad: list[str] = []
    for key in keys:
        en = src[key]["en"]
        ps = done[key]
        if not validate_placeholders(en, ps):
            bad.append(key)

    # Second pass: fix placeholder mismatches by forcing EN placeholders into PS structure
    for key in bad[:]:
        en = src[key]["en"]
        ph = PH_RE.findall(en)
        ps = done[key]
        if PH_RE.findall(ps) != ph:
            # rebuild: translate text with placeholders frozen
            done[key] = en  # temporary marker
            try:
                ps2 = translate_en(en)
            except Exception:
                ps2 = apply_glossary(src[key].get("fa", en))
            if validate_placeholders(en, ps2):
                done[key] = ps2
                bad.remove(key)
            else:
                # last resort: copy en placeholders positions from english template
                parts = re.split(r"(\{[^}]+\})", en)
                trans_parts = []
                for part in parts:
                    if PH_RE.fullmatch(part):
                        trans_parts.append(part)
                    elif part:
                        try:
                            trans_parts.append(translate_en(part))
                        except Exception:
                            trans_parts.append(part)
                merged = "".join(trans_parts)
                done[key] = apply_glossary(merged)
                if validate_placeholders(en, done[key]):
                    bad.remove(key)

    out_obj = {k: done[k] for k in keys}
    OUT.write_text(json.dumps(out_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    CHECKPOINT.unlink(missing_ok=True)

    print(json.dumps({
        "count": len(out_obj),
        "placeholder_mismatches": bad,
        "placeholder_ok": len(bad) == 0,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()