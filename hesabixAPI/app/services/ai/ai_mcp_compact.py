"""Compact MCP tool surface for large granted catalogs.

ChatGPT aborts tools/list when a connection exposes hundreds of tools across
many pages. When the granted catalog is large, advertise a small discovery
and invoke surface instead. Direct calls to granted domain tools still work.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Sequence

COMPACT_TOOL_THRESHOLD = 40
MCP_LIST_PAGE_SIZE = 100

LIST_CATEGORIES_TOOL = "list_mcp_categories"
SEARCH_TOOLS_TOOL = "search_mcp_tools"
INVOKE_READ_TOOL = "invoke_mcp_read_tool"
INVOKE_WRITE_TOOL = "invoke_mcp_write_tool"

COMPACT_HELPER_TOOLS = frozenset(
    {
        LIST_CATEGORIES_TOOL,
        SEARCH_TOOLS_TOOL,
        INVOKE_READ_TOOL,
        INVOKE_WRITE_TOOL,
    }
)

_READ_ANNOTATIONS = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_WRITE_ANNOTATIONS = {
    "readOnlyHint": False,
    "destructiveHint": True,
    "idempotentHint": False,
    "openWorldHint": False,
}

_INVOKE_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {
            "type": "string",
            "minLength": 1,
            "maxLength": 120,
            "description": "Exact tool name returned by search_mcp_tools or list_mcp_categories.",
        },
        "arguments": {
            "type": "object",
            "description": "Arguments matching that tool's input schema.",
            "additionalProperties": True,
        },
    },
    "required": ["name"],
    "additionalProperties": False,
}


def should_compact_tool_list(tool_count: int) -> bool:
    return int(tool_count or 0) > COMPACT_TOOL_THRESHOLD


def compact_mcp_instructions() -> str:
    return (
        "This connection exposes a compact discovery surface because many tools are granted. "
        "Call list_mcp_categories to see granted groups, then search_mcp_tools to find the exact tool. "
        "Run read-only tools with invoke_mcp_read_tool and write tools with invoke_mcp_write_tool. "
        "Use only names returned by search or category listing; do not guess tool names. "
        "If a needed group was not granted, tell the user to reconnect and enable that category."
    )


def compact_mcp_tool_list(*, write_allowed: bool, include_agent: bool = False) -> List[Dict[str, Any]]:
    tools: List[Dict[str, Any]] = [
        {
            "name": LIST_CATEGORIES_TOOL,
            "description": (
                "List granted tool categories for this connection, with counts and sample tool names. "
                "Call this first, then search_mcp_tools inside a category."
            ),
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            "annotations": dict(_READ_ANNOTATIONS),
        },
        {
            "name": SEARCH_TOOLS_TOOL,
            "description": (
                "Search granted tools by Persian or English query, optionally inside one category. "
                "Returns names, descriptions, and input schemas. Then invoke the matching tool."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 2, "maxLength": 200},
                    "category": {"type": ["string", "null"], "maxLength": 40},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            "annotations": dict(_READ_ANNOTATIONS),
        },
        {
            "name": INVOKE_READ_TOOL,
            "description": (
                "Call a granted read-only Hesabix tool by exact name. "
                "Discover the name with search_mcp_tools first and pass that tool's arguments."
            ),
            "inputSchema": dict(_INVOKE_SCHEMA),
            "annotations": dict(_READ_ANNOTATIONS),
        },
    ]
    if write_allowed:
        tools.append(
            {
                "name": INVOKE_WRITE_TOOL,
                "description": (
                    "Call a granted write Hesabix tool by exact name after the user confirms the change. "
                    "Discover the name with search_mcp_tools first and pass that tool's arguments."
                ),
                "inputSchema": dict(_INVOKE_SCHEMA),
                "annotations": dict(_WRITE_ANNOTATIONS),
            }
        )
    if include_agent:
        tools.append(
            {
                "name": "ask_hesabix_agent",
                "description": "پرسش چندمرحله‌ای از ایجنت حسابیکس؛ ایجنت ابزارهای مجاز و فقط‌خواندنی همین کسب‌وکار را انتخاب و ترکیب می‌کند.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"query": {"type": "string", "description": "درخواست یا پرسش درباره همین کسب‌وکار"}},
                    "required": ["query"],
                    "additionalProperties": False,
                },
                "annotations": {
                    "readOnlyHint": True,
                    "destructiveHint": False,
                    "idempotentHint": False,
                    "openWorldHint": False,
                },
            }
        )
    return tools


def parse_invoke_arguments(arguments: Dict[str, Any] | None) -> tuple[str, Dict[str, Any]]:
    payload = arguments or {}
    name = payload.get("name")
    inner = payload.get("arguments") or {}
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a granted tool name")
    if inner is None:
        inner = {}
    if not isinstance(inner, dict):
        raise ValueError("arguments must be an object")
    target = name.strip()
    if target in COMPACT_HELPER_TOOLS or target == "ask_hesabix_agent":
        raise ValueError("invoke tools cannot call discovery helpers")
    return target, inner


def granted_tool_names(definitions: Sequence[Dict[str, Any]]) -> set[str]:
    return {str((item.get("function") or {}).get("name") or "") for item in definitions if (item.get("function") or {}).get("name")}


def category_label_key(category: str) -> str:
    raw = (category or "other").strip().lower() or "other"
    aliases = {
        "people": "persons",
        "invoice": "invoices",
        "inventory": "warehouse",
    }
    return aliases.get(raw, raw)


CATEGORY_LABELS_FA = {
    "accounting": "حسابداری",
    "advanced_production": "تولید پیشرفته",
    "agent": "ایجنت",
    "audit": "حسابرسی",
    "business": "کسب‌وکار",
    "checks": "چک‌ها",
    "constraint": "محدودیت‌ها",
    "credit": "اعتبار",
    "crm": "CRM",
    "customer": "مشتری",
    "customer_club": "باشگاه مشتریان",
    "distribution": "توزیع",
    "export": "خروجی‌ها",
    "fact": "اطلاعات پایه",
    "financial": "مالی",
    "hscript": "اسکریپت",
    "identity": "هویت",
    "integration": "یکپارچه‌سازی",
    "invoices": "فاکتورها",
    "legacy": "قدیمی",
    "marketplace": "بازار افزونه",
    "memory": "حافظه",
    "misc": "متفرقه",
    "none": "عمومی",
    "office_automation": "اتوماسیون اداری",
    "other": "سایر",
    "payroll": "حقوق و دستمزد",
    "personal": "شخصی",
    "persons": "اشخاص",
    "plugin": "افزونه",
    "procurement": "تدارکات",
    "production": "تولید",
    "products": "کالاها",
    "projects": "پروژه‌ها",
    "purchase": "خرید",
    "query": "جستجو و کشف ابزار",
    "repair": "تعمیرگاه",
    "report_templates": "قالب گزارش",
    "reports": "گزارش‌ها",
    "sales": "فروش",
    "support": "پشتیبانی",
    "tax": "مالیات",
    "ui": "رابط کاربری",
    "user": "کاربر",
    "wallet": "کیف پول",
    "warehouse": "انبار",
    "warranty": "گارانتی",
    "workflow": "گردش‌کار",
}

CATEGORY_LABELS_EN = {
    "accounting": "Accounting",
    "advanced_production": "Advanced production",
    "agent": "Agent",
    "audit": "Audit",
    "business": "Business",
    "checks": "Checks",
    "constraint": "Constraints",
    "credit": "Credit",
    "crm": "CRM",
    "customer": "Customer",
    "customer_club": "Customer club",
    "distribution": "Distribution",
    "export": "Exports",
    "fact": "Master data",
    "financial": "Finance",
    "hscript": "Script",
    "identity": "Identity",
    "integration": "Integrations",
    "invoices": "Invoices",
    "legacy": "Legacy",
    "marketplace": "Marketplace",
    "memory": "Memory",
    "misc": "Miscellaneous",
    "none": "General",
    "office_automation": "Office automation",
    "other": "Other",
    "payroll": "Payroll",
    "personal": "Personal",
    "persons": "People",
    "plugin": "Add-on",
    "procurement": "Procurement",
    "production": "Production",
    "products": "Products",
    "projects": "Projects",
    "purchase": "Purchases",
    "query": "Tool discovery",
    "repair": "Repair shop",
    "report_templates": "Report templates",
    "reports": "Reports",
    "sales": "Sales",
    "support": "Support",
    "tax": "Tax",
    "ui": "Interface",
    "user": "User",
    "wallet": "Wallet",
    "warehouse": "Warehouse",
    "warranty": "Warranty",
    "workflow": "Workflow",
}


def default_category_label(category: str, *, locale: str | None = None) -> str:
    key = category_label_key(category)
    language = (locale or "fa").lower()
    table = CATEGORY_LABELS_FA if language.startswith("fa") or language in {"ar", "ckb", "ps"} else CATEGORY_LABELS_EN
    return table.get(key) or category.replace("_", " ")


def attach_category_labels(tools: Iterable[Dict[str, Any]], *, locale: str | None = None) -> List[Dict[str, Any]]:
    labeled = []
    for tool in tools:
        item = dict(tool)
        item["category_label"] = default_category_label(str(item.get("category") or "other"), locale=locale)
        labeled.append(item)
    return labeled
