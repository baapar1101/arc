#!/usr/bin/env python3
"""
کامپایل messages.po به messages.mo برای gettext (Babel).
پس از ویرایش فایل‌های .po، این اسکریپت را اجرا کنید و سپس API را دوباره راه‌اندازی کنید
(چون i18n_catalog.get_gettext_translation از حافظهٔ کش استفاده می‌کند).
"""
from __future__ import annotations

import os
import sys

# hesabixAPI/scripts/ → ریشهٔ پروژه API
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po


def main() -> None:
    locales_dir = os.path.join(_ROOT, "locales")
    written = 0
    for dirpath, _dirnames, filenames in os.walk(locales_dir):
        if "messages.po" not in filenames:
            continue
        po_path = os.path.join(dirpath, "messages.po")
        mo_path = os.path.join(dirpath, "messages.mo")
        with open(po_path, "rb") as f:
            catalog = read_po(f)
        tmp_path = mo_path + ".tmp"
        with open(tmp_path, "wb") as f:
            write_mo(f, catalog)
        os.replace(tmp_path, mo_path)
        print("wrote", mo_path, f"({os.path.getsize(mo_path)} bytes)")
        written += 1
    if written == 0:
        print("no messages.po files found under", locales_dir, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
