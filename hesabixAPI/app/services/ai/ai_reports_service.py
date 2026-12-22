"""
اجرای گزارش‌های AI — فاز ۶ (یک نقطهٔ ورود برای get_report).
"""
from __future__ import annotations

from app.services.ai.ai_mcp_tool_util import mcp_fmt

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.auth_dependency import AuthContext
from app.services.ai.ai_permission_map import has_any_ai_tool_permission
from app.services.ai.ai_reports_catalog import (
    REPORT_DEFINITIONS,
    REPORT_TYPES,
    ReportDefinition,
    get_report_definition,
)

_MAX_TAKE = 200
_PLUGIN_CHECKERS = {
    "distribution": "app.core.distribution_plugin_dependency.check_distribution_plugin_active",
    "basalam_connector": "app.core.basalam_plugin_dependency.check_basalam_plugin_active",
    "woocommerce_hesabix": "app.core.woocommerce_plugin_dependency.check_woocommerce_plugin_active",
    "advanced_production": "app.core.advanced_production_plugin_dependency.check_advanced_production_plugin_active",
}


def _pag(args: Dict[str, Any]) -> Dict[str, int]:
    take = max(1, min(int(args.get("take") or 50), _MAX_TAKE))
    skip = max(0, int(args.get("skip") or 0))
    return {"skip": skip, "take": take}


def _date_kw(args: Dict[str, Any], *, db: Session, business_id: int) -> Dict[str, Any]:
    kw: Dict[str, Any] = {
        "fiscal_year_id": args.get("fiscal_year_id"),
        "currency_id": args.get("currency_id"),
        "date_from": args.get("from_date"),
        "date_to": args.get("to_date"),
    }
    kw.update(_pag(args))
    return kw


def _ids_arg(args: Dict[str, Any], key: str) -> Optional[List[int]]:
    raw = args.get(key)
    if raw is None and key == "account_ids" and args.get("account_id") is not None:
        return [int(args["account_id"])]
    if isinstance(raw, list):
        return [int(x) for x in raw if x is not None]
    if raw is not None:
        return [int(raw)]
    return None


def _as_date(value: Any) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _search_activity_logs_for_report(db: Session, business_id: int, filters: Dict[str, Any]) -> Any:
    """جدا از execute تا تست بتواند بدون cycle فاز ۳ پچ کند."""
    import app.services.ai.ai_query_service  # noqa: F401

    from app.services.ai.ai_query_phase3_service import search_activity_logs

    return search_activity_logs(db, business_id, filters)


def plugin_is_active(db: Optional[Session], business_id: int, plugin_code: Optional[str]) -> bool:
    """گزارش بدون افزونه همیشه فعال است. بدون db، افزونه fail-closed است."""
    code = (plugin_code or "").strip()
    if not code:
        return True
    if db is None or not business_id:
        return False
    path = _PLUGIN_CHECKERS.get(code)
    if not path:
        return False
    module_name, func_name = path.rsplit(".", 1)
    try:
        from importlib import import_module

        fn = getattr(import_module(module_name), func_name)
        return bool(fn(db, int(business_id)))
    except Exception:
        return False


def _report_item(d: ReportDefinition) -> Dict[str, Any]:
    return {
        "report_type": d.report_type,
        "label_fa": d.label_fa,
        "category": d.category,
        "required_params": list(d.requires),
        "description": d.description or d.label_fa,
        "ui_key": d.resolved_ui_key(),
        "plugin_code": d.plugin_code,
    }


def list_available_reports(
    ctx: AuthContext,
    *,
    business_id: Optional[int] = None,
    category: Optional[str] = None,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """گزارش‌هایی که کاربر فعلی مجاز به فراخوانی آن‌هاست."""
    bid = business_id or ctx.business_id
    items: List[Dict[str, Any]] = []
    cat_filter = (category or "").strip().lower() or None
    for d in REPORT_DEFINITIONS:
        if cat_filter and d.category != cat_filter:
            continue
        if not has_any_ai_tool_permission(ctx, d.permissions, business_id=bid):
            continue
        if not plugin_is_active(db, int(bid or 0), d.plugin_code):
            continue
        items.append(_report_item(d))
    return {
        "items": items,
        "total": len(items),
        "categories": sorted({i["category"] for i in items}),
        "hint": "برای دریافت داده از get_report با report_type یکی از موارد بالا استفاده کنید.",
    }


def execute_ai_report(
    db: Session,
    business_id: int,
    report_type: str,
    args: Dict[str, Any],
    *,
    user_context: Optional[AuthContext] = None,
) -> Any:
    rt = (report_type or "").strip().lower()
    defn = get_report_definition(rt)
    if not defn:
        raise ValueError(mcp_fmt("AI_VF_4ff490f1db4e", rt=rt))
    if user_context is not None and not has_any_ai_tool_permission(
        user_context, defn.permissions, business_id=business_id
    ):
        raise ValueError(mcp_fmt("AI_VF_ee201f1cf05d", rt=rt))
    if not plugin_is_active(db, business_id, defn.plugin_code):
        raise ValueError(mcp_fmt("AI_VF_597cd33fc131", rt=rt))
    for req in defn.requires:
        if req == "account_ids" and not _ids_arg(args, "account_ids"):
            raise ValueError("AI_VE_8bdd7ac417e3")
        elif req not in args or args.get(req) is None:
            raise ValueError(mcp_fmt("AI_VF_27511f7e29b0", req=req, rt=rt))

    kw = _date_kw(args, db=db, business_id=business_id)

    if rt == "sales_by_product" or rt == "sales":
        from app.services.product_service import get_sales_by_product_report

        return get_sales_by_product_report(db, business_id, **kw)

    if rt == "item_movements":
        from app.services.product_service import get_item_movements_report

        pids = _ids_arg(args, "product_ids") or (
            [int(args["product_id"])] if args.get("product_id") else None
        )
        return get_item_movements_report(
            db, business_id, product_ids=pids, fiscal_year_id=kw.get("fiscal_year_id"),
            date_from=kw.get("date_from"), date_to=kw.get("date_to"),
            skip=kw["skip"], take=kw["take"],
        )

    if rt == "debtors":
        from app.services.person_service import get_debtors_report

        return get_debtors_report(
            db, business_id,
            fiscal_year_id=kw.get("fiscal_year_id"),
            date_from=kw.get("date_from"), date_to=kw.get("date_to"),
            skip=kw["skip"], take=kw["take"],
        )

    if rt == "creditors":
        from app.services.person_service import get_creditors_report

        return get_creditors_report(
            db, business_id,
            fiscal_year_id=kw.get("fiscal_year_id"),
            date_from=kw.get("date_from"), date_to=kw.get("date_to"),
            skip=kw["skip"], take=kw["take"],
        )

    if rt == "cash_flow":
        from app.services.receipt_payment_service import list_receipts_payments

        q_r = {
            "document_type": "receipt",
            "from_date": kw.get("date_from"),
            "to_date": kw.get("date_to"),
            "take": kw["take"],
            "skip": kw["skip"],
        }
        q_p = {**q_r, "document_type": "payment"}
        receipts = list_receipts_payments(db, business_id, q_r)
        payments = list_receipts_payments(db, business_id, q_p)
        total_r = sum(
            float((i.get("extra_info") or {}).get("total_amount") or 0)
            for i in receipts.get("items", [])
        )
        total_p = sum(
            float((i.get("extra_info") or {}).get("total_amount") or 0)
            for i in payments.get("items", [])
        )
        return {
            "total_receipts": total_r,
            "total_payments": total_p,
            "net_cash_flow": total_r - total_p,
        }

    if rt == "inventory_valuation":
        from adapters.db.models.product import Product
        from app.services.warehouse_service import get_warehouse_stock_report
        from decimal import Decimal

        stock = get_warehouse_stock_report(
            db,
            business_id,
            {
                "product_ids": [args["product_id"]] if args.get("product_id") else [],
                "as_of_date": args.get("as_of_date"),
                "include_zero": False,
            },
        )
        total = Decimal(0)
        items_out = []
        for item in stock.get("items", []):
            pid = item.get("product_id")
            product = db.query(Product).filter(Product.id == pid).first()
            if not product:
                continue
            qty = Decimal(str(item.get("quantity", 0)))
            price = Decimal(str(product.cost_price or product.base_purchase_price or 0))
            val = qty * price
            total += val
            items_out.append({"product_id": pid, "valuation": float(val)})
        return {"items": items_out, "total_valuation": float(total)}

    if rt == "purchase":
        return execute_ai_report(db, business_id, "daily_purchases", args)

    if rt == "daily_sales":
        from app.services.invoice_service import get_daily_sales_report

        return get_daily_sales_report(db, business_id, **kw)

    if rt == "daily_purchases":
        from app.services.invoice_service import get_daily_purchases_report

        return get_daily_purchases_report(db, business_id, **kw)

    if rt == "monthly_sales":
        from app.services.invoice_service import get_monthly_sales_report

        calendar_type = args.get("calendar_type")
        if not calendar_type and user_context is not None:
            calendar_type = user_context.get_calendar_type()
        return get_monthly_sales_report(
            db, business_id, calendar_type=calendar_type or "gregorian", **kw
        )

    if rt == "top_customers":
        from app.services.invoice_service import get_top_customers_report

        return get_top_customers_report(db, business_id, **kw)

    if rt == "top_suppliers":
        from app.services.invoice_service import get_top_suppliers_report

        return get_top_suppliers_report(db, business_id, **kw)

    if rt == "materials_consumption":
        from app.services.invoice_service import get_materials_consumption_report

        return get_materials_consumption_report(db, business_id, **kw)

    if rt == "production":
        from app.services.invoice_service import get_production_report

        return get_production_report(db, business_id, **kw)

    if rt.startswith("advprod_"):
        from app.services.advanced_production_service import run_named_report

        return run_named_report(
            db,
            business_id,
            rt,
            {
                "date_from": args.get("date_from") or args.get("from_date"),
                "date_to": args.get("date_to") or args.get("to_date"),
                "product_id": args.get("product_id"),
                "status": args.get("status"),
                "search": args.get("search"),
                "lot_code": args.get("lot_code"),
                "fixed_cost": args.get("fixed_cost"),
                "calendar_type": args.get("calendar_type"),
                "days_without_movement": args.get("days_without_movement"),
                "production_order_id": args.get("production_order_id"),
                "fiscal_year_id": args.get("fiscal_year_id"),
                "warehouse_id": args.get("warehouse_id"),
                "currency_id": args.get("currency_id"),
                "skip": args.get("skip") or 0,
                "take": args.get("take") or args.get("limit") or 50,
            },
        )

    if rt == "people_transactions":
        from app.services.person_service import get_people_transactions_report

        return get_people_transactions_report(
            db,
            business_id,
            person_ids=_ids_arg(args, "person_ids"),
            document_type=args.get("document_type"),
            search=args.get("search"),
            detail_level=args.get("detail_level") or "comprehensive",
            **{k: v for k, v in kw.items() if k != "detail_level"},
        )

    if rt == "bank_accounts_turnover":
        from app.services.bank_account_service import get_bank_accounts_turnover_report

        return get_bank_accounts_turnover_report(
            db,
            business_id,
            bank_account_ids=_ids_arg(args, "bank_account_ids"),
            **kw,
        )

    if rt == "cash_petty_turnover":
        from app.services.cash_register_service import get_cash_petty_turnover_report

        return get_cash_petty_turnover_report(
            db,
            business_id,
            cash_register_ids=_ids_arg(args, "cash_register_ids"),
            petty_cash_ids=_ids_arg(args, "petty_cash_ids"),
            **kw,
        )

    if rt == "inventory_stock":
        from app.services.product_service import get_inventory_stock_report

        return get_inventory_stock_report(
            db,
            business_id,
            product_ids=_ids_arg(args, "product_ids"),
            warehouse_ids=_ids_arg(args, "warehouse_ids"),
            category_ids=_ids_arg(args, "category_ids"),
            as_of_date=args.get("as_of_date"),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "inventory_kardex":
        from app.services.product_service import get_inventory_kardex_report

        return get_inventory_kardex_report(
            db,
            business_id,
            product_ids=_ids_arg(args, "product_ids"),
            warehouse_ids=_ids_arg(args, "warehouse_ids"),
            category_ids=_ids_arg(args, "category_ids"),
            fiscal_year_id=kw.get("fiscal_year_id"),
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "warehouse_documents_summary":
        from app.services.warehouse_reports_service import get_warehouse_documents_summary_report

        return get_warehouse_documents_summary_report(
            db,
            business_id,
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
            warehouse_ids=_ids_arg(args, "warehouse_ids"),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "slow_moving_items":
        from app.services.warehouse_reports_service import get_slow_moving_items_report

        return get_slow_moving_items_report(
            db, business_id, date_from=kw.get("date_from"), date_to=kw.get("date_to"),
            skip=kw["skip"], take=kw["take"],
        )

    if rt == "critical_stock":
        from app.services.warehouse_reports_service import get_critical_stock_report

        return get_critical_stock_report(db, business_id, skip=kw["skip"], take=kw["take"])

    if rt == "inter_warehouse_transfers":
        from app.services.warehouse_reports_service import get_inter_warehouse_transfers_report

        return get_inter_warehouse_transfers_report(
            db, business_id, date_from=kw.get("date_from"), date_to=kw.get("date_to"),
            skip=kw["skip"], take=kw["take"],
        )

    if rt == "adjustment_documents":
        from app.services.warehouse_reports_service import get_adjustment_documents_report

        return get_adjustment_documents_report(
            db, business_id, date_from=kw.get("date_from"), date_to=kw.get("date_to"),
            skip=kw["skip"], take=kw["take"],
        )

    if rt == "warehouse_performance":
        from app.services.warehouse_reports_service import get_warehouse_performance_report

        return get_warehouse_performance_report(
            db, business_id, date_from=kw.get("date_from"), date_to=kw.get("date_to"),
            skip=kw["skip"], take=kw["take"],
        )

    if rt == "product_movement_history":
        from app.services.warehouse_reports_service import get_product_movement_history_report

        return get_product_movement_history_report(
            db,
            business_id,
            product_ids=_ids_arg(args, "product_ids"),
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "inventory_turnover":
        from app.services.warehouse_reports_service import get_inventory_turnover_report

        return get_inventory_turnover_report(
            db, business_id, date_from=kw.get("date_from"), date_to=kw.get("date_to"),
            skip=kw["skip"], take=kw["take"],
        )

    if rt == "pending_documents":
        from app.services.warehouse_reports_service import get_pending_documents_report

        return get_pending_documents_report(db, business_id, skip=kw["skip"], take=kw["take"])

    if rt == "trial_balance":
        from app.services.trial_balance_service import get_trial_balance_report

        return get_trial_balance_report(
            db,
            business_id,
            account_ids=_ids_arg(args, "account_ids"),
            account_type=args.get("account_type"),
            project_id=args.get("project_id"),
            include_zero_balance=bool(args.get("include_zero_balance", False)),
            column_mode=int(args.get("column_mode", 8) or 8),
            display_mode=args.get("display_mode", "flat"),
            account_level=int(args.get("account_level", 4) or 4),
            **kw,
        )

    if rt == "general_ledger":
        from app.services.general_ledger_service import get_general_ledger_report

        aids = _ids_arg(args, "account_ids") or []
        return get_general_ledger_report(
            db,
            business_id,
            account_ids=aids,
            person_id=args.get("person_id"),
            project_id=args.get("project_id"),
            include_proforma=bool(args.get("include_proforma", False)),
            fiscal_year_id=kw.get("fiscal_year_id"),
            currency_id=kw.get("currency_id"),
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "journal_ledger":
        from app.services.journal_ledger_service import get_journal_ledger_report

        return get_journal_ledger_report(
            db,
            business_id,
            document_type=args.get("document_type"),
            project_id=args.get("project_id"),
            include_proforma=bool(args.get("include_proforma", False)),
            fiscal_year_id=kw.get("fiscal_year_id"),
            currency_id=kw.get("currency_id"),
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "pnl_period":
        from app.services.pnl_service import get_pnl_period_report

        return get_pnl_period_report(
            db, business_id, project_id=args.get("project_id"), **kw
        )

    if rt == "pnl_cumulative":
        from app.services.pnl_service import get_pnl_cumulative_report

        return get_pnl_cumulative_report(
            db, business_id, project_id=args.get("project_id"), **kw
        )

    if rt == "accounts_review":
        from app.services.account_review_service import get_accounts_review_report

        return get_accounts_review_report(
            db,
            business_id,
            account_type=args.get("account_type"),
            account_id=args.get("account_id"),
            include_zero_balance=bool(args.get("include_zero_balance", False)),
            **kw,
        )

    if rt == "balance_sheet":
        from app.services.balance_sheet_service import get_balance_sheet_report

        return get_balance_sheet_report(
            db,
            business_id,
            project_id=args.get("project_id"),
            include_zero_balance=bool(args.get("include_zero_balance", False)),
            account_level=int(args.get("account_level", 4) or 4),
            compare_prior_period=bool(args.get("compare_prior_period", False)),
            compare_mode=args.get("compare_mode"),
            fiscal_year_id=kw.get("fiscal_year_id"),
            currency_id=kw.get("currency_id"),
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
        )

    if rt == "distribution_dashboard":
        from datetime import datetime as dt_cls

        from app.services.distribution_service import get_distribution_reports_dashboard

        if user_context is None:
            raise ValueError("AI_VE_ad34c017fdad")
        fd = kw.get("date_from")
        td = kw.get("date_to")
        if not fd or not td:
            raise ValueError("AI_VE_30f3c1b0623e")
        try:
            d_from = dt_cls.strptime(str(fd)[:10], "%Y-%m-%d").date()
            d_to = dt_cls.strptime(str(td)[:10], "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError("AI_VE_aafbe86db26d") from exc
        return get_distribution_reports_dashboard(
            db,
            business_id,
            user_context,
            d_from,
            d_to,
            args.get("target_user_id"),
        )

    if rt == "basalam_overview":
        from app.services.basalam_reports_service import get_overview

        return get_overview(db, business_id, chart_days=int(args.get("chart_days") or 90))

    if rt == "basalam_dead_letter":
        from app.services.basalam_reports_service import list_dead_letter_for_report

        return list_dead_letter_for_report(
            db,
            business_id,
            item_type=args.get("item_type"),
            limit=kw["take"],
            offset=kw["skip"],
        )

    if rt == "basalam_synced_invoices":
        from app.services.basalam_reports_service import list_synced_invoices

        return list_synced_invoices(
            db,
            business_id,
            date_from=_as_date(kw.get("date_from")),
            date_to=_as_date(kw.get("date_to")),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "basalam_product_conflicts":
        from app.services.basalam_reports_service import list_product_conflicts_for_report

        return list_product_conflicts_for_report(
            db,
            business_id,
            conflict_type=args.get("conflict_type"),
            direction=args.get("direction"),
            search=args.get("search"),
            limit=kw["take"],
            offset=kw["skip"],
        )

    if rt == "installments":
        from app.services.invoice_service import search_installments

        query = {
            "fiscal_year_id": kw.get("fiscal_year_id"),
            "due_from": kw.get("date_from") or args.get("due_from"),
            "due_to": kw.get("date_to") or args.get("due_to"),
            "status": args.get("status"),
            "status_in": args.get("status_in"),
            "bucket": args.get("bucket"),
            "person_id": args.get("person_id"),
            "invoice_id": args.get("invoice_id"),
            "currency_id": kw.get("currency_id"),
            "group_by": args.get("group_by"),
            "skip": kw["skip"],
            "take": kw["take"],
        }
        return search_installments(db, business_id, query)

    if rt == "ar_aging" or rt == "ap_aging":
        from app.services.ar_ap_aging_service import get_ar_ap_aging_report

        return get_ar_ap_aging_report(
            db,
            business_id,
            mode="ap" if rt == "ap_aging" else "ar",
            fiscal_year_id=kw.get("fiscal_year_id"),
            currency_id=kw.get("currency_id"),
            as_of=args.get("as_of_date") or args.get("as_of"),
            person_ids=_ids_arg(args, "person_ids"),
            search=args.get("search"),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "person_balances_by_currency":
        from app.services.person_balances_by_currency_report_service import (
            get_person_balances_by_currency_report,
        )

        return get_person_balances_by_currency_report(
            db,
            business_id,
            fiscal_year_id=kw.get("fiscal_year_id"),
            person_ids=_ids_arg(args, "person_ids"),
            search=args.get("search"),
            only_with_balance=bool(args.get("only_with_balance", True)),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "checks":
        from app.services.check_service import list_checks

        filters = []
        check_type = args.get("check_type") or args.get("type")
        if check_type:
            filters.append({"property": "type", "operator": "=", "value": str(check_type).upper()})
        status = args.get("status")
        if status:
            filters.append({"property": "status", "operator": "=", "value": str(status)})
        if kw.get("date_from"):
            filters.append({"property": "due_date", "operator": ">=", "value": str(kw["date_from"])[:10]})
        if kw.get("date_to"):
            filters.append({"property": "due_date", "operator": "<=", "value": str(kw["date_to"])[:10]})
        query: Dict[str, Any] = {"skip": kw["skip"], "take": kw["take"], "sort_desc": True}
        if filters:
            query["filters"] = filters
        if args.get("person_id"):
            query["person_id"] = int(args["person_id"])
        if args.get("search"):
            query["search"] = str(args["search"])
            query["search_fields"] = ["check_number", "sayad_code", "bank_name", "person_name"]
        return list_checks(db, business_id, query)

    if rt == "stock_count":
        from sqlalchemy import String, cast

        from adapters.db.models.warehouse_document import WarehouseDocument
        from app.services.warehouse_service import warehouse_document_to_dict

        q = db.query(WarehouseDocument).filter(
            WarehouseDocument.business_id == business_id,
            WarehouseDocument.doc_type == "adjustment",
            WarehouseDocument.extra_info.isnot(None),
            cast(WarehouseDocument.extra_info, String).like("%stock_count_code%"),
        )
        status = args.get("status")
        if status:
            q = q.filter(WarehouseDocument.status == str(status))
        date_from = _as_date(kw.get("date_from"))
        date_to = _as_date(kw.get("date_to"))
        if date_from:
            q = q.filter(WarehouseDocument.document_date >= date_from)
        if date_to:
            q = q.filter(WarehouseDocument.document_date <= date_to)
        q = q.order_by(WarehouseDocument.document_date.desc(), WarehouseDocument.id.desc())
        total = q.count()
        rows = q.offset(kw["skip"]).limit(kw["take"]).all()
        items = []
        for wh in rows:
            extra = wh.extra_info if isinstance(wh.extra_info, dict) else {}
            if not extra.get("stock_count_code"):
                continue
            payload = warehouse_document_to_dict(db, wh)
            payload["stock_count_code"] = extra.get("stock_count_code")
            payload["stock_count_date"] = extra.get("stock_count_date")
            items.append(payload)
        return {"items": items, "total": total, "skip": kw["skip"], "take": kw["take"]}

    if rt == "cash_flow_statement":
        from app.services.cash_flow_report_service import get_cash_flow_report

        return get_cash_flow_report(
            db,
            business_id,
            fiscal_year_id=kw.get("fiscal_year_id"),
            currency_id=kw.get("currency_id"),
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
            include_indirect=bool(args.get("include_indirect", True)),
        )

    if rt == "fx_revaluation":
        from app.services.cash_flow_report_service import get_fx_revaluation_report

        return get_fx_revaluation_report(
            db,
            business_id,
            fiscal_year_id=kw.get("fiscal_year_id"),
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
            skip=kw["skip"],
            take=kw["take"],
        )

    if rt == "financial_package":
        from app.services.financial_package_service import get_financial_package_report

        return get_financial_package_report(
            db,
            business_id,
            fiscal_year_id=kw.get("fiscal_year_id"),
            currency_id=kw.get("currency_id"),
            date_from=kw.get("date_from"),
            date_to=kw.get("date_to"),
            project_id=args.get("project_id"),
            include_zero_balance=bool(args.get("include_zero_balance", False)),
            account_level=int(args.get("account_level", 4) or 4),
            compare_prior_period=bool(args.get("compare_prior_period", False)),
            compare_mode=args.get("compare_mode"),
            include_base_equivalent=bool(args.get("include_base_equivalent", False)),
        )

    if rt == "kardex":
        from app.services.kardex_service import list_kardex_lines

        return list_kardex_lines(
            db,
            business_id,
            {
                "from_date": kw.get("date_from"),
                "to_date": kw.get("date_to"),
                "fiscal_year_id": kw.get("fiscal_year_id"),
                "currency_id": kw.get("currency_id"),
                "person_ids": _ids_arg(args, "person_ids"),
                "product_ids": _ids_arg(args, "product_ids"),
                "account_ids": _ids_arg(args, "account_ids"),
                "skip": kw["skip"],
                "take": kw["take"],
            },
        )

    if rt == "activity_logs":
        return _search_activity_logs_for_report(
            db,
            business_id,
            {
                "from_date": kw.get("date_from"),
                "to_date": kw.get("date_to"),
                "category": args.get("log_category") or args.get("category"),
                "entity_type": args.get("entity_type"),
                "skip": kw["skip"],
                "take": min(kw["take"], 100),
            },
        )

    if rt == "hscript_reports":
        from app.services.hscript_report_service import list_reports as list_hscript_reports

        return list_hscript_reports(db, business_id, status=args.get("status"))

    if rt == "woocommerce_overview":
        from app.services.woocommerce_integration_service import reports_summary

        return reports_summary(
            db,
            business_id,
            after=kw.get("date_from"),
            before=kw.get("date_to"),
        )

    if rt == "woocommerce_orders":
        from app.services.woocommerce_integration_service import list_orders

        page = (kw["skip"] // kw["take"]) + 1
        return list_orders(
            db,
            business_id,
            page=page,
            per_page=min(kw["take"], 50),
            status=args.get("status"),
            after=kw.get("date_from"),
            before=kw.get("date_to"),
            search=args.get("search"),
        )

    if rt == "woocommerce_catalog":
        from app.services.woocommerce_integration_service import list_products

        page = (kw["skip"] // kw["take"]) + 1
        return list_products(
            db,
            business_id,
            page=page,
            per_page=min(kw["take"], 50),
            search=args.get("search"),
        )

    if rt == "woocommerce_bridge":
        from app.services.woocommerce_integration_service import control_connection, control_sync_stats

        return {
            "connection": control_connection(db, business_id),
            "sync_stats": control_sync_stats(db, business_id),
        }

    raise ValueError(mcp_fmt("AI_VF_ce197065e868", rt=rt))


__all__ = ["REPORT_TYPES", "execute_ai_report", "list_available_reports", "plugin_is_active"]
