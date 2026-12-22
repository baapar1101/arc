from __future__ import annotations

from pathlib import Path

from app.core.i18n import Translator
from app.services.pdf.template_renderer import render_template
from app.services.report_template_scope_registry import is_known_scope

_TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"


def test_receipt_scope_is_registered():
	assert is_known_scope("invoices", "receipt") is True


def test_receipt_html_renders_narrow_layout():
	html = render_template(
		"pdf/invoices/receipt.html",
		{
			"title_text": "فاکتور فروش",
			"business_name": "فروشگاه نمونه",
			"business_logo_data_uri": None,
			"invoice": {
				"code": "INV-80",
				"issue_date": "1405/01/01",
				"title": "فاکتور فروش",
				"is_proforma": False,
				"invoice_type_name": "فروش",
				"subtotal": 1000,
				"discount_total": 0,
				"tax_total": 0,
				"payable_total": 1000,
				"final_payable_total": 1000,
				"invoice_adjustments": [],
			},
			"lines": [
				{
					"product_name": "نان",
					"product_code": "B1",
					"quantity": 2,
					"quantity_display": "2",
					"unit_display": "عدد",
					"unit_price": 500,
					"line_total": 1000,
					"description": "",
				}
			],
			"buyer": {"name": "مشتری", "mobile": "09120000000"},
			"seller": {"name": "فروشنده"},
			"payments": [],
			"is_fa": True,
			"show_summary_discount": False,
			"show_summary_tax": False,
			"show_invoice_verify_qr": False,
			"invoice_verify_qr_data_uri": None,
			"business_stamp_data_uri": None,
			"invoice_footer_note": None,
			"show_footer_print_time": True,
			"show_footer_preparer": True,
			"generated_at": "1405/01/01 12:00",
			"issuer_name": "کاربر",
			"paper_size": "80mm",
			"orientation": "portrait",
			"page_size_css": "80mm 297mm",
			"hide_page_numbers": True,
			"fa_font_url_regular": "",
			"fa_font_url_bold": "",
			"footer_text": "",
		},
	)
	assert "INV-80" in html
	assert "نان" in html
	assert "80mm 297mm" in html
	assert "ادامه فاکتور" in html
	assert "قابل پرداخت" in html
	assert 'content: "صفحه ' not in html


class _Tr:
	def t(self, key, default=None):
		return default or key


def test_detail_html_renders_invoice_adjustments():
	html = render_template(
		"pdf/invoices/detail.html",
		{
			"title_text": "فاکتور فروش",
			"business_name": "فروشگاه نمونه",
			"business_logo_data_uri": None,
			"invoice": {
				"code": "INV-ADJ",
				"issue_date": "1405/01/01",
				"title": "فاکتور فروش",
				"is_proforma": False,
				"invoice_type_name": "فروش",
				"subtotal": 1000,
				"discount_total": 0,
				"tax_total": 0,
				"payable_total": 1500,
				"final_payable_total": 1500,
				"adjustments_additions_total": 500,
				"adjustments_deductions_total": 0,
				"invoice_adjustments": [
					{
						"kind": "addition",
						"kind_label": "Addition",
						"amount": 500,
						"tax_rate": 0,
						"tax_amount": 0,
						"total": 500,
						"account_code": "7",
						"account_name": "حمل",
						"description": "کرایه",
					}
				],
			},
			"lines": [
				{
					"product_name": "نان",
					"product_code": "B1",
					"quantity": 2,
					"quantity_display": "2",
					"unit_display": "عدد",
					"unit_price": 500,
					"line_total": 1000,
					"description": "",
				}
			],
			"buyer": {"name": "مشتری", "mobile": "09120000000"},
			"seller": {"name": "فروشنده"},
			"payments": [],
			"is_fa": True,
			"tr": _Tr(),
			"show_summary_discount": False,
			"show_summary_tax": False,
			"show_invoice_verify_qr": False,
			"invoice_verify_qr_data_uri": None,
			"business_stamp_data_uri": None,
			"invoice_footer_note": None,
			"show_footer_print_time": True,
			"show_footer_preparer": True,
			"generated_at": "1405/01/01 12:00",
			"issuer_name": "کاربر",
			"paper_size": "A4",
			"orientation": "landscape",
			"page_size_css": "A4 landscape",
			"hide_page_numbers": False,
			"fa_font_url_regular": "",
			"fa_font_url_bold": "",
			"footer_text": "",
		},
	)
	assert "INV-ADJ" in html
	assert "Invoice adjustments" in html
	assert "کرایه" in html
	assert "Addition" in html


def test_persian_invoice_detail_row_header_is_radif():
	html = render_template(
		"pdf/invoices/detail.html",
		{
			"title_text": "فاکتور فروش",
			"business_name": "فروشگاه نمونه",
			"business_logo_data_uri": None,
			"invoice": {
				"code": "INV-ROW",
				"issue_date": "1405/01/01",
				"title": "فاکتور فروش",
				"is_proforma": False,
				"invoice_type_name": "فروش",
				"subtotal": 1000,
				"discount_total": 0,
				"tax_total": 0,
				"payable_total": 1000,
				"final_payable_total": 1000,
				"invoice_adjustments": [
					{
						"kind": "addition",
						"kind_label": "اضافه",
						"amount": 100,
						"tax_rate": 0,
						"tax_amount": 0,
						"total": 100,
						"account_code": "7",
						"account_name": "حمل",
						"description": "کرایه",
					}
				],
			},
			"lines": [
				{
					"product_name": "نان",
					"product_code": "B1",
					"quantity": 2,
					"quantity_display": "2",
					"unit_display": "عدد",
					"unit_price": 500,
					"line_total": 1000,
					"description": "",
				}
			],
			"buyer": {"name": "مشتری", "mobile": "09120000000"},
			"seller": {"name": "فروشنده"},
			"payments": [],
			"is_fa": True,
			"locale": "fa",
			"tr": Translator("fa"),
			"show_summary_discount": False,
			"show_summary_tax": False,
			"show_invoice_verify_qr": False,
			"invoice_verify_qr_data_uri": None,
			"business_stamp_data_uri": None,
			"invoice_footer_note": None,
			"show_footer_print_time": True,
			"show_footer_preparer": True,
			"generated_at": "1405/01/01 12:00",
			"issuer_name": "کاربر",
			"paper_size": "A4",
			"orientation": "landscape",
			"page_size_css": "A4 landscape",
			"hide_page_numbers": False,
			"fa_font_url_regular": "",
			"fa_font_url_bold": "",
			"footer_text": "",
		},
	)
	assert "<th>ردیف</th>" in html
	assert "<th>خیر</th>" not in html
	assert html.count("<th>ردیف</th>") >= 2


def test_pdf_row_number_headers_do_not_use_boolean_no_key():
	templates = [
		"pdf/invoices/detail.html",
		"pdf/receipts_payments/detail.html",
		"pdf/transfers/detail.html",
	]
	for relative in templates:
		text = (_TEMPLATES_DIR / relative).read_text(encoding="utf-8")
		assert 'tr.t("UI_ROW_NUMBER", default="No.")' in text
		assert 'tr.t("UI_NO", default="No.")' not in text
