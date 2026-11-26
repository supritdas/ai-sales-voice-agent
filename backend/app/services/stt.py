import logging
from io import BytesIO

from faster_whisper import WhisperModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)
_model: WhisperModel | None = None


def _get_model() -> WhisperModel:
    """Load Whisper lazily (first call downloads the model)."""
    global _model
    if _model is None:
        s = get_settings()
        logger.info("Loading Whisper model '%s'...", s.whisper_model_size)
        _model = WhisperModel(
            s.whisper_model_size,
            device="cpu",
            compute_type=s.whisper_compute_type,
        )
    return _model


def transcribe(audio_bytes: bytes) -> str:
    s = get_settings()
    segments, _ = _get_model().transcribe(
        BytesIO(audio_bytes),
        language=s.whisper_language,
        beam_size=1,
        vad_filter=True,  # skips silence
    )
    return " ".join(seg.text.strip() for seg in segments).strip()
