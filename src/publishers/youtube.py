import json
import os
from datetime import UTC, datetime
from pathlib import Path

from filelock import FileLock

from src.config import PRIVACIES, Settings
from src.models import Clip
from src.storage import write_json

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def youtube_description(clip: Clip) -> str:
    tags = [tag.strip().lstrip("#").replace(" ", "") for tag in clip.hashtags]
    suffix = "\n\n" + " ".join("#" + tag for tag in tags if tag)
    if "#shorts" not in (clip.caption + suffix).lower():
        suffix += "\n#Shorts"
    # YouTube counts description bytes, including multibyte Portuguese characters.
    available = 5000 - len(suffix.encode("utf-8"))
    caption = clip.caption.encode("utf-8")[:available].decode("utf-8", errors="ignore")
    return caption + suffix


def save_token(credentials, token_file: Path) -> None:
    write_json(token_file, json.loads(credentials.to_json()))
    os.chmod(token_file, 0o600)


def load_credentials(settings: Settings):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    if not settings.token_file.is_file():
        raise RuntimeError("YouTube não conectado. Execute: python auth_youtube.py")
    with FileLock(str(settings.token_file) + ".lock", timeout=30):
        credentials = Credentials.from_authorized_user_file(str(settings.token_file), SCOPES)
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            save_token(credentials, settings.token_file)
        if not credentials.valid:
            raise RuntimeError("Autorização expirada. Execute novamente: python auth_youtube.py")
    return credentials


def upload_video(
    video: Path, clip: Clip, settings: Settings, privacy: str | None = None, progress=None
) -> dict:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    privacy = privacy or settings.privacy
    if privacy not in PRIVACIES:
        raise ValueError("Privacidade inválida.")
    if not video.is_file():
        raise FileNotFoundError("Arquivo do corte não encontrado.")
    receipt_path = video.with_suffix(".youtube.json")
    # A durable receipt prevents duplicate insert calls after UI reruns or crashes.
    with FileLock(str(receipt_path) + ".lock", timeout=1):
        if receipt_path.exists():
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            if receipt.get("status") == "uploaded":
                return receipt
            raise RuntimeError(
                "Há um envio anterior sem confirmação. Confira seu YouTube Studio antes "
                f"de tentar novamente. Recibo: {receipt_path.name}"
            )
        credentials = load_credentials(settings)
        description = youtube_description(clip)
        receipt = {
            "status": "uploading",
            "privacy": privacy,
            "started_at": datetime.now(UTC).isoformat(),
        }
        import httplib2
        from google_auth_httplib2 import AuthorizedHttp

        transport = AuthorizedHttp(
            credentials,
            http=httplib2.Http(ca_certs=os.getenv("REQUESTS_CA_BUNDLE"), timeout=120),
        )
        youtube = build("youtube", "v3", http=transport, cache_discovery=False)
        try:
            request = youtube.videos().insert(
                part="snippet,status",
                body={
                    "snippet": {
                        "title": clip.title,
                        "description": description,
                        "categoryId": "22",
                    },
                    "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
                },
                media_body=MediaFileUpload(
                    str(video),
                    mimetype="video/mp4",
                    chunksize=8 * 1024 * 1024,
                    resumable=True,
                ),
            )
            write_json(receipt_path, receipt)
            response = None
            while response is None:
                status, response = request.next_chunk(num_retries=5)
                if status and progress:
                    progress(float(status.progress()))
            video_id = response.get("id")
            if not video_id:
                raise RuntimeError("YouTube não retornou o ID do vídeo.")
            receipt.update(
                status="uploaded",
                video_id=video_id,
                url=f"https://www.youtube.com/watch?v={video_id}",
            )
            write_json(receipt_path, receipt)
        except Exception:
            if receipt_path.exists():
                receipt["status"] = "uncertain"
                write_json(receipt_path, receipt)
            raise
        finally:
            youtube.close()
        return receipt
