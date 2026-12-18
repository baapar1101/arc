"""ساخت فایل گفت‌وگو با فرمت درخواستی مدل؛ بدون تبدیل خودکار فایل‌های دیگر."""
from __future__ import annotations

import csv
import html
import io
import json
import zipfile
from typing import Any, Dict, List, Optional, Sequence
from xml.sax.saxutils import escape

from app.services.ai.ai_attachment_service import MAX_FILE_BYTES

CHAT_FILE_FORMATS = ("xlsx", "docx", "pdf", "csv", "txt", "md", "json", "html", "xml")
MAX_SHEETS = 8
MAX_ROWS_PER_SHEET = 5000
MAX_COLUMNS = 40
MAX_CONTENT_CHARS = 200_000

MIME_BY_FORMAT = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "csv": "text/csv",
    "txt": "text/plain",
    "md": "text/markdown",
    "json": "application/json",
    "html": "text/html",
    "xml": "application/xml",
}


def normalize_chat_file_format(value: Any) -> str:
    fmt = str(value or "").strip().lower().lstrip(".")
    if fmt == "excel":
        fmt = "xlsx"
    if fmt == "word":
        fmt = "docx"
    if fmt not in CHAT_FILE_FORMATS:
        raise ValueError("UNSUPPORTED_CHAT_FILE_FORMAT")
    return fmt


def filename_for_format(filename: str, fmt: str) -> str:
    base = str(filename or "").strip() or f"file.{fmt}"
    stem = base.rsplit(".", 1)[0] if "." in base else base
    stem = stem.strip(" .") or "file"
    return f"{stem}.{fmt}"


def build_chat_file(
    *,
    fmt: str,
    sheets: Optional[Sequence[Dict[str, Any]]] = None,
    content: Optional[str] = None,
    title: Optional[str] = None,
) -> bytes:
    kind = normalize_chat_file_format(fmt)
    if kind == "xlsx":
        data = _build_xlsx(sheets or [])
    elif kind == "docx":
        data = _build_docx(content or "", title=title)
    elif kind == "pdf":
        data = _build_pdf(content or "", title=title)
    elif kind == "csv":
        data = _build_csv(sheets or [], content)
    else:
        text = content if content is not None else ""
        if kind == "json" and text.strip():
            json.loads(text)
        data = text.encode("utf-8")
    if not data:
        raise ValueError("EMPTY_CHAT_FILE")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("CHAT_FILE_TOO_LARGE")
    return data


def _cell_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _normalize_sheets(sheets: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not sheets:
        raise ValueError("SHEETS_REQUIRED")
    if len(sheets) > MAX_SHEETS:
        raise ValueError("TOO_MANY_SHEETS")
    normalized: List[Dict[str, Any]] = []
    for index, sheet in enumerate(sheets, start=1):
        if not isinstance(sheet, dict):
            raise ValueError("INVALID_SHEET")
        name = str(sheet.get("name") or f"Sheet{index}").strip() or f"Sheet{index}"
        rows_in = sheet.get("rows") or []
        if not isinstance(rows_in, list):
            raise ValueError("INVALID_SHEET_ROWS")
        if len(rows_in) > MAX_ROWS_PER_SHEET:
            raise ValueError("TOO_MANY_ROWS")
        rows: List[List[Any]] = []
        for row in rows_in:
            if not isinstance(row, list):
                raise ValueError("INVALID_SHEET_ROWS")
            if len(row) > MAX_COLUMNS:
                raise ValueError("TOO_MANY_COLUMNS")
            rows.append([_cell_value(cell) for cell in row])
        normalized.append({"name": name[:31], "rows": rows})
    return normalized


def _build_xlsx(sheets: Sequence[Dict[str, Any]]) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    prepared = _normalize_sheets(sheets)
    for index, sheet in enumerate(prepared):
        worksheet = workbook.active if index == 0 else workbook.create_sheet()
        worksheet.title = sheet["name"]
        worksheet.sheet_view.rightToLeft = True
        for row_index, row in enumerate(sheet["rows"], start=1):
            for col_index, value in enumerate(row, start=1):
                worksheet.cell(row=row_index, column=col_index, value=value)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def _build_csv(sheets: Sequence[Dict[str, Any]], content: Optional[str]) -> bytes:
    if content:
        return content.encode("utf-8")
    prepared = _normalize_sheets(sheets)
    out = io.StringIO()
    writer = csv.writer(out)
    for row in prepared[0]["rows"]:
        writer.writerow(["" if cell is None else cell for cell in row])
    return out.getvalue().encode("utf-8")


def _require_content(content: str) -> str:
    text = str(content or "")
    if not text.strip():
        raise ValueError("CONTENT_REQUIRED")
    if len(text) > MAX_CONTENT_CHARS:
        raise ValueError("CONTENT_TOO_LARGE")
    return text


def _build_docx(content: str, title: Optional[str] = None) -> bytes:
    text = _require_content(content)
    paragraphs = []
    if title and str(title).strip():
        paragraphs.append(str(title).strip())
    paragraphs.extend(text.splitlines() or [text])
    body = []
    for paragraph in paragraphs:
        body.append(
            "<w:p><w:r><w:t xml:space=\"preserve\">"
            + escape(paragraph)
            + "</w:t></w:r></w:p>"
        )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        + "".join(body)
        + "</w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)
    return out.getvalue()


def _build_pdf(content: str, title: Optional[str] = None) -> bytes:
    text = _require_content(content)
    heading = html.escape(str(title).strip()) if title and str(title).strip() else ""
    body = html.escape(text).replace("\n", "<br>")
    markup = (
        "<html><head><meta charset='utf-8'><style>"
        "body{font-family:sans-serif;direction:rtl;text-align:right;line-height:1.7;}"
        "</style></head><body>"
        + (f"<h1>{heading}</h1>" if heading else "")
        + f"<div>{body}</div></body></html>"
    )
    try:
        from weasyprint import HTML
    except Exception as exc:
        raise ValueError("PDF_BUILD_UNAVAILABLE") from exc
    data = HTML(string=markup).write_pdf()
    if not data:
        raise ValueError("EMPTY_CHAT_FILE")
    return data


def generated_binary_is_valid(filename: str, data: bytes) -> bool:
    ext = filename[filename.rfind(".") :].lower() if "." in filename else ""
    if ext == ".xlsx":
        if not data.startswith(b"PK"):
            return False
        try:
            from openpyxl import load_workbook

            workbook = load_workbook(io.BytesIO(data), read_only=True)
            workbook.close()
            return True
        except Exception:
            return False
    if ext == ".docx":
        if not data.startswith(b"PK"):
            return False
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                return "word/document.xml" in archive.namelist()
        except Exception:
            return False
    if ext == ".pdf":
        return data.startswith(b"%PDF")
    return False
