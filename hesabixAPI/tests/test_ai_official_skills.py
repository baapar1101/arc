"""Official ERP skills: parse, matching, and tool allowlists."""
from __future__ import annotations

from adapters.db.seed_data.ai_official_skills_seed import (
    OFFICIAL_ERP_SKILLS,
    OFFICIAL_SKILLS_VERSION,
)
from app.services.ai.ai_skill_parser import (
    MAX_DESCRIPTION_LEN,
    compose_skill_md,
    parse_skill_md,
)
from app.services.ai.ai_skill_runtime import (
    SkillMetadata,
    is_strong_skill_match,
    select_skills_for_query,
    skill_overlap_score,
)
from app.services.ai.function_registry import registry


def _official_metadata() -> list[SkillMetadata]:
    out: list[SkillMetadata] = []
    for i, row in enumerate(OFFICIAL_ERP_SKILLS, 1):
        out.append(
            SkillMetadata(
                install_id=i,
                package_id=i,
                skill_slug=row["skill_slug"],
                description=row["description"],
                allowed_tool_names=list(row["allowed_tool_names"]),
                source_type="hesabix_native",
                anthropic_skill_id=None,
                title=row["title"],
            )
        )
    return out


def test_official_skills_parse_and_fit_limits():
    assert OFFICIAL_SKILLS_VERSION
    assert len(OFFICIAL_ERP_SKILLS) == 9
    slugs = [row["skill_slug"] for row in OFFICIAL_ERP_SKILLS]
    assert len(slugs) == len(set(slugs))
    for row in OFFICIAL_ERP_SKILLS:
        assert len(row["description"]) <= MAX_DESCRIPTION_LEN
        md = compose_skill_md(
            skill_slug=row["skill_slug"],
            description=row["description"],
            skill_body=row["skill_body"],
            allowed_tool_names=row["allowed_tool_names"],
        )
        parsed = parse_skill_md(md)
        assert parsed.skill_slug == row["skill_slug"]
        assert parsed.allowed_tool_names == row["allowed_tool_names"]
        assert parsed.skill_body.strip()


def test_official_skill_tools_exist_in_registry():
    names = set(registry.function_names())
    missing = [
        (row["skill_slug"], tool)
        for row in OFFICIAL_ERP_SKILLS
        for tool in row["allowed_tool_names"]
        if tool not in names
    ]
    assert missing == []


def test_official_skills_match_common_persian_queries():
    metas = _official_metadata()
    cases = {
        "افتتاحیه را نشان بده": "fiscal-year-close",
        "سال مالی را ببند": "fiscal-year-close",
        "کالا را پس آوردند": "sales-return",
        "برگشت از فروش": "sales-return",
        "نقطه سفارش": "inventory-reorder",
        "کسری کالا": "inventory-reorder",
        "کی بهم بدهکاره": "debtors-analysis",
        "ببین چقدر به فروشگاه رسولی بدهکارم": "debtors-analysis",
        "مطالبات معوق": "debtors-analysis",
        "مرور مالی ماهانه": "monthly-financial-review",
        "خلاصه ماه": "monthly-financial-review",
        "گزارش سود و زیان": "profit-loss-interpretation",
        "سود این ماه چقدر است": "profit-loss-interpretation",
        "سند حسابداری بزن": "accounting-document-guide",
        "خروجی PDF طراحی شده با نمودار": "designed-pdf-report",
        "روش ساخت اتوماسیون را بگو": "workflow-automation",
        "هر روز ساعت ۹ گزارش فروش را در تلگرام بفرست": "workflow-automation",
    }
    for query, slug in cases.items():
        picked = select_skills_for_query(query, metas)
        assert picked, query
        assert picked[0].skill_slug == slug, (query, [m.skill_slug for m in picked])
        matched = next(m for m in metas if m.skill_slug == slug)
        assert is_strong_skill_match(query, matched), query


def test_designed_pdf_report_skill_teaches_design_without_a_fixed_template():
    skill = next(row for row in OFFICIAL_ERP_SKILLS if row["skill_slug"] == "designed-pdf-report")
    body = skill["skill_body"]
    assert "تکنیک طراحی" in body
    assert "کاور" in body
    assert "سلسله مراتب" in body
    assert "قالب آماده نگیر" in body
    assert "تسعیر" in body
    assert "جداکننده هزارگان" in body
    assert "×۱٬۰۰۰٬۰۰۰" in body
    assert "list_currencies" in skill["allowed_tool_names"]
    assert "<article class='hx-page hx-cover'>" not in body
    assert "تهیه‌شده از داده‌های حسابیکس" not in body


def test_workflow_automation_skill_teaches_graph_and_output_wiring():
    skill = next(row for row in OFFICIAL_ERP_SKILLS if row["skill_slug"] == "workflow-automation")
    body = skill["skill_body"]
    assert "list_workflow_trigger_catalog" in body
    assert "$شناسه_نود.content" in body
    assert "$شناسه_نود.output" in body
    assert "validate_workflow_draft" in body
    assert "create_workflow" in skill["allowed_tool_names"]
    assert "test_workflow" in skill["allowed_tool_names"]


def test_persian_comma_does_not_block_opening_balance_match():
    meta = SkillMetadata(
        install_id=1,
        package_id=1,
        skill_slug="fiscal-year-close",
        description="وقتی کاربر از بستن سال، افتتاحیه، انتقال مانده صحبت کرد.",
        allowed_tool_names=[],
        source_type="hesabix_native",
        anthropic_skill_id=None,
        title="بستن سال مالی و افتتاحیه",
    )
    assert skill_overlap_score("افتتاحیه را نشان بده", meta) > 0
    assert is_strong_skill_match("افتتاحیه را نشان بده", meta) is True
