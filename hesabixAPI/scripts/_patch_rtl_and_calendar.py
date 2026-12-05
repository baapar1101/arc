"""Replace fa/en html_lang/dir and language-based calendar fallbacks."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HTML_LANG_RE = re.compile(
    r"""html_lang\s*=\s*(['"])fa\1\s*if\s+is_fa\s+else\s*(['"])en\2"""
)
HTML_DIR_RE = re.compile(
    r"""html_dir\s*=\s*(['"])rtl\1\s*if\s+is_fa\s+else\s*(['"])ltr\2"""
)
CAL_FALLBACK = '"jalali" if is_fa else "gregorian"'
CAL_FALLBACK2 = "('jalali' if is_fa else 'gregorian')"

IMPORT_NEEDLE = "from app.core.i18n import"

def iter_files() -> list[Path]:
    files: list[Path] = []
    for base in (ROOT / "adapters", ROOT / "app"):
        files.extend(p for p in base.rglob("*.py") if "scripts" not in p.parts)
    return files


def ensure_arabic_import(src: str) -> str:
    if "ARABIC_SCRIPT_LOCALES" in src and "from app.core.i18n import" in src:
        for line in src.splitlines():
            if line.startswith("from app.core.i18n import") and "ARABIC_SCRIPT_LOCALES" in line:
                return src
        src = src.replace(
            "from app.core.i18n import ",
            "from app.core.i18n import ARABIC_SCRIPT_LOCALES, ",
            1,
        )
        return src
    if "from app.core.i18n import" in src:
        src = src.replace(
            "from app.core.i18n import ",
            "from app.core.i18n import ARABIC_SCRIPT_LOCALES, ",
            1,
        )
        return src
    insert = "from app.core.i18n import ARABIC_SCRIPT_LOCALES\n"
    lines = src.splitlines(keepends=True)
    last_import = 0
    for i, line in enumerate(lines):
        if line.startswith("from ") or line.startswith("import "):
            last_import = i
    lines.insert(last_import + 1, insert)
    return "".join(lines)


def patch_file(path: Path) -> None:
    src = path.read_text(encoding="utf-8")
    orig = src
    src = HTML_LANG_RE.sub('html_lang = (locale or "en").replace("_", "-")', src)
    src = HTML_DIR_RE.sub('html_dir = "rtl" if locale in ARABIC_SCRIPT_LOCALES else "ltr"', src)
    src = src.replace(CAL_FALLBACK, '"gregorian"')
    src = src.replace(CAL_FALLBACK2, '"gregorian"')
    src = src.replace(
        "html_lang = \"fa\" if is_fa else \"en\"",
        'html_lang = (locale or "en").replace("_", "-")',
    )
    src = src.replace(
        "html_dir = \"rtl\" if is_fa else \"ltr\"",
        'html_dir = "rtl" if locale in ARABIC_SCRIPT_LOCALES else "ltr"',
    )
    # CSS / PDF layout should follow script, not Persian-only.
    src = src.replace("if is_fa else 'right'", "if locale in ARABIC_SCRIPT_LOCALES else 'right'")
    src = src.replace("if is_fa else 'left'", "if locale in ARABIC_SCRIPT_LOCALES else 'left'")
    src = src.replace("if is_fa else \"right\"", 'if locale in ARABIC_SCRIPT_LOCALES else "right"')
    src = src.replace("if is_fa else \"left\"", 'if locale in ARABIC_SCRIPT_LOCALES else "left"')
    src = src.replace("if is_fa else 'ltr'", "if locale in ARABIC_SCRIPT_LOCALES else 'ltr'")
    src = src.replace("if is_fa else \"ltr\"", 'if locale in ARABIC_SCRIPT_LOCALES else "ltr"')
    src = src.replace(
        "if is_fa else 'Arial, sans-serif'",
        "if locale in ARABIC_SCRIPT_LOCALES else 'Arial, sans-serif'",
    )
    src = src.replace(
        'if is_fa else "Arial, sans-serif"',
        'if locale in ARABIC_SCRIPT_LOCALES else "Arial, sans-serif"',
    )
    src = src.replace(
        "if is_fa else 'Arial, sans-serif' !important",
        "if locale in ARABIC_SCRIPT_LOCALES else 'Arial, sans-serif' !important",
    )
    src = src.replace(
        "YekanBakhFaNum, Vazirmatn, Tahoma, Arial, sans-serif !important; }\\n\" if is_fa else",
        'YekanBakhFaNum, Vazirmatn, Tahoma, Arial, sans-serif !important; }\\n" if locale in ARABIC_SCRIPT_LOCALES else',
    )
    src = src.replace(" if is_fa else \"Arial, sans-serif\"", " if locale in ARABIC_SCRIPT_LOCALES else \"Arial, sans-serif\"")
    src = src.replace(" if is_fa else 'Arial'", " if locale in ARABIC_SCRIPT_LOCALES else 'Arial'")
    src = src.replace(
        "cur_label = (cur.title or cur.name or \"\") if is_fa else (cur.code or cur.name or cur.title or \"\")",
        'cur_label = cur.title or cur.name or cur.code or ""',
    )
    if src != orig:
        if "ARABIC_SCRIPT_LOCALES" in src:
            src = ensure_arabic_import(src)
        path.write_text(src, encoding="utf-8")
        print("patched", path.relative_to(ROOT).as_posix())
    else:
        print("unchanged", path.relative_to(ROOT).as_posix())


def main() -> None:
    for p in iter_files():
        patch_file(p)


if __name__ == "__main__":
    main()
