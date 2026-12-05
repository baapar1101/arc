"""Move Persian-only AI tool labels into ARB and a generated l10n switch."""
from __future__ import annotations

import json
import re
from pathlib import Path

from _apply_l10n_file import append_arb

ROOT = Path(__file__).resolve().parents[1]
DART = ROOT / "lib/widgets/ai/ai_chat_l10n.dart"
EN_ARB = ROOT / "lib/l10n/app_en.arb"
FA_ARB = ROOT / "lib/l10n/app_fa.arb"

EN = {
    "batch_query_business_data": "Batch query",
    "get_report": "Unified report",
    "search_categories": "Search categories",
    "list_person_groups": "Person groups",
    "list_currencies": "Currency list",
    "delete_person": "Delete person",
    "create_product": "Create product",
    "update_product": "Update product",
    "create_check": "Create check",
    "create_transfer": "Create transfer",
    "create_expense_income": "Create expense/income",
    "update_invoice": "Update invoice",
    "delete_invoice": "Delete invoice",
    "create_lead": "Create CRM lead",
    "execute_workflow": "Run workflow",
    "list_workflow_trigger_catalog": "Automation trigger catalog",
    "list_workflow_action_catalog": "Automation action catalog",
    "list_workflow_builtin_nodes": "Condition and loop nodes",
    "get_workflow_component_schema": "Workflow component schema",
    "get_workflow_design_rules": "Workflow design rules",
    "validate_workflow_draft": "Validate workflow",
    "get_workflow": "Get workflow",
    "create_workflow": "Create automation",
    "update_workflow": "Update automation",
    "delete_workflow": "Delete automation",
    "test_workflow": "Test automation",
    "get_workflow_execution_debug": "Workflow execution debug",
    "poll_workflow_execution": "Poll workflow execution",
    "export_business_data": "Export data",
    "list_queryable_fields": "Queryable fields",
    "list_available_reports": "Allowed reports",
    "list_report_templates": "Report templates",
    "get_report_template": "Report template details",
    "get_report_template_scope_catalog": "Template scope catalog",
    "set_default_report_template": "Default template",
    "publish_report_template": "Publish report template",
    "list_marketplace_plugins": "Plugin catalog",
    "list_business_plugins": "Business plugins",
    "get_basalam_overview": "Basalam overview",
    "list_basalam_dead_letter": "Basalam errors",
    "adjust_customer_club_points": "Adjust club points",
    "recalculate_customer_club_rfm": "Recalculate RFM",
    "update_customer_club_settings": "Customer club settings",
    "get_user_memory": "Read assistant memory",
    "update_user_memory": "Update standing instructions",
    "list_memory_items": "Learned memory list",
    "upsert_memory_item": "Save a fact to memory",
    "delete_memory_item": "Delete a fact from memory",
    "read_memory": "Read assistant memory",
    "upsert_memory_entry": "Save to memory",
    "delete_memory_entry": "Delete from memory",
    "get_oa_dashboard": "Office automation dashboard",
    "get_oa_settings": "Office automation settings",
    "update_oa_settings": "Update automation settings",
    "list_oa_org_units": "Organization units",
    "create_oa_org_unit": "Create organization unit",
    "update_oa_org_unit": "Update organization unit",
    "list_oa_positions": "Positions",
    "create_oa_position": "Create position",
    "update_oa_position": "Update position",
    "list_my_oa_positions": "My positions",
    "list_oa_position_holders": "Position holders",
    "assign_oa_position_holder": "Assign position",
    "end_oa_position_holder": "End position assignment",
    "list_oa_delegations": "Delegations",
    "create_oa_delegation": "Set delegate",
    "end_oa_delegation": "End delegation",
    "list_oa_cartable": "Letter inbox",
    "get_oa_letter": "Letter details",
    "get_oa_letter_print": "Print letter",
    "create_oa_letter_draft": "Letter draft",
    "update_oa_letter_draft": "Update letter draft",
    "delete_oa_letter_draft": "Delete letter draft",
    "register_oa_letter": "Register and number letter",
    "refer_oa_letter": "Refer letter",
    "complete_oa_referral": "Act on referral",
    "return_oa_referral": "Return referral",
    "add_oa_paraph": "Add paraf",
    "add_oa_letter_attachment": "Letter attachment",
    "remove_oa_letter_attachment": "Remove letter attachment",
    "archive_oa_letter": "Archive letter",
    "set_oa_follow_up": "Set letter follow-up",
    "link_oa_letters": "Link letters",
}


def camel(tool: str) -> str:
    parts = tool.split("_")
    return "aiTool" + "".join(p[:1].upper() + p[1:] for p in parts if p)


def main() -> None:
    src = DART.read_text(encoding="utf-8")
    m = re.search(r"const _toolLabelFallbackFa = <String, String>\{(.*?)\n\};", src, re.S)
    if not m:
        raise SystemExit("fallback map not found")
    fa_map: dict[str, str] = {}
    for km in re.finditer(r"'([^']+)':\s*'((?:\\'|[^'])*)'", m.group(1)):
        fa_map[km.group(1)] = km.group(2).replace("\\'", "'")
    used = {k for k in json.loads(EN_ARB.read_text(encoding="utf-8")) if not k.startswith("@")}
    new_en: dict[str, object] = {}
    new_fa: dict[str, object] = {}
    cases: list[str] = []
    missing_en = []
    for tool, fa in fa_map.items():
        key = camel(tool)
        if key in used:
            n = 2
            while f"{key}{n}" in used or f"{key}{n}" in new_en:
                n += 1
            key = f"{key}{n}"
        en = EN.get(tool)
        if not en:
            missing_en.append(tool)
            continue
        used.add(key)
        new_en[key] = en
        new_fa[key] = fa
        cases.append(f"    case '{tool}':\n      return l10n.{key};")
    if missing_en:
        raise SystemExit("missing EN: " + ", ".join(missing_en))
    helper = (
        "String? _extraToolLabel(AppLocalizations l10n, String toolName) {\n"
        "  switch (toolName) {\n"
        + "\n".join(cases)
        + "\n    default:\n      return null;\n  }\n}\n"
    )
    src = src[: m.start()] + helper + src[m.end() :]
    src = src.replace(
        "      return _toolLabelFallbackFa[toolName] ?? l10n.aiToolGeneric;",
        "      return _extraToolLabel(l10n, toolName) ?? l10n.aiToolGeneric;",
    )
    DART.write_text(src, encoding="utf-8")
    append_arb(EN_ARB, new_en)
    append_arb(FA_ARB, new_fa)
    print("keys", len(new_en))


if __name__ == "__main__":
    main()
