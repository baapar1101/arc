"""Convert `EN if locale != 'fa' else FA` user-facing strings to gettext."""
from __future__ import annotations

import ast
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERN = re.compile(
    r'''(["'])([^\\'"\n]*)\1\s*if\s+locale\s*!=\s*(['"])fa\3\s*else\s*(["'])([^\\'"\n]*)\4'''
)

SKIP_PARTS = {"scripts", "tests", "alembic", "migrations", ".venv", "venv"}


def slug(en: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", en).strip("_").upper()
    if not cleaned:
        cleaned = "MSG"
    if len(cleaned) > 48:
        cleaned = cleaned[:48].rstrip("_")
    digest = hashlib.sha1(en.encode("utf-8")).hexdigest()[:6].upper()
    return f"MSG_{cleaned}_{digest}"


def unescape(s: str) -> str:
    return s


def process(path: Path) -> tuple[int, dict[str, tuple[str, str]]]:
    src = path.read_text(encoding="utf-8")
    keys: dict[str, tuple[str, str]] = {}
    count = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal count
        en = unescape(m.group(2))
        fa = unescape(m.group(5))
        msgid = slug(en)
        keys[msgid] = (fa, en)
        count += 1
        en_esc = en.replace("\\", "\\\\").replace('"', '\\"')
        return f'get_translator(locale).t("{msgid}", default="{en_esc}")'

    new = PATTERN.sub(repl, src)
    if count:
        if "get_translator" not in src:
            if "from app.core.i18n import" in new:
                new = new.replace(
                    "from app.core.i18n import ",
                    "from app.core.i18n import get_translator, ",
                    1,
                )
            else:
                lines = new.splitlines(keepends=True)
                last_import = 0
                for i, line in enumerate(lines):
                    if line.startswith("from ") or line.startswith("import "):
                        last_import = i
                lines.insert(last_import + 1, "from app.core.i18n import get_translator\n")
                new = "".join(lines)
        path.write_text(new, encoding="utf-8")
    return count, keys


def main() -> None:
    all_keys: dict[str, tuple[str, str]] = {}
    for path in (ROOT / "adapters").rglob("*.py"):
        if any(p in SKIP_PARTS for p in path.parts):
            continue
        n, keys = process(path)
        if n:
            print(path.relative_to(ROOT).as_posix(), n)
            all_keys.update(keys)
    for path in (ROOT / "app").rglob("*.py"):
        if any(p in SKIP_PARTS for p in path.parts):
            continue
        n, keys = process(path)
        if n:
            print(path.relative_to(ROOT).as_posix(), n)
            all_keys.update(keys)
    for loc in ("en", "fa", "fa_AF", "ar", "tr", "ps", "ckb"):
        po = ROOT / "locales" / loc / "LC_MESSAGES" / "messages.po"
        text = po.read_text(encoding="utf-8")
        added = 0
        for msgid, (fa, en) in all_keys.items():
            if f'msgid "{msgid}"' in text:
                continue
            msgstr = (en if loc not in {"fa", "fa_AF"} else fa).replace("\\", "\\\\").replace('"', '\\"')
            text = text.rstrip() + f'\nmsgid "{msgid}"\nmsgstr "{msgstr}"\n'
            added += 1
        if added:
            po.write_text(text, encoding="utf-8")
        print("po", loc, added)


if __name__ == "__main__":
    main()
