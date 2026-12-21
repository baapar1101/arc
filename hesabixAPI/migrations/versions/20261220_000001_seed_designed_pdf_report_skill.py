"""Seed the official designed PDF report skill.

Revision ID: 20261220_000001_seed_designed_pdf_report_skill
Revises: 20261219_000003_voice_local_grok_defaults
"""
from __future__ import annotations

revision = "20261220_000001_seed_designed_pdf_report_skill"
down_revision = "20261219_000003_voice_local_grok_defaults"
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
    # Official skill rows stay; removing them would drop installs and reviews.
    return
