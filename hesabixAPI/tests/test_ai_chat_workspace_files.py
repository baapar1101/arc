"""Generated chat files stay text-only and inside the session out/ folder."""
from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from adapters.db.models.ai_chat_attachment import AIChatAttachment
from adapters.db.models.ai_chat_message import AIChatMessage
from adapters.db.models.ai_chat_session import AIChatSession
from adapters.db.models.user import User
from app.services.ai.ai_chat_workspace_files import (
    GENERATED_SOURCE,
    bind_generated_attachments,
    harvest_output_files,
    lock_workspace_except_out,
    prepare_workspace_dirs,
    restore_generated_files,
    safe_output_filename,
    unlock_workspace,
    write_tool_result,
)
from app.services.ai.grok_build_runtime import GROK_ALLOWED_TOOLS, GROK_DISALLOWED_TOOLS


@pytest.fixture
def attach_db():
    engine = create_engine("sqlite://")
    tables = (User, AIChatSession, AIChatMessage, AIChatAttachment)
    with engine.begin() as connection:
        for model in tables:
            connection.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
    with Session(engine, autoflush=False, expire_on_commit=False) as db:
        db.add(User(id=1, first_name="Test", last_name="Owner", password_hash="fixture", referral_code="CHATFILE"))
        db.add(AIChatSession(id=7, user_id=1, title="گفتگو"))
        db.commit()
        yield db


def test_grok_can_edit_text_but_not_run_shell():
    assert "edit" in GROK_ALLOWED_TOOLS
    assert "delete" in GROK_ALLOWED_TOOLS
    assert "shell" not in GROK_ALLOWED_TOOLS
    assert "shell" in GROK_DISALLOWED_TOOLS
    assert "task" in GROK_ALLOWED_TOOLS
    assert "task" not in GROK_DISALLOWED_TOOLS
    assert "edit" not in GROK_DISALLOWED_TOOLS
    assert "webSearch" in GROK_ALLOWED_TOOLS
    assert "webFetch" in GROK_ALLOWED_TOOLS


def test_safe_output_filename_keeps_persian_and_drops_paths():
    assert safe_output_filename("../secret.csv") == "secret.csv"
    assert safe_output_filename("فروش مشتریان.csv") == "فروش مشتریان.csv"
    assert safe_output_filename("..") == ""


def test_tool_results_are_written_under_data(tmp_path: Path):
    prepare_workspace_dirs(tmp_path)
    rel = write_tool_result(
        tmp_path,
        "grok_1",
        "search_persons",
        {"items": [{"id": 7, "name": "سارا"}]},
    )
    assert rel == "data/grok_1_search_persons.json"
    text = (tmp_path / rel).read_text(encoding="utf-8")
    assert "سارا" in text
    assert (tmp_path / "out").is_dir()


def test_lock_allows_writes_only_in_out(tmp_path: Path):
    prepare_workspace_dirs(tmp_path)
    (tmp_path / "INDEX.md").write_text("catalog\n", encoding="utf-8")
    lock_workspace_except_out(tmp_path)
    (tmp_path / "out" / "report.csv").write_text("name\nسارا\n", encoding="utf-8")
    with pytest.raises(PermissionError):
        (tmp_path / "INDEX.md").write_text("changed\n", encoding="utf-8")
    unlock_workspace(tmp_path)
    (tmp_path / "INDEX.md").write_text("changed\n", encoding="utf-8")


def test_harvest_publishes_new_text_files_and_skips_binaries(attach_db, tmp_path: Path):
    prepare_workspace_dirs(tmp_path)
    (tmp_path / "out" / "customers.csv").write_text("name\nسارا\n", encoding="utf-8")
    (tmp_path / "out" / "book.xlsx").write_bytes(b"PK\x03\x04not-allowed")
    (tmp_path / "secret.csv").write_text("nope\n", encoding="utf-8")

    published = harvest_output_files(
        attach_db, session_id=7, user_id=1, workspace=tmp_path
    )
    assert [item["filename"] for item in published] == ["customers.csv"]
    assert published[0]["source"] == GENERATED_SOURCE
    assert published[0]["id"]

    bind_generated_attachments(attach_db, 7, 99)
    row = attach_db.query(AIChatAttachment).one()
    assert row.message_id == 99
    assert row.source == GENERATED_SOURCE

    again = harvest_output_files(
        attach_db, session_id=7, user_id=1, workspace=tmp_path
    )
    assert again == []


def test_restore_rewrites_saved_files_and_drops_deleted_ones(attach_db, tmp_path: Path):
    prepare_workspace_dirs(tmp_path)
    (tmp_path / "out" / "keep.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    harvest_output_files(attach_db, session_id=7, user_id=1, workspace=tmp_path)
    bind_generated_attachments(attach_db, 7, 12)

    (tmp_path / "out" / "keep.csv").unlink()
    (tmp_path / "out" / "stale.csv").write_text("old\n", encoding="utf-8")
    restored = restore_generated_files(attach_db, 7, tmp_path)
    assert restored == ["out/keep.csv"]
    assert (tmp_path / "out" / "keep.csv").read_text(encoding="utf-8") == "a,b\n1,2\n"
    assert not (tmp_path / "out" / "stale.csv").exists()

    (tmp_path / "out" / "keep.csv").unlink()
    published = harvest_output_files(
        attach_db, session_id=7, user_id=1, workspace=tmp_path
    )
    assert published == []
    assert attach_db.query(AIChatAttachment).count() == 0
