from unittest.mock import MagicMock

from app.services.ai.ai_pet_activity import (
    PET_STATUS_BLOCKED,
    PET_STATUS_IDLE,
    PET_STATUS_NEEDS_INPUT,
    PET_STATUS_READY,
    PET_STATUS_RUNNING,
    pet_status_for_run,
    pick_aggregate_pet_status,
)


def test_pet_status_maps_codex_states():
    assert pet_status_for_run(status="awaiting_approval") == PET_STATUS_NEEDS_INPUT
    assert pet_status_for_run(status="running", live=True) == PET_STATUS_RUNNING
    assert pet_status_for_run(status="running", fresh=True) == PET_STATUS_RUNNING
    assert pet_status_for_run(status="running", live=False, fresh=False) == PET_STATUS_BLOCKED
    assert pet_status_for_run(status="error") == PET_STATUS_BLOCKED
    assert pet_status_for_run(status="interrupted") == PET_STATUS_BLOCKED
    assert pet_status_for_run(status="budget_exhausted") == PET_STATUS_BLOCKED
    assert pet_status_for_run(status="completed") == PET_STATUS_READY
    assert pet_status_for_run(status="unknown") == PET_STATUS_IDLE


def test_aggregate_priority_needs_input_first():
    assert (
        pick_aggregate_pet_status(
            [PET_STATUS_RUNNING, PET_STATUS_READY, PET_STATUS_NEEDS_INPUT]
        )
        == PET_STATUS_NEEDS_INPUT
    )
    assert (
        pick_aggregate_pet_status([PET_STATUS_RUNNING, PET_STATUS_BLOCKED])
        == PET_STATUS_BLOCKED
    )
    assert pick_aggregate_pet_status([PET_STATUS_RUNNING, PET_STATUS_READY]) == PET_STATUS_READY
    assert pick_aggregate_pet_status([]) == PET_STATUS_IDLE


def test_stale_awaiting_approval_is_not_fresh():
    from datetime import datetime, timedelta

    from app.services.ai.ai_write_guard import is_stale_approval_timestamp

    now = datetime(2026, 12, 7, 8, 0, 0)
    assert is_stale_approval_timestamp(now - timedelta(hours=3), now=now) is True
    assert is_stale_approval_timestamp(now - timedelta(minutes=20), now=now) is False
    assert is_stale_approval_timestamp(None, now=now) is True


def test_ai_pet_enabled_for_all_defaults_true():
    from app.services.system_settings_service import is_ai_pet_enabled_for_all

    db = MagicMock()
    db.execute.return_value.scalars.return_value.first.return_value = None
    assert is_ai_pet_enabled_for_all(db) is True


def test_localize_pet_phase_uses_translator():
    from app.services.ai.ai_pet_activity import localize_pet_phase

    class _Tr:
        def t(self, key, default=None):
            return {"PET_PHASE_AGENT_LOOP": "در حال کار"}.get(key, default)

    assert localize_pet_phase("agent_loop", _Tr()) == "در حال کار"
    assert localize_pet_phase("agent_loop", None) == "Working on it"
    assert localize_pet_phase("unknown", None) == "unknown"
