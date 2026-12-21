"""تبدیل HTML گزارش گفت‌وگو به PDF با کیت حسابیکس، بدون دسترسی شبکه یا فایل بیرونی."""
from __future__ import annotations

import base64
import logging
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

from app.services.ai.ai_attachment_service import MAX_FILE_BYTES
from app.services.ai.ai_chat_report_kit import apply_report_kit, load_kit_css

logger = logging.getLogger(__name__)

MAX_HTML_BYTES = 1_500_000
MAX_ASSET_BYTES = 2_000_000
MAX_DATA_URI_CHARS = 2_800_000
MAX_PDF_PAGES = 40
RENDER_TIMEOUT_SEC = 45

_HTML_SUFFIXES = {".html", ".htm"}
_ASSET_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".css"}
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
_DATA_URI_PREFIXES = (
    "data:image/png",
    "data:image/jpeg",
    "data:image/jpg",
    "data:image/webp",
    "data:image/gif",
    "data:image/svg+xml",
    "data:font/",
    "data:application/font",
    "data:application/x-font",
    "data:application/vnd.ms-fontobject",
)
_FONT_FACES = (
    ("YekanBakhFaNum-Light.ttf", 300),
    ("YekanBakhFaNum-Regular.ttf", 400),
    ("YekanBakhFaNum-SemiBold.ttf", 600),
    ("YekanBakhFaNum-Bold.ttf", 700),
    ("YekanBakhFaNum-ExtraBold.ttf", 800),
    ("YekanBakhFaNum-Black.ttf", 900),
)

_BLOCK_PAIR_RE = re.compile(
    r"<(script|iframe|object|embed|applet|form|frameset|frame|noscript)\b[^>]*>.*?</\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
_BLOCK_OPEN_RE = re.compile(
    r"<(script|iframe|object|embed|applet|form|frameset|frame|noscript|base|link)\b[^>]*/?>",
    re.IGNORECASE,
)
_META_REFRESH_RE = re.compile(
    r"<meta\b[^>]*http-equiv\s*=\s*['\"]?\s*refresh\b[^>]*>",
    re.IGNORECASE,
)
_EVENT_ATTR_RE = re.compile(
    r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)",
    re.IGNORECASE,
)
_DANGEROUS_URL_ATTR_RE = re.compile(
    r"""\s+(href|src|xlink:href|action|formaction|poster)\s*=\s*(['"])\s*(?:javascript|vbscript|data\s*:\s*text/html)[^'"]*\2""",
    re.IGNORECASE,
)
_CSS_IMPORT_RE = re.compile(r"@import\b[^;]*;?", re.IGNORECASE)
_CSS_URL_RE = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE)
_SRC_ATTR_RE = re.compile(
    r"""\s(src|href|xlink:href|poster)\s*=\s*(['"])(.*?)\2""",
    re.IGNORECASE,
)
_HEAD_OPEN_RE = re.compile(r"<head\b[^>]*>", re.IGNORECASE)
_HEAD_CLOSE_RE = re.compile(r"</head\s*>", re.IGNORECASE)
_HTML_OPEN_RE = re.compile(r"<html\b[^>]*>", re.IGNORECASE)


class ChatPdfError(ValueError):
    """خطای قابل برگشت به ابزار گفت‌وگو."""


def api_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _font_candidates() -> list[Path]:
    root = api_root()
    return [
        root / "assets" / "fonts",
        root.parent / "hesabixUI" / "hesabix_ui" / "assets" / "fonts",
    ]


def _first_font(names: tuple[str, ...]) -> Optional[Path]:
    for folder in _font_candidates():
        for name in names:
            path = folder / name
            if path.is_file():
                return path
    return None


def _font_data_uri(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:font/ttf;base64,{encoded}"


def load_report_fonts() -> dict[str, Path]:
    regular = _first_font(("YekanBakhFaNum-Regular.ttf", "Vazirmatn-Regular.ttf"))
    bold = _first_font(("YekanBakhFaNum-Bold.ttf", "Vazirmatn-Bold.ttf"))
    vazir = _first_font(("Vazirmatn-Regular.ttf",))
    vazir_bold = _first_font(("Vazirmatn-Bold.ttf",))
    if regular is None:
        raise ChatPdfError("PDF_FONT_UNAVAILABLE")
    fonts = {"regular": regular, "bold": bold or regular}
    if vazir is not None:
        fonts["vazir"] = vazir
        fonts["vazir_bold"] = vazir_bold or vazir
    return fonts


def report_font_css() -> str:
    fonts = load_report_fonts()
    faces: list[str] = []
    loaded_weights: set[int] = set()
    for filename, weight in _FONT_FACES:
        path = _first_font((filename,))
        if path is None:
            continue
        loaded_weights.add(weight)
        faces.append(
            '@font-face{font-family:"YekanBakhFaNum";src:url("%s") format("truetype");'
            "font-weight:%s;font-style:normal;}" % (_font_data_uri(path), weight)
        )
    if 400 not in loaded_weights:
        faces.append(
            '@font-face{font-family:"YekanBakhFaNum";src:url("%s") format("truetype");'
            "font-weight:400;font-style:normal;}" % _font_data_uri(fonts["regular"])
        )
    if 700 not in loaded_weights:
        faces.append(
            '@font-face{font-family:"YekanBakhFaNum";src:url("%s") format("truetype");'
            "font-weight:700;font-style:normal;}" % _font_data_uri(fonts["bold"])
        )
    regular = _font_data_uri(fonts["regular"])
    bold = _font_data_uri(fonts["bold"])
    faces.extend(
        [
            '@font-face{font-family:"Tahoma";src:url("%s") format("truetype");font-weight:400;font-style:normal;}'
            % regular,
            '@font-face{font-family:"Tahoma";src:url("%s") format("truetype");font-weight:700;font-style:normal;}'
            % bold,
            '@font-face{font-family:"Segoe UI";src:url("%s") format("truetype");font-weight:400;font-style:normal;}'
            % regular,
            '@font-face{font-family:"Segoe UI";src:url("%s") format("truetype");font-weight:700;font-style:normal;}'
            % bold,
        ]
    )
    if "vazir" in fonts:
        faces.append(
            '@font-face{font-family:"Vazirmatn";src:url("%s") format("truetype");font-weight:400;font-style:normal;}'
            % _font_data_uri(fonts["vazir"])
        )
        faces.append(
            '@font-face{font-family:"Vazirmatn";src:url("%s") format("truetype");font-weight:700;font-style:normal;}'
            % _font_data_uri(fonts["vazir_bold"])
        )
    faces.append('html,body{font-family:"YekanBakhFaNum","Vazirmatn",sans-serif;}')
    return "".join(faces)


def report_kit_css() -> str:
    try:
        return load_kit_css()
    except FileNotFoundError as exc:
        raise ChatPdfError(str(exc)) from exc


def sanitize_report_html(markup: str) -> str:
    text = markup or ""
    text = _BLOCK_PAIR_RE.sub("", text)
    text = _BLOCK_OPEN_RE.sub("", text)
    text = _META_REFRESH_RE.sub("", text)
    text = _EVENT_ATTR_RE.sub("", text)
    text = _DANGEROUS_URL_ATTR_RE.sub("", text)
    text = _CSS_IMPORT_RE.sub("", text)
    return text


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _safe_data_uri(raw: str) -> bool:
    lowered = raw[:80].lower().replace(" ", "")
    return len(raw) <= MAX_DATA_URI_CHARS and lowered.startswith(_DATA_URI_PREFIXES)


def _local_asset_path(raw: str, allowed_root: Path) -> Optional[Path]:
    value = (raw or "").strip()
    if not value or value.startswith("#"):
        return None
    parsed = urlsplit(value)
    if parsed.scheme in {"http", "https", "javascript", "vbscript", "data"}:
        return None
    if parsed.scheme == "file":
        path = Path(url2pathname(unquote(parsed.path))).resolve()
    elif parsed.scheme:
        return None
    else:
        path = (allowed_root / unquote(parsed.path)).resolve()
    if not _is_within(path, allowed_root) or not path.is_file():
        return None
    if path.suffix.lower() not in _ASSET_SUFFIXES:
        return None
    size = path.stat().st_size
    if size <= 0 or size > MAX_ASSET_BYTES:
        return None
    return path


def _file_data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def isolate_report_assets(markup: str, allowed_root: Path) -> str:
    """لینک شبکه و فایل بیرون از گزارش را حذف می‌کند و فایل مجاز را data URI می‌کند."""
    root = Path(allowed_root).resolve()

    def replace_attr(match: re.Match[str]) -> str:
        attr, quote, value = match.group(1), match.group(2), match.group(3)
        raw = value.strip()
        if raw.startswith("data:"):
            return match.group(0) if _safe_data_uri(raw) else ""
        if raw.startswith("#"):
            return match.group(0)
        path = _local_asset_path(raw, root)
        if path is None or path.suffix.lower() not in _IMAGE_SUFFIXES:
            return ""
        return f" {attr}={quote}{_file_data_uri(path)}{quote}"

    def replace_css_url(match: re.Match[str]) -> str:
        raw = (match.group(2) or "").strip()
        if raw.startswith("data:"):
            return match.group(0) if _safe_data_uri(raw) else "url()"
        path = _local_asset_path(raw, root)
        if path is None:
            return "url()"
        return f'url("{_file_data_uri(path)}")'

    text = _SRC_ATTR_RE.sub(replace_attr, markup or "")
    return _CSS_URL_RE.sub(replace_css_url, text)


def prepare_report_html(markup: str, allowed_root: Path) -> str:
    cleaned = sanitize_report_html(markup)
    isolated = isolate_report_assets(cleaned, allowed_root)
    designed = apply_report_kit(isolated)
    css = "<style id='hx-report-base'>" + report_font_css() + report_kit_css() + "</style>"
    if _HEAD_OPEN_RE.search(designed):
        return _HEAD_OPEN_RE.sub(lambda match: match.group(0) + css, designed, count=1)
    if _HEAD_CLOSE_RE.search(designed):
        return _HEAD_CLOSE_RE.sub(css + "</head>", designed, count=1)
    if _HTML_OPEN_RE.search(designed):
        return _HTML_OPEN_RE.sub(lambda match: match.group(0) + "<head>" + css + "</head>", designed, count=1)
    return "<!DOCTYPE html><html lang='fa' dir='rtl'><head><meta charset='utf-8'>" + css + "</head><body>" + designed + "</body></html>"


def inject_report_fonts(markup: str) -> str:
    """سازگاری با مسیر قبلی: فونت و کیت را بدون ریشه فایل تزریق می‌کند."""
    return prepare_report_html(markup, api_root() / "assets" / "report-kit")


def resolve_report_html(out_dir: Path, filename: str) -> Path:
    from app.services.ai.ai_chat_workspace_files import safe_output_filename

    safe = safe_output_filename(filename)
    if not safe or Path(safe).suffix.lower() not in _HTML_SUFFIXES:
        raise ChatPdfError("INVALID_HTML_FILENAME")
    root = Path(out_dir).resolve()
    path = (root / safe).resolve()
    if not _is_within(path, root) or path.parent != root:
        raise ChatPdfError("HTML_OUTSIDE_SESSION")
    if not path.is_file():
        raise ChatPdfError("HTML_NOT_FOUND")
    size = path.stat().st_size
    if size <= 0:
        raise ChatPdfError("EMPTY_HTML")
    if size > MAX_HTML_BYTES:
        raise ChatPdfError("HTML_TOO_LARGE")
    return path


class RestrictedReportFetcher:
    """فقط data URI مجاز و فایل داخل پوشه out همان گزارش."""

    _fail_on_errors = False

    def __init__(self, allowed_root: Path):
        from weasyprint import URLFetcher

        self.allowed_root = Path(allowed_root).resolve()
        self._data_fetcher = URLFetcher(allowed_protocols=["data"], allow_redirects=False)

    def __call__(self, url: str):
        from weasyprint.urls import URLFetcherResponse

        raw = str(url or "")
        scheme = urlsplit(raw).scheme.lower()
        if scheme == "data":
            lowered = raw[:80].lower().replace(" ", "")
            if len(raw) > MAX_DATA_URI_CHARS or not lowered.startswith(_DATA_URI_PREFIXES):
                raise ValueError("DATA_URI_BLOCKED")
            return self._data_fetcher.fetch(raw)
        if scheme != "file":
            raise ValueError("REMOTE_FETCH_BLOCKED")
        parsed = urlsplit(raw)
        path = Path(url2pathname(unquote(parsed.path))).resolve()
        if not _is_within(path, self.allowed_root):
            raise ValueError("FILE_OUTSIDE_REPORT")
        if path.suffix.lower() not in _ASSET_SUFFIXES or not path.is_file():
            raise ValueError("FILE_TYPE_BLOCKED")
        size = path.stat().st_size
        if size <= 0 or size > MAX_ASSET_BYTES:
            raise ValueError("FILE_TOO_LARGE")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return URLFetcherResponse(raw, BytesIO(path.read_bytes()), {"Content-Type": mime})


def find_chromium() -> Optional[Path]:
    configured = (os.environ.get("HESABIX_CHROMIUM") or "").strip()
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured))
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    candidates.extend(
        [
            Path("/usr/local/bin/chromium"),
            Path("/usr/bin/chromium"),
            Path("/usr/bin/google-chrome"),
            Path("/usr/bin/google-chrome-stable"),
            Path("/opt/hesabix/chromium/chrome"),
        ]
    )
    cache = Path.home() / ".cache" / "ms-playwright"
    if cache.is_dir():
        candidates.extend(sorted(cache.glob("chromium-*/chrome-linux*/chrome"), reverse=True))
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return path
    return None


def _pdf_page_count(data: bytes) -> int:
    from pypdf import PdfReader

    return len(PdfReader(BytesIO(data)).pages)


def _write_checked_pdf(target: Path, data: bytes) -> bytes:
    if not data.startswith(b"%PDF"):
        target.unlink(missing_ok=True)
        raise ChatPdfError("PDF_BUILD_FAILED")
    if _pdf_page_count(data) > MAX_PDF_PAGES:
        target.unlink(missing_ok=True)
        raise ChatPdfError("PDF_TOO_MANY_PAGES")
    if len(data) > MAX_FILE_BYTES:
        target.unlink(missing_ok=True)
        raise ChatPdfError("CHAT_FILE_TOO_LARGE")
    target.write_bytes(data)
    return data


def _render_with_weasyprint(prepared: str, pdf_path: Path, allowed_root: Path) -> bytes:
    try:
        from weasyprint import HTML
    except Exception as exc:
        raise ChatPdfError("PDF_BUILD_UNAVAILABLE") from exc
    document = HTML(
        string=prepared,
        base_url=Path(allowed_root).resolve().as_uri() + "/",
        url_fetcher=RestrictedReportFetcher(allowed_root),
    ).render()
    if len(document.pages) > MAX_PDF_PAGES:
        raise ChatPdfError("PDF_TOO_MANY_PAGES")
    buffer = BytesIO()
    document.write_pdf(buffer)
    return _write_checked_pdf(Path(pdf_path), buffer.getvalue())


def _render_with_chromium(prepared: str, pdf_path: Path, chromium: Path) -> bytes:
    target = Path(pdf_path).resolve()
    with tempfile.TemporaryDirectory(prefix="hx-chat-pdf-") as tmp:
        work = Path(tmp)
        html_path = work / "report.html"
        out_pdf = work / "report.pdf"
        profile = work / "profile"
        profile.mkdir()
        html_path.write_text(prepared, encoding="utf-8")
        command = [
            str(chromium),
            "--headless=new",
            "--disable-gpu",
            "--disable-javascript",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-sync",
            "--disable-translate",
            "--metrics-recording-only",
            "--mute-audio",
            "--hide-scrollbars",
            "--no-pdf-header-footer",
            "--print-to-pdf-no-header",
            f"--user-data-dir={profile}",
            "--proxy-server=http://127.0.0.1:9",
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
            f"--print-to-pdf={out_pdf}",
            html_path.as_uri(),
        ]
        try:
            completed = subprocess.run(
                command,
                cwd=str(work),
                capture_output=True,
                timeout=max(10, RENDER_TIMEOUT_SEC - 5),
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ChatPdfError("PDF_RENDER_TIMEOUT") from exc
        if completed.returncode != 0 or not out_pdf.is_file():
            detail = (completed.stderr or b"").decode("utf-8", errors="replace").strip().splitlines()
            logger.warning("Chromium chat PDF failed: %s", detail[-1] if detail else completed.returncode)
            raise ChatPdfError("PDF_BUILD_FAILED")
        return _write_checked_pdf(target, out_pdf.read_bytes())


def render_html_file_to_pdf(html_path: Path, pdf_path: Path, allowed_root: Path) -> bytes:
    html_file = Path(html_path).resolve()
    root = Path(allowed_root).resolve()
    if not _is_within(html_file, root) or html_file.suffix.lower() not in _HTML_SUFFIXES:
        raise ChatPdfError("HTML_OUTSIDE_SESSION")
    markup = html_file.read_text(encoding="utf-8")
    if not markup.strip():
        raise ChatPdfError("EMPTY_HTML")
    prepared = prepare_report_html(markup, root)
    engine = (os.environ.get("HESABIX_PDF_ENGINE") or "").strip().lower()
    chromium = None if engine == "weasyprint" else find_chromium()
    if engine == "chromium" and chromium is None:
        raise ChatPdfError("PDF_BUILD_UNAVAILABLE")
    if chromium is not None:
        try:
            return _render_with_chromium(prepared, Path(pdf_path), chromium)
        except ChatPdfError as exc:
            if str(exc) in {"PDF_TOO_MANY_PAGES", "CHAT_FILE_TOO_LARGE", "PDF_RENDER_TIMEOUT"}:
                raise
            logger.warning("Chromium render failed, falling back to WeasyPrint: %s", exc)
    return _render_with_weasyprint(prepared, Path(pdf_path), root)


def render_html_file_to_pdf_with_timeout(
    html_path: Path,
    pdf_path: Path,
    allowed_root: Path,
    *,
    timeout: int = RENDER_TIMEOUT_SEC,
) -> bytes:
    command = [
        sys.executable,
        "-m",
        "app.services.ai.ai_chat_html_pdf",
        str(Path(html_path).resolve()),
        str(Path(pdf_path).resolve()),
        str(Path(allowed_root).resolve()),
    ]
    env = os.environ.copy()
    root = str(api_root())
    env["PYTHONPATH"] = root + os.pathsep + env.get("PYTHONPATH", "")
    try:
        completed = subprocess.run(
            command,
            cwd=root,
            env=env,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        Path(pdf_path).unlink(missing_ok=True)
        raise ChatPdfError("PDF_RENDER_TIMEOUT") from exc
    if completed.returncode != 0:
        Path(pdf_path).unlink(missing_ok=True)
        detail = (completed.stderr or b"").decode("utf-8", errors="replace").strip().splitlines()
        code = "PDF_BUILD_FAILED"
        for line in reversed(detail):
            if line.startswith("CHATPDF:"):
                code = line.split(":", 1)[1] or code
                break
        if code != "PDF_BUILD_FAILED":
            raise ChatPdfError(code)
        logger.warning("Chat PDF render failed: %s", detail[-1] if detail else code)
        raise ChatPdfError("PDF_BUILD_FAILED")
    data = Path(pdf_path).read_bytes()
    if not data.startswith(b"%PDF") or len(data) > MAX_FILE_BYTES:
        Path(pdf_path).unlink(missing_ok=True)
        raise ChatPdfError("PDF_BUILD_FAILED")
    return data


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 3:
        print("CHATPDF:PDF_BUILD_FAILED", file=sys.stderr)
        return 2
    try:
        render_html_file_to_pdf(Path(args[0]), Path(args[1]), Path(args[2]))
    except ChatPdfError as exc:
        print(f"CHATPDF:{exc}", file=sys.stderr)
        return 1
    except Exception:
        logger.exception("Chat PDF child render failed")
        print("CHATPDF:PDF_BUILD_FAILED", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
