"""Repair incomplete official AI skill seeds on previously upgraded databases."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.orm import Session

revision = "20261201_000001_ai_skills_repair"
down_revision = "20261130_000003_van_remediation"
branch_labels = None
depends_on = None


def upgrade():
    from adapters.db.models.ai_skill import AISkillPackage
    from adapters.db.seed_data.ai_official_skills_seed import OFFICIAL_ERP_SKILLS
    from app.services.ai.ai_skill_service import seed_official_skills

    conn = op.get_bind()
    expected = {row["skill_slug"] for row in OFFICIAL_ERP_SKILLS}
    with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
        rows = db.execute(
            sa.select(AISkillPackage.skill_slug, AISkillPackage.compatibility_report)
            .where(AISkillPackage.is_official.is_(True), AISkillPackage.skill_slug.in_(expected))
        ).all()
        reports = {}
        for slug, report in rows:
            if slug in reports:
                raise RuntimeError(f"Duplicate official AI skill: {slug}; resolve explicitly")
            reports[slug] = report
        incomplete = {
            slug for slug in expected
            if not isinstance(reports.get(slug), dict) or not reports[slug]
        }
        if not incomplete:
            return
        # The standard seed updates official content only. Existing package IDs,
        # pricing, visibility and installation relationships are preserved.
        seed_official_skills(db)
        rows = db.execute(
            sa.select(AISkillPackage.skill_slug, AISkillPackage.compatibility_report)
            .where(AISkillPackage.is_official.is_(True), AISkillPackage.skill_slug.in_(expected))
        ).all()
        if len(rows) != len(expected) or {slug for slug, _ in rows} != expected or any(
            not isinstance(report, dict) or not report for _, report in rows
        ):
            raise RuntimeError("Official AI skill repair incomplete")


def downgrade():
    # Do not delete or revert skills which may already have installs or purchases.
    pass
