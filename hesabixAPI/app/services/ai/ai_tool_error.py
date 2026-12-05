"""Normalize tool errors for the model — recoverable, localized, no raw stacks."""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from app.core.i18n import apply_format

_UNEXPECTED_KW = re.compile(
    r"got an unexpected keyword argument ['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)
_MISSING_ARG = re.compile(
    r"missing \d+ required positional argument",
    re.IGNORECASE,
)
_NOT_FOUND = re.compile(
    r"Function ['\"]([^'\"]+)['\"] not found",
    re.IGNORECASE,
)


def _tr():
    try:
        from app.services.ai.ai_mcp_tool_util import mcp_translator

        return mcp_translator()
    except Exception:
        from app.core.i18n import get_translator

        return get_translator()


def unknown_tool_result(
    function_name: str,
    *,
    rediscovery: bool = False,
) -> Dict[str, Any]:
    name = (function_name or "unknown").strip() or "unknown"
    tr = _tr()
    hint_key = "AI_TOOL_UNKNOWN_HINT_REDISCOVERY" if rediscovery else "AI_TOOL_UNKNOWN_HINT"
    hint_default = (
        "This tool was not in the previous turn's list. If it appears in tools next turn, "
        "use the new schema; until then do not call it."
        if rediscovery
        else (
            "Only use tool names given to you in this turn. "
            "Do not guess names or request write approval for a missing tool."
        )
    )
    message = apply_format(
        tr.t("AI_TOOL_UNKNOWN", default='Tool "{name}" is not in this turn\'s catalog.'),
        name=name,
    )
    message_short = apply_format(
        tr.t("AI_TOOL_UNKNOWN_SHORT", default='Tool "{name}" does not exist.'),
        name=name,
    )
    return {
        "ok": False,
        "error": "UNKNOWN_TOOL",
        "tool": name,
        "message": message,
        "message_fa": message_short,
        "hint_fa": tr.t(hint_key, default=hint_default),
        "retryable": True,
        "rediscovery": bool(rediscovery),
    }


def normalize_tool_error(
    function_name: str,
    exc: BaseException,
    *,
    schema: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    tr = _tr()
    raw = str(exc).strip() or type(exc).__name__
    translated_raw = tr.t(raw, default=raw)
    code = "TOOL_ERROR"
    hint = tr.t(
        "AI_TOOL_HINT_GENERIC",
        default=(
            "Fix the arguments to match this tool's schema; do not repeat the same JSON. "
            "Get IDs from search/list tools."
        ),
    )
    message = tr.t("AI_TOOL_FAILED", default="The tool failed.")
    retryable = True

    unexpected = _UNEXPECTED_KW.search(raw)
    if unexpected:
        code = "INVALID_ARGUMENTS"
        bad = unexpected.group(1)
        if bad in {"db", "user_id", "business_id"}:
            message = tr.t(
                "AI_TOOL_INTERNAL_ARG",
                default="An internal system argument was sent to the tool by mistake.",
            )
            hint = tr.t(
                "AI_TOOL_INTERNAL_ARG_HINT",
                default=(
                    "Do not send db/user_id/business_id; the session injects them. "
                    "Send only this tool's schema fields."
                ),
            )
        else:
            message = apply_format(
                tr.t("AI_TOOL_BAD_PARAM", default='Parameter "{bad}" is not valid for this tool.'),
                bad=bad,
            )
            hint = apply_format(
                tr.t(
                    "AI_TOOL_BAD_PARAM_HINT",
                    default='Remove argument "{bad}" and send only this tool\'s schema fields.',
                ),
                bad=bad,
            )
    elif _NOT_FOUND.search(raw) or "not found in registry" in raw.lower():
        return unknown_tool_result(function_name)
    elif _is_api_error(exc):
        code = str(getattr(exc, "code", None) or getattr(exc, "error_code", None) or "TOOL_ERROR")
        api_message = str(getattr(exc, "message", None) or raw)
        message = tr.t(api_message, default=api_message) if api_message else tr.t(
            "AI_TOOL_FAILED", default="The tool failed."
        )
        hint = _hint_for_business_code(code, function_name, message, tr)
    elif isinstance(exc, PermissionError):
        code = "PERMISSION_DENIED"
        message = tr.t("AI_TOOL_PERMISSION_DENIED", default="You are not allowed to run this tool.")
        hint = tr.t(
            "AI_TOOL_PERMISSION_HINT",
            default="Do not suggest this action, or ask the user to check access.",
        )
        retryable = False
    elif isinstance(exc, ValueError) or _MISSING_ARG.search(raw):
        code = "INVALID_ARGUMENTS"
        message = translated_raw if translated_raw and translated_raw != type(exc).__name__ else tr.t(
            "AI_TOOL_INVALID_ARGS",
            default="Tool arguments are missing or invalid.",
        )
        hint = translated_raw if translated_raw != raw or _looks_persian(raw) else hint
        if "فیلتر" in raw and "مجاز نیست" in raw:
            hint = apply_format(
                tr.t(
                    "AI_TOOL_FILTER_HINT",
                    default=(
                        "{raw} Do not guess column names; call list_queryable_fields "
                        "or use search for name/code."
                    ),
                ),
                raw=translated_raw,
            )

    expected = _schema_property_names(schema)
    required = _schema_required_names(schema)
    payload: Dict[str, Any] = {
        "ok": False,
        "error": code,
        "tool": function_name,
        "message": message,
        "message_fa": message,
        "hint_fa": hint,
        "retryable": retryable,
    }
    if expected:
        payload["expected_args"] = expected
    if required:
        payload["required_args"] = required
    if raw and raw != message:
        payload["detail"] = raw[:400]
    return payload


_BUSINESS_HINT_KEYS: Dict[str, tuple[str, str]] = {
    "PERSON_REQUIRED": (
        "AI_HINT_PERSON_REQUIRED",
        "Take the numeric customer person_id from search_persons and send it at the argument root. A person name is not an ID.",
    ),
    "CURRENCY_REQUIRED": (
        "AI_HINT_CURRENCY_REQUIRED",
        "Get currency_id from list_currencies, or omit it to use the business default currency.",
    ),
    "LINES_REQUIRED": (
        "AI_HINT_LINES_REQUIRED",
        "Send at least one row in lines with product_id, quantity, and unit_price on invoices.",
    ),
    "INVALID_LINE": (
        "AI_HINT_INVALID_LINE",
        "Each line must have product_id and a positive quantity.",
    ),
    "INVALID_INVOICE_TYPE": (
        "AI_HINT_INVALID_INVOICE_TYPE",
        "Set invoice_type to one of invoice_sales / invoice_purchase / invoice_sales_return / invoice_purchase_return (waste: invoice_waste, consumption: invoice_direct_consumption, production: invoice_production).",
    ),
    "PERSON_NOT_FOUND_OR_WRONG_BUSINESS": (
        "AI_HINT_PERSON_NOT_FOUND_OR_WRONG_BUSINESS",
        "person_id does not belong to this business. Call search_persons again in this business.",
    ),
    "PERSON_LINES_REQUIRED": (
        "AI_HINT_PERSON_LINES_REQUIRED",
        "Get numeric person_id from search_persons and send it with amount.",
    ),
    "ACCOUNT_LINES_REQUIRED": (
        "AI_HINT_ACCOUNT_LINES_REQUIRED",
        "account_type=bank|cash_register|petty_cash and account_id from list_bank_accounts / list_cash_registers / list_petty_cash — not list_accounts.",
    ),
    "ACCOUNT_NOT_FOUND": (
        "AI_HINT_ACCOUNT_NOT_FOUND",
        "account_id is not a chart-of-accounts code. For receipts/payments use list_bank_accounts or list_cash_registers.",
    ),
    "UNBALANCED_AMOUNTS": (
        "AI_HINT_UNBALANCED_AMOUNTS",
        "Person amount and account amount must be equal.",
    ),
    "INVALID_CHECK_TYPE": (
        "AI_HINT_INVALID_CHECK_TYPE",
        "Check type is only received or transferred.",
    ),
    "CHECK_NUMBER_REQUIRED": (
        "AI_HINT_CHECK_NUMBER_REQUIRED",
        "Send check_number.",
    ),
    "INVALID_AMOUNT": (
        "AI_HINT_INVALID_AMOUNT",
        "amount must be a number greater than zero.",
    ),
    "INVALID_SOURCE": (
        "AI_HINT_INVALID_SOURCE",
        "from_account_type must be bank, cash_register, or petty_cash.",
    ),
    "INVALID_DESTINATION": (
        "AI_HINT_INVALID_DESTINATION",
        "to_account_type must be bank, cash_register, or petty_cash.",
    ),
    "INVALID_DOC_TYPE": (
        "AI_HINT_INVALID_DOC_TYPE",
        "Warehouse doc_type: receipt (in), issue (out), transfer, adjustment.",
    ),
    "WAREHOUSE_REQUIRED": (
        "AI_HINT_WAREHOUSE_REQUIRED",
        "Get the warehouse id from list_warehouses.",
    ),
    "WAREHOUSES_REQUIRED": (
        "AI_HINT_WAREHOUSES_REQUIRED",
        "Transfer requires both warehouse_id_from and warehouse_id_to.",
    ),
    "PRODUCT_REQUIRED": (
        "AI_HINT_PRODUCT_REQUIRED",
        "Get product_id from search_products.",
    ),
    "DATE_REQUIRED": (
        "AI_HINT_DATE_REQUIRED",
        "Send document_date as YYYY-MM-DD or Jalali, or omit it to use today.",
    ),
}


def _hint_for_business_code(code: str, function_name: str, api_message: str, tr) -> str:
    mapped = _BUSINESS_HINT_KEYS.get(code)
    if mapped:
        return tr.t(mapped[0], default=mapped[1])
    if _looks_persian(api_message):
        return api_message
    fn_hints = {
        "create_invoice": (
            "AI_HINT_FN_CREATE_INVOICE",
            "Complete create_invoice with invoice_type, lines[].product_id/quantity/unit_price, and person_id for sales/purchases. Global discount, due date, payment and extras are on the same tool.",
        ),
        "create_receipt_payment": (
            "AI_HINT_FN_CREATE_RECEIPT_PAYMENT",
            "type=receipt|payment. Simple document: person_id from search_persons and account_type/account_id from bank/cash/petty-cash/check lists. Full form: person_lines and account_lines with fee, project, invoice or installments.",
        ),
        "update_receipt_payment": (
            "AI_HINT_FN_UPDATE_RECEIPT_PAYMENT",
            "document_id from search_receipts_payments and full person_lines/account_lines like the edit form.",
        ),
        "create_expense_income": (
            "AI_HINT_FN_CREATE_EXPENSE_INCOME",
            "document_type=expense|income. Simple document: account_id from list_accounts and counterparty_type/id. Full form: item_lines and counterparty_lines (bank/cash/petty-cash/check/person/account) and project_id if needed.",
        ),
        "update_expense_income": (
            "AI_HINT_FN_UPDATE_EXPENSE_INCOME",
            "document_id from search_expense_income and full item_lines/counterparty_lines like the edit form.",
        ),
        "create_check": (
            "AI_HINT_FN_CREATE_CHECK",
            "type=received|transferred, check_number, amount, issue/due dates, and person_id for received checks.",
        ),
        "create_warehouse_document": (
            "AI_HINT_FN_CREATE_WAREHOUSE_DOCUMENT",
            "doc_type=receipt|issue|transfer, warehouse from list_warehouses, and lines with product_id and quantity.",
        ),
        "create_workflow": (
            "AI_HINT_FN_WORKFLOW",
            "workflow_data must be {nodes, connections}. Call get_workflow_design_rules and validate_workflow_draft first.",
        ),
        "update_workflow": (
            "AI_HINT_FN_WORKFLOW",
            "workflow_data must be {nodes, connections}. Call get_workflow_design_rules and validate_workflow_draft first.",
        ),
        "validate_workflow_draft": (
            "AI_HINT_FN_WORKFLOW",
            "workflow_data must be {nodes, connections}. Call get_workflow_design_rules and validate_workflow_draft first.",
        ),
    }
    mapped_fn = fn_hints.get(function_name)
    if mapped_fn:
        return tr.t(mapped_fn[0], default=mapped_fn[1])
    return tr.t("AI_TOOL_HINT_RETRY", default="Fix the arguments to match the tool contract and try again.")


def _schema_property_names(schema: Optional[Dict[str, Any]]) -> list[str]:
    if not isinstance(schema, dict):
        return []
    props = schema.get("properties")
    if not isinstance(props, dict):
        return []
    names = [str(k) for k in props.keys()]
    for nest_key in ("lines", "person_lines", "account_lines", "item_lines", "counterparty_lines"):
        nested_node = props.get(nest_key)
        if not isinstance(nested_node, dict):
            continue
        items = nested_node.get("items")
        nested = (items or {}).get("properties") if isinstance(items, dict) else None
        if isinstance(nested, dict):
            names.extend(f"{nest_key}[].{k}" for k in nested.keys())
    wd = props.get("workflow_data")
    if isinstance(wd, dict):
        names.extend(["workflow_data.nodes", "workflow_data.connections"])
    return names[:36]


def _schema_required_names(schema: Optional[Dict[str, Any]]) -> list[str]:
    if not isinstance(schema, dict):
        return []
    req = schema.get("required")
    if not isinstance(req, list):
        return []
    return [str(x) for x in req if x][:24]


def _is_api_error(exc: BaseException) -> bool:
    return type(exc).__name__ == "ApiError" or (
        hasattr(exc, "error_code") and hasattr(exc, "message")
    )


def _looks_persian(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06FF" for ch in text or "")
