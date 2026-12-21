"""تبدیل پاسخ پنل AI به متن قابل‌نمایش در تلگرام و بله.

مدل برای پنل بلوک‌های ```table / ```chart و مارک‌داون می‌سازد؛ پیام‌رسان‌ها
آن را رندر نمی‌کنند. این ماژول همان محتوا را به HTML سادهٔ Bot API تبدیل می‌کند.
"""
from __future__ import annotations

import html
import json
import re
from typing import Any, Dict, List, Optional, Sequence

from app.services.telegram_ai_chat_text import split_messenger_text

_FENCE_RE = re.compile(
    r"```(chart|table|json)?[ \t]*\r?\n?(.*?)```",
    re.IGNORECASE | re.DOTALL,
)
_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*$")
_HR_RE = re.compile(r"^(-{3,}|\*{3,}|_{3,})$")
_UL_RE = re.compile(r"^[-*][ \t]+(.+)$")
_PIPE_ROW_RE = re.compile(r"^[ \t]*\|.+\|[ \t]*$")
_PIPE_SEP_CELL_RE = re.compile(r"^:?-{1,}:?$")
_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_HTML_TAG_RE = re.compile(r"</?([a-zA-Z][a-zA-Z0-9-]*)\b[^>]*>")
_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)

_MAX_TABLE_ROWS = 30
_MAX_CHART_POINTS = 20
_HEADING_KEYS = ("name", "title", "label")
_SKIP_EMPTY = {"", "-", "—", "–", "null", "none"}

MESSENGER_PARSE_MODE = "HTML"


def format_ai_message_for_messenger(text: str) -> str:
    """مارک‌داون پنل + بلوک جدول/نمودار → HTML مجاز تلگرام/بله."""
    raw = (text or "").replace("\r\n", "\n")
    if not raw.strip():
        return ""
    pieces: List[str] = []
    pos = 0
    for match in _FENCE_RE.finditer(raw):
        if match.start() > pos:
            pieces.append(_markdown_to_html(raw[pos : match.start()]))
        lang = (match.group(1) or "").lower()
        pieces.append(_format_fence(lang, match.group(2) or ""))
        pos = match.end()
    if pos < len(raw):
        pieces.append(_markdown_to_html(raw[pos:]))
    elif not pieces:
        pieces.append(_markdown_to_html(raw))
    out = "".join(pieces)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def messenger_plain_text(text: str) -> str:
    """نسخهٔ بدون تگ برای ایمیل یا fallback اگر HTML رد شود."""
    return html_to_plain(format_ai_message_for_messenger(text))


def html_to_plain(text: str) -> str:
    t = _BR_RE.sub("\n", text or "")
    t = re.sub(r"</(?:p|div|h[1-6]|li|tr|pre)\s*>", "\n", t, flags=re.IGNORECASE)
    t = _HTML_TAG_RE.sub("", t)
    t = html.unescape(t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def send_formatted_ai_text(
    provider: Any,
    chat_id: int,
    text: str,
    *,
    reply_markup: Any = None,
) -> bool:
    formatted = format_ai_message_for_messenger(text)
    if not formatted:
        formatted = (text or "").strip() or "—"
    chunks = split_messenger_text(formatted)
    sent_ok = True
    for index, chunk in enumerate(chunks):
        markup = reply_markup if index == len(chunks) - 1 else None
        ok = provider.send_text(
            chat_id=chat_id,
            text=chunk,
            parse_mode=MESSENGER_PARSE_MODE,
            reply_markup=markup,
        )
        if not ok:
            ok = provider.send_text(
                chat_id=chat_id,
                text=html_to_plain(chunk),
                parse_mode=None,
                reply_markup=markup,
            )
        sent_ok = sent_ok and bool(ok)
    return sent_ok


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=False)


def _format_fence(lang: str, body: str) -> str:
    if lang in ("table", "json", ""):
        table = _parse_table(body)
        if table is not None:
            return _render_table(table)
    if lang in ("chart", "json", ""):
        chart = _parse_chart(body)
        if chart is not None:
            return _render_chart(chart)
    inner = (body or "").strip()
    if lang == "json" or (inner.startswith("{") or inner.startswith("[")):
        return ""
    if inner:
        return f"<pre>{_esc(inner)}</pre>"
    return ""


def _loads_object(raw: str) -> Optional[Dict[str, Any]]:
    text = (raw or "").strip()
    if not text:
        return None
    candidates = [text]
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidates.append(text[start : end + 1])
    for blob in candidates:
        try:
            data = json.loads(blob)
        except (json.JSONDecodeError, ValueError, TypeError):
            continue
        if isinstance(data, dict):
            return data
    return None


def _parse_table(raw: str) -> Optional[Dict[str, Any]]:
    data = _loads_object(raw)
    if not data:
        return None
    columns = _table_columns(data)
    rows = _table_rows(data, columns)
    if not columns or not rows:
        return None
    return {"title": data.get("title"), "columns": columns, "rows": rows}


def _table_columns(data: Dict[str, Any]) -> List[Dict[str, str]]:
    raw_columns = data.get("columns")
    columns: List[Dict[str, str]] = []
    if isinstance(raw_columns, list) and raw_columns:
        for index, item in enumerate(raw_columns):
            if isinstance(item, str):
                columns.append({"key": f"col_{index}", "label": item})
            elif isinstance(item, dict):
                key = str(item.get("key") or f"col_{index}")
                label = str(item.get("label") or item.get("key") or key)
                columns.append({"key": key, "label": label})
        return columns
    raw_headers = data.get("headers")
    if isinstance(raw_headers, list):
        return [
            {"key": f"col_{index}", "label": str(header)}
            for index, header in enumerate(raw_headers)
        ]
    return []


def _table_rows(
    data: Dict[str, Any], columns: Sequence[Dict[str, str]]
) -> List[Dict[str, Any]]:
    raw_rows = data.get("rows")
    if not isinstance(raw_rows, list):
        return []
    rows: List[Dict[str, Any]] = []
    for row in raw_rows:
        if isinstance(row, dict):
            rows.append(dict(row))
        elif isinstance(row, list):
            mapped: Dict[str, Any] = {}
            for index, column in enumerate(columns):
                if index < len(row):
                    mapped[column["key"]] = row[index]
            if mapped:
                rows.append(mapped)
    return rows


def _parse_chart(raw: str) -> Optional[Dict[str, Any]]:
    data = _loads_object(raw)
    if not data:
        return None
    labels = data.get("labels")
    values = data.get("values")
    series = data.get("series")
    has_values = isinstance(values, list) and values
    has_series = isinstance(series, list) and series
    if not isinstance(labels, list) or not (has_values or has_series):
        return None
    return data


def _cell_text(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "بله" if value else "خیر"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if value.is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}"
    return str(value)


def _is_empty_cell(value: Any) -> bool:
    text = str(value if value is not None else "").strip().lower()
    return text in _SKIP_EMPTY


def _row_heading(row: Dict[str, Any], columns: Sequence[Dict[str, str]], index: int) -> tuple[str, Optional[str]]:
    for key in _HEADING_KEYS:
        value = row.get(key)
        if not _is_empty_cell(value):
            return _cell_text(value), key
    if columns:
        key = columns[0]["key"]
        value = row.get(key)
        if not _is_empty_cell(value):
            return _cell_text(value), key
    return str(index), None


def _render_table(spec: Dict[str, Any]) -> str:
    columns: List[Dict[str, str]] = spec["columns"]
    rows: List[Dict[str, Any]] = spec["rows"]
    lines: List[str] = []
    title = spec.get("title")
    if title:
        lines.append(f"<b>{_esc(title)}</b>")
        lines.append("")
    shown = rows[:_MAX_TABLE_ROWS]
    for index, row in enumerate(shown, start=1):
        heading, heading_key = _row_heading(row, columns, index)
        lines.append(f"<b>{_esc(index)}. {_esc(heading)}</b>")
        for column in columns:
            key = column["key"]
            if key == heading_key:
                continue
            value = row.get(key)
            if _is_empty_cell(value):
                continue
            lines.append(f"{_esc(column['label'])}: {_esc(_cell_text(value))}")
        lines.append("")
    omitted = len(rows) - len(shown)
    if omitted > 0:
        lines.append(f"… و {_esc(omitted)} ردیف دیگر")
        lines.append("")
    rendered = "\n".join(lines).rstrip()
    return f"\n{rendered}\n\n" if rendered else ""


def _chart_series(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw_series = data.get("series")
    if isinstance(raw_series, list) and raw_series:
        out = []
        for item in raw_series:
            if isinstance(item, dict) and isinstance(item.get("values"), list):
                out.append(item)
        if out:
            return out
    values = data.get("values")
    if isinstance(values, list):
        return [{"name": "", "values": values}]
    return []


def _render_chart(data: Dict[str, Any]) -> str:
    title = str(data.get("title") or "نمودار")
    unit = str(data.get("unit") or "").strip()
    title_html = _esc(title)
    if unit:
        title_html = f"{title_html} ({_esc(unit)})"
    labels = [str(item) for item in (data.get("labels") or [])]
    lines = [f"<b>{title_html}</b>", ""]
    series_list = _chart_series(data)
    multi = len(series_list) > 1
    for series in series_list:
        name = str(series.get("name") or "").strip()
        if multi and name:
            lines.append(f"<b>{_esc(name)}</b>")
        values = list(series.get("values") or [])
        limit = min(len(labels), len(values), _MAX_CHART_POINTS)
        for index in range(limit):
            lines.append(
                f"• {_esc(labels[index])}: {_esc(_cell_text(values[index]))}"
            )
        omitted = min(len(labels), len(values)) - limit
        if omitted > 0:
            lines.append(f"… و {_esc(omitted)} مورد دیگر")
        lines.append("")
    rendered = "\n".join(lines).rstrip()
    return f"\n{rendered}\n\n" if rendered else ""


def _split_pipe_cells(line: str) -> List[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [cell.strip() for cell in inner.split("|")]


def _is_pipe_separator(cells: Sequence[str]) -> bool:
    return bool(cells) and all(_PIPE_SEP_CELL_RE.match(cell.replace(" ", "")) for cell in cells)


def _pipe_table_spec(block: Sequence[str]) -> Optional[Dict[str, Any]]:
    rows = [_split_pipe_cells(line) for line in block]
    if len(rows) < 2:
        return None
    data_start = 2 if _is_pipe_separator(rows[1]) else 1
    headers = rows[0]
    if len(headers) < 2:
        return None
    columns = [{"key": f"col_{index}", "label": header} for index, header in enumerate(headers)]
    data_rows: List[Dict[str, Any]] = []
    for cells in rows[data_start:]:
        if _is_pipe_separator(cells):
            continue
        mapped = {
            columns[index]["key"]: cells[index]
            for index in range(min(len(columns), len(cells)))
        }
        if mapped:
            data_rows.append(mapped)
    if not data_rows:
        return None
    return {"title": None, "columns": columns, "rows": data_rows}


def _markdown_line_to_html(line: str) -> str:
    stripped = line.strip()
    if not stripped:
        return ""
    if _HR_RE.match(stripped):
        return "────────"
    heading = _HEADING_RE.match(stripped)
    if heading:
        inner = _inline_markdown(heading.group(2))
        if "<b>" not in inner:
            inner = f"<b>{inner}</b>"
        return inner
    bullet = _UL_RE.match(stripped)
    if bullet:
        return f"• {_inline_markdown(bullet.group(1))}"
    return _inline_markdown(line.rstrip())


def _markdown_to_html(text: str) -> str:
    if not text:
        return ""
    lines = text.split("\n")
    out_lines: List[str] = []
    index = 0
    while index < len(lines):
        if _PIPE_ROW_RE.match(lines[index]):
            block = [lines[index]]
            index += 1
            while index < len(lines) and _PIPE_ROW_RE.match(lines[index]):
                block.append(lines[index])
                index += 1
            spec = _pipe_table_spec(block)
            if spec is not None:
                rendered = _render_table(spec).strip("\n")
                if rendered:
                    out_lines.append(rendered)
                    continue
            out_lines.extend(_markdown_line_to_html(line) for line in block)
            continue
        out_lines.append(_markdown_line_to_html(lines[index]))
        index += 1
    return "\n".join(out_lines)


def _inline_markdown(text: str) -> str:
    codes: List[str] = []
    bolds: List[str] = []

    def save_code(match: re.Match[str]) -> str:
        codes.append(match.group(1))
        return f"\x00C{len(codes) - 1}\x00"

    def save_bold(match: re.Match[str]) -> str:
        bolds.append(match.group(1))
        return f"\x00B{len(bolds) - 1}\x00"

    tmp = _CODE_RE.sub(save_code, text)
    tmp = _BOLD_RE.sub(save_bold, tmp)
    tmp = _esc(tmp)
    for index, value in enumerate(codes):
        tmp = tmp.replace(f"\x00C{index}\x00", f"<code>{_esc(value)}</code>")
    for index, value in enumerate(bolds):
        tmp = tmp.replace(f"\x00B{index}\x00", f"<b>{_esc(value)}</b>")
    return tmp
