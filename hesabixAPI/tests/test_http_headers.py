from starlette.datastructures import MutableHeaders

from app.core.http_headers import content_disposition


def test_content_disposition_ascii_filename_is_quoted():
    assert content_disposition("contract.docx") == 'attachment; filename="contract.docx"'


def test_content_disposition_persian_filename_is_rfc5987_and_latin1_safe():
    header = content_disposition("قرارداد توسعه نرم_افزار حسابیکس (1).docx")
    MutableHeaders()["Content-Disposition"] = header
    assert "filename=" in header
    header.encode("latin-1")
    assert "filename*=UTF-8''" in header
    assert ".docx" in header
    assert "قرارداد" not in header.split("filename*=", 1)[0]


def test_content_disposition_inline_pdf():
    header = content_disposition("نیازمندی های حسابداری پلاسکو پارس_3.pdf", disposition="inline")
    assert header.startswith("inline;")
    header.encode("latin-1")
