"""Chromium enforcement rehearsal for the *generated* staging CSP.

All responses are intercepted in-process. No credentials or remote services.
This exercises browser policy, not the full Flutter UI or Vercel routing.
"""
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main(root):
    config = json.loads((root / "vercel.json").read_text())
    receipt = json.loads((root / "arc-release.json").read_text())
    origins = receipt["approved_origins"]
    assert receipt["profile"] in ("full", "platform-only")
    assert set(origins) == ({"ui", "api", "edge"} if receipt["profile"] == "full" else {"ui", "api"})
    headers = config["routes"][0]["headers"]
    ui = origins["ui"]
    allowed = list(origins.values())
    blocked = "https://unapproved.example.invalid"
    assert blocked not in allowed
    seen = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(service_workers="block")

        def handle(route):
            url = route.request.url
            seen.append(url)
            u = urlsplit(url)
            origin = f"{u.scheme}://{u.netloc}"
            if url == ui + "/fixture":
                route.fulfill(status=200, headers={**headers, "Content-Type": "text/html"},
                    body="<html><body>ARC CSP fixture</body></html>")
            elif origin in allowed and u.path == "/probe":
                route.fulfill(status=200, headers={"Access-Control-Allow-Origin": ui,
                    "Content-Type": "text/plain"}, body="fixture-ok")
            else:
                route.abort()

        context.route("**/*", handle)
        page = context.new_page()
        page.goto(ui + "/fixture")
        result = page.evaluate("""async ({origins, blocked}) => {
            const violations = [];
            document.addEventListener('securitypolicyviolation',
                e => violations.push([e.effectiveDirective,e.blockedURI]));
            const probe = async url => {
                try { const r = await fetch(url + '/probe'); return await r.text(); }
                catch (_) { return 'blocked'; }
            };
            const allowed = await Promise.all(origins.map(probe));
            const denied = await probe(blocked);
            await new Promise(resolve => setTimeout(resolve,100));
            return {allowed, denied, violations};
        }""", dict(origins=allowed, blocked=blocked))
        assert result["allowed"] == ["fixture-ok"] * len(allowed), result
        assert result["denied"] == "blocked"
        assert any(d == "connect-src" and u.startswith(blocked)
                   for d, u in result["violations"]), result
        assert not any(u.startswith(blocked) for u in seen), seen
        assert all(origin + "/probe" in seen for origin in allowed)
        context.close()
        browser.close()
    print("ARC_STAGING_CHROMIUM_CSP_ENFORCED")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
