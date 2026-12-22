from pathlib import Path
from urllib.parse import urlsplit

from src.config import Settings

PLATFORMS = ("youtube.com", "youtu.be", "twitch.tv", "kick.com", "vimeo.com")


def validate_url(url: str) -> str:
    url = url.strip()
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        valid_port = parsed.port in (None, 443)
    except ValueError as exc:
        raise ValueError("URL inválida.") from exc
    if (
        parsed.scheme != "https"
        or not valid_port
        or parsed.username
        or parsed.password
        or not any(host == domain or host.endswith("." + domain) for domain in PLATFORMS)
    ):
        raise ValueError("Use um link HTTPS de YouTube, Twitch, Kick ou Vimeo.")
    return url


def download_video(url: str, folder: Path, settings: Settings) -> tuple[Path, dict]:
    import yt_dlp

    url = validate_url(url)
    folder.mkdir(parents=True, exist_ok=True)

    def match_filter(info, *, incomplete=False):
        if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
            return "Transmissões ao vivo não são aceitas. Use uma gravação encerrada."
        duration = info.get("duration")
        if duration and duration > settings.max_video_minutes * 60:
            return f"Vídeo excede o limite de {settings.max_video_minutes} minutos."
        return None

    options = {
        "format": "bv*[height<=1080]+ba/b[height<=1080]",
        "outtmpl": str(folder / "source.%(ext)s"),
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        "noplaylist": True,
        "playlistend": 1,
        "match_filter": match_filter,
        "max_downloads": 1,
        "restrictfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
        "js_runtimes": {"node": {}},
    }
    if settings.cookies_file:
        if not settings.cookies_file.is_file():
            raise ValueError("Arquivo YTDLP_COOKIES_FILE não encontrado.")
        options["cookiefile"] = str(settings.cookies_file)
    with yt_dlp.YoutubeDL(options) as downloader:
        info = downloader.extract_info(url, download=True)
    path = folder / "source.mp4"
    if not info or not path.is_file():
        raise RuntimeError("Download não gerou um vídeo MP4. Verifique o link e o acesso.")
    return path, {
        "title": info.get("title", "Vídeo"),
        "url": url,
        "duration": info.get("duration"),
        "uploader": info.get("uploader", ""),
    }
