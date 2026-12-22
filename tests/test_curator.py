from unittest.mock import MagicMock

import pytest

from src.config import Settings
from src.curator import curate
from src.models import Segment, Selection, Transcript
from tests.test_core import make_clip


def test_structured_selection_rejects_hallucinated_window_times(monkeypatch):
    from google import genai

    client = MagicMock()
    client.__enter__.return_value = client
    client.models.generate_content.return_value.text = Selection(
        clips=[
            make_clip(0, 30, 100),
            make_clip(30, 60, 90),
        ]
    ).model_dump_json()
    monkeypatch.setattr(genai, "Client", lambda **kwargs: client)
    transcript = Transcript(
        language="pt",
        duration=100,
        segments=[
            Segment(start=30, end=80, text="Somente esta parte contém fala."),
        ],
    )
    clips = curate(transcript, 2, Settings(gemini_api_key="test"))
    assert len(clips) == 1
    assert clips[0].start == 30
    config = client.models.generate_content.call_args.kwargs["config"]
    assert config.response_mime_type == "application/json"


def test_empty_selection_returns_actionable_error(monkeypatch):
    from google import genai

    client = MagicMock()
    client.__enter__.return_value = client
    client.models.generate_content.return_value.text = '{"clips": []}'
    monkeypatch.setattr(genai, "Client", lambda **kwargs: client)
    transcript = Transcript(
        language="pt",
        duration=60,
        segments=[
            Segment(start=0, end=60, text="Transcrição"),
        ],
    )
    with pytest.raises(ValueError, match="não retornou cortes válidos"):
        curate(transcript, 1, Settings(gemini_api_key="test"))
