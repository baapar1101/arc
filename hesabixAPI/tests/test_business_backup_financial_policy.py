"""تست سیاست امنیت مالی بکاپ کسب‌وکار."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.core.responses import ApiError
from app.services.business_backup_financial_policy import (
    BACKUP_EXCLUDED_TABLES,
    BACKUP_SCHEMA_VERSION,
    PLATFORM_DOCUMENT_SOURCES,
    build_backup_metadata,
    collect_platform_wallet_document_ids,
    compute_backup_checksum,
    delete_non_platform_documents_for_replace,
    filter_documents_for_backup,
    filter_restorable_table_names,
    finalize_financial_state_after_restore,
    is_backup_excluded_table,
    is_platform_backup_document,
    keeps_live_platform_financial_state,
    resolve_backup_owner_id,
    should_skip_restore_row,
    validate_backup_owner,
)


def test_wallet_tables_excluded():
    assert is_backup_excluded_table("wallet_accounts")
    assert is_backup_excluded_table("wallet_transactions")
    assert "wallet_accounts" in BACKUP_EXCLUDED_TABLES


def test_ai_voice_interactions_excluded():
    assert is_backup_excluded_table("ai_voice_interactions")
    assert "ai_voice_interactions" in BACKUP_EXCLUDED_TABLES


def test_document_monetization_and_ai_skills_excluded():
    for table in (
        "business_document_subscriptions",
        "document_usage_policies",
        "document_usage_charges",
        "document_usage_periods",
        "document_usage_cursors",
        "ai_skill_purchases",
        "ai_skill_installs",
    ):
        assert is_backup_excluded_table(table), table


def test_filter_restorable_tables():
    tables = [
        "documents",
        "wallet_accounts",
        "persons",
        "user_ai_subscriptions",
        "document_usage_charges",
        "ai_skill_purchases",
    ]
    filtered = filter_restorable_table_names(tables)
    assert "documents" in filtered
    assert "persons" in filtered
    assert "wallet_accounts" not in filtered
    assert "user_ai_subscriptions" not in filtered
    assert "document_usage_charges" not in filtered
    assert "ai_skill_purchases" not in filtered


def test_build_backup_metadata():
    meta = build_backup_metadata(business_id=10, table_names=["documents", "wallet_accounts"], owner_id=5)
    assert meta["schema_version"] == BACKUP_SCHEMA_VERSION
    assert meta["financial_data_excluded"] is True
    assert meta["platform_documents_excluded"] is True
    assert meta["owner_id"] == 5
    assert "wallet_accounts" not in meta["tables"]
    assert "documents" in meta["tables"]
    assert "wallet" in meta["platform_document_sources"]
    assert "document_usage_charges" in meta["excluded_tables"]


def test_compute_backup_checksum_stable():
    data = b"test-backup-content"
    assert compute_backup_checksum(data) == compute_backup_checksum(data)
    assert len(compute_backup_checksum(data)) == 64


def test_resolve_owner_from_metadata():
    assert resolve_backup_owner_id({"owner_id": 7}) == 7


def test_resolve_owner_from_business_row():
    meta = {"business_id": 1}
    row = {"owner_id": 42}
    assert resolve_backup_owner_id(meta, backup_business_row=row) == 42


def test_validate_owner_mismatch():
    with pytest.raises(ApiError) as exc:
        validate_backup_owner({"owner_id": 1}, importing_user_id=2)
    assert exc.value.detail["error"]["code"] == "BACKUP_OWNER_MISMATCH"


def test_validate_legacy_without_owner_rejected():
    with pytest.raises(ApiError) as exc:
        validate_backup_owner({"business_id": 1, "schema_version": "v1"}, importing_user_id=1)
    assert exc.value.detail["error"]["code"] == "BACKUP_LEGACY_NOT_ALLOWED"


def test_validate_legacy_with_business_row_owner_ok():
    validate_backup_owner(
        {"business_id": 1, "schema_version": "v1"},
        importing_user_id=99,
        backup_business_row={"owner_id": 99},
    )


@pytest.mark.parametrize(
    "extra_info",
    [
        {"source": "wallet"},
        {"source": "storage_invoice", "storage_invoice_id": 9},
        {"source": "document_monetization"},
        {"source": "marketplace_plugin_revenue", "locked": True},
        {"source": "business_notification"},
        {"source": "zohal_service"},
        '{"source": "wallet"}',
    ],
)
def test_platform_mirror_documents_detected(extra_info):
    assert is_platform_backup_document({"id": 1, "extra_info": extra_info})


@pytest.mark.parametrize(
    "extra_info",
    [
        None,
        {},
        {"source": "invoice"},
        {"source": "public_invoice_share_link"},
        {"source": "public_pay_link"},
        {"source": "digipay_settlement"},
        {"locked": True},
    ],
)
def test_tenant_documents_not_treated_as_platform(extra_info):
    assert not is_platform_backup_document({"id": 1, "extra_info": extra_info})


def test_filter_documents_for_backup_drops_platform_and_wallet_linked_rows():
    rows = [
        {"id": 1, "extra_info": {"source": "wallet"}},
        {"id": 2, "extra_info": {"source": "invoice"}},
        {"id": 3, "extra_info": {"source": "storage_invoice"}},
        {"id": 4, "extra_info": {"source": "public_invoice_share_link"}},
        {"id": 5, "extra_info": {"source": "manual"}},
        {"id": 6, "extra_info": None},
    ]
    kept = filter_documents_for_backup(rows, platform_wallet_document_ids={5})
    assert [row["id"] for row in kept] == [2, 4, 6]


def test_collect_platform_wallet_document_ids_skips_merchant_gateway_receipts():
    ids = collect_platform_wallet_document_ids(
        [
            {"document_id": 11, "type": "top_up"},
            {"document_id": 12, "type": "public_invoice_share_pay"},
            {"document_id": 13, "type": "public_pay_link"},
            {"document_id": 14, "type": "ai_subscription"},
            {"document_id": None, "type": "top_up"},
        ]
    )
    assert ids == {11, 14}


def test_should_skip_restore_row():
    assert should_skip_restore_row("wallet_accounts", {"available_balance": 50000})
    assert should_skip_restore_row("ai_skill_installs", {"package_id": 1})
    assert should_skip_restore_row("documents", {"extra_info": {"source": "wallet"}})
    assert not should_skip_restore_row("documents", {"extra_info": {"source": "invoice"}})
    assert not should_skip_restore_row("persons", {"name": "Ali"})


def test_keeps_live_platform_state_only_for_replace():
    assert keeps_live_platform_financial_state("replace")
    assert not keeps_live_platform_financial_state("new_business")
    assert not keeps_live_platform_financial_state("legacy_api")
    assert not keeps_live_platform_financial_state(None)


def test_finalize_new_business_resets_wallet_and_purges():
    called: list[str] = []
    db = MagicMock()
    with patch(
        "app.services.business_backup_financial_policy.purge_imported_platform_documents",
        lambda _db, _bid: called.append("docs"),
    ), patch(
        "app.services.business_backup_financial_policy.purge_excluded_financial_data",
        lambda _db, _bid: called.append("purge"),
    ), patch(
        "app.services.business_backup_financial_policy.reset_wallet_balances",
        lambda _db, _bid: called.append("reset"),
    ):
        finalize_financial_state_after_restore(db, 7, import_mode="new_business")
    assert called == ["docs", "purge", "reset"]


def test_finalize_legacy_api_resets_wallet():
    called: list[str] = []
    with patch(
        "app.services.business_backup_financial_policy.purge_imported_platform_documents",
        lambda _db, _bid: called.append("docs"),
    ), patch(
        "app.services.business_backup_financial_policy.purge_excluded_financial_data",
        lambda _db, _bid: called.append("purge"),
    ), patch(
        "app.services.business_backup_financial_policy.reset_wallet_balances",
        lambda _db, _bid: called.append("reset"),
    ):
        finalize_financial_state_after_restore(MagicMock(), 7, import_mode="legacy_api")
    assert called == ["docs", "purge", "reset"]


def test_finalize_replace_keeps_live_wallet():
    called: list[str] = []
    with patch(
        "app.services.business_backup_financial_policy.purge_imported_platform_documents",
        lambda _db, _bid: called.append("docs"),
    ), patch(
        "app.services.business_backup_financial_policy.purge_excluded_financial_data",
        lambda _db, _bid: called.append("purge"),
    ), patch(
        "app.services.business_backup_financial_policy.reset_wallet_balances",
        lambda _db, _bid: called.append("reset"),
    ):
        finalize_financial_state_after_restore(MagicMock(), 7, import_mode="replace")
    assert called == []


class _MappingRow:
    def __init__(self, data: dict):
        self._mapping = data


class _FakeResult:
    def __init__(self, rows: list[dict]):
        self._rows = [_MappingRow(row) for row in rows]

    def all(self):
        return self._rows


class _FakeConn:
    def __init__(self, documents: list[dict], wallet_txs: list[dict] | None = None):
        self.documents = documents
        self.wallet_txs = wallet_txs or []
        self.executed: list[tuple[str, dict | None]] = []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.executed.append((sql, params))
        if "SELECT id, extra_info FROM documents" in sql:
            return _FakeResult(self.documents)
        if "FROM wallet_transactions" in sql:
            return _FakeResult(self.wallet_txs)
        return _FakeResult([])


def test_replace_delete_keeps_platform_documents_and_drops_tenant_ones():
    conn = _FakeConn(
        documents=[
            {"id": 1, "extra_info": {"source": "wallet"}},
            {"id": 2, "extra_info": {"source": "invoice"}},
            {"id": 3, "extra_info": {"source": "storage_invoice"}},
        ],
        wallet_txs=[
            {"document_id": 4, "type": "top_up"},
            {"document_id": 5, "type": "public_pay_link"},
        ],
    )
    delete_non_platform_documents_for_replace(conn, 10)
    delete_calls = [item for item in conn.executed if item[0].strip().upper().startswith("DELETE")]
    assert len(delete_calls) == 1
    _sql, params = delete_calls[0]
    assert params["bid"] == 10
    assert set(params["keep_ids"]) == {1, 3, 4}


def test_replace_delete_without_platform_docs_deletes_all():
    conn = _FakeConn(
        documents=[
            {"id": 2, "extra_info": {"source": "invoice"}},
        ]
    )
    delete_non_platform_documents_for_replace(conn, 10)
    delete_calls = [item for item in conn.executed if "DELETE FROM documents" in item[0]]
    assert len(delete_calls) == 1
    _sql, params = delete_calls[0]
    assert params == {"bid": 10}
    assert "keep_ids" not in params


def test_platform_document_sources_cover_saas_money_mirrors():
    assert PLATFORM_DOCUMENT_SOURCES >= {
        "wallet",
        "storage_invoice",
        "document_monetization",
        "marketplace_plugin_revenue",
    }
    assert "public_pay_link" not in PLATFORM_DOCUMENT_SOURCES
    assert "public_invoice_share_link" not in PLATFORM_DOCUMENT_SOURCES
    assert "digipay_settlement" not in PLATFORM_DOCUMENT_SOURCES
