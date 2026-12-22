import threading
from functools import lru_cache
from pathlib import Path

from src.config import Settings
from src.models import Segment, Transcript, Word

_MODEL_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _load_model(name: str, device: str, compute_type: str, cache: str):
    from faster_whisper import WhisperModel

    return WhisperModel(name, device=device, compute_type=compute_type, download_root=cache)


def transcribe(audio: Path, settings: Settings) -> Transcript:
    # Serialize local inference to avoid concurrent model loads / GPU exhaustion.
    with _MODEL_LOCK:
        model = _load_model(
            settings.whisper_model,
            settings.device,
            settings.compute_type,
            str(settings.cache_dir),
        )
        segments, info = model.transcribe(
            str(audio),
            language=None if settings.language == "auto" else settings.language,
            vad_filter=True,
            word_timestamps=True,
            beam_size=5,
        )
        result = [
            Segment(
                start=s.start,
                end=s.end,
                text=s.text.strip(),
                words=[Word(start=w.start, end=w.end, text=w.word) for w in (s.words or [])],
            )
            for s in segments
            if s.text.strip()
        ]
    if not result:
        raise ValueError("Nenhuma fala detectada no vídeo.")
    return Transcript(language=info.language, duration=info.duration, segments=result)
