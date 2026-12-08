from __future__ import annotations


def test_sort_tables_for_delete_reverses_insert_fk_order(monkeypatch):
    from adapters.api.v1 import business_backups as bb

    class FakeInspector:
        def get_foreign_keys(self, table):
            return {
                "document_lines": [{"referred_table": "documents"}],
                "documents": [{"referred_table": "accounts"}],
                "accounts": [],
            }.get(table, [])

    monkeypatch.setattr(bb, "inspect", lambda engine: FakeInspector())
    names = ["document_lines", "documents", "accounts"]
    insert_order = bb._sort_tables_for_insert_by_fks(object(), names)
    delete_order = bb._sort_tables_for_delete_by_fks(object(), names)
    assert insert_order == ["accounts", "documents", "document_lines"]
    assert delete_order == ["document_lines", "documents", "accounts"]
