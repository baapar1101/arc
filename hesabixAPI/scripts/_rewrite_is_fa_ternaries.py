"""Replace `"fa" if is_fa else "en"` user-facing labels with gettext."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARABIC = re.compile(r"[\u0600-\u06FF]")
SKIP_CAL = {("jalali", "gregorian"), ("شمسی", "gregorian")}  # calendar, not UI copy

TERNARY = re.compile(
    r"""(?P<fa_f>f)?(?P<q1>["'])(?P<fa>[^\\'"\n]*)(?P=q1)\s*if\s+is_fa\s+else\s+(?P<en_f>f)?(?P<q2>["'])(?P<en>[^\\'"\n]*)(?P=q2)"""
)

# Reuse already-catalogued English defaults.
KNOWN = {
    ("فاکتور", "Invoice"): "SHARE_INVOICE_TITLE",
    ("فروش", "Sales"): "SHARE_TYPE_SALES",
    ("برگشت از فروش", "Sales return"): "SHARE_TYPE_SALES_RETURN",
    ("برگشت از فروش", "Sales Return"): "SHARE_TYPE_SALES_RETURN",
    ("خرید", "Purchase"): "SHARE_TYPE_PURCHASE",
    ("برگشت از خرید", "Purchase return"): "SHARE_TYPE_PURCHASE_RETURN",
    ("برگشت از خرید", "Purchase Return"): "SHARE_TYPE_PURCHASE_RETURN",
    ("مصرف مستقیم", "Direct consumption"): "SHARE_TYPE_DIRECT_CONSUMPTION",
    ("مصرف مستقیم", "Direct Consumption"): "SHARE_TYPE_DIRECT_CONSUMPTION",
    ("تولید", "Production"): "SHARE_TYPE_PRODUCTION",
    ("ضایعات", "Waste"): "SHARE_TYPE_WASTE",
    ("اضافه", "Addition"): "SHARE_KIND_ADDITION",
    ("کسر", "Deduction"): "SHARE_KIND_DEDUCTION",
    ("پرداخت‌شده", "Paid"): "SHARE_STATUS_PAID",
    ("پرداخت ناقص", "Partial"): "SHARE_STATUS_PARTIAL",
    ("سررسید گذشته", "Overdue"): "SHARE_STATUS_OVERDUE",
    ("در انتظار", "Pending"): "SHARE_STATUS_PENDING",
    ("تخفیف", "Discount"): "PRINT_DISCOUNT",
    ("تخفیف سطری", "Line discount"): "PRINT_LINE_DISCOUNT",
    ("تخفیف کلی", "Invoice discount"): "PRINT_INVOICE_DISCOUNT",
}


def unescape(s: str) -> str:
    return s.replace(r"\'", "'").replace(r"\"", '"').replace(r"\n", "\n")


def slug(en: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", en)
    body = "_".join(w.upper() for w in words[:8]) or "LABEL"
    return "UI_" + body[:60]


def fstring_to_format(text: str) -> tuple[str, list[str]]:
    names: list[str] = []

    def repl(m: re.Match[str]) -> str:
        expr = m.group(1).strip()
        if "!" in expr or ":" in expr:
            expr = expr.split("!")[0].split(":")[0].strip()
        name = re.sub(r"[^A-Za-z0-9_]", "_", expr) or f"p{len(names)}"
        if name[0].isdigit():
            name = "p" + name
        names.append(expr if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", expr) else expr)
        return "{" + name + "}"

    out = re.sub(r"\{([^{}]+)\}", repl, text)
    return out, names


def process(src: str) -> tuple[str, dict[str, tuple[str, str]], int]:
    keys: dict[str, tuple[str, str]] = {}
    used: dict[tuple[str, str], str] = dict(KNOWN)
    n = 0

    def sub(m: re.Match[str]) -> str:
        nonlocal n
        fa = unescape(m.group("fa"))
        en = unescape(m.group("en"))
        if (fa, en) in {("jalali", "gregorian"), ("gregorian", "jalali")}:
            return m.group(0)
        if not ARABIC.search(fa):
            return m.group(0)
        is_f = bool(m.group("fa_f") or m.group("en_f"))
        pair = (fa, en)
        key = used.get(pair)
        if key is None:
            tmpl_en, _ = fstring_to_format(en) if is_f else (en, [])
            key = slug(tmpl_en)
            base = key
            i = 2
            existing = {k for k in used.values()} | set(keys)
            while key in existing:
                key = f"{base}_{i}"
                i += 1
            used[pair] = key
            fa_tmpl, _ = fstring_to_format(fa) if is_f else (fa, [])
            keys[key] = (fa_tmpl, tmpl_en)
        n += 1
        if is_f:
            en_tmpl, names = fstring_to_format(en)
            en_esc = en_tmpl.replace("\\", "\\\\").replace('"', '\\"')
            if names and all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", x) for x in names):
                kwargs = ", ".join(f"{x}={x}" for x in names)
                return f'apply_format(tr.t("{key}", default="{en_esc}"), {kwargs})'
            return f'tr.t("{key}", default="{en_esc}")'
        en_esc = en.replace("\\", "\\\\").replace('"', '\\"')
        return f'tr.t("{key}", default="{en_esc}")'

    out = TERNARY.sub(sub, src)
    return out, keys, n


def ensure_imports(src: str) -> str:
    if "from app.core.i18n import" in src and "get_translator" in src.split("from app.core.i18n import", 1)[1].split("\n", 1)[0]:
        need_gt = False
    else:
        need_gt = "get_translator" not in src or "from app.core.i18n import" not in src
    need_af = "apply_format(" in src and "apply_format" not in src.split("def ", 1)[0]
    if "from app.core.i18n import" in src:
        # patch existing import
        def patch(m: re.Match[str]) -> str:
            names = m.group(1)
            extras = []
            if "get_translator" not in names:
                extras.append("get_translator")
            if "apply_format(" in src and "apply_format" not in names:
                extras.append("apply_format")
            if not extras:
                return m.group(0)
            return f"from app.core.i18n import {names}, {', '.join(extras)}"

        src = re.sub(r"from app\.core\.i18n import ([^\n]+)", patch, src, count=1)
    elif need_gt:
        needle = "from app.core.responses import"
        if needle in src:
            src = src.replace(needle, "from app.core.i18n import apply_format, get_translator\n" + needle, 1)
        else:
            src = "from app.core.i18n import apply_format, get_translator\n" + src
    return src


def inject_tr(src: str) -> str:
    # After is_fa = locale == "fa" (any quotes), inject tr = get_translator(locale)
    def add(m: re.Match[str]) -> str:
        block = m.group(0)
        if "tr = get_translator" in block:
            return block
        indent = m.group(1)
        return block + f"\n{indent}tr = get_translator(locale)"

    src = re.sub(
        r'(^[ \t]*)is_fa\s*=\s*\(?locale\s*==\s*[\'"]fa[\'"]\)?[ \t]*$',
        add,
        src,
        flags=re.M,
    )
    return src


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]]
    if not paths:
        paths = sorted(ROOT.glob("adapters/api/v1/*.py")) + sorted(ROOT.glob("app/services/*export*.py"))
        paths += [
            ROOT / "app/services/distribution_phase4_service.py",
            ROOT / "app/services/print_footer_settings.py",
            ROOT / "app/services/warehouse_postal_label_service.py",
            ROOT / "app/services/product_excel_export_service.py",
        ]
    all_keys: dict[str, tuple[str, str]] = {}
    for path in paths:
        if not path.exists():
            continue
        src = path.read_text(encoding="utf-8")
        if "if is_fa else" not in src:
            continue
        out, keys, n = process(src)
        if n == 0:
            continue
        out = inject_tr(out)
        out = ensure_imports(out)
        path.write_text(out, encoding="utf-8")
        all_keys.update(keys)
        try:
            rel = path.resolve().relative_to(ROOT.resolve()).as_posix()
        except ValueError:
            rel = str(path)
        print(rel, "replaced", n, "new_keys", len(keys))
    # append PO
    locales = {
        "en": lambda fa, en: en,
        "fa": lambda fa, en: fa,
        "fa_AF": lambda fa, en: fa,
        "ar": lambda fa, en: en,
        "tr": lambda fa, en: en,
        "ps": lambda fa, en: en,
        "ckb": lambda fa, en: en,
    }
    for loc, fn in locales.items():
        po = ROOT / "locales" / loc / "LC_MESSAGES" / "messages.po"
        text = po.read_text(encoding="utf-8")
        added = 0
        for key, (fa, en) in all_keys.items():
            if f'msgid "{key}"' in text:
                continue
            msgstr = fn(fa, en).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            msgid = key.replace('"', '\\"')
            text = text.rstrip() + f'\nmsgid "{msgid}"\nmsgstr "{msgstr}"\n'
            added += 1
        if added:
            po.write_text(text, encoding="utf-8")
        print("po", loc, added)
    print("TOTAL new catalog keys", len(all_keys))


if __name__ == "__main__":
    main()
