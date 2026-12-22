"""Seed the official workflow automation skill for every business.

Revision ID: 20261223_000001_workflow_automation_skill
Revises: 20261222_000003_workflow_scheduled_prompt
"""
from __future__ import annotations

revision = "20261223_000001_workflow_automation_skill"
down_revision = "20261222_000003_workflow_scheduled_prompt"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from adapters.db.session import SessionLocal
    from app.services.ai.ai_skill_service import seed_official_skills

    db = SessionLocal()
    try:
        seed_official_skills(db)
    finally:
        db.close()


def downgrade() -> None:
    return
