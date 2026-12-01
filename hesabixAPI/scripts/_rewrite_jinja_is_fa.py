"""Replace Jinja `'fa' if is_fa else 'en'` (and if/else blocks) with tr.t()."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARABIC = re.compile(r"[\u0600-\u06FF]")

TERNARY = re.compile(
    r"""(?P<q1>['"])(?P<fa>[^\\'"\n]*)(?P=q1)\s*if\s+is_fa\s+else\s+(?P<q2>['"])(?P<en>[^\\'"\n]*)(?P=q2)"""
)
BLOCK = re.compile(
    r"""\{%\s*if\s+is_fa\s*%\}(?P<fa>.*?)\{\%\s*else\s*%\}(?P<en>.*?)\{\%\s*endif\s*%\}""",
    re.S,
)

KNOWN = {
    ("فاکتور", "Invoice"): "SHARE_INVOICE_TITLE",
    ("تخفیف", "Discount"): "PRINT_DISCOUNT",
    ("کد", "Code"): "UI_CODE",
    ("تاریخ", "Date"): "UI_DATE",
    ("آدرس", "Address"): "UI_ADDRESS",
    ("تلفن", "Phone"): "UI_PHONE",
    ("واحد", "Unit"): "UI_UNIT",
}


def slug(en: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", en)
    body = "_".join(w.upper() for w in words[:8]) or "LABEL"
    return "UI_" + body[:60]


def process(src: str) -> tuple[str, dict[str, tuple[str, str]], int]:
    keys: dict[str, tuple[str, str]] = {}
    used: dict[tuple[str, str], str] = dict(KNOWN)
    n = 0

    def key_for(fa: str, en: str) -> str:
        fa, en = fa.strip(), en.strip()
        pair = (fa, en)
        key = used.get(pair)
        if key is None:
            key = slug(en)
            base = key
            i = 2
            existing = set(used.values()) | set(keys)
            while key in existing:
                key = f"{base}_{i}"
                i += 1
            used[pair] = key
            keys[key] = (fa, en)
        return key

    def sub_ternary(m: re.Match[str]) -> str:
        nonlocal n
        fa, en = m.group("fa"), m.group("en")
        if not ARABIC.search(fa):
            return m.group(0)
        n += 1
        key = key_for(fa, en)
        en_esc = en.replace("\\", "\\\\").replace('"', '\\"')
        return f'tr.t("{key}", default="{en_esc}")'

    def sub_block(m: re.Match[str]) -> str:
        nonlocal n
        fa, en = m.group("fa"), m.group("en")
        if "{{" in fa or "{{" in en or "{%" in fa or "{%" in en:
            return m.group(0)
        if not ARABIC.search(fa):
            return m.group(0)
        n += 1
        key = key_for(fa, en)
        en_esc = en.replace("\\", "\\\\").replace('"', '\\"')
        return f'{{{{ tr.t("{key}", default="{en_esc}") }}}}'

    out = TERNARY.sub(sub_ternary, src)
    out = BLOCK.sub(sub_block, out)
    return out, keys, n


def append_po(all_keys: dict[str, tuple[str, str]]) -> None:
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


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]]
    if not paths:
        paths = sorted((ROOT / "templates" / "pdf").rglob("*.html"))
    all_keys: dict[str, tuple[str, str]] = {}
    for path in paths:
        if not path.exists():
            continue
        src = path.read_text(encoding="utf-8")
        if "if is_fa" not in src:
            continue
        out, keys, n = process(src)
        if n == 0:
            continue
        path.write_text(out, encoding="utf-8")
        all_keys.update(keys)
        print(path.relative_to(ROOT).as_posix(), "replaced", n, "new_keys", len(keys))
    append_po(all_keys)
    print("TOTAL new catalog keys", len(all_keys))


if __name__ == "__main__":
    main()
