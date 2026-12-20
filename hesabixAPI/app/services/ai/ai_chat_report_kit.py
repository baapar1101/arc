"""کمک‌های اختیاری گزارش PDF: نمودار، کارت شاخص و نشان حسابیکس."""
from __future__ import annotations

import base64
import html
import math
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional

_KIT_DIR_NAME = "report-kit"
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_HAS_CHART_RE = re.compile(r"""\bdata-chart\s*=""", re.IGNORECASE)
_KPI_TAG_RE = re.compile(
    r"<(div|section|article)\b([^>]*\bclass\s*=\s*['\"][^'\"]*(?<![\w-])hx-kpi(?![\w-])[^'\"]*['\"][^>]*)>(.*?)</\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
_ATTR_RE = re.compile(r"""([^\s=]+)\s*=\s*(['"])(.*?)\2""", re.IGNORECASE | re.DOTALL)
_TABLE_RE = re.compile(r"<table\b([^>]*)>(.*?)</table\s*>", re.IGNORECASE | re.DOTALL)
_TH_RE = re.compile(r"<th\b", re.IGNORECASE)
_CELL_RE = re.compile(r"<(td|th)\b([^>]*)>(.*?)</\1\s*>", re.IGNORECASE | re.DOTALL)
_KEEP_TEXT_RE = re.compile(
    r"^(?:"
    r"[-+]?[۰-۹٠-٩0-9](?:[۰-۹٠-٩0-9٬,.\s]*[۰-۹٠-٩0-9])?"
    r"|[۰-۹٠-٩0-9]{2,4}[/\-.][۰-۹٠-٩0-9]{1,2}[/\-.][۰-۹٠-٩0-9]{1,4}"
    r")(?:\s*(?:ریال|تومان|درصد|٪|%|نفر|عدد))?$"
)
_MARK_SRC_RE = re.compile(
    r"""(<img\b[^>]*\bsrc\s*=\s*['"])([^'"]*hesabix-mark(?:-white)?\.(?:png|svg))(['"])""",
    re.IGNORECASE,
)
_MAX_CHART_POINTS = 12
_CHART_COLORS = ("#001870", "#0EA5E9", "#F97316", "#5b6472", "#0f766e", "#7c3aed")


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


def _fa_number(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        raw = f"{int(round(value)):,}"
    else:
        raw = f"{value:,.1f}"
    return raw.replace(",", "٬").replace(".", "٫").translate(_FA_DIGITS)


def chart_scale(values: list[float]) -> tuple[float, str]:
    nonzero = [abs(value) for value in values if abs(value) > 0]
    if not nonzero:
        return 1.0, ""
    floor = min(nonzero)
    for scale, name in (
        (1_000_000_000.0, "میلیارد"),
        (1_000_000.0, "میلیون"),
        (1_000.0, "هزار"),
    ):
        if floor >= scale:
            return scale, name
    return 1.0, ""


def _fa_scaled(value: float, scale: float) -> str:
    scaled = value / scale if scale else value
    if abs(value) > 0 and abs(scaled) < 0.05:
        return _fa_number(scaled)
    if abs(scaled - round(scaled)) < 0.05:
        return _fa_number(round(scaled))
    return _fa_number(scaled)


def scale_note(scale: float, unit: str = "") -> str:
    if scale <= 1:
        return f"واحد: {unit}" if unit else ""
    note = f"اعداد ×{_fa_number(scale)}"
    return f"{note} {unit}".strip()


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


def _attrs(raw: str) -> dict[str, str]:
    return {match.group(1).lower(): html.unescape(match.group(3)) for match in _ATTR_RE.finditer(raw or "")}


def _chart_points(labels: list[str], values: list[float]) -> list[tuple[str, float]]:
    return list(zip(labels[:_MAX_CHART_POINTS], values[:_MAX_CHART_POINTS]))


def _use_horizontal_bars(points: list[tuple[str, float]]) -> bool:
    if len(points) > 6:
        return True
    return any(len(label) > 14 for label, _ in points)


def _chart_heading(title: str, scale: float, unit: str) -> str:
    note = scale_note(scale, unit)
    if not title and not note:
        return ""
    caption = html.escape(title) if title else ""
    if note:
        caption = (caption + " " if caption else "") + f"<small>{html.escape(note)}</small>"
    return f"<figcaption>{caption}</figcaption>"


def render_horizontal_bars(labels: list[str], values: list[float], title: str = "", unit: str = "") -> str:
    points = _chart_points(labels, values)
    if len(points) < 2:
        return ""
    peak = max(abs(value) for _, value in points) or 1.0
    scale, _scale_name = chart_scale([value for _, value in points])
    rows = []
    for index, (label, value) in enumerate(points):
        width = max(2.0, abs(value) / peak * 100)
        color = _CHART_COLORS[index % len(_CHART_COLORS)]
        rows.append(
            "<div class='hx-hbar'>"
            f"<span class='hx-hbar__label'>{html.escape(label)}</span>"
            f"<span class='hx-hbar__track'><i style='width:{width:.1f}%;background:{color}'></i></span>"
            f"<b>{html.escape(_fa_scaled(value, scale))}</b>"
            "</div>"
        )
    heading = _chart_heading(title, scale, unit)
    return heading + "<div class='hx-chart__hbars'>" + "".join(rows) + "</div>"


def render_pie_chart(labels: list[str], values: list[float], title: str = "", unit: str = "") -> str:
    points = [(label, abs(value)) for label, value in _chart_points(labels, values) if abs(value) > 0]
    if len(points) < 2:
        return ""
    total = sum(value for _, value in points) or 1.0
    cx, cy, radius = 90, 90, 78
    angle = -math.pi / 2
    slices = []
    legend = []
    for index, (label, value) in enumerate(points):
        sweep = (value / total) * math.pi * 2
        end = angle + sweep
        x1 = cx + radius * math.cos(angle)
        y1 = cy + radius * math.sin(angle)
        x2 = cx + radius * math.cos(end)
        y2 = cy + radius * math.sin(end)
        large = 1 if sweep > math.pi else 0
        color = _CHART_COLORS[index % len(_CHART_COLORS)]
        slices.append(
            f'<path d="M{cx},{cy} L{x1:.2f},{y1:.2f} A{radius},{radius} 0 {large} 1 {x2:.2f},{y2:.2f} Z" fill="{color}"/>'
        )
        percent = _fa_number(value / total * 100)
        legend.append(
            "<span>"
            f"<i style='background:{color}'></i>"
            f"{html.escape(label)} · {percent}٪"
            "</span>"
        )
        angle = end
    heading = _chart_heading(title, 1.0, unit)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" role="img">'
        + "".join(slices)
        + "</svg>"
    )
    return heading + "<div class='hx-chart__pie'>" + svg + "<div class='hx-chart__legend'>" + "".join(legend) + "</div></div>"


def render_chart_svg(kind: str, labels: list[str], values: list[float], title: str = "", unit: str = "") -> str:
    points = _chart_points(labels, values)
    if len(points) < 2:
        return ""
    if kind == "pie":
        return render_pie_chart(labels, values, title, unit)
    if kind == "bar" and _use_horizontal_bars(points):
        return render_horizontal_bars(labels, values, title, unit)
    width, height = 680, 188
    left, right, top, bottom = 18, 18, 22, 12
    plot_w = width - left - right
    plot_h = height - top - bottom
    peak = max(abs(value) for _, value in points) or 1.0
    scale, _scale_name = chart_scale([value for _, value in points])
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
                "<span><b>" + html.escape(_fa_scaled(value, scale)) + "</b>" + html.escape(label) + "</span>"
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
                "<span><b>" + html.escape(_fa_scaled(value, scale)) + "</b>" + html.escape(label) + "</span>"
            )
    parts.append("</svg>")
    heading = _chart_heading(title, scale, unit)
    labels_html = '<div class="hx-chart__labels">' + "".join(captions) + "</div>"
    return heading + "".join(parts) + labels_html


class _ChartPlaceholderParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self._skip_depth = 0
        self._original = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        raw = self.get_starttag_text() or f"<{tag}>"
        if self._skip_depth:
            self._skip_depth += 1
            self._original += raw
            return
        attr_map = {key.lower(): (value or "") for key, value in attrs}
        kind = attr_map.get("data-chart", "").strip().lower()
        if kind in {"bar", "line", "pie"} and tag in {"figure", "div", "section"}:
            labels = [item.strip() for item in attr_map.get("data-labels", "").split("|") if item.strip()]
            values = [parse_report_number(item) for item in attr_map.get("data-values", "").split("|")]
            numeric = [item for item in values if item is not None]
            title = attr_map.get("data-title", "").strip()
            unit = attr_map.get("data-unit", "").strip()
            drawn = ""
            if len(labels) == len(numeric) and len(labels) >= 2:
                drawn = render_chart_svg(kind, labels, numeric, title, unit)
            if drawn:
                self.parts.append(f'<figure class="hx-chart">{drawn}</figure>')
                self._skip_depth = 1
                self._original = raw
                return
        self.parts.append(raw)

    def handle_endtag(self, tag: str) -> None:
        if self._skip_depth:
            self._original += f"</{tag}>"
            self._skip_depth -= 1
            if self._skip_depth == 0:
                if not self.parts or not self.parts[-1].startswith('<figure class="hx-chart">'):
                    self.parts.append(self._original)
                self._original = ""
            return
        self.parts.append(f"</{tag}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        raw = self.get_starttag_text() or f"<{tag} />"
        if self._skip_depth:
            self._original += raw
            return
        self.parts.append(raw)

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            self._original += data
            return
        self.parts.append(data)

    def handle_entityref(self, name: str) -> None:
        text = f"&{name};"
        if self._skip_depth:
            self._original += text
            return
        self.parts.append(text)

    def handle_charref(self, name: str) -> None:
        text = f"&#{name};"
        if self._skip_depth:
            self._original += text
            return
        self.parts.append(text)

    def handle_comment(self, data: str) -> None:
        text = f"<!--{data}-->"
        if self._skip_depth:
            self._original += text
            return
        self.parts.append(text)


def expand_chart_placeholders(markup: str) -> str:
    if not _HAS_CHART_RE.search(markup or ""):
        return markup
    parser = _ChartPlaceholderParser()
    parser.feed(markup)
    parser.close()
    return "".join(parser.parts)


def expand_kpi_cards(markup: str) -> str:
    def replace(match: re.Match[str]) -> str:
        tag, attrs, inner = match.group(1), match.group(2), match.group(3)
        if re.sub(r"<[^>]+>", "", inner or "").strip():
            return match.group(0)
        data = _attrs(attrs)
        label = (data.get("data-label") or "").strip()
        value = (data.get("data-value") or "").strip()
        unit = (data.get("data-unit") or "").strip()
        if not label and not value:
            return match.group(0)
        number = parse_report_number(value)
        compact = value.translate(_EN_DIGITS).replace("٬", "").replace(",", "").replace(" ", "")
        if number is not None and re.fullmatch(r"-?\d+(?:\.\d+)?", compact or ""):
            scale, scale_name = chart_scale([number])
            if scale > 1:
                value = _fa_scaled(number, scale)
                unit = f"{scale_name} {unit}".strip()
            else:
                value = _fa_number(number)
        unit_html = f"<small>{html.escape(unit)}</small>" if unit else ""
        return (
            f"<{tag}{attrs}>"
            f"<span>{html.escape(label)}</span>"
            f"<strong>{html.escape(value)}</strong>"
            f"{unit_html}"
            f"</{tag}>"
        )

    return _KPI_TAG_RE.sub(replace, markup or "")


def mark_dense_tables(markup: str) -> str:
    def replace(match: re.Match[str]) -> str:
        attrs, inner = match.group(1), match.group(2)
        columns = len(_TH_RE.findall(inner))
        if columns < 7:
            return match.group(0)
        if re.search(r"\bclass\s*=", attrs or "", re.IGNORECASE):
            attrs = re.sub(
                r"""class\s*=\s*(['"])(.*?)\1""",
                lambda item: f"class={item.group(1)}{item.group(2)} hx-table--dense{item.group(1)}",
                attrs,
                count=1,
                flags=re.IGNORECASE,
            )
        else:
            attrs = (attrs or "") + ' class="hx-table--dense"'
        return f"<table{attrs}>{inner}</table>"

    return _TABLE_RE.sub(replace, markup or "")


def _plain_cell_text(inner: str) -> str:
    text = re.sub(r"<[^>]+>", "", inner or "")
    return html.unescape(text).replace("\u200c", "").strip()


def _with_class(attrs: str, class_name: str) -> str:
    if re.search(rf"\b{re.escape(class_name)}\b", attrs or ""):
        return attrs or ""
    if re.search(r"\bclass\s*=", attrs or "", re.IGNORECASE):
        return re.sub(
            r"""class\s*=\s*(['"])(.*?)\1""",
            lambda item: f"class={item.group(1)}{item.group(2)} {class_name}{item.group(1)}",
            attrs,
            count=1,
            flags=re.IGNORECASE,
        )
    return (attrs or "") + f' class="{class_name}"'


def mark_keep_cells(markup: str) -> str:
    def replace(match: re.Match[str]) -> str:
        tag, attrs, inner = match.group(1), match.group(2), match.group(3)
        text = _plain_cell_text(inner)
        if not text or not _KEEP_TEXT_RE.fullmatch(text):
            return match.group(0)
        return f"<{tag}{_with_class(attrs, 'hx-cell--keep')}>{inner}</{tag}>"

    return _CELL_RE.sub(replace, markup or "")


def inline_optional_brand_mark(markup: str) -> str:
    if "hesabix-mark" not in (markup or ""):
        return markup
    try:
        uri = logo_data_uri()
    except FileNotFoundError:
        return markup
    return _MARK_SRC_RE.sub(lambda match: match.group(1) + uri + match.group(3), markup)


def apply_report_kit(markup: str) -> str:
    text = expand_chart_placeholders(markup or "")
    text = expand_kpi_cards(text)
    text = mark_dense_tables(text)
    text = mark_keep_cells(text)
    return inline_optional_brand_mark(text)
