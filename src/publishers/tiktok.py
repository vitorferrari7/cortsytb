from pathlib import Path
from typing import Protocol

from src.models import Clip


class TikTokPublisher(Protocol):
    def upload(self, video: Path, clip: Clip) -> str:
        """Return the official Content Posting API publish ID."""
        ...


def upload_video(video: Path, clip: Clip) -> str:
    raise NotImplementedError(
        "TikTok é um ponto de extensão. Configure um aplicativo aprovado e implemente "
        "TikTokPublisher usando a Content Posting API oficial. Baixe o MP4 para envio manual."
    )
