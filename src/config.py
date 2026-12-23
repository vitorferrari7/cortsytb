import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from src.network import configure_network_trust

ROOT = Path(__file__).resolve().parent.parent
WHISPER_MODELS = ("small", "medium", "large-v3")
PRIVACIES = ("private", "unlisted", "public")


def project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = field(default="", repr=False)
    gemini_model: str = "gemini-2.5-flash"
    whisper_model: str = "small"
    language: str = "pt"
    device: str = "cpu"
    compute_type: str = "int8"
    cache_dir: Path = ROOT / ".cache/whisper"
    input_dir: Path = ROOT / "input"
    output_dir: Path = ROOT / "output"
    client_secrets: Path = ROOT / "credentials/client_secrets.json"
    token_file: Path = ROOT / "credentials/youtube_token.json"
    privacy: str = "private"
    max_video_minutes: int = 180
    ffmpeg_timeout: int = 1800
    cookies_file: Path | None = None

    def __post_init__(self):
        if self.whisper_model not in WHISPER_MODELS:
            raise ValueError("Modelo Whisper inválido.")
        if self.privacy not in PRIVACIES:
            raise ValueError("YOUTUBE_PRIVACY deve ser private, unlisted ou public.")
        if self.device not in ("cpu", "cuda", "auto"):
            raise ValueError("WHISPER_DEVICE deve ser cpu, cuda ou auto.")
        if self.max_video_minutes < 1 or self.ffmpeg_timeout < 1:
            raise ValueError("Limites de duração e timeout devem ser positivos.")

    @classmethod
    def load(cls):
        load_dotenv(ROOT / ".env")
        configure_network_trust(ROOT)
        cookies = os.getenv("YTDLP_COOKIES_FILE", "")
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            whisper_model=os.getenv("WHISPER_MODEL", "small"),
            language=os.getenv("WHISPER_LANGUAGE", "pt"),
            device=os.getenv("WHISPER_DEVICE", "cpu"),
            compute_type=os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
            cache_dir=project_path(os.getenv("WHISPER_CACHE_DIR", ".cache/whisper")),
            client_secrets=project_path(
                os.getenv("YOUTUBE_CLIENT_SECRETS", "credentials/client_secrets.json")
            ),
            token_file=project_path(
                os.getenv("YOUTUBE_TOKEN_FILE", "credentials/youtube_token.json")
            ),
            privacy=os.getenv("YOUTUBE_PRIVACY", "private"),
            max_video_minutes=int(os.getenv("MAX_VIDEO_MINUTES", "180")),
            ffmpeg_timeout=int(os.getenv("FFMPEG_TIMEOUT_SECONDS", "1800")),
            cookies_file=project_path(cookies) if cookies else None,
        )
