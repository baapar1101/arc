"""Exercise real invoice HTML and physical PDF output on an isolated PostgreSQL server."""

import os
import re
from base64 import b64decode
from datetime import date
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from adapters.api.v1.invoices import router as invoices_router
from adapters.api.v1.report_templates import router as templates_router
from adapters.db.models import crm_chat as _crm_chat  # noqa: F401
from adapters.db.models.account import Account
from adapters.db.models.api_key import ApiKey
from adapters.db.models.business import Business, BusinessField, BusinessType
from adapters.db.models.business_permission import BusinessPermission
from adapters.db.models.currency import Currency
from adapters.db.models.document import Document
from adapters.db.models.document_line import DocumentLine
from adapters.db.models.fiscal_year import FiscalYear
from adapters.db.models.invoice_item_line import InvoiceItemLine
from adapters.db.models.person import Person
from adapters.db.models.product import Product
from adapters.db.models.report_template import ReportTemplate
from adapters.db.models.user import User
from adapters.db.session import Base, SessionLocal, engine
from app.core.error_handlers import register_error_handlers
from app.core.security import hash_api_key

pytestmark = pytest.mark.skipif(
    os.environ.get("HESABIX_STUDIO_REAL_PG_TEST") != "1",
    reason="requires the isolated studio real-invoice PostgreSQL fixture",
)
DATE = date(2026, 9, 2)
SCOPE = {"module_key": "invoices", "subtype": "detail"}
ADDRESS = "تهران، کوچهٔ شکوفه <نمونه>"
FOOTER = "Final payable total"


def _design(preset="A4", margins=(12, 12, 12, 12)):
    return {
        "schema_version": 1,
        "paper": {
            "preset": preset,
            "orientation": "portrait",
            "margins_mm": dict(zip(("top", "right", "bottom", "left"), margins, strict=True)),
        },
        "nodes": [
            {"id": 0, "kind": "column", "children": [1, 2, 3, 4], "gap": 8},
            {
                "id": 1, "kind": "text",
                "text": "{{invoice.code}} {{seller.name}} {{buyer.name}} {{buyer.address}}",
                "formats": {"buyer.address": {"hideEmpty": True}},
                "paint": {"paddingRight": 0, "color": "#223344"},
            },
            {
                "id": 2, "kind": "table", "collection": "lines", "fontSize": 12,
                "columns": ["lines[].product_name", "lines[].line_total"],
                "table": {
                    "cellPatterns": {"lines[].product_name": "{{lines[].product_code}} {{lines[].description}}"},
                    "footerField": "invoice.final_payable_total",
                },
            },
            {"id": 3, "kind": "table", "collection": "payments", "fontSize": 12,
             "columns": ["payments[].code", "payments[].total_amount"],
             "table": {"cellPatterns": {"empty": "Empty payments"}}},
            {
                "id": 4, "kind": "text",
                "text": "{{invoice.discount_total}} / {{invoice.tax_total}} / "
                        "{{customer_balance_info.current_balance}}",
            },
        ],
    }


def _api(app, business_id, token, year=None):
    return TestClient(
        app,
        headers={
            "Authorization": f"ApiKey {token}",
            "X-Business-ID": str(business_id),
            **({"X-Fiscal-Year-ID": str(year)} if year is not None else {}),
        },
    )


def _base(business):
    return f"/api/v1/report-templates/business/{business}/document-studio/designs"


@pytest.fixture(scope="module")
def scenario():
    with engine.begin() as conn:
        target = conn.execute(text("""
            SELECT current_database(), host(inet_server_addr()), inet_server_port(),
                   current_schema(), current_setting('server_version')
        """)).one()
        assert target[:4] == (
            "document_studio_phase3_validation", "127.0.0.1", 55493, "studio_real_invoice",
        )
        print(f"PostgreSQL fixture {target}")
    # Some models declare the same index with both index=True and Index(...).
    # Reuse the ORM table definitions for this fixture with one index per name.
    duplicates = []
    for table in Base.metadata.tables.values():
        names = set()
        for index in tuple(table.indexes):
            if index.name in names:
                table.indexes.remove(index)
                duplicates.append((table, index))
            names.add(index.name)
    try:
        Base.metadata.create_all(engine)
    finally:
        for table, index in duplicates:
            table.indexes.add(index)
    tag = uuid4().hex[:8]
    tokens = {name: uuid4().hex for name in ("owner", "outsider", "designer", "invoice_reader")}
    with SessionLocal.begin() as db:
        users = {}
        for name, token in tokens.items():
            user = User(email=f"{tag}-{name}@example.test", password_hash="synthetic", referral_code=uuid4().hex[:10])
            db.add(user)
            db.flush()
            users[name] = user.id
            db.add(ApiKey(user_id=user.id, key_hash=hash_api_key(token), key_type="session"))
        currency = Currency(name=f"studio-{tag}", title="Synthetic rial", code=tag, symbol="IRR")
        db.add(currency)
        db.flush()
        businesses = {}
        for role in ("owner", "outsider"):
            business = Business(
                name=f"Store-{role}", owner_id=users[role], default_currency_id=currency.id,
                business_type=BusinessType.SHOP, business_field=BusinessField.TRADING,
                invoice_profit_calculation_method="disabled",
            )
            db.add(business)
            db.flush()
            businesses[role] = business.id
        owner = businesses["owner"]
        for role, grants in (
            ("designer", {"report_templates": {"write": True}}),
            ("invoice_reader", {"invoices": {"view": True}}),
        ):
            db.add(BusinessPermission(business_id=owner, user_id=users[role],
                                      business_permissions={"join": True, **grants}))
        year = FiscalYear(business_id=owner, title="Test year", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
        old_year = FiscalYear(business_id=owner, title="Old year", start_date=date(2025, 1, 1), end_date=date(2025, 12, 31))
        outsider_year = FiscalYear(business_id=businesses["outsider"], title="Outside", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
        buyer = Person(business_id=owner, alias_name="خریدار نمونه", person_types="[]", address=ADDRESS)
        no_address = Person(business_id=owner, alias_name="خریدار دوم", person_types="[]")
        db.add_all([year, old_year, outsider_year, buyer, no_address])
        db.flush()

        def doc(code, *, kind="invoice_sales", scope=year, role="owner", extra=None):
            row = Document(
                business_id=businesses[role], fiscal_year_id=scope.id, currency_id=currency.id,
                created_by_user_id=users[role], document_type=kind, document_date=DATE,
                code=code, extra_info=extra,
            )
            db.add(row)
            db.flush()
            return row.id

        ledger = Account(business_id=owner, name="Customer ledger", account_type="person", code="110")
        cash = Account(business_id=owner, name="Cash account", account_type="asset", code="120")
        db.add_all([ledger, cash])
        db.flush()
        payment = doc("PAY-9531", kind="receipt")
        db.add_all([
            DocumentLine(document_id=payment, account_id=ledger.id, person_id=buyer.id, credit=700),
            DocumentLine(document_id=payment, account_id=cash.id, debit=700,
                         extra_info={"transaction_type": "cash_register"}),
        ])
        invoice = doc(
            "INV-STUDIO-847",
            extra={
                "person_id": buyer.id, "totals": {"gross": 40_000, "discount": 2_000, "tax": 3_800, "net": 41_800},
                "links": {"receipt_payment_document_ids": [payment]},
            },
        )
        db.add(DocumentLine(document_id=invoice, account_id=ledger.id, person_id=buyer.id, debit=41_800))
        product = Product(business_id=owner, name="کالای آزمایشی", code="STSKU", main_unit="عدد")
        db.add(product)
        db.flush()
        for index in range(1, 41):
            db.add(InvoiceItemLine(
                document_id=invoice, product_id=product.id, quantity=1,
                description=f"ROW{index:03d} شرح بلند فارسی برای آزمون شکست سطر، کالا با جزئیات کامل",
                extra_info={"unit_price": 1000, "line_discount": 50, "tax_amount": 95, "line_total": 1045},
            ))
        zero = doc("INV-STUDIO-ZERO", extra={
            "person_id": no_address.id,
            "totals": {"gross": 0, "discount": 0, "tax": 0, "net": 0},
        })
        db.add(InvoiceItemLine(document_id=zero, product_id=product.id, quantity=1, extra_info={"line_total": 0}))
        outsider = doc("OUTSIDE", scope=outsider_year, role="outsider")
        db.add(ReportTemplate(
            business_id=owner, module_key="invoices", subtype="detail", name="Published legacy",
            engine="jinja2", status="published", is_default=True, content_html="<h2>LEGACY-PUBLISHED {{ invoice.code }}</h2>",
            created_by=users["owner"],
        ))
        saved = owner, businesses["outsider"], year.id, old_year.id, outsider_year.id, invoice, zero, outsider, payment

    app = FastAPI()
    app.include_router(templates_router, prefix="/api/v1")
    app.include_router(invoices_router, prefix="/api/v1")
    register_error_handlers(app)
    return app, tokens, saved


def _save(client, business, design, scope=SCOPE):
    response = client.post(_base(business), params=scope, json={
        "name": "Printable draft", "request_id": str(uuid4()), "design": design,
    })
    assert response.status_code == 200, response.text
    return response.json()


def _render(client, business, saved, invoice, scope=SCOPE, version=None):
    return client.get(
        f"{_base(business)}/{saved['id']}/invoices/{invoice}/render",
        params={**scope, "expected_version": version or saved["version"]},
    )


def _pdf(data):
    from pypdf import PdfReader

    return PdfReader(BytesIO(data))


def _pdf_table_insets(page):
    # WeasyPrint emits the filled header cells as rectangles in CSS pixels.
    # Half of the one-pixel collapsed border is inside the printable box.
    px_to_mm = 25.4 / 96
    rectangles = [
        tuple(map(float, operands)) for operands, operator in page.get_contents().operations
        if operator == b"re" and len(operands) == 4 and operands[2] > 0 and operands[3] > 0
    ]
    left = min(rect[0] for rect in rectangles) * px_to_mm
    top = min(rect[1] for rect in rectangles) * px_to_mm
    right = float(page.mediabox.width) * 25.4 / 72 - max(rect[0] + rect[2] for rect in rectangles) * px_to_mm
    return top, right, left


def test_same_invoice_in_two_papers_and_legacy_print(scenario, tmp_path):
    app, tokens, (owner, _, year, _, _, invoice, zero, _, _) = scenario
    client = _api(app, owner, tokens["owner"], year)
    receipt_scope = {**SCOPE, "subtype": "receipt"}
    sheet = _save(client, owner, _design())
    receipt = _save(client, owner, _design("80mm", (3, 2, 4, 2)), receipt_scope)
    reopened = client.get(f"{_base(owner)}/{sheet['id']}", params=SCOPE)
    assert reopened.json()["design"] == _design()

    for draft, scope, width, configured in (
        (sheet, SCOPE, 210, (12, 12, 12, 12)),
        (receipt, receipt_scope, 80, (3, 2, 4, 2)),
    ):
        result = _render(client, owner, draft, invoice, scope)
        assert result.status_code == 200, result.text[:900]
        assert result.headers["cache-control"] == "no-store"
        body = result.json()
        assert body["invoice_code"] == "INV-STUDIO-847"
        assert body["design_version"] == 1
        margins = " ".join(f"{value}mm" for value in configured)
        assert f"margin:{margins};" in body["html"]
        assert ADDRESS.replace("<", "&lt;").replace(">", "&gt;") in body["html"]
        for value in ("STSKU", "PAY-9531", "700.0", "3800", "2000", "-41100.0", "41800.0"):
            assert value in body["html"], value
        data = b64decode(body["pdf_base64"])
        (tmp_path / f"invoice-{width}mm.pdf").write_bytes(data)
        pages = _pdf(data).pages
        assert len(pages) >= 2
        extracted = [page.extract_text() for page in pages]
        for page in pages:
            assert float(page.mediabox.width) * 25.4 / 72 == pytest.approx(width, abs=.01)
            assert float(page.mediabox.height) * 25.4 / 72 == pytest.approx(297, abs=.01)
        top, right, _, left = configured
        assert _pdf_table_insets(pages[1]) == pytest.approx((top, right, left), abs=.2)
        assert re.findall(r"ROW[0-9]{3}", "\n".join(extracted)) == [f"ROW{i:03d}" for i in range(1, 41)]
        assert all("Item or service name" in page for page in extracted[:-1])
        assert sum(page.count(FOOTER) for page in extracted) == 1
        assert "\n".join(extracted).index(FOOTER) > "\n".join(extracted).index("ROW040")
        print(f"{width} × 297 mm; {len(pages)} pages; margins {margins}; 40 rows ordered")

    empty = _render(client, owner, sheet, zero).json()["html"]
    assert '<bdi></bdi>' in empty
    assert "Empty payments" in empty
    assert re.search(r"<bdi>0(?:\.0)?</bdi> / <bdi>0(?:\.0)?</bdi>", empty)
    edited = client.put(
        f"{_base(owner)}/{receipt['id']}", params=receipt_scope,
        json={"name": "Printable draft", "expected_version": 1, "design": _design("80mm", (4, 5, 6, 7))},
    )
    assert edited.status_code == 200, edited.text
    assert _render(client, owner, receipt, invoice, receipt_scope).status_code == 409
    roll_with_new_margins = _render(client, owner, edited.json(), zero, receipt_scope).json()
    assert "margin:4mm 5mm 6mm 7mm;" in roll_with_new_margins["html"]
    assert "margin:12mm 12mm 12mm 12mm;" in _render(client, owner, sheet, zero).json()["html"]
    previous = client.get(f"/api/v1/invoices/business/{owner}/{invoice}/pdf")
    assert previous.status_code == 200, previous.text[:900]
    assert "LEGACY-PUBLISHED INV-STUDIO-847" in _pdf(previous.content).pages[0].extract_text()

    client.headers["Accept-Language"] = "fa"
    persian = _render(client, owner, edited.json(), invoice, receipt_scope).json()
    assert '<html lang="fa" dir="rtl">' in persian["html"]
    assert "جمع نهایی قابل پرداخت" in persian["html"]
    pdf_fa = b64decode(persian["pdf_base64"])
    (tmp_path / "invoice-80mm-fa.pdf").write_bytes(pdf_fa)
    persian_pages = _pdf(pdf_fa).pages
    assert any("خریدار" in page.extract_text() for page in persian_pages)
    assert persian_pages[0].extract_text().find("ROW001") >= 0

    legacy = _design()
    del legacy["paper"]
    legacy["nodes"][3]["columns"] = ["payments[].method_name", "payments[].amount"]
    old = _save(client, owner, {
        **legacy, "schema_version": 2, "mode": "visual", "html_source": "<script>inactive</script>",
    })
    assert client.get(f"{_base(owner)}/{old['id']}", params=SCOPE).json()["design"]["mode"] == "visual"
    output = _render(client, owner, old, invoice).json()
    assert (output["width_mm"], output["height_mm"]) == (210, 297)
    assert "inactive" not in output["html"]
    assert "700.0" in output["html"]
    assert "{{payments[]" not in output["html"]


def test_refuses_scope_business_year_permission_and_stale_version(scenario):
    app, tokens, (owner, outside, year, old_year, outsider_year, invoice, _, foreign_invoice, payment) = scenario
    client = _api(app, owner, tokens["owner"], year)
    outsider = _api(app, outside, tokens["outsider"], outsider_year)
    saved = _save(client, owner, _design())
    other = _save(outsider, outside, _design())
    assert _render(client, owner, saved, foreign_invoice).status_code in (403, 404)
    assert _render(client, owner, other, invoice).status_code == 404
    assert _render(client, owner, saved, payment).status_code == 404
    assert _render(client, owner, saved, invoice, {**SCOPE, "subtype": "receipt"}).status_code == 404
    assert _render(_api(app, owner, tokens["owner"], old_year), owner, saved, invoice).status_code == 404
    assert _render(_api(app, owner, tokens["owner"]), owner, saved, invoice).status_code == 400
    for role in ("designer", "invoice_reader"):
        assert _render(_api(app, owner, tokens[role], year), owner, saved, invoice).status_code == 403
    assert _render(client, owner, saved, invoice, version=2).status_code == 409
    raw = _save(client, owner, {
        **_design(), "schema_version": 2, "mode": "html", "html_source": "<h1>Raw source</h1>",
    })
    assert _render(client, owner, raw, invoice).status_code == 422
