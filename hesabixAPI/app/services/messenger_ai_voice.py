"""تبدیل پیام صوتی ربات به متن با همان پشتهٔ STT داخل برنامه."""
from __future__ import annotations

import io
import logging
from sqlalchemy.orm import Session

from app.services.voice.contracts import TranscriptResult, VoiceResolveRequest
from app.services.voice.runtime import resolve_voice_stack

logger = logging.getLogger(__name__)

PCM_RATE_HZ = 16000
MAX_AUDIO_SECONDS = 60


def decode_audio_to_pcm16(data: bytes, *, sample_rate_hz: int = PCM_RATE_HZ) -> tuple[bytes, int]:
	"""هر ظرف صوتی رایج (ogg/opus/mp3/wav/m4a) → PCM16 مونو."""
	if not data:
		raise RuntimeError("empty_audio")
	try:
		import av  # type: ignore
		import numpy as np  # type: ignore
	except ImportError as exc:
		raise RuntimeError("audio_decoder_unavailable") from exc

	out = bytearray()
	with av.open(io.BytesIO(data)) as container:
		stream = next((s for s in container.streams if s.type == "audio"), None)
		if stream is None:
			raise RuntimeError("no_audio_stream")
		resampler = av.audio.resampler.AudioResampler(
			format="s16",
			layout="mono",
			rate=sample_rate_hz,
		)
		max_bytes = sample_rate_hz * 2 * MAX_AUDIO_SECONDS
		for frame in container.decode(audio=0):
			for resampled in resampler.resample(frame) or []:
				arr = resampled.to_ndarray()
				pcm = np.ascontiguousarray(arr).astype(np.int16).tobytes()
				out.extend(pcm)
				if len(out) > max_bytes:
					raise RuntimeError("audio_too_long")
	if not out:
		raise RuntimeError("empty_pcm")
	return bytes(out), sample_rate_hz


async def transcribe_messenger_audio(
	db: Session,
	business_id: int,
	audio_bytes: bytes,
	*,
	language: str | None = None,
) -> TranscriptResult:
	pcm, rate = decode_audio_to_pcm16(audio_bytes)
	stack = resolve_voice_stack(
		db,
		VoiceResolveRequest(business_id=int(business_id), language=language),
	)
	result = await stack.stt.transcribe_pcm16(pcm, rate, language=language)
	text = (result.text if isinstance(result, TranscriptResult) else str(result or "")).strip()
	if isinstance(result, TranscriptResult):
		return TranscriptResult(
			text=text,
			language=result.language,
			engine=result.engine,
			model_id=result.model_id,
			duration_ms=result.duration_ms,
			extra=result.extra,
		)
	return TranscriptResult(text=text, language=language or "fa")
