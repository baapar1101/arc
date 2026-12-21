"""Tests for goods expense/income accounting service (unit-style with mocks where needed)."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.responses import ApiError
from app.services import goods_expense_income_service as svc


def test_money_and_qty_helpers():
	assert svc._money("10.456") == Decimal("10.46")
	assert svc._qty("1.2345678") == Decimal("1.234568")


def test_resolve_product_unit_cost():
	p = SimpleNamespace(base_purchase_price=Decimal("1500.5"))
	assert svc.resolve_product_unit_cost(p) == Decimal("1500.500000")
	p2 = SimpleNamespace(base_purchase_price=None)
	assert svc.resolve_product_unit_cost(p2) == Decimal("0")


def test_assert_account_kind_compatible_expense():
	acc = SimpleNamespace(code="70407", name="کسری")
	svc._assert_account_kind_compatible(acc, svc.DOC_KIND_EXPENSE)
	with pytest.raises(ApiError) as ei:
		svc._assert_account_kind_compatible(acc, svc.DOC_KIND_INCOME)
	detail = ei.value.detail
	assert isinstance(detail, dict)
	assert detail.get("error", {}).get("code") == "ACCOUNT_KIND_MISMATCH"


def test_assert_account_kind_compatible_income():
	acc = SimpleNamespace(code="60103", name="اضافه")
	svc._assert_account_kind_compatible(acc, svc.DOC_KIND_INCOME)
	with pytest.raises(ApiError):
		svc._assert_account_kind_compatible(acc, svc.DOC_KIND_EXPENSE)


def test_get_workflow_settings_defaults():
	biz = SimpleNamespace(
		goods_expense_income_workflow_mode=None,
		goods_expense_income_auto_post_in_simple_mode=True,
		goods_expense_income_default_expense_account_code=None,
		goods_expense_income_default_income_account_code=None,
		goods_expense_income_stock_count_mode=None,
		goods_expense_income_allow_manual_unit_cost=False,
		goods_expense_income_require_person=False,
	)
	s = svc.get_workflow_settings(biz)
	assert s["workflow_mode"] == "simple"
	assert s["default_expense_account_code"] == "70407"
	assert s["default_income_account_code"] == "60103"
	assert s["stock_count_mode"] == "goods_docs"


def test_get_workflow_settings_two_step():
	biz = SimpleNamespace(
		goods_expense_income_workflow_mode="two_step",
		goods_expense_income_auto_post_in_simple_mode=False,
		goods_expense_income_default_expense_account_code="70406",
		goods_expense_income_default_income_account_code="60103",
		goods_expense_income_stock_count_mode="ask",
		goods_expense_income_allow_manual_unit_cost=True,
		goods_expense_income_require_person=True,
	)
	s = svc.get_workflow_settings(biz)
	assert s["workflow_mode"] == "two_step"
	assert s["stock_count_mode"] == "ask"
	assert s["default_expense_account_code"] == "70406"
	assert s["require_person"] is True


def test_line_extra_from_payload_copies_variant_fields():
	raw = {
		"variant_id": 11,
		"allocations": [{"variant_id": 11, "quantity": 2}],
		"lot_allocations": [{"lot_id": 1, "quantity": 2}],
	}
	extra = svc._line_extra_from_payload(raw)
	assert extra["variant_id"] == 11
	assert extra["allocations"] == [{"variant_id": 11, "quantity": 2}]
	assert extra["lot_allocations"] == [{"lot_id": 1, "quantity": 2}]


def test_line_extra_promotes_single_allocation_variant_id():
	extra = svc._line_extra_from_payload({"allocations": [{"variant_id": 4, "quantity": 1}]})
	assert extra["variant_id"] == 4


def test_line_extra_promotes_variant_from_single_lot():
	extra = svc._line_extra_from_payload(
		{"lot_allocations": [{"lot_id": 3, "variant_id": 6, "quantity": 1}]}
	)
	assert extra["variant_id"] == 6


def test_line_extra_keeps_existing_extra_info_variant():
	extra = svc._line_extra_from_payload({"extra_info": {"variant_id": 8, "unit": "main"}})
	assert extra["variant_id"] == 8
	assert extra["unit"] == "main"


def test_validate_variant_line_skips_unique_and_plain_products():
	db = object()
	unique = SimpleNamespace(inventory_mode="unique", variant_mode="inventory")
	svc._validate_variant_line(db, 1, unique, {}, {}, Decimal("1"))
	plain = SimpleNamespace(inventory_mode="bulk", variant_mode="none")
	svc._validate_variant_line(db, 1, plain, {}, {}, Decimal("1"))


def test_validate_variant_line_requires_allocation_for_inventory_variant(monkeypatch):
	from app.services import variant_allocation_service

	def boom(*_args, **_kwargs):
		raise ApiError("VARIANT_REQUIRED", "VARIANT_REQUIRED", http_status=422)

	monkeypatch.setattr(variant_allocation_service, "validate_payload_for_product", boom)
	product = SimpleNamespace(inventory_mode="bulk", variant_mode="inventory")
	with pytest.raises(ApiError) as ei:
		svc._validate_variant_line(object(), 1, product, {}, {}, Decimal("1"))
	detail = ei.value.detail
	assert isinstance(detail, dict)
	assert detail.get("error", {}).get("code") == "VARIANT_REQUIRED"


def test_mcp_gei_line_schema_includes_variants():
	from app.services.ai.ai_function_extensions_mcp_gei import CREATE_GOODS_EXPENSE_INCOME_SCHEMA

	props = CREATE_GOODS_EXPENSE_INCOME_SCHEMA["properties"]["lines"]["items"]["properties"]
	assert "variant_id" in props
	assert "allocations" in props


def test_gei_post_attaches_variants_for_manual_documents():
	import inspect

	src = inspect.getsource(svc._create_warehouse_and_post)
	assert "attach_warehouse_line_from_payload" in src
	assert 'or attach_correction_variants)' not in src
	assert src.rfind("attach_warehouse_line_from_payload(") < src.rfind(
		"attach_warehouse_line_lots_from_payload("
	)


def test_stock_count_create_allows_zero_cost_lines():
	import inspect

	validate_src = inspect.getsource(svc._validate_and_build_lines)
	assert "allow_zero_cost" in validate_src
	assert 'details={"detail": i}' in validate_src
	create_src = inspect.getsource(svc.create_document)
	assert "stock_count" in create_src
	assert "allow_zero_cost" in create_src
	from_sc = inspect.getsource(svc.create_from_stock_count)
	assert '"source": "stock_count"' in from_sc
