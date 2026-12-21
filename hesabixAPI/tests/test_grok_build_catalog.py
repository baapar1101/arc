from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from app.services.ai.grok_build_catalog import (
    GrokCatalogItem,
    authorized_catalog_items,
    catalog_item_payload,
    find_catalog_item,
    is_hidden_grok_tool,
    search_catalog_items,
    write_catalog_workspace,
)


class _Fn:
    def __init__(
        self,
        name: str,
        *,
        description: str = "",
        category: str = "misc",
        requires_approval: bool = False,
        enabled: bool = True,
        deprecated: bool = False,
        keywords=(),
        aliases=(),
    ):
        self.name = name
        self.description = description
        self.category = category
        self.parameters_schema = {"type": "object", "properties": {"q": {"type": "string"}}}
        self.requires_approval = requires_approval
        self.always_confirm = False
        self.enabled = enabled
        self.deprecated = deprecated
        self.keywords = keywords
        self.aliases = aliases

    def search_text(self) -> str:
        return " ".join(
            part for part in (self.name, self.description, self.category, *self.keywords, *self.aliases) if part
        )


class _Reg:
    def __init__(self, fns: list[_Fn]):
        self._fns = {fn.name: fn for fn in fns}

    def get_authorized_function_names(self, context, category=None):
        return list(self._fns)

    def get_function(self, name):
        return self._fns.get(name)


def _item(name: str, **kwargs) -> GrokCatalogItem:
    description = kwargs.get("description", name)
    category = kwargs.get("category", "misc")
    return GrokCatalogItem(
        name=name,
        description=description,
        category=category,
        parameters_schema={"type": "object", "properties": {}},
        read_only=kwargs.get("read_only", True),
        requires_approval=kwargs.get("requires_approval", False),
        keywords=tuple(kwargs.get("keywords", ())),
        aliases=tuple(kwargs.get("aliases", ())),
        search_text=" ".join(
            part
            for part in (
                name,
                description,
                category,
                *kwargs.get("keywords", ()),
                *kwargs.get("aliases", ()),
            )
            if part
        ).lower(),
    )


def test_hidden_subagent_and_mcp_agent_tools_are_excluded():
    assert is_hidden_grok_tool("spawn_subagent")
    assert is_hidden_grok_tool("ask_hesabix_agent")
    registry = _Reg(
        [
            _Fn("search_invoices", description="جستجوی فاکتور", category="sales"),
            _Fn("spawn_subagent", description="hidden"),
            _Fn("ask_hesabix_agent", description="hidden"),
            _Fn("broken", enabled=False),
            _Fn("old_tool", deprecated=True),
        ]
    )
    items = authorized_catalog_items({"user_context": SimpleNamespace()}, registry=registry)
    names = [item.name for item in items]
    assert names == ["search_invoices"]


def test_search_ranks_exact_name_first():
    items = [
        _item("list_people", description="list contacts", category="people"),
        _item("search_invoices", description="find invoices", category="sales", keywords=("invoice",)),
        _item("create_invoice", description="create invoice", category="sales", read_only=False),
    ]
    found = search_catalog_items(items, "search_invoices")
    assert found[0].name == "search_invoices"
    invoice_hits = search_catalog_items(items, "invoice")
    assert [item.name for item in invoice_hits][:2] == ["create_invoice", "search_invoices"]


def test_write_catalog_workspace_writes_index_and_schema(tmp_path):
    items = [
        _item("search_invoices", description="find invoices", category="sales"),
        _item("create_invoice", description="create invoice", category="sales", read_only=False),
    ]
    workspace = write_catalog_workspace(tmp_path, items)
    assert (tmp_path / "INDEX.md").is_file()
    index = (tmp_path / "INDEX.md").read_text(encoding="utf-8")
    assert "search_invoices" in index
    assert "create_invoice" in index
    assert (tmp_path / "domains" / "sales.md").is_file()
    schema = (tmp_path / "schemas" / "search_invoices.json").read_text(encoding="utf-8")
    assert "find invoices" in schema
    assert workspace.names == {"search_invoices", "create_invoice"}
    payload = catalog_item_payload(items[0], include_schema=True)
    assert payload["parameters"]["type"] == "object"
    assert find_catalog_item(items, "CREATE_INVOICE").name == "create_invoice"
    assert find_catalog_item(items, "missing") is None


def test_unattended_catalog_preserves_approval_flag():
    from app.services.ai.grok_build_catalog import catalog_items_for_execution_mode

    items = [
        _item(
            "create_invoice",
            description="create invoice",
            category="sales",
            read_only=False,
            requires_approval=True,
        ),
    ]
    adjusted = catalog_items_for_execution_mode(items, "sovereign")
    assert adjusted[0].requires_approval is True
    autonomous = catalog_items_for_execution_mode(items, "autonomous")
    assert autonomous[0].requires_approval is False
    high_risk_items = [
        replace(
            _item(
                "delete_invoice",
                description="delete invoice",
                category="sales",
                read_only=False,
                requires_approval=True,
            ),
            high_risk=True,
        )
    ]
    still_confirm = catalog_items_for_execution_mode(high_risk_items, "autonomous")
    assert still_confirm[0].requires_approval is True
