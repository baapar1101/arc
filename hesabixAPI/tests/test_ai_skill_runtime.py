"""تست انتخاب مهارت برای پرسش (SKL-01)."""
from app.services.ai.ai_skill_runtime import (
    SkillMetadata,
    is_strong_skill_match,
    select_skills_for_query,
    skill_overlap_score,
)


def _meta(slug: str, description: str = "") -> SkillMetadata:
    return SkillMetadata(
        install_id=1,
        package_id=1,
        skill_slug=slug,
        description=description,
        allowed_tool_names=[],
        source_type="portable",
        anthropic_skill_id=None,
    )


def test_select_skills_matches_slug_substring():
    picked = select_skills_for_query(
        "با hscript-docs یک اسکریپت بنویس",
        [_meta("hscript-docs"), _meta("unrelated")],
    )
    assert [m.skill_slug for m in picked] == ["hscript-docs"]


def test_select_skills_matches_persian_description_tokens():
    picked = select_skills_for_query(
        "تحلیل بدهکاران را شروع کن",
        [_meta("en-slug", "تحلیل بدهکاران و مطالبات")],
    )
    assert picked and picked[0].skill_slug == "en-slug"


def test_weak_overlap_activates_tools_but_is_not_strong():
    meta = _meta("tax-help", "مالیات")
    picked = select_skills_for_query("گزارش مالیات ماه", [meta, _meta("unrelated")])
    assert picked and picked[0].skill_slug == "tax-help"
    assert skill_overlap_score("گزارش مالیات ماه", meta) > 0
    assert is_strong_skill_match("گزارش مالیات ماه", meta) is False


def test_slug_in_query_is_strong_match():
    meta = _meta("hscript-docs", "اسکریپت")
    assert is_strong_skill_match("با hscript-docs یک اسکریپت بنویس", meta) is True
    assert is_strong_skill_match("سلام", meta, forced=True) is True


def test_persian_comma_is_not_part_of_token():
    meta = _meta("opening", "افتتاحیه، انتقال مانده")
    picked = select_skills_for_query("افتتاحیه را نشان بده", [meta, _meta("unrelated")])
    assert picked and picked[0].skill_slug == "opening"
    assert skill_overlap_score("افتتاحیه را نشان بده", meta) > 0
