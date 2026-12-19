"""create_chat_file builds the requested format and does not convert other files."""
from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from adapters.db.models.ai_chat_attachment import AIChatAttachment
from adapters.db.models.ai_chat_message import AIChatMessage
from adapters.db.models.ai_chat_session import AIChatSession
from adapters.db.models.user import User
from app.services.ai.ai_attachment_service import extract_text_from_bytes
from app.services.ai.ai_chat_file_builder import build_chat_file, filename_for_format
from app.services.ai.ai_chat_workspace_files import harvest_output_files, prepare_workspace_dirs
from app.services.ai.ai_function_extensions_chat_files import create_chat_file_handler


@pytest.fixture
def attach_db():
    engine = create_engine("sqlite://")
    tables = (User, AIChatSession, AIChatMessage, AIChatAttachment)
    with engine.begin() as connection:
        for model in tables:
            connection.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
    with Session(engine, autoflush=False, expire_on_commit=False) as db:
        db.add(User(id=1, first_name="Test", last_name="Owner", password_hash="fixture", referral_code="CHATFILE2"))
        db.add(AIChatSession(id=7, user_id=1, title="گفتگو"))
        db.commit()
        yield db


def test_excel_tool_builds_real_xlsx_with_two_sheets():
    data = build_chat_file(
        fmt="xlsx",
        sheets=[
            {"name": "اشخاص", "rows": [["نام"], ["سارا"]]},
            {"name": "کالاها", "rows": [["کالا", "تعداد"], ["دفتر", 2]]},
        ],
    )
    workbook = load_workbook(__import__("io").BytesIO(data), data_only=True)
    assert workbook.sheetnames == ["اشخاص", "کالاها"]
    assert workbook["اشخاص"]["A2"].value == "سارا"
    assert workbook["کالاها"]["B2"].value == 2
    workbook.close()
    assert filename_for_format("خالی.xml", "xlsx") == "خالی.xlsx"


def test_word_tool_builds_docx_without_changing_other_formats():
    docx = build_chat_file(fmt="docx", title="گزارش", content="سلام بابک")
    assert "سلام بابک" in extract_text_from_bytes("report.docx", docx)
    xml = build_chat_file(fmt="xml", content="<note>keep xml</note>")
    assert xml.startswith(b"<note>")


def test_harvest_keeps_xml_and_publishes_only_valid_xlsx(attach_db, tmp_path: Path):
    prepare_workspace_dirs(tmp_path)
    xlsx = build_chat_file(fmt="xlsx", sheets=[{"name": "اشخاص", "rows": [["نام"], ["سارا"]]}])
    (tmp_path / "out" / "اشخاص.xlsx").write_bytes(xlsx)
    (tmp_path / "out" / "خالی.xml").write_text("<Workbook/>", encoding="utf-8")
    (tmp_path / "out" / "fake.xlsx").write_bytes(b"PK\x03\x04not-allowed")

    published = harvest_output_files(attach_db, session_id=7, user_id=1, workspace=tmp_path)
    names = {item["filename"] for item in published}
    assert names == {"اشخاص.xlsx", "خالی.xml"}
    xlsx_row = next(item for item in published if item["filename"] == "اشخاص.xlsx")
    assert xlsx_row["mime_type"].endswith("spreadsheetml.sheet")


def test_create_chat_file_writes_requested_format(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.catalog_workspace_root",
        lambda session_id: tmp_path,
    )
    result = create_chat_file_handler(
        {
            "filename": "فروش",
            "format": "xlsx",
            "sheets": [{"name": "شیت", "rows": [["کد"], [12]]}],
        },
        {"session_id": 44},
    )
    assert result["ok"] is True
    assert result["filename"] == "فروش.xlsx"
    assert (tmp_path / "out" / "فروش.xlsx").is_file()
    assert not (tmp_path / "out" / "فروش.xml").exists()
