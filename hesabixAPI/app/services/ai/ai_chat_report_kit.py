"""کیت ظاهری گزارش PDF گفت‌وگو: جلد، جدول، نمودار و نشان حسابیکس."""
from __future__ import annotations

import base64
import html
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional

_KIT_DIR_NAME = "report-kit"
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_BODY_RE = re.compile(r"<body\b[^>]*>(.*)</body\s*>", re.IGNORECASE | re.DOTALL)
_H1_RE = re.compile(r"<h1\b[^>]*>(.*?)</h1\s*>", re.IGNORECASE | re.DOTALL)
_TITLE_RE = re.compile(r"<title\b[^>]*>(.*?)</title\s*>", re.IGNORECASE | re.DOTALL)
_P_RE = re.compile(r"<p\b[^>]*>(.*?)</p\s*>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table\s*>", re.IGNORECASE | re.DOTALL)
_HAS_COVER_RE = re.compile(r"""class\s*=\s*['"][^'"]*\bhx-cover\b""", re.IGNORECASE)
_HAS_CHART_RE = re.compile(r"""\bdata-chart\s*=""", re.IGNORECASE)
_HAS_SVG_RE = re.compile(r"<svg\b", re.IGNORECASE)
_STYLE_RE = re.compile(r"<style\b[^>]*>.*?</style\s*>", re.IGNORECASE | re.DOTALL)
_MAX_CHART_POINTS = 12
_CHART_COLORS = ("#001870", "#0EA5E9", "#F97316", "#5b6472")


def api_root() -> Path:
    return Path(__file__).resolve().parents[3]


def kit_dir() -> Path:
    return api_root() / "assets" / _KIT_DIR_NAME


def load_kit_css() -> str:
    path = kit_dir() / "report.css"
    if not path.is_file():
        raise FileNotFoundError("REPORT_KIT_CSS_MISSING")
    return path.read_text(encoding="utf-8")


def logo_data_uri() -> str:
    path = kit_dir() / "hesabix-mark.png"
    if not path.is_file():
        raise FileNotFoundError("REPORT_KIT_LOGO_MISSING")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _plain_text(markup: str) -> str:
    text = _TAG_RE.sub(" ", markup or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _fa_number(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        raw = f"{int(round(value)):,}"
    else:
        raw = f"{value:,.1f}"
    return raw.replace(",", "٬").translate(_FA_DIGITS)


def parse_report_number(raw: str) -> Optional[float]:
    text = html.unescape(raw or "").translate(_EN_DIGITS)
    text = text.replace("٬", "").replace(",", "").replace(" ", "").replace("\u200c", "")
    text = re.sub(r"[^\d.\-]", "", text)
    if not text or text in {".", "-", "-."}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def render_chart_svg(kind: str, labels: list[str], values: list[float], title: str = "") -> str:
    points = list(zip(labels[:_MAX_CHART_POINTS], values[:_MAX_CHART_POINTS]))
    if len(points) < 2:
        return ""
    width, height = 680, 188
    left, right, top, bottom = 18, 18, 22, 12
    plot_w = width - left - right
    plot_h = height - top - bottom
    peak = max(abs(value) for _, value in points) or 1.0
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
    ]
    baseline = top + plot_h
    parts.append(
        f'<line x1="{left}" y1="{baseline}" x2="{width - right}" y2="{baseline}" stroke="#d9d4c8" stroke-width="1"/>'
    )
    captions: list[str] = []
    if kind == "line":
        coords = []
        step = plot_w / max(len(points) - 1, 1)
        for index, (label, value) in enumerate(points):
            x = width - right - index * step
            y = baseline - (abs(value) / peak) * (plot_h - 8)
            coords.append((x, y, label, value))
        path = " ".join(
            f"{'M' if index == 0 else 'L'}{x:.1f},{y:.1f}" for index, (x, y, _, _) in enumerate(coords)
        )
        parts.append(f'<path d="{path}" fill="none" stroke="#001870" stroke-width="2.4"/>')
        for x, y, label, value in coords:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="#0EA5E9"/>')
            captions.append(
                "<span><b>" + html.escape(_fa_number(value)) + "</b>" + html.escape(label) + "</span>"
            )
    else:
        gap = 10
        bar_w = max(12.0, (plot_w - gap * (len(points) + 1)) / len(points))
        for index, (label, value) in enumerate(points):
            bar_h = (abs(value) / peak) * (plot_h - 8)
            x = width - right - gap - (index + 1) * bar_w - index * gap
            y = baseline - bar_h
            color = _CHART_COLORS[index % len(_CHART_COLORS)]
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" fill="{color}"/>'
            )
            captions.append(
                "<span><b>" + html.escape(_fa_number(value)) + "</b>" + html.escape(label) + "</span>"
            )
    parts.append("</svg>")
    heading = f"<figcaption>{html.escape(title)}</figcaption>" if title else ""
    labels = '<div class="hx-chart__labels">' + "".join(captions) + "</div>"
    return heading + "".join(parts) + labels


class _ChartPlaceholderParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self._skip_depth = 0
        self._chart_tag = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        raw = self.get_starttag_text() or f"<{tag}>"
        if self._skip_depth:
            self._skip_depth += 1
            return
        attr_map = {key.lower(): (value or "") for key, value in attrs}
        kind = attr_map.get("data-chart", "").strip().lower()
        if kind in {"bar", "line"} and tag in {"figure", "div", "section"}:
            labels = [item.strip() for item in attr_map.get("data-labels", "").split("|") if item.strip()]
            values = [parse_report_number(item) for item in attr_map.get("data-values", "").split("|")]
            numeric = [item for item in values if item is not None]
            title = attr_map.get("data-title", "").strip()
            svg = ""
            if len(labels) == len(numeric) and len(labels) >= 2:
                svg = render_chart_svg(kind, labels, numeric, title)
            self.parts.append(f'<figure class="hx-chart">{svg}</figure>' if svg else "")
            self._skip_depth = 1
            self._chart_tag = tag
            return
        self.parts.append(raw)

    def handle_endtag(self, tag: str) -> None:
        if self._skip_depth:
            self._skip_depth -= 1
            if self._skip_depth == 0:
                self._chart_tag = ""
            return
        self.parts.append(f"</{tag}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if self._skip_depth:
            return
        self.parts.append(self.get_starttag_text() or f"<{tag} />")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)

    def handle_entityref(self, name: str) -> None:
        if not self._skip_depth:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self._skip_depth:
            self.parts.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(f"<!--{data}-->")


def expand_chart_placeholders(markup: str) -> str:
    if not _HAS_CHART_RE.search(markup or ""):
        return markup
    parser = _ChartPlaceholderParser()
    parser.feed(markup)
    parser.close()
    return "".join(parser.parts)


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] = []
        self._cell: list[str] = []
        self._in_cell = False
        self._table_depth = 0
        self.done = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if self.done:
            return
        if tag == "table":
            self._table_depth += 1
        elif self._table_depth == 1 and tag == "tr":
            self._row = []
        elif self._table_depth == 1 and tag in {"td", "th"}:
            self._in_cell = True
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if self.done:
            return
        if tag in {"td", "th"} and self._in_cell:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._in_cell = False
        elif tag == "tr" and self._table_depth == 1 and self._row:
            self.rows.append(self._row)
        elif tag == "table" and self._table_depth:
            self._table_depth -= 1
            if self._table_depth == 0:
                self.done = True

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell.append(data)


def _chart_from_table(table_html: str) -> str:
    parser = _TableParser()
    parser.feed(table_html)
    parser.close()
    rows = [row for row in parser.rows if len(row) >= 2]
    if len(rows) < 3:
        return ""
    body = rows[1:] if parse_report_number(rows[0][1]) is None else rows
    labels: list[str] = []
    values: list[float] = []
    for row in body:
        number = parse_report_number(row[1])
        label = row[0].strip()
        if number is None or not label:
            return ""
        labels.append(label)
        values.append(number)
    if len(labels) < 2:
        return ""
    svg = render_chart_svg("bar", labels, values, "")
    return f'<figure class="hx-chart">{svg}</figure>' if svg else ""


def maybe_add_table_chart(markup: str) -> str:
    if _HAS_CHART_RE.search(markup or "") or _HAS_SVG_RE.search(markup or ""):
        return markup
    match = _TABLE_RE.search(markup or "")
    if not match:
        return markup
    chart = _chart_from_table(match.group(0))
    if not chart:
        return markup
    return markup[: match.end()] + chart + markup[match.end() :]


def _extract_title(markup: str) -> str:
    for pattern in (_H1_RE, _TITLE_RE):
        match = pattern.search(markup or "")
        if match:
            title = _plain_text(match.group(1))
            if title:
                return title[:120]
    return "گزارش حسابیکس"


def _extract_lead(markup: str) -> str:
    match = _P_RE.search(markup or "")
    if not match:
        return "گزارش تهیه‌شده از داده‌های همین گفت‌وگو."
    lead = _plain_text(match.group(1))
    return (lead[:220] if lead else "گزارش تهیه‌شده از داده‌های همین گفت‌وگو.")


def _body_inner(markup: str) -> str:
    match = _BODY_RE.search(markup or "")
    if match:
        return match.group(1).strip()
    return (markup or "").strip()


def wrap_report_chrome(markup: str) -> str:
    if _HAS_COVER_RE.search(markup or ""):
        return markup
    title = html.escape(_extract_title(markup))
    lead = html.escape(_extract_lead(markup))
    logo = logo_data_uri()
    inner = _body_inner(markup)
    styles = "".join(_STYLE_RE.findall(markup or ""))
    return (
        "<!DOCTYPE html><html lang='fa' dir='rtl'><head><meta charset='utf-8'>"
        f"<title>{title}</title>{styles}</head><body>"
        "<article class='hx-page hx-cover'>"
        "<div class='hx-cover__top'><span>حسابیکس</span><span>گزارش</span></div>"
        "<div class='hx-cover__brand'>"
        f"<img class='hx-mark' src='{logo}' alt='حسابیکس'>"
        "<p class='hx-kicker'>گزارش</p>"
        f"<h1>{title}</h1>"
        f"<p class='hx-cover__lead'>{lead}</p>"
        "</div>"
        "<div class='hx-cover__meta'>تهیه‌شده از داده‌های حسابیکس</div>"
        "<footer class='hx-folio'><span>حسابیکس</span><span>۱</span></footer>"
        "</article>"
        "<article class='hx-page hx-body'>"
        "<div class='hx-body__top'><span>حسابیکس</span><span>گزارش</span></div>"
        f"{inner}"
        "<footer class='hx-folio'><span>حسابیکس</span><span>گزارش</span></footer>"
        "</article></body></html>"
    )


def apply_report_kit(markup: str) -> str:
    text = expand_chart_placeholders(markup or "")
    text = maybe_add_table_chart(text)
    return wrap_report_chrome(text)
