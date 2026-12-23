from pathlib import Path
from urllib.parse import urlsplit

from src.config import Settings

PLATFORMS = ("youtube.com", "youtu.be", "twitch.tv", "kick.com", "vimeo.com")


class _DownloadDiagnostics:
    def __init__(self):
        self.certificate_error = False
        self.forbidden = False

    def debug(self, message):
        pass

    def warning(self, message):
        self.certificate_error |= "CERTIFICATE_VERIFY_FAILED" in message
        self.forbidden |= "HTTP Error 403" in message

    def error(self, message):
        self.warning(message)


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

    diagnostics = _DownloadDiagnostics()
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
        # Use OS trust / SSL_CERT_FILE, including explicitly configured network CAs.
        "compat_opts": {"no-certifi"},
        "logger": diagnostics,
    }
    if settings.cookies_file:
        if not settings.cookies_file.is_file():
            raise ValueError("Arquivo YTDLP_COOKIES_FILE não encontrado.")
        options["cookiefile"] = str(settings.cookies_file)
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as exc:
        if diagnostics.certificate_error or "CERTIFICATE_VERIFY_FAILED" in str(exc):
            raise RuntimeError(
                "O certificado HTTPS da rede não é reconhecido. No Windows, execute "
                "scripts/export-network-ca.ps1 e reinicie a aplicação. Em outros sistemas, "
                "configure EXTRA_CA_CERTS com a autoridade confiável da sua rede."
            ) from exc
        if diagnostics.forbidden or "HTTP Error 403" in str(exc):
            raise RuntimeError(
                "O acesso ao vídeo foi recusado (HTTP 403). Verifique se o YouTube está "
                "liberado no proxy/firewall da rede e se o vídeo está disponível para sua conta."
            ) from exc
        raise
    path = folder / "source.mp4"
    if not info or not path.is_file():
        raise RuntimeError("Download não gerou um vídeo MP4. Verifique o link e o acesso.")
    return path, {
        "title": info.get("title", "Vídeo"),
        "url": url,
        "duration": info.get("duration"),
        "uploader": info.get("uploader", ""),
    }
