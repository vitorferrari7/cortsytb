import json
import shutil
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from filelock import FileLock, Timeout

from src.config import Settings
from src.curator import curate
from src.downloader import download_video, validate_url
from src.editor import render_clip
from src.media import extract_audio, probe, require_ffmpeg
from src.storage import write_json
from src.transcriber import transcribe

_PIPELINE_LOCK = threading.Lock()


class PipelineBusyError(RuntimeError):
    pass


class JobError(RuntimeError):
    def __init__(self, message: str, folder: Path):
        super().__init__(message)
        self.folder = folder


def run_pipeline(
    url: str, count: int, settings: Settings, progress: Callable[[str, float], None] | None = None
) -> Path:
    url = validate_url(url)
    if not 1 <= count <= 10:
        raise ValueError("Escolha entre 1 e 10 cortes.")
    if not settings.gemini_api_key.strip():
        raise ValueError("Configure GEMINI_API_KEY antes de iniciar.")
    require_ffmpeg()
    if not _PIPELINE_LOCK.acquire(blocking=False):
        raise PipelineBusyError("Já existe uma execução em andamento neste servidor.")
    try:
        settings.output_dir.mkdir(parents=True, exist_ok=True)
        try:
            with FileLock(str(settings.output_dir / ".pipeline.lock"), timeout=0):
                return _run_job(url, count, settings, progress)
        except Timeout as exc:
            raise PipelineBusyError("Já existe outra execução usando esta pasta output.") from exc
    finally:
        _PIPELINE_LOCK.release()


def _run_job(url: str, count: int, settings: Settings, progress) -> Path:
    job_id = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_") + uuid4().hex[:8]
    folder = settings.output_dir / job_id
    folder.mkdir(parents=True, exist_ok=False)
    manifest = {
        "id": job_id,
        "created_at": datetime.now(UTC).isoformat(),
        "status": "running",
        "source": {"url": url},
        "requested_clips": count,
        "clips": [],
        "warnings": [],
        "source_files_cleaned": False,
        "settings": {
            "whisper_model": settings.whisper_model,
            "language": settings.language,
            "gemini_model": settings.gemini_model,
        },
    }

    def report(message: str, fraction: float):
        manifest["stage"] = message
        write_json(folder / "manifest.json", manifest)
        if progress:
            progress(message, fraction)

    source_dir = settings.input_dir / job_id
    owns_source_dir = False
    try:
        report("Baixando vídeo", 0.05)
        settings.input_dir.mkdir(parents=True, exist_ok=True)
        source_dir.mkdir(exist_ok=False)
        owns_source_dir = True
        video, metadata = download_video(url, source_dir, settings)
        manifest["source"] = metadata
        media = probe(video)
        duration = float(media["format"]["duration"])
        if not 25 <= duration <= settings.max_video_minutes * 60:
            raise ValueError("Vídeo deve ter ao menos 25s e respeitar MAX_VIDEO_MINUTES.")
        if not any(s["codec_type"] == "audio" for s in media["streams"]):
            raise ValueError("Vídeo não possui faixa de áudio.")
        report("Extraindo áudio", 0.18)
        audio = source_dir / "audio.wav"
        extract_audio(video, audio, settings.ffmpeg_timeout)
        report("Transcrevendo — o primeiro uso baixa o modelo Whisper", 0.25)
        transcript = transcribe(audio, settings)
        transcript.duration = min(duration, transcript.duration)
        write_json(folder / "transcript.json", transcript.model_dump())
        report("Selecionando os melhores momentos", 0.5)
        clips = curate(transcript, count, settings, lambda msg: report(msg, 0.5))
        write_json(folder / "selection.json", {"clips": [c.model_dump() for c in clips]})
        if len(clips) < count:
            manifest["warnings"].append(
                f"Foram encontrados {len(clips)} cortes válidos de {count} solicitados."
            )
        for index, clip in enumerate(clips, 1):
            report(
                f"Renderizando corte {index}/{len(clips)}", 0.6 + 0.38 * (index - 1) / len(clips)
            )
            output, subtitles = render_clip(
                video,
                transcript,
                clip,
                folder,
                index,
                settings.ffmpeg_timeout,
            )
            manifest["clips"].append(
                {
                    **clip.model_dump(),
                    "video": output.name,
                    "subtitles": subtitles.name,
                }
            )
            write_json(folder / "manifest.json", manifest)
        manifest["status"] = "completed"
        report("Concluído", 1.0)
        return folder
    except KeyboardInterrupt:
        manifest["status"] = "interrupted"
        write_json(folder / "manifest.json", manifest)
        raise
    except Exception as exc:
        manifest["status"] = "failed"
        # Some SDK exceptions contain request URLs. Never persist or show the API key.
        message = str(exc).replace(settings.gemini_api_key, "[oculta]")
        manifest["error"] = message
        write_json(folder / "manifest.json", manifest)
        raise JobError(message, folder) from exc
    finally:
        if owns_source_dir:
            try:
                # Only this job's directory may be removed, never the input root or a link.
                if (
                    source_dir.is_symlink()
                    or source_dir.resolve().parent != settings.input_dir.resolve()
                ):
                    raise ValueError("Pasta temporária fora do diretório input.")
                if source_dir.exists():
                    shutil.rmtree(source_dir)
                manifest["source_files_cleaned"] = True
            except (OSError, ValueError):
                manifest["warnings"].append(
                    "Não foi possível apagar os arquivos temporários. "
                    f"Remova manualmente a pasta input/{job_id} quando ela não estiver em uso."
                )
            write_json(folder / "manifest.json", manifest)


def read_manifest(folder: Path) -> dict:
    return json.loads((folder / "manifest.json").read_text(encoding="utf-8"))


def list_jobs(settings: Settings) -> list[Path]:
    return sorted(settings.output_dir.glob("*/manifest.json"), reverse=True)[:50]
