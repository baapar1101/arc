"""Render a stored studio block tree against the invoice print context."""

import re
from base64 import b64encode
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from html import escape
from itertools import pairwise
from pathlib import Path

from app.services.document_studio_design import _SHEETS
from app.services.document_studio_fields import studio_field_catalog
from app.services.pdf.page_size import RECEIPT_PAGE_HEIGHT

_TOKEN = re.compile(r"\{\{([A-Za-z_]\w*(?:\[\])?(?:\.[A-Za-z_]\w*(?:\[\])?)*)\}\}")
_COLOR = re.compile(r"#[\da-fA-F]{6}(?:[\da-fA-F]{2})?", re.ASCII)
_BASE64 = r"[A-Za-z0-9+/]+={0,2}"
_IMAGE = re.compile(r"data:image/(?:png|jpeg|webp|gif);base64," + _BASE64)
_FONT = re.compile(r"data:(?:font/(?:ttf|woff2?)|application/(?:x-font-ttf|font-woff|octet-stream));base64," + _BASE64)
_DIGITS = str.maketrans("0123456789,.", "۰۱۲۳۴۵۶۷۸۹٬٫")
_BOX_LENGTHS = {
    "height": "height", "minWidth": "min-width", "maxWidth": "max-width",
    "minHeight": "min-height", "maxHeight": "max-height",
    "rowGap": "row-gap", "columnGap": "column-gap", "indent": "text-indent",
    **{f"{kind}{side.title()}": f"{kind}-{side}"
       for kind in ("margin", "padding") for side in ("top", "right", "bottom", "left")},
    **{f"radius{v.title()}{h.title()}": f"border-{v}-{h}-radius"
       for v in ("top", "bottom") for h in ("left", "right")},
}
_OPTIONS = {
    "align": ("text-align", "start center end left right justify"),
    "vertical": ("vertical-align", "top middle bottom"),
    "direction": ("direction", "ltr rtl"),
    "transform": ("text-transform", "none uppercase lowercase"),
    "flexWrap": ("flex-wrap", "wrap nowrap wrap-reverse"),
    "alignItems": ("align-items", "flex-start flex-end center stretch"),
    "alignContent": ("align-content", "flex-start flex-end center stretch space-between space-around space-evenly"),
    "self": ("align-self", "flex-start flex-end center stretch"),
    "justify": ("justify-content", "flex-start flex-end center space-between space-around space-evenly"),
    "backgroundSize": ("background-size", "auto contain cover"),
    "backgroundPosition": ("background-position", "left right center top bottom"),
    "backgroundRepeat": ("background-repeat", "repeat no-repeat repeat-x repeat-y"),
}
_FONTS = {
    "yekan": "StudioPrint,Tahoma,sans-serif",
    "latin": "Arial,StudioPrint,sans-serif",
    "vazirmatn": "StudioVazirmatn,StudioPrint,Tahoma,sans-serif",
}
_LEGACY_PAYMENT_FIELDS = {"payments[].method_name": "payments[].methods", "payments[].amount": "payments[].total_amount"}


@lru_cache(maxsize=1)
def _studio_font_css():
    font_dir = Path(__file__).resolve().parents[3] / "hesabixUI" / "hesabix_ui" / "assets" / "fonts"
    fonts = []
    for name, weight in (("Regular", 400), ("Bold", 700)):
        file = font_dir / f"Vazirmatn-{name}.ttf"
        if file.is_file():
            data = b64encode(file.read_bytes()).decode("ascii")
            fonts.append(f'@font-face{{font-family:StudioVazirmatn;src:url(data:font/ttf;base64,{data});font-weight:{weight}}}')
    return "".join(fonts)


def paper_geometry(paper):
    """Dimensions and margins in millimetres. Rolls use the legacy fixed slice height."""
    if paper is None:
        return 210, 297, (12, 12, 12, 12)
    preset = paper["preset"]
    if preset in _SHEETS:
        width, height = _SHEETS[preset]
    elif preset == "customSheet":
        width, height = paper["width_mm"], paper["height_mm"]
    else:
        width = paper["width_mm"] if preset == "customRoll" else float(preset.removesuffix("mm"))
        height = float(RECEIPT_PAGE_HEIGHT.removesuffix("mm"))
    if paper["orientation"] == "landscape":
        width, height = height, width
    return width, height, tuple(paper["margins_mm"][side] for side in ("top", "right", "bottom", "left"))


def _value(data, path):
    for part in path.split("."):
        if not isinstance(data, Mapping):
            return None
        data = data.get(part)
    return data


def _color(value):
    return value if isinstance(value, str) and _COLOR.fullmatch(value) else None


def _number(value, minimum=0, maximum=2000):
    return value if type(value) in (float, int) and minimum <= value <= maximum else None


def _format(value, options, field, context, row):
    if value is None or value == "":
        return "" if options.get("hideEmpty") else options.get("empty", "—")
    if not options:
        return str(value) if not isinstance(value, bool) else str(value).lower()
    if field["type"] == "number":
        try:
            number = Decimal(str(value))
            decimals = options.get("decimals")
            spec = "," if options.get("grouped", True) else ""
            text = format(number, f"{spec}.{decimals}f" if decimals is not None else f"{spec}f")
        except (InvalidOperation, ValueError):
            text = str(value)
    elif isinstance(value, bool):
        text = options.get("yes" if value else "no") or str(value).lower()
    elif field["type"] == "date":
        text = value.isoformat() if isinstance(value, (date, datetime)) else str(value)
        calendar = options.get("calendar")
        parts = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(.*)", text)
        if parts and calendar in ("gregorian", "jalali"):
            import jdatetime

            year, month, day = map(int, parts.groups()[:3])
            try:
                if calendar == "jalali" and year >= 1700:
                    text = jdatetime.date.fromgregorian(date=date(year, month, day)).isoformat() + parts[4]
                if calendar == "gregorian" and year < 1700:
                    text = jdatetime.date(year, month, day).togregorian().isoformat() + parts[4]
            except ValueError:
                pass
        text = text.replace("/", "-") if options.get("datePattern") == "iso" else text.replace("-", "/", 2)
    else:
        text = str(value)
    if options.get("persianDigits"):
        text = text.translate(_DIGITS)
    if options.get("currency"):
        currency = (
            (row or {}).get("currency_symbol") or (row or {}).get("currency_code")
            or _value(context, "invoice.currency_symbol") or _value(context, "invoice.currency_code")
        )
        if currency:
            text = f"{text} {currency}"
    return f"{options.get('prefix', '')}{text}{options.get('suffix', '')}"


class _Blocks:
    def __init__(self, design, context, subtype):
        self.nodes = {node["id"]: node for node in design["nodes"]}
        self.context = context
        self.fields = {field["id"]: field for field in studio_field_catalog("invoices", subtype)}
        self.fields.update({old: self.fields[current] for old, current in _LEGACY_PAYMENT_FIELDS.items()})
        self.language = "fa" if context["is_fa"] else "en"

    def label(self, binding):
        return self.fields[binding][f"title_{self.language}"]

    def image(self, binding):
        field = self.fields.get(binding)
        if field and field["type"] == "image" and "collection" not in field:
            binding = _value(self.context, field["path"])
        return binding if isinstance(binding, str) and _IMAGE.fullmatch(binding) else None

    def display(self, binding, node, row=None):
        field = self.fields.get(binding)
        if not field or field.get("collection") not in (None, node.get("collection")):
            return "{{" + binding + "}}"
        source = row if "collection" in field else self.context
        if source is None or field["type"] == "image":
            return "{{" + binding + "}}"
        return _format(_value(source, field["path"]), node.get("formats", {}).get(binding, {}),
                       field, self.context, row)

    def css(self, paint, *, inline=False):
        result = {}
        sizes = {"size": "font-size", "letterSpacing": "letter-spacing", "wordSpacing": "word-spacing"}
        if not inline:
            sizes.update(_BOX_LENGTHS)
            sizes.update({"paragraphBefore": "padding-top", "paragraphAfter": "padding-bottom"})
            background = self.image(paint.get("backgroundImage"))
            if background:
                result["background-image"] = f"url({background})"
            for side in ("top", "right", "bottom", "left"):
                capital = side.title()
                width = _number(paint.get(f"border{capital}"))
                style = paint.get(f"border{capital}Style", paint.get("borderStyle"))
                if not isinstance(style, str) or style not in ("solid", "dashed", "dotted", "double", "none"):
                    style = "solid"
                color = _color(paint.get(f"border{capital}Color")) or _color(paint.get("borderColor")) or "#526975"
                if width is not None:
                    result[f"border-{side}"] = f"{width}px {style} {color}"
                elif style == "none":
                    result[f"border-{side}"] = "none"
            basis = paint.get("flexBasis")
            if isinstance(basis, str) and re.fullmatch(r"(?:auto|content|\d+(?:\.\d+)?(?:px|%))", basis):
                result["flex-basis"] = basis
            for key, prop in {"flexGrow": "flex-grow", "flexShrink": "flex-shrink", "opacity": "opacity"}.items():
                if (value := _number(paint.get(key))) is not None:
                    result[prop] = value
        for key, prop in sizes.items():
            if (value := _number(paint.get(key), -20)) is not None:
                result[prop] = f"{value}px"
        for key, (prop, choices) in _OPTIONS.items():
            if isinstance(paint.get(key), str) and paint[key] in choices.split():
                result[prop] = paint[key]
        for key, prop in (("background", "background-color"), ("color", "color"), ("highlight", "background-color")):
            if value := _color(paint.get(key)):
                result[prop] = value
        for key, prop in (("weight", "font-weight"), ("lineHeight", "line-height")):
            if (value := _number(paint.get(key))) is not None:
                result[prop] = value
        if (family := paint.get("family")) in _FONTS:
            result["font-family"] = _FONTS[family]
        if "italic" in paint:
            result["font-style"] = "italic" if paint["italic"] is True else "normal"
        if "underline" in paint or "strike" in paint:
            result["text-decoration"] = " ".join(
                item for key, item in (("underline", "underline"), ("strike", "line-through")) if paint.get(key) is True
            ) or "none"
        if paint.get("tabular") is True:
            result["font-variant-numeric"] = "tabular-nums"
        wrap = paint.get("wrap")
        if wrap in ("normal", "preserve", "break"):
            result["white-space"] = "normal" if wrap == "normal" else "pre-wrap"
        if wrap in ("single", "ellipsis"):
            result.update({"white-space": "nowrap", "overflow": "hidden"})
            if wrap == "ellipsis":
                result["text-overflow"] = "ellipsis"
        return result

    @staticmethod
    def style(css):
        return ' style="' + escape(";".join(f"{key}:{value}" for key, value in css.items()), quote=True) + '"'

    def text(self, node):
        source = node.get("text", "")
        marks = node.get("marks", [])
        # Mark coordinates use Dart's UTF-16 code units.
        offsets = [0]
        for character in source:
            offsets.append(offsets[-1] + (2 if ord(character) > 0xFFFF else 1))

        def run(text, start, end):
            mark = next((item["paint"] for item in marks
                         if item["start"] <= offsets[start] and item["end"] >= offsets[end]), {})
            return f"<span{self.style(self.css(mark, inline=True))}>{escape(text)}</span>" if mark else escape(text)

        def literal(start, end):
            if not marks:
                return escape(source[start:end])
            cuts = [start] + [index for index in range(start + 1, end) if offsets[index] in boundaries] + [end]
            return "".join(run(source[a:b], a, b) for a, b in pairwise(cuts))

        boundaries = {mark[edge] for mark in marks for edge in ("start", "end")}
        parts = []
        cursor = 0
        for token in _TOKEN.finditer(source):
            start, end = token.span()
            parts.append(literal(cursor, start))
            parts.append(f'<bdi>{run(self.display(token[1], node), start, end)}</bdi>')
            cursor = end
        parts.append(literal(cursor, len(source)))
        rich = "".join(parts)
        block = node.get("paint", {}).get("block")
        tag = {"heading": "h2", "paragraph": "p", "numbered": "ol", "bulleted": "ul"}.get(block, "div")
        if tag in ("ol", "ul"):
            rich = "<li>" + rich.replace("\n", "</li><li>") + "</li>"
        return f'<{tag} class="studio-text" dir="auto">{rich}</{tag}>'

    def table(self, node):
        collection = node.get("collection", "")
        columns = [key for key in node.get("columns", [])
                   if key in self.fields and self.fields[key].get("collection") == collection]
        table = node.get("table", {})
        styles = table.get("styles", {})
        patterns = table.get("cellPatterns", {})
        rows = _value(self.context, collection)
        rows = [row for row in rows if isinstance(row, Mapping)] if isinstance(rows, (list, tuple)) else []
        if not columns:
            return ""

        def local(*keys):
            return {key: value for region in keys for key, value in styles.get(region, {}).items()}

        layout = "auto" if node.get("paint", {}).get("tableLayout") == "auto" else "fixed"
        collapse = "separate" if node.get("paint", {}).get("collapse") is False else "collapse"
        out = [f'<table style="table-layout:{layout};border-collapse:{collapse}"><colgroup>']
        weighted = [local(f"column:{key}").get("columnMode") != "fixed" for key in columns]
        weights = [_number(local(f"column:{key}").get("columnWidth")) for key in columns]
        total = sum(weight if weight is not None else 1 for weight in weights)
        for key, weight, percent in zip(columns, weights, weighted, strict=True):
            css = {}
            if weight is not None and not percent:
                css["width"] = f"{weight}px"
            elif all(weighted) and total and any(item is not None for item in weights):
                css["width"] = f"{100 * (weight if weight is not None else 1) / total}%"
            if (minimum := _number(local(f"column:{key}").get("minWidth"))) is not None:
                css["min-width"] = f"{minimum}px"
            out.append(f'<col{self.style(css)}>')
        out.append("</colgroup><thead><tr>")
        for key in columns:
            css = self.css(local("common", "header", f"column:{key}", f"header:{key}"))
            out.append(f'<th scope="col"{self.style(css)}>{escape(self.label(key))}</th>')
        out.append("</tr></thead><tbody>")
        if not rows and patterns.get("empty"):
            out.append(f'<tr><td colspan="{len(columns)}"{self.style(self.css(local("empty")))}>'
                       f'{escape(patterns["empty"])}</td></tr>')
        for index, row in enumerate(rows):
            out.append("<tr>")
            for key in columns:
                paint = local("common", "body", "even" if index % 2 else "odd", f"column:{key}", f"body:{key}")
                css = self.css(paint)
                value = _value(row, self.fields[key]["path"])
                if isinstance(value, (int, float, Decimal)) and value < 0 and (negative := _color(paint.get("negative"))):
                    css["color"] = negative
                pattern = patterns.get(key, "{{" + key + "}}")
                content = _TOKEN.sub(lambda match, current_row=row: self.display(match[1], node, current_row), pattern)
                out.append(f'<td dir="auto"{self.style(css)}>{escape(content)}</td>')
            out.append("</tr>")
        out.append("</tbody>")
        footer = table.get("footerField")
        if len(columns) >= 2 and footer in self.fields and "collection" not in self.fields[footer]:
            label = table.get("footerLabel") or self.label(footer)
            value = self.display(footer, node)
            label_style = self.style(self.css(local("common", "footer", "footer-label")))
            value_style = self.style(self.css(local("common", "footer", "footer-value")))
            out.append(f'<tfoot><tr><th scope="row" colspan="{len(columns) - 1}"{label_style}>{escape(label)}</th>'
                       f'<td{value_style}>{escape(value)}</td></tr></tfoot>')
        return "".join(out) + "</table>"

    def render(self, node, parent=None):
        kind = node["kind"]
        paint = node.get("paint", {})
        width = node.get("width", 100)
        alignment = node.get("alignment", "start")
        css = {"text-align": alignment, "font-size": f'{node.get("fontSize", 16)}px'}
        if parent in ("row", "rowReverse"):
            css.update({"width": f"{width}%", "flex": f'{width} 1 0'})
        elif parent != "grid":
            css["width"] = f"{width}%"
            if alignment != "start":
                css["margin-inline-start"] = "auto"
                if alignment == "center":
                    css["margin-inline-end"] = "auto"
        if node.get("font") in _FONTS:
            css["font-family"] = _FONTS[node["font"]]
        if kind == "text":
            content = self.text(node)
        elif kind == "table":
            content = self.table(node)
        elif kind == "image":
            image = self.image(node.get("image"))
            fit = paint.get("imageFit", "contain")
            if fit not in ("contain", "cover", "fill", "scale-down", "none"):
                fit = "contain"
            content = f'<img alt="" src="{image}" style="object-fit:{fit}">' if image else ""
        else:
            children = node.get("children", [])
            gap = node.get("gap", 10)
            if kind in ("row", "rowReverse", "grid"):
                css.update({"display": "grid" if kind == "grid" else "flex", "gap": f"{gap}px"})
                if kind == "rowReverse":
                    css["flex-direction"] = "row-reverse"
                if kind == "grid":
                    css["grid-template-columns"] = "repeat(2,minmax(0,1fr))"
                content = "".join(self.render(self.nodes[child], kind) for child in children)
            else:
                if kind == "columnReverse":
                    children = reversed(children)
                spacing = _number(paint.get("rowGap"))
                spacing = spacing if spacing is not None else gap
                # A block flow lets the table fragment and repeat its header.
                content = "".join(
                    self.render(self.nodes[child], kind)
                    if index == 0
                    else f'<div style="padding-top:{spacing}px">{self.render(self.nodes[child], kind)}</div>'
                    for index, child in enumerate(children)
                )
        css.update(self.css(paint))
        return f'<div class="studio-node"{self.style(css)}>{content}</div>'


def invoice_html(design, context, subtype):
    blocks = _Blocks(design, context, subtype)
    width, height, margins = paper_geometry(design.get("paper"))
    margin_css = " ".join(f"{value}mm" for value in margins)
    direction = "rtl" if context["is_fa"] else "ltr"
    code = escape(str(context["invoice"]["code"]))
    fonts = [_studio_font_css()]
    for key, weight in (("fa_font_url_regular", 400), ("fa_font_url_bold", 700)):
        value = context.get(key)
        if isinstance(value, str) and _FONT.fullmatch(value):
            fonts.append(f'@font-face{{font-family:StudioPrint;src:url({value});font-weight:{weight}}}')
    body = blocks.render(blocks.nodes[0])
    return f"""<!doctype html>
<html lang="{blocks.language}" dir="{direction}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:">
<title>{code}</title><style>
{"".join(fonts)}
@page {{size:{width}mm {height}mm; margin:{margin_css};}}
* {{box-sizing:border-box}}
body {{margin:0;color:#172a33;font:16px StudioPrint,StudioVazirmatn,Tahoma,Arial,sans-serif;line-height:1.4}}
.studio-node {{min-width:0;overflow-wrap:anywhere}}
.studio-text {{white-space:pre-wrap;margin:0}}
img {{display:block;max-width:100%;max-height:110px}}
table {{width:100%;font:inherit}}
thead {{display:table-header-group}}
tfoot {{display:table-row-group}}
tr {{break-inside:avoid}}
th,td {{padding:4px;border:1px solid #cdd9dd;text-align:start;vertical-align:top;overflow-wrap:anywhere;white-space:pre-wrap}}
th {{background:#e6eff0}}
@media screen {{body {{width:{width}mm;padding:{margin_css};min-height:{height}mm}}}}
</style></head><body>{body}</body></html>"""


def render_pdf(html):
    from weasyprint import HTML
    from weasyprint.text.fonts import FontConfiguration

    try:
        from weasyprint import URLFetcher
    except ImportError:
        from weasyprint.urls import default_url_fetcher as fetch_data
    else:
        fetch_data = URLFetcher(allowed_protocols=["data"], allow_redirects=False)

    def embedded_only(url, *args, **kwargs):
        if not (_IMAGE.fullmatch(url) or _FONT.fullmatch(url)):
            raise ValueError("Only embedded print fonts and images are allowed")
        return fetch_data(url, *args, **kwargs)

    return HTML(string=html, url_fetcher=embedded_only).write_pdf(font_config=FontConfiguration())
