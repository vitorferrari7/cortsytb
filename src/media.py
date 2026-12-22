import json
import shutil
import subprocess
from pathlib import Path


def require_ffmpeg() -> None:
    missing = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
    if missing:
        raise RuntimeError(f"Instale FFmpeg e coloque no PATH: {', '.join(missing)} ausente(s).")


def run_media(args: list[str], *, timeout: int, cwd: Path | None = None) -> str:
    try:
        result = subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("FFmpeg excedeu o tempo limite configurado.") from exc
    if result.returncode:
        raise RuntimeError(f"Falha no processamento de mídia: {result.stderr[-2500:]}")
    return result.stdout


def probe(path: Path) -> dict:
    return json.loads(
        run_media(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
                str(path),
            ],
            timeout=60,
        )
    )


def extract_audio(video: Path, audio: Path, timeout: int) -> None:
    run_media(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-y",
            "-i",
            str(video),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(audio),
        ],
        timeout=timeout,
    )
