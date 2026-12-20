"""فضای کاری متنی گفت‌وگو: داده ابزار، خروجی عامل، انتشار برای دانلود."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from adapters.db.models.ai_chat_attachment import AIChatAttachment
from app.core.json_safe import json_safe_value
from app.services.ai.ai_attachment_service import (
    MAX_FILE_BYTES,
    attachment_kind,
    extract_text_from_bytes,
)

logger = logging.getLogger(__name__)

GENERATED_EXTENSIONS = {
    ".txt",
    ".md",
    ".csv",
    ".json",
    ".xml",
    ".html",
    ".htm",
    ".xlsx",
    ".docx",
    ".pdf",
}
BINARY_GENERATED_EXTENSIONS = {".xlsx", ".docx", ".pdf"}
MAX_GENERATED_FILES_PER_SESSION = 40
GENERATED_SOURCE = "assistant"
USER_SOURCE = "user"

MIME_BY_EXT = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".json": "application/json",
    ".xml": "application/xml",
    ".html": "text/html",
    ".htm": "text/html",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
}


def prepare_workspace_dirs(workspace: Path) -> None:
    root = Path(workspace)
    for name in ("data", "out", "uploads"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (root / "data" / "README.md").write_text(
        "Tool results for this conversation are written here as JSON. Read them before creating files.\n",
        encoding="utf-8",
    )
    (root / "out" / "README.md").write_text(
        "Write downloadable text files in this folder: .csv .xml .md .txt .json .html.\n"
        "For Excel, Word, or a plain PDF, call create_chat_file. Do not rename another format to .xlsx.\n"
        "For a designed PDF report, write HTML and CSS here and call render_chat_pdf.\n"
        "Design the report for this topic with clear hierarchy. Use a cover only when it helps. "
        "Show business details from the data. Hesabix branding is optional.\n"
        "Do not convert a file the user asked for into a different format.\n",
        encoding="utf-8",
    )


def safe_output_filename(name: str) -> str:
    base = Path(str(name or "").replace("\\", "/")).name.strip()
    base = base.replace("\x00", "").strip(" .")
    if not base or base in {".", ".."}:
        return ""
    return base[:180]


def write_tool_result(workspace: Optional[Path], call_id: str, name: str, result: Any) -> Optional[str]:
    if workspace is None:
        return None
    data_dir = Path(workspace) / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    _chmod(Path(workspace), 0o755)
    _chmod(data_dir, 0o755)
    safe_name = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in (name or "tool"))[:60]
    filename = f"{call_id}_{safe_name or 'tool'}.json"
    path = data_dir / filename
    payload = {
        "tool": name,
        "call_id": call_id,
        "result": json_safe_value(result),
    }
    if path.exists():
        _chmod(path, 0o644)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    _chmod(path, 0o444)
    _chmod(data_dir, 0o555)
    _chmod(Path(workspace), 0o555)
    return f"data/{filename}"


def _chmod(path: Path, mode: int) -> None:
    try:
        path.chmod(mode)
    except OSError:
        logger.debug("Could not chmod %s", path, exc_info=True)


def unlock_workspace(workspace: Path) -> None:
    root = Path(workspace)
    if not root.exists():
        return
    for path in [root, *root.rglob("*")]:
        _chmod(path, 0o755 if path.is_dir() else 0o644)


def lock_workspace_except_out(workspace: Path) -> None:
    root = Path(workspace)
    if not root.exists():
        return
    for path in root.rglob("*"):
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        if relative.parts and relative.parts[0] == "out":
            continue
        _chmod(path, 0o555 if path.is_dir() else 0o444)
    _chmod(root, 0o555)
    out_dir = root / "out"
    if out_dir.exists():
        _chmod(out_dir, 0o755)
        for path in out_dir.rglob("*"):
            _chmod(path, 0o755 if path.is_dir() else 0o644)


def restore_generated_files(db: Session, session_id: int, workspace: Path) -> List[str]:
    out_dir = Path(workspace) / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    restored: List[str] = []
    known: set[str] = set()
    rows = (
        db.query(AIChatAttachment)
        .filter(
            AIChatAttachment.session_id == int(session_id),
            AIChatAttachment.source == GENERATED_SOURCE,
        )
        .order_by(AIChatAttachment.id.asc())
        .all()
    )
    for row in rows:
        filename = safe_output_filename(row.filename)
        data = bytes(row.file_bytes or b"")
        if not filename or not data:
            continue
        (out_dir / filename).write_bytes(data)
        restored.append(f"out/{filename}")
        known.add(filename)
    for path in _iter_output_files(workspace):
        if path.name in known:
            continue
        try:
            path.unlink()
        except OSError:
            logger.debug("Could not remove stale generated file %s", path, exc_info=True)
    return restored


def _iter_output_files(workspace: Path) -> List[Path]:
    out_dir = (Path(workspace) / "out").resolve()
    if not out_dir.is_dir():
        return []
    files: List[Path] = []
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if out_dir not in resolved.parents and resolved != out_dir:
            continue
        if resolved.name.lower() == "readme.md":
            continue
        files.append(resolved)
    return files


def harvest_output_files(
    db: Session,
    *,
    session_id: int,
    user_id: int,
    workspace: Path,
) -> List[Dict[str, Any]]:
    published: List[Dict[str, Any]] = []
    existing = {
        row.filename: row
        for row in db.query(AIChatAttachment)
        .filter(
            AIChatAttachment.session_id == int(session_id),
            AIChatAttachment.source == GENERATED_SOURCE,
        )
        .all()
    }
    generated_count = len(existing)
    present: set[str] = set()
    mutated = False
    for path in _iter_output_files(workspace):
        filename = safe_output_filename(path.name)
        ext = Path(filename).suffix.lower()
        if not filename or ext not in GENERATED_EXTENSIONS:
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if not data or len(data) > MAX_FILE_BYTES:
            continue
        if ext in BINARY_GENERATED_EXTENSIONS:
            from app.services.ai.ai_chat_file_builder import generated_binary_is_valid

            if not generated_binary_is_valid(filename, data):
                continue
        present.add(filename)
        try:
            text = extract_text_from_bytes(filename, data, MIME_BY_EXT.get(ext))
        except Exception:
            logger.debug("Generated file text extract failed for %s", filename, exc_info=True)
            text = ""
        row = existing.get(filename)
        if row is None:
            if generated_count >= MAX_GENERATED_FILES_PER_SESSION:
                continue
            row = AIChatAttachment(
                session_id=int(session_id),
                user_id=int(user_id),
                filename=filename,
                mime_type=MIME_BY_EXT.get(ext, "text/plain"),
                extracted_text=text,
                char_count=len(text),
                file_bytes=data,
                size_bytes=len(data),
                kind=attachment_kind(filename, MIME_BY_EXT.get(ext)),
                source=GENERATED_SOURCE,
                message_id=None,
            )
            db.add(row)
            existing[filename] = row
            generated_count += 1
            mutated = True
        else:
            if bytes(row.file_bytes or b"") == data and row.user_id == int(user_id):
                if row.message_id is None:
                    published.append(_file_payload(row))
                continue
            row.file_bytes = data
            row.size_bytes = len(data)
            row.extracted_text = text
            row.char_count = len(text)
            row.mime_type = MIME_BY_EXT.get(ext, row.mime_type)
            row.kind = attachment_kind(filename, row.mime_type)
            row.message_id = None
            mutated = True
        db.flush()
        published.append(_file_payload(row))
    for filename, row in list(existing.items()):
        if filename in present:
            continue
        db.delete(row)
        existing.pop(filename, None)
        mutated = True
    if mutated:
        db.commit()
        for item in published:
            row = existing.get(item["filename"])
            if row is not None:
                db.refresh(row)
                item["id"] = row.id
                item["message_id"] = row.message_id
    return published


def bind_generated_attachments(db: Session, session_id: int, message_id: int) -> int:
    rows = (
        db.query(AIChatAttachment)
        .filter(
            AIChatAttachment.session_id == int(session_id),
            AIChatAttachment.source == GENERATED_SOURCE,
            AIChatAttachment.message_id.is_(None),
        )
        .all()
    )
    for row in rows:
        row.message_id = int(message_id)
    if rows:
        db.commit()
    return len(rows)


def _file_payload(row: AIChatAttachment) -> Dict[str, Any]:
    return {
        "id": row.id,
        "filename": row.filename,
        "mime_type": row.mime_type,
        "size_bytes": row.size_bytes or 0,
        "kind": row.kind or "text",
        "source": GENERATED_SOURCE,
        "message_id": row.message_id,
    }
