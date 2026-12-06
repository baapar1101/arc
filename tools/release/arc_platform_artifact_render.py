"""Render the qualified platform-only Flutter artifact in actual Chromium.

All network responses are local fixtures. This is not a live Vercel E2E
or a test of authentication, datastore, or business functionality.
"""
import argparse
import json
import mimetypes
from time import monotonic
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

MIME = {".js": "application/javascript", ".mjs": "application/javascript",
        ".wasm": "application/wasm", ".bin": "application/octet-stream",
        ".ttf": "font/ttf", ".woff2": "font/woff2"}


READINESS_CHECK = """(() => {
    const e = window.__arcRenderEvidence;
    const engine = window.__hesabixEngineStartup;
    const views = Array.from(document.querySelectorAll('flutter-view, flt-glass-pane'));
    return {
        first_frame_event: e?.firstFrame === true,
        app_ready_event: e?.appReady === true,
        app_ready_flag: window.__hesabixAppReady === true,
        first_frame_flag: window.__hesabixFirstFrame === true,
        splash_removed_flag: window.__hesabixSplashRemoved === true,
        splash_absent: !document.getElementById('flutter-loading-screen'),
        engine_resolved: engine?.phase === 'run-app-resolved',
        no_engine_error: engine?.error === null,
        visible_view: views.some(view => {
            const rect = view.getBoundingClientRect();
            const style = getComputedStyle(view);
            return rect.width >= 100 && rect.height >= 100 &&
                style.display !== 'none' && style.visibility !== 'hidden';
        })
    };
})()"""


def wait_for_readiness(page, timeout_seconds=180, poll_ms=1000):
    # Allow cold CI software rendering and controller initialization without
    # treating a missed deadline as success. This is not a UX latency SLA.
    deadline = monotonic() + timeout_seconds
    last = {}
    while True:
        last = page.evaluate(READINESS_CHECK)
        if isinstance(last, dict) and len(last) == 9 and all(
            value is True for value in last.values()
        ):
            return last
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise AssertionError(f"Flutter readiness deadline exceeded: {last}")
        # Pump Playwright's event loop so intercepted requests still resolve.
        page.wait_for_timeout(min(poll_ms, max(1, int(remaining * 1000))))


def render(root, screenshot):
    root = root.resolve(strict=True)
    receipt = json.loads((root / "arc-release.json").read_text())
    assert receipt["profile"] == "platform-only"
    assert receipt["production_ready"] is False
    ui = receipt["approved_origins"]["ui"]
    api = receipt["approved_origins"]["api"]
    headers = json.loads((root / "vercel.json").read_text())["routes"][0]["headers"]
    loaded, missing, external, page_errors = set(), set(), set(), []
    console_messages, failed_requests = [], []
    screenshot.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--use-gl=angle",
                                                         "--use-angle=swiftshader",
                                                         "--enable-unsafe-swiftshader"])
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 800},
                                          service_workers="block")
            page = context.new_page()
            page.add_init_script("""(() => {
                window.__arcRenderEvidence = {firstFrame: false, appReady: false,
                    violations: [], rejections: []};
                const e = window.__arcRenderEvidence;
                window.addEventListener('flutter-first-frame', () => e.firstFrame = true);
                window.addEventListener('hesabix-app-ready', () => e.appReady = true);
                window.addEventListener('securitypolicyviolation', event => {
                    if (e.violations.length < 20) e.violations.push({
                        directive: event.effectiveDirective,
                        blocked: event.blockedURI.split('?')[0].slice(0, 160)
                    });
                });
                window.addEventListener('unhandledrejection', event => {
                    if (e.rejections.length < 20) e.rejections.push(
                        String(event.reason).slice(0, 300));
                });
            })()""")
            page.on("console", lambda msg: console_messages.append(
                {"type": msg.type, "text": msg.text[:350]})
                if msg.type in {"error", "warning"} and len(console_messages) < 40 else None)
            page.on("requestfailed", lambda req: failed_requests.append(
                {"path": urlsplit(req.url).path, "failure": req.failure})
                if len(failed_requests) < 40 else None)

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
                # Public lifecycle signals and a laid-out Flutter host are
                # required; screenshot pixels are independently checked below.
                # Poll directly through Python. The previous Playwright
                # wait_for_function timed out even though page.evaluate
                # returned true for every invariant in the final report.
                readiness = wait_for_readiness(page)
                page.wait_for_timeout(1500)
                assert "main.dart.js" in loaded, "Compiled Dart was not loaded"
                assert any(name.endswith(".wasm") for name in loaded), "Wasm renderer not loaded"
                assert not page_errors, f"Browser page errors: {page_errors[:5]}"
                assert not external, f"Unexpected external requests: {sorted(external)}"
                assert not missing, f"Missing local assets: {sorted(missing)}"
                evidence = page.evaluate("window.__arcRenderEvidence")
                assert not evidence["violations"], "Unexpected CSP violations"
                assert not evidence["rejections"], "Unhandled promise rejections"
            finally:
                try:
                    state = page.evaluate("""() => ({
                        evidence: window.__arcRenderEvidence || null,
                        phase: window.__hesabixStartupPhase || null,
                        engineStartup: window.__hesabixEngineStartup || null,
                        appReady: window.__hesabixAppReady === true,
                        firstFrameFlag: window.__hesabixFirstFrame === true,
                        splashRemoved: window.__hesabixSplashRemoved === true,
                        splash: Boolean(document.getElementById('flutter-loading-screen')),
                        splashDisplay: (() => {
                            const node = document.getElementById('flutter-loading-screen');
                            if (!node) return null;
                            const style = getComputedStyle(node);
                            return {display: style.display, visibility: style.visibility,
                                opacity: style.opacity, hidden: node.classList.contains('hidden')};
                        })(),
                        viewCount: document.querySelectorAll('flutter-view, flt-glass-pane').length,
                        views: Array.from(document.querySelectorAll('flutter-view, flt-glass-pane')).map(node => {
                            const rect = node.getBoundingClientRect();
                            return {tag: node.tagName, width: rect.width, height: rect.height,
                                shadowRoot: Boolean(node.shadowRoot)};
                        }),
                        loaderStatus: document.getElementById('loading-status')?.textContent || null
                    })""")
                except Exception as exc:
                    state = {"diagnostic_error": type(exc).__name__}
                try:
                    state["readiness_checks"] = page.evaluate(READINESS_CHECK)
                except Exception as exc:
                    state["readiness_diagnostic_error"] = type(exc).__name__
                report = {"source_sha": receipt["source_sha"],
                          "state": state,
                          "console": console_messages,
                          "failed_requests": failed_requests,
                                  "loaded": sorted(loaded),
                                  "missing": sorted(missing),
                                  "external": sorted(external),
                                  "page_errors": page_errors[:10],
                                  "mode": "intercepted-qualified-artifact",
                                  "live_network_verified": False,
                                  "business_api_verified": False}
                screenshot.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
                print(json.dumps(report))
                try:
                    page.screenshot(path=str(screenshot), timeout=15000)
                except Exception as exc:
                    report["screenshot_error"] = type(exc).__name__
                    screenshot.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
                    print("ARC_RENDER_SCREENSHOT_FAILED", type(exc).__name__)
            assert screenshot.is_file(), "Successful render requires screenshot evidence"
            # Verify actual painted output, not just a file or DOM event.
            from PIL import Image
            with Image.open(screenshot) as image:
                assert image.size == (1280, 800), "Unexpected screenshot dimensions"
                rgb = image.convert("RGB")
                # Quantized colors reject solid/near-solid blank surfaces.
                sampled = rgb.resize((160, 100)).quantize(colors=32)
                histogram = sampled.histogram()
                substantial_colors = sum(count >= 16 for count in histogram)
                largest_fraction = max(histogram) / (160 * 100)
                assert substantial_colors >= 5 and largest_fraction < 0.98, (
                    "Screenshot is blank or near-uniform"
                )
            report["pixel_evidence"] = {"width": 1280, "height": 800,
                                        "substantial_colors": substantial_colors,
                                        "largest_color_fraction": largest_fraction}
            screenshot.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print("ARC_PLATFORM_ARTIFACT_CHROMIUM_RENDERED", json.dumps(report["pixel_evidence"]))
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--screenshot", required=True, type=Path)
    args = parser.parse_args()
    render(args.artifact, args.screenshot)
