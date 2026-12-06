"""Render the qualified platform-only Flutter artifact in actual Chromium.

All network responses are local fixtures. This is not a live Vercel E2E
or a test of authentication, datastore, or business functionality.
"""
import argparse
import json
import mimetypes
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

MIME = {".js": "application/javascript", ".mjs": "application/javascript",
        ".wasm": "application/wasm", ".bin": "application/octet-stream",
        ".ttf": "font/ttf", ".woff2": "font/woff2"}


def render(root, screenshot):
    root = root.resolve(strict=True)
    receipt = json.loads((root / "arc-release.json").read_text())
    assert receipt["profile"] == "platform-only"
    assert receipt["production_ready"] is False
    ui = receipt["approved_origins"]["ui"]
    api = receipt["approved_origins"]["api"]
    headers = json.loads((root / "vercel.json").read_text())["routes"][0]["headers"]
    loaded, missing, external, page_errors = set(), set(), set(), []
    screenshot.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--use-gl=angle",
                                                         "--use-angle=swiftshader",
                                                         "--enable-unsafe-swiftshader"])
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 800},
                                          service_workers="block")
            page = context.new_page()

            def serve(route):
                req = route.request
                u = urlsplit(req.url)
                origin = f"{u.scheme}://{u.netloc}"
                if origin == api:
                    # Never send login data, credentials, or business operations.
                    route.fulfill(status=503, content_type="application/json",
                                  body='{"success":false,"code":"ARC_PLATFORM_PREVIEW_ONLY"}')
                    return
                if origin != ui:
                    external.add(origin)
                    route.abort()
                    return
                if req.method != "GET":
                    route.abort()
                    return
                rel = unquote(u.path).lstrip("/") or "index.html"
                file = (root / rel).resolve()
                if not file.is_relative_to(root):
                    route.abort()
                    return
                prefix = rel.split("/", 1)[0]
                if prefix in {"api", "ws", "__arc"}:
                    route.fulfill(status=404, headers=headers, body="not found")
                    return
                if not file.is_file():
                    if prefix in {"assets", "canvaskit", "fonts", "icons"} or Path(rel).suffix:
                        missing.add(rel)
                        route.fulfill(status=404, headers=headers, body="not found")
                        return
                    file = root / "index.html"
                    rel = "index.html"
                loaded.add(rel)
                content_type = MIME.get(file.suffix, mimetypes.guess_type(file.name)[0]
                                        or "application/octet-stream")
                route.fulfill(status=200, headers=headers, content_type=content_type,
                              path=str(file))

            context.route("**/*", serve)
            page.on("pageerror", lambda exc: page_errors.append(str(exc)[:240]))
            response = page.goto(ui + "/", wait_until="domcontentloaded", timeout=45000)
            assert response and response.status == 200
            try:
                # Flutter creates a real view with a laid-out canvas/scene when
                # the engine starts. A loader-only DOM must never pass.
                page.wait_for_function("""() => {
                    const view = document.querySelector('flutter-view, flt-glass-pane');
                    if (!view) return false;
                    const box = view.getBoundingClientRect();
                    if (box.width < 100 || box.height < 100) return false;
                    const roots = [document, view.shadowRoot, view].filter(Boolean);
                    for (const root of roots) {
                        const scene = root.querySelector('flt-scene-host, canvas, flt-scene');
                        if (scene && scene.getBoundingClientRect().width > 0 &&
                            scene.getBoundingClientRect().height > 0) return true;
                    }
                    return false;
                }""", timeout=90000)
                page.wait_for_timeout(1500)
                assert "main.dart.js" in loaded, "Compiled Dart was not loaded"
                assert any(name.endswith(".wasm") for name in loaded), "Wasm renderer not loaded"
                assert not page_errors, f"Browser page errors: {page_errors[:5]}"
                assert not external, f"Unexpected external requests: {sorted(external)}"
                assert not missing, f"Missing local assets: {sorted(missing)}"
            finally:
                page.screenshot(path=str(screenshot), timeout=15000)
                print(json.dumps({"source_sha": receipt["source_sha"],
                                  "loaded": sorted(loaded),
                                  "missing": sorted(missing),
                                  "external": sorted(external),
                                  "page_errors": page_errors[:10],
                                  "mode": "intercepted-qualified-artifact",
                                  "live_network_verified": False,
                                  "business_api_verified": False}))
            print("ARC_PLATFORM_ARTIFACT_CHROMIUM_RENDERED")
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--screenshot", required=True, type=Path)
    args = parser.parse_args()
    render(args.artifact, args.screenshot)
