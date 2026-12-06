"""Finalize or verify a local staging web artifact; never deploy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit

PRODUCTION_HINT = re.compile(
    r'<link\b[^>]*\brel=["\x27](?:preconnect|dns-prefetch)["\x27][^>]*'
    r'\bhref=["\x27]https://tamastore\.ir["\x27][^>]*>', re.I)
HEADERS = {
    "Cache-Control": "no-store, max-age=0",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
    "X-DNS-Prefetch-Control": "off",
}
CONFIG = {
    "git": {"deploymentEnabled": False},
    "routes": [
        {"src": "/(.*)", "headers": HEADERS, "continue": True},
        {"src": "/(?:api|ws|__arc)(?:/.*)?", "status": 404},
        {"handle": "filesystem"},
        # Missing asset files must not return HTML under a script/image URL.
        {"src": "/(?:assets|canvaskit|fonts|icons)(?:/.*)?", "status": 404},
        {"src": "/.*\\.[^/]+", "status": 404},
        {"src": "/(.*)", "dest": "/index.html"},
    ],
}


def approved_origins(env=None):
    env = os.environ if env is None else env
    origins = {}
    for role in ("ui", "api", "edge"):
        value = env.get("ARC_STAGING_" + role.upper() + "_ORIGIN", "")
        if not re.fullmatch(r"https://[a-z0-9.-]+(?::[1-9][0-9]{0,4})?", value):
            raise ValueError("Explicit canonical HTTPS staging origin required")
        uri = urlsplit(value)
        host = uri.hostname or ""
        if (len(host) > 253 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                                       for label in host.split("."))
                or uri.port == 443 or uri.port == 0
                or host == "tamastore.ir" or host.endswith(".tamastore.ir")
                or host in {"arc-api-black.vercel.app", "arc-api-baapar1101s-projects.vercel.app",
                            "arc-crm-baapar1101s-projects.vercel.app"}
                or uri.netloc != host + (f":{uri.port}" if uri.port else "")):
            raise ValueError("Invalid or shared staging origin")
        origins[role] = value
    if len(set(origins.values())) != 3:
        raise ValueError("Separate staging origins required")
    return origins


def hosting_config(origins):
    # Existing Flutter HTML contains inline bootstrap/splash code and styles.
    # Allow those and Wasm, but do not allow arbitrary JS eval or remote scripts.
    # Explicit wss sources are necessary; HTTPS alone is not portable for WS.
    api, edge = origins["api"], origins["edge"]
    ws = [origin.replace("https://", "wss://", 1) for origin in (api, edge)]
    policy = "; ".join([
        "default-src 'none'",
        "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'",
        "style-src 'self' 'unsafe-inline'",
        f"connect-src 'self' {api} {edge} {' '.join(ws)}",
        f"img-src 'self' data: blob: {api} {edge}",
        "font-src 'self' data: blob:",
        f"media-src 'self' data: blob: {api} {edge}",
        "worker-src 'self' blob:",
        "manifest-src 'self'",
        "object-src 'none'",
        "frame-src 'none'",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'none'",
    ])
    config = json.loads(json.dumps(CONFIG))
    config["routes"][0]["headers"]["Content-Security-Policy"] = policy
    return config


def validate_tree(root):
    """Refuse links and special files before any artifact read or write."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Regular staging output directory required")
    for p in root.rglob("*"):
        info = p.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Link or special file in staging artifact")


def inventory(root):
    validate_tree(root)
    files = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p == root / "arc-release.json":
            continue
        digest = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        files[p.relative_to(root).as_posix()] = digest.hexdigest()
    return files


def check_files(root):
    for name in ("index.html", "main.dart.js", "flutter_bootstrap.js"):
        p = root / name
        if not p.is_file() or not p.stat().st_size:
            raise ValueError("Missing required staging asset")
    if "https://tamastore.ir" in (root / "index.html").read_text(encoding="utf-8"):
        raise ValueError("Production URL in staging HTML")


def receipt(root, sha):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Full source SHA required")
    return {"schema": "arc-staging-build-v3", "source_sha": sha,
            "target": "staging-preview", "production_ready": False,
            "approved_origins": approved_origins(),
            "files_sha256": inventory(root)}


def finalize(root, sha):
    validate_tree(root)
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Full source SHA required")
    config = hosting_config(approved_origins())
    for name in ("index.html", "main.dart.js", "flutter_bootstrap.js"):
        if not (root / name).is_file() or not (root / name).stat().st_size:
            raise ValueError("Missing required staging asset")
    html = root / "index.html"
    original = html.read_text(encoding="utf-8")
    # Staging only. The tracked production HTML is never modified.
    cleaned = PRODUCTION_HINT.sub("", original)
    if "https://tamastore.ir" in cleaned:
        raise ValueError("Unreviewed production URL in staging HTML")
    html.write_text(cleaned, encoding="utf-8")
    check_files(root)
    (root / "vercel.json").write_text(json.dumps(config, indent=2) + "\n")
    (root / "arc-release.json").write_text(
        json.dumps(receipt(root, sha), sort_keys=True) + "\n")
    verify(root, sha)


def verify(root, sha):
    validate_tree(root)
    check_files(root)
    if json.loads((root / "vercel.json").read_text()) != hosting_config(approved_origins()):
        raise ValueError("Unexpected staging hosting configuration")
    if json.loads((root / "arc-release.json").read_text()) != receipt(root, sha):
        raise ValueError("Staging artifact identity or file digest mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("finalize", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    {"finalize": finalize, "verify": verify}[args.mode](args.directory, args.sha)
    print("ARC_STAGING_ARTIFACT_VERIFIED")


if __name__ == "__main__":
    main()
