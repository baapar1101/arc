"""Chat attachments: images, office files, and outbound file delivery helpers."""
from __future__ import annotations

import io
import zipfile

from openpyxl import Workbook
from PIL import Image

from app.services.ai.ai_attachment_service import (
    attachment_kind,
    extract_text_from_bytes,
    prepare_image_for_model,
)


def _png_bytes() -> bytes:
    image = Image.new("RGB", (24, 16), (20, 90, 200))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _docx_bytes(text: str) -> bytes:
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return out.getvalue()


def _xlsx_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet["A1"] = "کالا"
    sheet["B1"] = 12
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_attachment_kind_detects_image_and_office():
    assert attachment_kind("scan.png", "image/png") == "image"
    assert attachment_kind("letter.docx") == "document"
    assert attachment_kind("sheet.xlsx") == "document"
    assert attachment_kind("note.txt") == "text"


def test_extract_text_from_image_docx_xlsx():
    image_text = extract_text_from_bytes("scan.png", _png_bytes(), "image/png")
    assert "scan.png" in image_text

    docx_text = extract_text_from_bytes("letter.docx", _docx_bytes("سلام حسابیکس"))
    assert "سلام حسابیکس" in docx_text

    xlsx_text = extract_text_from_bytes("sheet.xlsx", _xlsx_bytes())
    assert "کالا" in xlsx_text
    assert "12" in xlsx_text


def test_prepare_image_for_model_returns_bytes():
    data, mime = prepare_image_for_model(_png_bytes(), "image/png")
    assert data
    assert mime.startswith("image/")


def test_flatten_file_parts_for_chat_keeps_images():
    from app.services.ai.ai_provider import flatten_file_parts_for_chat

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "بررسی کن"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,abc"}},
                {"type": "file", "file": {"filename": "sheet.xlsx", "data": "Zg=="}},
            ],
        }
    ]
    flattened = flatten_file_parts_for_chat(messages)
    content = flattened[0]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image_url"
    assert content[2] == {"type": "text", "text": "[فایل پیوست‌شده: sheet.xlsx]"}
