#!/usr/bin/env python3
"""Static migration review inventory; never imports or executes migrations."""
import ast
import json
import re
from collections import Counter
from pathlib import Path

# Conservative candidate search, not a SQL parser or effective-head reconstruction.
PATTERNS = {
    "extension": r"\b(?:CREATE|ALTER|DROP)\s+EXTENSION\b",
    "routine": r"\b(?:CREATE(?:\s+OR\s+REPLACE)?|ALTER|DROP)\s+(?:FUNCTION|PROCEDURE)\b",
    "trigger": r"\b(?:CREATE(?:\s+OR\s+REPLACE)?|ALTER|DROP)\s+(?:CONSTRAINT\s+)?TRIGGER\b",
    "view": r"\b(?:CREATE(?:\s+OR\s+REPLACE)?|ALTER|DROP|REFRESH)\s+(?:MATERIALIZED\s+)?VIEW\b",
    "index": r"\b(?:CREATE\s+(?:UNIQUE\s+)?|ALTER\s+|DROP\s+)INDEX\b",
    "sequence": r"\b(?:CREATE|ALTER|DROP)\s+SEQUENCE\b|\bsetval\s*\(",
    "security": r"\b(?:CREATE|ALTER|DROP)\s+POLICY\b|\b(?:ENABLE|DISABLE|FORCE)\s+ROW\s+LEVEL\s+SECURITY\b|\b(?:GRANT|REVOKE)\s+",
    "data_change": r"\bINSERT\s+INTO\b|\bUPDATE\s+\S+\s+SET\b|\bDELETE\s+FROM\b|\bTRUNCATE\s+",
    "raw_alter_table": r"\bALTER\s+TABLE\b",
}


# Human-reviewed triage of all 35 v1 data-change candidates at 1ed63de.
# These are review dispositions, NOT an executable seed list. Even global
# candidates require final-head schema, values and dependency review.
REFERENCE_REVIEW = {
    "20250228_000001_add_crm_code_columns.py": ("historical_backfill", "crm_leads,crm_deals,crm_activities", "ca3a9620c861444a5ac98315c232a5610295f3e7"),
    "20260411_000002_seed_notification_templates_all_channels.py": ("global_candidate", "notification_templates", "2bc029af58ae52570f348ec65d605f4fc3b7a200"),
    "20260419_000002_seed_year_end_fixed_accounts.py": ("global_candidate", "accounts", "d7b05170981b97e1982e43d1e7842736a43bcbb3"),
    "20260425_000001_currency_decimal_places.py": ("reference_transform", "currencies", "de1f16a6b1f77f4c7a39fe0e12560a3cc91a157d"),
    "20260528_000001_firewall_rate_policies.py": ("global_candidate", "firewall_rate_policies", "3964bc88cada4cf0089090be381720846602872d"),
    "20260604_000001_seed_notification_event_types.py": ("global_candidate", "notification_event_types", "9b1d83eccd0e4d07fc348a8cc2da7ad388c7b51a"),
    "20260605_000001_seed_notification_event_types_workflow_extensions.py": ("global_candidate", "notification_event_types", "cc4bcfd7d4aab3f948bc1da4cf47692397a40e39"),
    "20260613_000001_seed_received_loan_facility_chart_accounts.py": ("global_candidate", "accounts", "fe2164496cb6196964566a2d7e2ba6d29eaaac2b"),
    "20260613_000004_seed_ai_default_prompts.py": ("mixed_review", "ai_prompts", "3b590dd65dac410028da978f73d7e4df2e3d6134"),
    "20260618_000001_upgrade_ai_prompts_accounting_domain.py": ("global_candidate", "ai_prompts", "0522e580e021183a75cbedd31360b029b0ae2be0"),
    "20260622_000001_invoice_purchase_accounting_mode.py": ("mixed_review", "accounts,documents", "e046f5c560d5448c8b50cd858a444969b2e2815c"),
    "20260627_000001_ai_phase7_schedule.py": ("global_candidate", "ai_eval_schedule", "901b7afeb95648517c3c89e467b27ac038d8fbd3"),
    "20260629_000001_ai_provider_credentials.py": ("credential_backfill", "ai_provider_credentials", "f312d93586f97a4ef8349171b130e54d984c498d"),
    "20260630_000001_invoice_share_link_notification_event.py": ("global_candidate", "notification_event_types", "7d7142be120a2e88762d9e503cdd8af923986166"),
    "20260701_000001_backfill_notification_event_type_defaults.py": ("global_candidate", "notification_event_types", "d64329bbc97ffda1ddb90eebe49c232e71d616b4"),
    "20260702_000003_ai_skills_phase4.py": ("global_candidate", "ai_skill_packages", "213f08e19a8190566b3ba50e083597d208b66890"),
    "20260705_000002_support_phase3_sla_realtime.py": ("global_candidate", "support_sla_policies", "3e760d450cb383383710da1bc7d0bcbe421fef4d"),
    "20260714_000001_ai_prompts_language_policy.py": ("global_candidate", "ai_prompts", "bf703368f3567139edc4ac5daa2e21e2790ec0ff"),
    "20260714_000002_fix_ai_chat_message_trace_content.py": ("historical_backfill", "ai_chat_messages", "ef514ed35ab0dbfa3e6521caedfaaf12199c4ab2"),
    "20260718_000001_fx_rate_providers_global_rates.py": ("global_candidate", "fx_rate_providers", "385edb576fdefbf368cc38220ae6b031fb14008c"),
    "20260721_000001_support_billing.py": ("global_candidate", "support_plans", "87fe30b8e9d4c4161519010ec591c012510d41fb"),
    "20260731_000001_crm_sales_automation_upgrade.py": ("global_candidate", "notification_event_types,notification_templates", "edfa237b08e149c642c6a4bd704f616c70108ab5"),
    "20260819_000001_ai_memory_identity_prompt.py": ("global_candidate", "ai_prompts", "74e1c2c6322c331db1525b968cb484896753acd1"),
    "20260902_000002_distribution_target_product_key.py": ("historical_backfill", "distribution_sales_targets", "5f0b914a048124fd17b0e9f33fd581117dbbb6c7"),
    "20261017_000001_quick_sales_audit_permissions.py": ("historical_backfill", "business_permissions", "6891d42f738f423f74cbc0326ab139a04cf55766"),
    "20261018_000001_person_phone_identity.py": ("historical_backfill", "persons", "9d743408e27df673b76235b7a9944ace69b52e0f"),
    "20261023_000004_advanced_addons.py": ("global_candidate", "marketplace_plugins", "77c04fa397ee890b1d474cc09529b577dce48e79"),
    "20261028_000004_fixed_assets_plugin.py": ("global_candidate", "accounts", "b1b732a42a7124b6ed54753f361a4cb2230b476d"),
    "20261028_000005_fixed_assets_phase2.py": ("global_candidate", "accounts", "d1ec84fcebf995460b12d793b9c1da13629cf631"),
    "20261101_000004_business_pay_pages.py": ("global_candidate", "notification_event_types", "fdd914031afe495db0413bda758104d13ae428dc"),
    "20261101_000005_office_automation_plugin.py": ("global_candidate", "notification_event_types", "3fc54e5db8f049d03e6b43fe8b4ba926311d6ba4"),
    "20261102_000003_oa_commercial_upgrade.py": ("mixed_review", "oa_secretariats,oa_letters,notification_event_types", "9a1e601e13e5de17d06f64e2e67d1ef009bed6f2"),
    "20261102_000004_inventory_lots_expiry.py": ("global_candidate", "notification_event_types", "0fb15bc0c7e09cf46b1c8df357bb45862752e7cc"),
    "20261110_000001_crm_notes_deal_documents.py": ("historical_backfill", "crm_deal_documents", "0b97a0f831a13a6462e86e7819b12013ed120d9e"),
    "20261110_000001_procurement_plugin.py": ("global_candidate", "notification_event_types", "021686ce41481804e0b25362679cdcfe9effb0d6"),
}


def reference_review(directory, candidates):
    """Fail closed on source drift, additions or removals of reviewed files."""
    from hashlib import sha1
    detected = {row["file"] for row in candidates if "data_change" in row["categories"]}
    reviewed = set(REFERENCE_REVIEW)
    changed = []
    entries = []
    for name in sorted(detected & reviewed):
        disposition, tables, expected = REFERENCE_REVIEW[name]
        data = (directory / name).read_bytes()
        actual = sha1(b"blob " + str(len(data)).encode("ascii") + b"\\x00" + data).hexdigest()
        if actual != expected:
            changed.append(name)
        entries.append({"file":name,"disposition":disposition,
                        "reviewed_table_candidates":tables.split(","),
                        "source_matches":actual==expected})
    missing = sorted(reviewed - detected)
    unreviewed = sorted(detected - reviewed)
    return {"reviewed_count":len(entries),
            "disposition_counts":dict(sorted(Counter(x["disposition"] for x in entries).items())),
            "changed_sources":changed,"missing_sources":missing,"unreviewed_sources":unreviewed,
            "triage_current":not (changed or missing or unreviewed),
            "entries":entries,"reference_data_complete":False,"live_bootstrap_authorized":False}


def scan_source(source):
    tree = ast.parse(source)
    upgrade = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "upgrade"]
    if len(upgrade) != 1:
        raise ValueError("Expected exactly one upgrade function")
    # Scan all executable definitions except downgrade, including helpers
    # and top-level SQL constants. This intentionally over-reports dead code.
    roots = [node for node in tree.body if not
             (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "downgrade")]
    categories = set()
    operations = Counter()
    dynamic = 0
    for root in roots:
        for node in ast.walk(root):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for category, pattern in PATTERNS.items():
                    if re.search(pattern, node.value, re.IGNORECASE):
                        categories.add(category)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                name = node.func.attr
                if isinstance(node.func.value, ast.Name) and node.func.value.id == "op":
                    operations[name] += 1
                    if name == "bulk_insert":
                        categories.add("data_change")
                    if name in ("create_index", "drop_index"):
                        categories.add("index")
                if name in ("execute", "exec_driver_sql", "text", "bulk_insert"):
                    if not node.args or not isinstance(node.args[0], ast.Constant):
                        dynamic += 1
    if dynamic:
        categories.add("dynamic_sql_or_data_call")
    return {"categories": sorted(categories), "alembic_operations": dict(sorted(operations.items())),
            "dynamic_call_count": dynamic}


def inventory(directory):
    files = sorted(directory.glob("*.py"))
    files = [file for file in files if file.name != "__init__.py"]
    if not files:
        raise RuntimeError("No migration source files")
    results, totals = [], Counter()
    for file in files:
        result = scan_source(file.read_text(encoding="utf-8"))
        totals.update(result["categories"])
        if result["categories"]:
            results.append({"file": file.name, **result})
    review = reference_review(directory, results)
    return {"reference_review":review,"schema":"arc-migration-review-inventory-v1", "source_files":len(files),
            "candidate_files":len(results), "category_file_counts":dict(sorted(totals.items())),
            "candidates":results, "historical_schema_equivalence_verified":False,
            "complete_sql_analysis":False, "live_bootstrap_authorized":False}


if __name__ == "__main__":
    result = inventory(Path(__file__).resolve().parent / "migrations" / "versions")
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    if not result["reference_review"]["triage_current"]:
        raise SystemExit("Reference-data review requires renewal")
