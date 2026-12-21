"""Teach designed PDF reports currency, FX revaluation, and number formatting.

Revision ID: 20261220_000005_report_currency_and_number_skill
Revises: 20261220_000004_teach_designed_pdf_report_design
"""
from __future__ import annotations

revision = "20261220_000005_report_currency_and_number_skill"
down_revision = "20261220_000004_teach_designed_pdf_report_design"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from alembic import op
    from sqlalchemy.orm import Session
    from app.services.ai.ai_skill_service import seed_official_skills

    # The previous revisions can hold locks on tables used while seeding.
    db = Session(bind=op.get_bind())
    try:
        seed_official_skills(db)
    finally:
        db.close()


def downgrade() -> None:
    return
