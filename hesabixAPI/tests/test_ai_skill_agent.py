"""بارگذاری مهارت، ساخت+نصب، و استفاده در گفتگوی بعدی."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from adapters.db.models.ai_skill import (
    AISkillInstall,
    AISkillPackage,
    AISkillPurchase,
    AISkillSourceType,
    AISkillVisibility,
)
from adapters.db.session import Base
from app.services.ai.ai_execution_policy import (
    EXECUTION_MODE_ANALYZER,
    EXECUTION_MODE_AUTONOMOUS,
    EXECUTION_MODE_SOVEREIGN,
    EXECUTION_MODE_SUPERVISED,
    should_block_write_in_analyzer,
    should_require_write_approval,
)
from app.services.ai.ai_function_extensions_mcp_ops3 import (
    create_native_ai_skill_handler,
    install_ai_skill_handler,
    load_ai_skill_handler,
)
from app.services.ai.ai_skill_runtime import (
    format_skills_metadata_for_prompt,
    get_runtime_skill_context,
    select_skills_for_query,
)
from app.services.ai.ai_skill_service import (
    create_and_install_native_skill,
    install_package,
    load_skill_for_business,
    search_skills_for_business,
)
from app.services.ai.function_registry import registry


@pytest.fixture()
def db() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[
            AISkillPackage.__table__,
            AISkillInstall.__table__,
            AISkillPurchase.__table__,
        ],
    )
    factory = sessionmaker(bind=engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()


def _ctx(db: Session, *, business_id: int = 11, user_id: int = 22, service=None):
    user = MagicMock()
    user.get_user_id.return_value = user_id
    return {
        "db": db,
        "business_id": business_id,
        "user_context": user,
        "ai_service": service,
    }


def test_create_installs_skill_and_later_query_can_activate_it(db: Session):
    pkg, inst, updated = create_and_install_native_skill(
        db,
        business_id=11,
        user_id=22,
        skill_slug="cash-close-check",
        title="بستن صندوق",
        description="روال بستن صندوق روزانه و کنترل مغایرت نقد",
        skill_body="1. مانده صندوق را بخوان.\n2. مغایرت را گزارش کن.",
        allowed_tool_names=["get_financial_summary"],
    )
    assert updated is False
    assert inst.is_enabled is True
    assert inst.package_id == pkg.id

    ctx = get_runtime_skill_context(db, 11, "روال بستن صندوق روزانه را انجام بده")
    slugs = [item.skill_slug for item in ctx["activated"]]
    assert "cash-close-check" in slugs
    assert "بستن صندوق" in str(ctx["metadata_prompt"])
    assert "load_ai_skill" in str(ctx["metadata_prompt"])
    assert "create_native_ai_skill" in str(ctx["metadata_prompt"])


def test_create_same_slug_updates_owned_skill(db: Session):
    create_and_install_native_skill(
        db,
        business_id=11,
        user_id=22,
        skill_slug="cash-close-check",
        title="بستن صندوق",
        description="روال قدیمی",
        skill_body="نسخه یک",
    )
    pkg, inst, updated = create_and_install_native_skill(
        db,
        business_id=11,
        user_id=22,
        skill_slug="cash-close-check",
        title="بستن صندوق",
        description="روال تازه بستن صندوق",
        skill_body="نسخه دو",
    )
    assert updated is True
    assert pkg.skill_body.strip() == "نسخه دو"
    assert inst.is_enabled is True
    assert db.query(AISkillPackage).count() == 1


def test_load_skill_returns_body_and_marks_turn(db: Session):
    pkg, _inst, _updated = create_and_install_native_skill(
        db,
        business_id=11,
        user_id=22,
        skill_slug="cash-close-check",
        title="بستن صندوق",
        description="روال بستن صندوق روزانه",
        skill_body="دستور کامل بستن صندوق",
    )
    service = SimpleNamespace(_turn_activated_skills=[])
    loaded = load_ai_skill_handler(
        {"skill_slug": "cash-close-check"},
        _ctx(db, service=service),
    )
    assert loaded["skill_body"] == "دستور کامل بستن صندوق"
    assert loaded["reuse_ready"] is True
    assert loaded["package_id"] == pkg.id
    assert service._turn_activated_skills[0]["slug"] == "cash-close-check"


def test_search_finds_owned_skill(db: Session):
    create_and_install_native_skill(
        db,
        business_id=11,
        user_id=22,
        skill_slug="cash-close-check",
        title="بستن صندوق",
        description="روال بستن صندوق روزانه",
        skill_body="دستور",
    )
    rows = search_skills_for_business(db, 11, query="صندوق")
    assert rows and rows[0]["skill_slug"] == "cash-close-check"
    assert rows[0]["installed"] is True
    assert rows[0]["can_load"] is True


def test_paid_unpurchased_skill_cannot_be_loaded_or_installed_by_ai(db: Session):
    pkg = AISkillPackage(
        skill_slug="paid-audit",
        title="حسابرسی پولی",
        description="مهارت پولی مارکت",
        skill_body="متن محرمانه",
        source_type=AISkillSourceType.HESABIX_NATIVE.value,
        visibility=AISkillVisibility.PUBLISHED.value,
        price_amount=1000,
        owner_business_id=99,
    )
    db.add(pkg)
    db.commit()
    db.refresh(pkg)

    with pytest.raises(ValueError, match="SKILL_PURCHASE_REQUIRED"):
        load_skill_for_business(db, 11, package_id=pkg.id)
    with pytest.raises(ValueError, match="SKILL_PURCHASE_REQUIRED"):
        install_ai_skill_handler({"package_id": pkg.id}, _ctx(db))


def test_other_business_draft_cannot_be_installed(db: Session):
    pkg = AISkillPackage(
        skill_slug="secret-draft",
        title="پیش‌نویس",
        description="مال کسب‌وکار دیگر",
        skill_body="متن",
        source_type=AISkillSourceType.HESABIX_NATIVE.value,
        visibility=AISkillVisibility.DRAFT.value,
        owner_business_id=99,
    )
    db.add(pkg)
    db.commit()
    db.refresh(pkg)
    with pytest.raises(ValueError, match="SKILL_PACKAGE_NOT_AVAILABLE"):
        install_package(db, business_id=11, user_id=22, package_id=pkg.id)


def test_create_handler_returns_reuse_ready(db: Session):
    result = create_native_ai_skill_handler(
        {
            "skill_slug": "cash-close-check",
            "title": "بستن صندوق",
            "description": "روال بستن صندوق روزانه",
            "skill_body": "دستور کامل",
        },
        _ctx(db),
    )
    assert result["installed"] is True
    assert result["reuse_ready"] is True
    assert result["install"]["is_enabled"] is True


def test_empty_skill_prompt_still_explains_load_and_create():
    text = format_skills_metadata_for_prompt([])
    assert "load_ai_skill" in text
    assert "create_native_ai_skill" in text


def test_skill_writes_need_no_approval_in_autonomous_or_sovereign():
    live = registry
    for name in ("create_native_ai_skill", "install_ai_skill", "update_native_ai_skill"):
        fn = live.get_function(name)
        assert fn is not None, name
        assert fn.risk_level == "medium"
        assert fn.always_confirm is False
        assert should_require_write_approval(
            EXECUTION_MODE_AUTONOMOUS,
            name,
            approve_writes=False,
            registry=live,
        ) is False
        assert should_require_write_approval(
            EXECUTION_MODE_SOVEREIGN,
            name,
            approve_writes=False,
            registry=live,
        ) is False
        assert should_require_write_approval(
            EXECUTION_MODE_SUPERVISED,
            name,
            approve_writes=False,
            registry=live,
        ) is True
        assert should_block_write_in_analyzer(EXECUTION_MODE_ANALYZER, name, live) is True


def test_load_skill_is_readonly_in_analyzer():
    fn = registry.get_function("load_ai_skill")
    assert fn is not None
    assert fn.is_readonly is True
    assert should_block_write_in_analyzer(EXECUTION_MODE_ANALYZER, "load_ai_skill", registry) is False
    assert should_require_write_approval(
        EXECUTION_MODE_AUTONOMOUS,
        "load_ai_skill",
        approve_writes=False,
        registry=registry,
    ) is False


def test_select_skills_still_matches_created_description():
    from app.services.ai.ai_skill_runtime import SkillMetadata

    meta = SkillMetadata(
        install_id=1,
        package_id=1,
        skill_slug="cash-close-check",
        description="روال بستن صندوق روزانه و کنترل مغایرت نقد",
        allowed_tool_names=[],
        source_type="hesabix_native",
        anthropic_skill_id=None,
        title="بستن صندوق",
    )
    picked = select_skills_for_query("بستن صندوق روزانه", [meta])
    assert picked and picked[0].skill_slug == "cash-close-check"
