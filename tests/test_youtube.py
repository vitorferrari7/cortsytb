import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.config import Settings
from src.publishers import youtube
from tests.test_core import make_clip


def test_description_respects_utf8_byte_limit():
    clip = make_clip().model_copy(update={"caption": "ação " * 750})
    description = youtube.youtube_description(clip)
    assert len(description.encode("utf-8")) <= 5000
    assert "#Shorts" in description
    assert "�" not in description


def setup_upload(tmp_path, monkeypatch):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake")
    service = MagicMock()
    request = service.videos.return_value.insert.return_value
    monkeypatch.setattr(youtube, "load_credentials", lambda _: SimpleNamespace())
    monkeypatch.setattr("googleapiclient.discovery.build", lambda *args, **kwargs: service)
    monkeypatch.setattr("googleapiclient.http.MediaFileUpload", lambda *args, **kwargs: object())
    return video, service, request


def test_success_receipt_prevents_duplicate_upload(tmp_path, monkeypatch):
    video, service, request = setup_upload(tmp_path, monkeypatch)
    request.next_chunk.return_value = (None, {"id": "video123"})
    result = youtube.upload_video(video, make_clip(), Settings())
    assert result["privacy"] == "private"
    assert result["status"] == "uploaded"
    assert youtube.upload_video(video, make_clip(), Settings()) == result
    service.videos.return_value.insert.assert_called_once()


def test_uncertain_upload_is_not_automatically_recreated(tmp_path, monkeypatch):
    video, service, request = setup_upload(tmp_path, monkeypatch)
    request.next_chunk.side_effect = OSError("Connection lost")
    with pytest.raises(OSError):
        youtube.upload_video(video, make_clip(), Settings())
    receipt = json.loads(video.with_suffix(".youtube.json").read_text())
    assert receipt["status"] == "uncertain"
    with pytest.raises(RuntimeError, match="sem confirmação"):
        youtube.upload_video(video, make_clip(), Settings())
    service.videos.return_value.insert.assert_called_once()
