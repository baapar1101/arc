"""Use local STT/TTS by default so voice answers stay on Grok Build.

Revision ID: 20261219_000003_voice_local_grok_defaults
Revises: 20261219_000002_ai_quota_free_double_paid_6x
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261219_000003_voice_local_grok_defaults"
down_revision = "20261219_000002_ai_quota_free_double_paid_6x"
branch_labels = None
depends_on = None

_LOCAL_STT = "stt-local-whisper-small"
_LOCAL_TTS = "tts-local-piper-ganji"
_CLOUD_STT = (
	"stt-parspack-whisper-1",
	"stt-openai-whisper-1",
	"stt-openai-gpt-4o-mini-transcribe",
)
_CLOUD_TTS = (
	"tts-parspack-gpt-4o-mini-tts",
	"tts-openai-gpt-4o-mini-tts",
	"tts-openai-tts-1",
)


def upgrade() -> None:
	conn = op.get_bind()
	conn.execute(
		sa.text(
			"""
			UPDATE ai_voice_policy
			SET default_stt_code = :local_stt,
				default_tts_code = :local_tts,
				conversation_mode = 'pipeline',
				updated_at = NOW()
			"""
		),
		{"local_stt": _LOCAL_STT, "local_tts": _LOCAL_TTS},
	)
	stt_in = ", ".join(f"'{code}'" for code in _CLOUD_STT)
	tts_in = ", ".join(f"'{code}'" for code in _CLOUD_TTS)
	conn.execute(
		sa.text(
			f"""
			UPDATE business_ai_voice_settings
			SET preferred_stt_code = :local_stt,
				updated_at = NOW()
			WHERE preferred_stt_code IN ({stt_in})
			"""
		),
		{"local_stt": _LOCAL_STT},
	)
	conn.execute(
		sa.text(
			f"""
			UPDATE business_ai_voice_settings
			SET preferred_tts_code = :local_tts,
				updated_at = NOW()
			WHERE preferred_tts_code IN ({tts_in})
			"""
		),
		{"local_tts": _LOCAL_TTS},
	)


def downgrade() -> None:
	conn = op.get_bind()
	conn.execute(
		sa.text(
			"""
			UPDATE ai_voice_policy
			SET default_stt_code = :parspack_stt,
				default_tts_code = :local_tts,
				conversation_mode = 'realtime',
				updated_at = NOW()
			WHERE default_stt_code = :local_stt
			"""
		),
		{
			"parspack_stt": "stt-parspack-whisper-1",
			"local_stt": _LOCAL_STT,
			"local_tts": _LOCAL_TTS,
		},
	)
