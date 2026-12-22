"""کاتالوگ مکان‌های UI پنل کسب‌وکار برای راهنمای روی صفحه.

شناسه‌ها باید با `AiUiAnchor` در Flutter یکی باشند.
path نسبی است (بدون /business/{id}/tabN).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class UiLocation:
    id: str
    kind: str  # menu | report | settings | page
    title_fa: str
    path: str
    parent_id: str = ""
    aliases: Tuple[str, ...] = ()
    keywords: Tuple[str, ...] = ()
    open_menu_id: str = ""

    def search_blob(self) -> str:
        parts = [
            self.id,
            self.kind,
            self.title_fa,
            self.path,
            *self.aliases,
            *self.keywords,
        ]
        return " ".join(p for p in parts if p).lower()


def _m(
    key: str,
    title: str,
    path: str,
    *,
    parent: str = "",
    aliases: Tuple[str, ...] = (),
    keywords: Tuple[str, ...] = (),
) -> UiLocation:
    menu_id = f"menu.{key}"
    open_id = parent or menu_id
    return UiLocation(
        id=menu_id,
        kind="menu",
        title_fa=title,
        path=path,
        parent_id=parent,
        aliases=aliases,
        keywords=keywords,
        open_menu_id=open_id,
    )


UI_LOCATIONS: Tuple[UiLocation, ...] = (
    _m("dashboard", "داشبورد", "dashboard", aliases=("خانه", "خلاصه", "dashboard")),
    _m("persons", "اشخاص", "persons", aliases=("طرف حساب", "مشتری", "تامین‌کننده")),
    _m(
        "group:products",
        "کالا و خدمات",
        "products",
        aliases=("محصولات", "کالا"),
    ),
    _m(
        "products",
        "کالا / خدمات",
        "products",
        parent="menu.group:products",
        aliases=("محصول", "لیست کالا"),
    ),
    _m(
        "product-bundles",
        "بسته‌های کالا",
        "product-bundles",
        parent="menu.group:products",
    ),
    _m(
        "categories",
        "دسته‌بندی کالا",
        "categories",
        parent="menu.group:products",
    ),
    _m(
        "product-attributes",
        "ویژگی کالا",
        "product-attributes",
        parent="menu.group:products",
    ),
    _m(
        "catalog-spec-fields",
        "فیلدهای مشخصات",
        "catalog-spec-fields",
        parent="menu.group:products",
    ),
    _m(
        "barcode-labels",
        "برچسب بارکد",
        "barcode-labels",
        parent="menu.group:products",
        aliases=("بارکد",),
    ),
    _m("group:accounts", "صندوق و بانک", "accounts", aliases=("حساب بانکی", "نقد")),
    _m("accounts", "حساب‌های بانکی", "accounts", parent="menu.group:accounts"),
    _m("petty-cash", "تنخواه", "petty-cash", parent="menu.group:accounts"),
    _m("cash-box", "صندوق", "cash-box", parent="menu.group:accounts", aliases=("صندوق‌ها",)),
    _m("wallet", "کیف پول", "wallet", parent="menu.group:accounts"),
    _m(
        "loan-facilities",
        "تسهیلات",
        "loan-facilities",
        parent="menu.group:accounts",
        aliases=("وام",),
    ),
    _m("quick-sales", "فروش سریع", "quick-sales"),
    _m("invoice", "فاکتور", "invoice", aliases=("فروش", "خرید", "فاکتورها")),
    _m("receipts-payments", "دریافت و پرداخت", "receipts-payments"),
    _m("pay-page", "صفحه پرداخت", "pay-page"),
    _m("expense-income", "هزینه و درآمد", "expense-income"),
    _m("transfers", "انتقال وجه", "transfers"),
    _m("checks", "چک", "checks"),
    _m("documents", "اسناد حسابداری", "documents", aliases=("سند", "اسناد")),
    _m(
        "group:chart-of-accounts",
        "حسابداری",
        "chart-of-accounts",
        aliases=("سرفصل", "دفتر حساب"),
    ),
    _m(
        "chart-of-accounts",
        "سرفصل حساب‌ها",
        "chart-of-accounts",
        parent="menu.group:chart-of-accounts",
    ),
    _m(
        "opening-balance",
        "تراز افتتاحیه",
        "opening-balance",
        parent="menu.group:chart-of-accounts",
    ),
    _m(
        "year-end-closing",
        "بستن سال مالی",
        "year-end-closing",
        parent="menu.group:chart-of-accounts",
    ),
    _m(
        "currency-revaluation",
        "تسعیر ارز",
        "currency-revaluation",
        parent="menu.group:chart-of-accounts",
    ),
    _m(
        "reports",
        "گزارش‌ها",
        "reports",
        aliases=("گزارشات", "گزارش", "reports"),
        keywords=("سود", "زیان", "تراز", "فروش"),
    ),
    _m("basalam", "باسلام", "basalam"),
    _m("woocommerce", "ووکامرس", "woocommerce"),
    _m("digipay", "دیجی‌پی", "digipay"),
    _m("hscript", "HScript", "hscript"),
    _m("group:warehouses", "انبار", "warehouses", aliases=("موجودی",)),
    _m("warehouses", "انبارها", "warehouses", parent="menu.group:warehouses"),
    _m(
        "warehouse-docs",
        "اسناد انبار",
        "warehouse-docs",
        parent="menu.group:warehouses",
    ),
    _m("stock-count", "انبارگردانی", "stock-count", parent="menu.group:warehouses"),
    _m(
        "goods-expense-income",
        "هزینه و درآمد کالایی",
        "goods-expense-income",
        parent="menu.group:warehouses",
    ),
    _m(
        "production-orders",
        "دستور تولید",
        "production-orders",
        parent="menu.group:warehouses",
    ),
    _m("storage-files", "فایل‌ها", "storage-files"),
    _m("tax-workspace", "مالیات / مودیان", "tax-workspace", aliases=("سامانه مودیان",)),
    _m("group:ai", "هوش مصنوعی", "ai/chat", aliases=("دستیار", "AI")),
    _m("ai/chat", "گفتگوی هوش مصنوعی", "ai/chat", parent="menu.group:ai"),
    _m("workflows", "گردش‌کار", "workflows", aliases=("اتوماسیون",)),
    _m("group:crm", "CRM", "crm/dashboard", aliases=("سرنخ", "معامله", "فروش")),
    _m("crm/leads", "سرنخ‌ها", "crm/leads", parent="menu.group:crm"),
    _m("crm/deals", "معاملات", "crm/deals", parent="menu.group:crm"),
    _m("crm/dashboard", "داشبورد CRM", "crm/dashboard", parent="menu.group:crm"),
    _m("warranty", "گارانتی", "warranty"),
    _m("repair-shop", "تعمیرگاه", "repair-shop"),
    _m("customer-club", "باشگاه مشتریان", "customer-club"),
    _m("payroll", "حقوق و دستمزد", "payroll"),
    _m("advanced-production", "تولید پیشرفته", "advanced-production"),
    _m("procurement", "خرید و تدارکات", "procurement"),
    _m("fixed-assets", "دارایی ثابت", "fixed-assets"),
    _m("telephony", "تلفن", "telephony"),
    _m("distribution", "پخش مویرگی", "distribution"),
    _m("plugin-marketplace", "افزونه‌ها", "plugin-marketplace"),
    _m("settings", "تنظیمات", "settings", aliases=("پیکربندی", "settings")),
    UiLocation(
        id="report.pnl_period",
        kind="report",
        title_fa="گزارش سود و زیان دوره",
        path="reports/pnl-period",
        parent_id="menu.reports",
        aliases=(
            "سود و زیان",
            "صورت سود",
            "P&L",
            "pnl",
            "محاسبه سود",
            "سود خالص",
            "profit and loss",
        ),
        keywords=("سود", "زیان", "درآمد", "هزینه", "گزارش"),
        open_menu_id="menu.reports",
    ),
    UiLocation(
        id="report.pnl_cumulative",
        kind="report",
        title_fa="سود و زیان تجمیعی",
        path="reports/pnl-cumulative",
        parent_id="menu.reports",
        aliases=("سود تجمیعی", "سود انباشته"),
        keywords=("سود", "زیان"),
        open_menu_id="menu.reports",
    ),
    UiLocation(
        id="report.debtors",
        kind="report",
        title_fa="بدهکاران",
        path="reports/debtors",
        parent_id="menu.reports",
        aliases=("مطالبات",),
        open_menu_id="menu.reports",
    ),
    UiLocation(
        id="report.creditors",
        kind="report",
        title_fa="بستانکاران",
        path="reports/creditors",
        parent_id="menu.reports",
        open_menu_id="menu.reports",
    ),
    UiLocation(
        id="report.kardex",
        kind="report",
        title_fa="کاردکس",
        path="reports/kardex",
        parent_id="menu.reports",
        aliases=("گردش کالا",),
        open_menu_id="menu.reports",
    ),
    UiLocation(
        id="report.sales_by_product",
        kind="report",
        title_fa="فروش به تفکیک کالا",
        path="reports/sales-by-product",
        parent_id="menu.reports",
        open_menu_id="menu.reports",
    ),
    UiLocation(
        id="settings.business",
        kind="settings",
        title_fa="اطلاعات کسب‌وکار",
        path="settings/business",
        parent_id="menu.settings",
        aliases=("مشخصات کسب‌وکار", "تنظیمات کسب‌وکار"),
        open_menu_id="menu.settings",
    ),
    UiLocation(
        id="settings.report_templates",
        kind="settings",
        title_fa="قالب‌ها",
        path="report-templates",
        parent_id="menu.settings",
        aliases=("قالب گزارش", "قالب چاپ", "قالب‌های چاپ"),
        open_menu_id="menu.settings",
    ),
    UiLocation(
        id="settings.invoice_profit_method",
        kind="settings",
        title_fa="روش محاسبه سود فاکتور",
        path="settings/business",
        parent_id="settings.business",
        aliases=(
            "محاسبه سود",
            "سود فاکتور",
            "نحوه محاسبه سود",
            "invoice profit",
            "profit calculation",
        ),
        keywords=("سود", "فاکتور", "تنظیمات"),
        open_menu_id="menu.settings",
    ),
)

_BY_ID: Dict[str, UiLocation] = {item.id: item for item in UI_LOCATIONS}


def get_ui_location(target_id: str) -> Optional[UiLocation]:
    key = (target_id or "").strip()
    if not key:
        return None
    found = _BY_ID.get(key)
    if found:
        return found
    if not key.startswith(("menu.", "report.", "settings.")):
        return _BY_ID.get(f"menu.{key}") or _BY_ID.get(f"report.{key}")
    return None


def _score(location: UiLocation, query: str) -> int:
    q = (query or "").strip().lower()
    if not q:
        return 0
    blob = location.search_blob()
    score = 0
    if q == location.title_fa.lower() or q == location.id.lower():
        score += 80
    if q in blob:
        score += 40
    for token in q.replace("?", " ").replace("؟", " ").split():
        token = token.strip()
        if len(token) < 2:
            continue
        if token in location.id.lower() or token in location.path.lower():
            score += 18
        elif token in location.title_fa.lower():
            score += 14
        elif any(token in alias.lower() for alias in location.aliases):
            score += 12
        elif token in blob:
            score += 6
    return score


def search_ui_locations(query: str, *, limit: int = 8) -> List[UiLocation]:
    ranked = sorted(
        ((_score(item, query), item) for item in UI_LOCATIONS),
        key=lambda pair: pair[0],
        reverse=True,
    )
    out: List[UiLocation] = []
    for score, item in ranked:
        if score <= 0:
            continue
        out.append(item)
        if len(out) >= max(1, min(int(limit), 20)):
            break
    return out


def location_to_dict(item: UiLocation) -> Dict[str, Any]:
    return {
        "id": item.id,
        "kind": item.kind,
        "title": item.title_fa,
        "path": item.path,
        "parent_id": item.parent_id or None,
        "open_menu_id": item.open_menu_id or item.id,
        "aliases": list(item.aliases),
    }


def build_guide_plan(
    *,
    query: str,
    target_id: str = "",
    message: str = "",
    mode: str = "guide",
) -> Dict[str, Any]:
    mode_norm = (mode or "guide").strip().lower()
    if mode_norm not in {"guide", "demo", "do"}:
        mode_norm = "guide"
    chosen: Optional[UiLocation] = None
    matches: Sequence[UiLocation] = ()
    if target_id:
        chosen = get_ui_location(target_id)
    if chosen is None and query:
        matches = search_ui_locations(query, limit=6)
        chosen = matches[0] if matches else None
    if chosen is None:
        return {
            "ok": False,
            "error": "UI_LOCATION_NOT_FOUND",
            "query": query,
            "target_id": target_id,
            "matches": [location_to_dict(item) for item in matches],
        }
    alt = [item for item in matches if item.id != chosen.id][:4]
    callout = (message or "").strip() or _default_callout(chosen, query)
    steps: List[Dict[str, Any]] = []
    open_id = chosen.open_menu_id or chosen.id
    if open_id.startswith("menu."):
        parent = get_ui_location(open_id)
        if parent and parent.parent_id:
            steps.append({"action": "open_menu", "target_id": parent.parent_id})
        steps.append({"action": "open_menu", "target_id": open_id})
        steps.append(
            {
                "action": "highlight",
                "target_id": open_id,
                "message": callout if chosen.kind == "menu" else f"از منو «{parent.title_fa if parent else 'گزارش‌ها'}»",
            }
        )
    if chosen.kind == "report":
        # اول فهرست گزارش‌ها تا کارت هدف روی صفحه باشد، بعد خود گزارش.
        steps.append(
            {
                "action": "navigate",
                "target_id": chosen.id,
                "path": "reports",
            }
        )
        steps.append(
            {
                "action": "highlight",
                "target_id": chosen.id,
                "message": callout,
            }
        )
        if mode_norm in {"do", "demo"} and chosen.path:
            steps.append(
                {
                    "action": "navigate",
                    "target_id": chosen.id,
                    "path": chosen.path,
                }
            )
    elif chosen.path:
        steps.append(
            {
                "action": "navigate",
                "target_id": chosen.id,
                "path": chosen.path,
            }
        )
    last = steps[-1] if steps else None
    if not (
        last
        and last.get("action") == "highlight"
        and last.get("target_id") == chosen.id
    ):
        steps.append(
            {
                "action": "highlight",
                "target_id": chosen.id,
                "message": callout,
            }
        )
    steps.append(
        {
            "action": "annotate",
            "target_id": chosen.id,
            "message": callout,
        }
    )
    return {
        "ok": True,
        "client_action": "ui_coach",
        "plan": {
            "mode": mode_norm,
            "query": query,
            "target_id": chosen.id,
            "message": callout,
            "steps": steps,
            "alternatives": [location_to_dict(item) for item in alt],
            "location": location_to_dict(chosen),
        },
    }


def _default_callout(item: UiLocation, query: str) -> str:
    if item.id == "settings.invoice_profit_method":
        return "روش محاسبه سود فاکتور اینجاست. از این فیلد نوع محاسبه را انتخاب کنید."
    if item.id.startswith("report.pnl"):
        return f"«{item.title_fa}» اینجاست. از این گزارش درآمد، هزینه و سود را ببینید."
    if query:
        return f"برای «{query.strip()}» این بخش را باز کنید: {item.title_fa}."
    return f"اینجا «{item.title_fa}» است."
