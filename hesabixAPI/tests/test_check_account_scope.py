from __future__ import annotations

from types import SimpleNamespace


def test_get_fixed_account_by_code_passes_business_id(monkeypatch):
    from app.services import check_service

    calls: list[tuple[int, str]] = []

    def fake_resolve(db, business_id, code):
        calls.append((int(business_id), str(code)))
        return SimpleNamespace(id=43, code=code, business_id=business_id)

    monkeypatch.setattr(
        "app.services.goods_expense_income_service.resolve_account_by_code",
        fake_resolve,
    )
    acc = check_service._get_fixed_account_by_code(object(), 6843, "20202")
    assert acc.id == 43
    assert calls == [(6843, "20202")]


def test_ensure_account_uses_business_scoped_resolver(monkeypatch):
    from app.services import check_service

    monkeypatch.setattr(
        check_service,
        "_get_fixed_account_by_code",
        lambda db, business_id, code: SimpleNamespace(id=43, code=code, business_id=business_id),
    )
    assert check_service._ensure_account(object(), 6843, "20202") == 43
