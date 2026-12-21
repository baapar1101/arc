"""Designed chat reports render to PDF without network or outside files."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.services.ai.ai_attachment_service import extract_text_from_bytes
from app.services.ai.ai_chat_html_pdf import (
    ChatPdfError,
    RestrictedReportFetcher,
    prepare_report_html,
    render_html_file_to_pdf,
    render_html_file_to_pdf_with_timeout,
    resolve_report_html,
    sanitize_report_html,
)
from app.services.ai.ai_chat_report_kit import apply_report_kit, parse_report_number
from app.services.ai.ai_chat_workspace_files import harvest_output_files, prepare_workspace_dirs
from app.services.ai.ai_function_extensions_chat_files import render_chat_pdf_handler
from app.services.ai.function_registry import registry


_REPORT_HTML = """<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8" />
  <title>گزارش فروش</title>
  <style>
    @page { size: A4; margin: 16mm; }
    body { font-family: Tahoma, sans-serif; }
    table { width: 100%; border-collapse: collapse; }
    td, th { border: 1px solid #ccc; padding: 6px; }
  </style>
</head>
<body>
  <h1>گزارش فروش سه ماه</h1>
  <table>
    <tr><th>ماه</th><th>فروش</th></tr>
    <tr><td>مهر</td><td>120</td></tr>
  </table>
  <svg xmlns="http://www.w3.org/2000/svg" width="240" height="80" viewBox="0 0 240 80">
    <rect x="10" y="20" width="40" height="50" fill="#0EA5E9" />
    <rect x="70" y="35" width="40" height="35" fill="#001870" />
  </svg>
  <script>window.location='https://example.com'</script>
  <img src="https://example.com/logo.png" />
</body>
</html>
"""


def test_sanitize_removes_script_and_keeps_table_and_svg():
    cleaned = sanitize_report_html(_REPORT_HTML)
    assert "<script" not in cleaned.lower()
    assert "<table" in cleaned
    assert "viewBox" in cleaned
    assert "گزارش فروش سه ماه" in cleaned


def test_fetcher_blocks_network_and_files_outside_report(tmp_path: Path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    fetcher = RestrictedReportFetcher(out_dir)
    with pytest.raises(ValueError, match="REMOTE_FETCH_BLOCKED"):
        fetcher("https://example.com/logo.png")
    with pytest.raises(ValueError, match="FILE_OUTSIDE_REPORT"):
        fetcher(secret.resolve().as_uri())
    with pytest.raises(ValueError, match="DATA_URI_BLOCKED"):
        fetcher("data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==")


def test_render_embeds_persian_font_table_and_chart(tmp_path: Path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    html_path = out_dir / "گزارش.html"
    html_path.write_text(_REPORT_HTML, encoding="utf-8")
    pdf_path = out_dir / "گزارش.pdf"
    data = render_html_file_to_pdf(html_path, pdf_path, out_dir)
    assert data.startswith(b"%PDF")
    from pypdf import PdfReader
    import io

    fonts = PdfReader(io.BytesIO(data)).pages[0]["/Resources"]["/Font"].get_object()
    base_fonts = " ".join(str(item.get_object().get("/BaseFont") or "") for item in fonts.values())
    assert "Tahoma" in base_fonts or "YekanBakhFaNum" in base_fonts or "Vazirmatn" in base_fonts
    text = extract_text_from_bytes("گزارش.pdf", data, "application/pdf")
    compact = "".join(text.split())
    assert "گزارش" in text or "ﮔﺰارش" in text
    assert "فروش" in text or "ﻓﺮوش" in text
    assert "مهر" in text or "ﻣﻬﺮ" in text
    assert "120" in compact


def test_timeout_renderer_writes_pdf(tmp_path: Path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    html_path = out_dir / "report.html"
    html_path.write_text(_REPORT_HTML, encoding="utf-8")
    pdf_path = out_dir / "report.pdf"
    data = render_html_file_to_pdf_with_timeout(html_path, pdf_path, out_dir, timeout=45)
    assert data.startswith(b"%PDF")
    assert pdf_path.is_file()


def test_resolve_rejects_path_escape_and_non_html(tmp_path: Path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    (out_dir / "report.html").write_text("<html><body>ok</body></html>", encoding="utf-8")
    (tmp_path / "outside.html").write_text("<html></html>", encoding="utf-8")
    with pytest.raises(ChatPdfError, match="HTML_NOT_FOUND"):
        resolve_report_html(out_dir, "../outside.html")
    with pytest.raises(ChatPdfError, match="INVALID_HTML_FILENAME"):
        resolve_report_html(out_dir, "report.pdf")


def test_handler_writes_pdf_into_session_out(monkeypatch, tmp_path: Path):
    prepare_workspace_dirs(tmp_path)
    (tmp_path / "out" / "فروش.html").write_text(_REPORT_HTML, encoding="utf-8")
    monkeypatch.setattr(
        "app.services.ai.grok_build_runtime.catalog_workspace_root",
        lambda session_id: tmp_path,
    )
    result = render_chat_pdf_handler(
        {"html_filename": "فروش.html", "pdf_filename": "فروش-سه-ماه"},
        {"session_id": 44},
    )
    assert result["ok"] is True
    assert result["filename"] == "فروش-سه-ماه.pdf"
    pdf = tmp_path / "out" / "فروش-سه-ماه.pdf"
    assert pdf.read_bytes().startswith(b"%PDF")


def test_report_kit_keeps_model_layout_and_draws_chart(tmp_path: Path):
    source = """<!DOCTYPE html><html lang="fa" dir="rtl"><head>
    <style>body { background: #fff; } h1 { color: #0f766e; }</style>
    </head><body>
    <header><strong>سیم و کابل باختر</strong><span>گزارش بدهکاران</span></header>
    <h1>گزارش فروش</h1>
    <p>فروش سه ماه اخیر از دفتر فروش آمده است.</p>
    <div class="hx-kpi-row"><div class="hx-kpi" data-label="جمع فروش" data-value="۱٬۲۴۰" data-unit="ریال"></div></div>
    <table>
      <tr><th>ماه</th><th>فروش</th></tr>
      <tr><td>مهر</td><td>۳۸۰</td></tr>
      <tr><td>آبان</td><td>۴۱۰</td></tr>
      <tr><td>آذر</td><td>۴۵۰</td></tr>
    </table>
    <figure class="hx-chart" data-chart="bar" data-labels="مهر|آبان|آذر" data-values="380|410|450" data-title="فروش ماهانه"></figure>
    <figure class="hx-chart" data-chart="pie" data-labels="مهر|آبان|آذر" data-values="380|410|450" data-title="سهم ماه"></figure>
    </body></html>"""
    designed = apply_report_kit(source)
    assert "hx-cover" not in designed
    assert "سیم و کابل باختر" in designed
    assert "جمع فروش" in designed
    assert "جمع فروش" in designed
    assert "ریال" in designed
    assert designed.count("<svg") == 2
    assert "data-chart" not in designed
    assert parse_report_number("۴۵۰") == 450
    prepared = prepare_report_html(source, tmp_path)
    assert "YekanBakhFaNum" in prepared
    assert prepared.find("hx-report-base") < prepared.find("background: #fff")
    assert "<article class='hx-page hx-cover'>" not in prepared
    assert "تهیه‌شده از داده‌های حسابیکس" not in prepared


def test_plain_numeric_table_is_not_forced_into_a_chart():
    source = """<html><body><h1>فروش</h1>
    <table><tr><th>ماه</th><th>مبلغ</th></tr>
    <tr><td>مهر</td><td>120</td></tr>
    <tr><td>آبان</td><td>140</td></tr></table>
    </body></html>"""
    designed = apply_report_kit(source)
    assert "<svg" not in designed
    assert "مهر" in designed


def test_large_chart_numbers_are_scaled_with_a_multiplier_note():
    source = """<figure class="hx-chart" data-chart="bar" data-unit="ریال"
    data-labels="الف|ب|ج" data-values="12000000|13500000|15000000" data-title="فروش"></figure>"""
    designed = apply_report_kit(source)
    assert "×۱٬۰۰۰٬۰۰۰" in designed
    assert "ریال" in designed
    assert ">۱۲<" in designed or ">۱۲</b>" in designed
    assert "۱۲۰۰۰۰۰۰" not in designed
    assert "۱۲٬۰۰۰٬۰۰۰" not in designed


def test_mixed_magnitude_chart_keeps_small_values_visible():
    source = """<figure class="hx-chart" data-chart="bar"
    data-labels="بزرگ|کوچک" data-values="6531250000|38500000" data-title="مانده"></figure>"""
    designed = apply_report_kit(source)
    assert "×۱٬۰۰۰٬۰۰۰" in designed
    assert "×۱٬۰۰۰٬۰۰۰٬۰۰۰" not in designed
    assert ">۰<" not in designed
    assert "۰٫۰" not in designed


def test_numeric_and_date_cells_stay_together():
    source = """<table><tr><th>تاریخ</th><th>مبلغ</th><th>نام</th></tr>
    <tr><td>۱۴۰۵/۰۹/۲۸</td><td>۶٬۵۳۱٬۲۵۰٬۰۰۰</td><td>مبین امین</td></tr></table>"""
    designed = apply_report_kit(source)
    assert designed.count("hx-cell--keep") == 2
    assert "مبین امین" in designed


def test_wide_table_is_marked_dense():
    source = """<table><tr>
    <th>۱</th><th>۲</th><th>۳</th><th>۴</th><th>۵</th><th>۶</th><th>۷</th>
    </tr><tr><td>a</td><td>b</td><td>c</td><td>d</td><td>e</td><td>f</td><td>g</td></tr></table>"""
    designed = apply_report_kit(source)
    assert "hx-table--dense" in designed


def test_prepare_drops_remote_image(tmp_path: Path):
    prepared = prepare_report_html(_REPORT_HTML, tmp_path)
    assert "https://example.com/logo.png" not in prepared
    assert "<script" not in prepared.lower()


def test_render_tool_is_registered_and_user_scoped():
    fn = registry.get_function("render_chat_pdf")
    plain = registry.get_function("create_chat_file")
    assert fn is not None
    assert plain is not None
    assert fn.is_readonly is True
    assert fn.permission_policy == "user_context"
    assert plain.permission_policy == "user_context"


def test_harvest_publishes_rendered_pdf(attach_db, tmp_path: Path):
    prepare_workspace_dirs(tmp_path)
    html_path = tmp_path / "out" / "report.html"
    html_path.write_text(_REPORT_HTML, encoding="utf-8")
    render_html_file_to_pdf(html_path, tmp_path / "out" / "report.pdf", tmp_path / "out")
    published = harvest_output_files(attach_db, session_id=7, user_id=1, workspace=tmp_path)
    names = {item["filename"] for item in published}
    assert "report.pdf" in names
    assert "report.html" in names


@pytest.fixture
def attach_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.schema import CreateTable

    from adapters.db.models.ai_chat_attachment import AIChatAttachment
    from adapters.db.models.ai_chat_message import AIChatMessage
    from adapters.db.models.ai_chat_session import AIChatSession
    from adapters.db.models.user import User

    engine = create_engine("sqlite://")
    tables = (User, AIChatSession, AIChatMessage, AIChatAttachment)
    with engine.begin() as connection:
        for model in tables:
            connection.execute(CreateTable(model.__table__, include_foreign_key_constraints=[]))
    with Session(engine, autoflush=False, expire_on_commit=False) as db:
        db.add(User(id=1, first_name="Test", last_name="Owner", password_hash="fixture", referral_code="CHATPDF"))
        db.add(AIChatSession(id=7, user_id=1, title="گفتگو"))
        db.commit()
        yield db
