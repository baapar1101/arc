#!/usr/bin/env python3
"""Render the small-shop Hesabix catalog HTML to an A4 PDF."""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
HTML = ROOT / "index.html"
PDF = ROOT / "hesabix-small-shops.pdf"
PREVIEW = ROOT / "preview"


def main() -> None:
    PREVIEW.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 794, "height": 1123})
        page.goto(HTML.as_uri(), wait_until="networkidle")
        page.evaluate("() => document.fonts.ready")
        page.pdf(
            path=str(PDF),
            format="A4",
            print_background=True,
            prefer_css_page_size=True,
            margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
        )
        pages = page.locator(".page")
        count = pages.count()
        for i in range(count):
            pages.nth(i).screenshot(path=str(PREVIEW / f"page-{i + 1:02d}.png"))
        browser.close()
    print(f"wrote {PDF} ({count} pages)")


if __name__ == "__main__":
    main()
