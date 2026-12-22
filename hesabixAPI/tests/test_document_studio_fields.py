import re

import pytest

from app.services.document_studio_fields import studio_field_catalog
from app.services.report_template_scope_registry import catalog

_PATH = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")


@pytest.mark.parametrize("scope", catalog(), ids=lambda scope: scope["scope_id"])
def test_each_studio_scope_has_explicit_unique_insertable_fields(scope):
    fields = studio_field_catalog(scope["module_key"], scope["subtype"])
    assert fields
    assert len({field["id"] for field in fields}) == len(fields)
    for field in fields:
        path = field["path"]
        collection = field.get("collection")
        assert _PATH.fullmatch(path)
        assert not collection or _PATH.fullmatch(collection)
        assert field["type"] in {"text", "number", "date", "boolean", "image"}
        assert not collection or field["type"] != "image"
        assert field["id"] == (f"{collection}[].{path}" if collection else path)
        for language in ("fa", "en"):
            assert field[f"group_{language}"]
            assert field[f"title_{language}"] != field["id"]
            assert field[f"description_{language}"] != field[f"title_{language}"]


@pytest.mark.parametrize("subtype", ["detail", "receipt"])
def test_invoice_print_types_declare_optional_parties_and_separate_collections(subtype):
    fields = {field["id"]: field for field in studio_field_catalog("invoices", subtype)}
    for party in ("buyer", "seller"):
        for key in ("name", "address", "mobile", "phone", "postal_code", "national_id", "economic_code"):
            assert fields[f"{party}.{key}"]["group"] == party
    assert fields["buyer.address"]["title_fa"] == "آدرس خریدار"
    assert fields["lines[].product_code"]["collection"] == "lines"
    assert fields["payments[].total_amount"]["collection"] == "payments"
    assert fields["invoice.invoice_adjustments[].amount"]["collection"] == "invoice.invoice_adjustments"
    assert fields["installment_plan.data.schedule[].seq"]["collection"] == "installment_plan.data.schedule"
    assert fields["invoice_verify_qr_data_uri"]["type"] == "image"
    assert not fields.keys() & {"payments[].method_name", "reference", "fa_font_url_regular"}


def test_list_and_non_invoice_bindings_stay_in_scope():
    invoice = {field["id"] for field in studio_field_catalog("invoices", "list")}
    assert {"items[].code", "items[].total_amount", "items[].counterparty"} <= invoice
    assert not invoice & {"buyer.address", "items[].payable_total", "table_rows_html", "payments[].total_amount"}
    transfers = {field["id"] for field in studio_field_catalog("transfers", "detail")}
    assert {"commission", "account_lines[].side"} <= transfers
    assert not transfers & {"buyer.address", "person_lines[].person_name"}
    postal = {field["id"] for field in studio_field_catalog("warehouse_documents", "postal_label")}
    assert {"receiver.postal_code", "lines_summary"} <= postal
    assert "document.lines[].product_name" not in postal
    assert studio_field_catalog("trial_balance", "reports/trial-balance") == []
