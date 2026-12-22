import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from src import pipeline
from src.config import Settings
from src.models import Segment, Transcript
from tests.test_core import make_clip


@pytest.fixture
def environment(tmp_path, monkeypatch):
    settings = Settings(
        gemini_api_key="test-secret", input_dir=tmp_path / "input", output_dir=tmp_path / "output"
    )
    monkeypatch.setattr(pipeline, "require_ffmpeg", lambda: None)
    monkeypatch.setattr(
        pipeline,
        "download_video",
        lambda *args: (
            tmp_path / "video.mp4",
            {"title": "Teste", "url": "https://youtu.be/test"},
        ),
    )
    monkeypatch.setattr(
        pipeline,
        "probe",
        lambda _: {
            "format": {"duration": "60"},
            "streams": [{"codec_type": "audio"}],
        },
    )
    monkeypatch.setattr(pipeline, "extract_audio", lambda *args: None)
    monkeypatch.setattr(
        pipeline,
        "transcribe",
        lambda *args: Transcript(
            language="pt",
            duration=60,
            segments=[Segment(start=0, end=60, text="Olá mundo")],
        ),
    )
    monkeypatch.setattr(pipeline, "curate", lambda *args: [make_clip()])

    def render(video, transcript, clip, folder, index, timeout):
        out, sub = folder / "clip_01.mp4", folder / "clip_01.srt"
        out.write_bytes(b"test")
        sub.write_text("test", encoding="utf-8")
        return out, sub

    monkeypatch.setattr(pipeline, "render_clip", render)
    return settings


def test_pipeline_persists_results_and_partial_count_warning(environment):
    folder = pipeline.run_pipeline("https://youtu.be/test", 3, environment)
    manifest = pipeline.read_manifest(folder)
    assert manifest["status"] == "completed"
    assert len(manifest["clips"]) == 1
    assert manifest["warnings"]
    assert (folder / "transcript.json").is_file()
    assert (folder / "selection.json").is_file()
    assert "test-secret" not in (folder / "manifest.json").read_text()


def test_failure_preserves_report_and_releases_lock(environment, monkeypatch):
    monkeypatch.setattr(pipeline, "curate", Mock(side_effect=RuntimeError("bad test-secret")))
    with pytest.raises(pipeline.JobError) as error:
        pipeline.run_pipeline("https://youtu.be/test", 1, environment)
    manifest = pipeline.read_manifest(error.value.folder)
    assert manifest["status"] == "failed"
    assert manifest["error"] == "bad [oculta]"
    assert (error.value.folder / "transcript.json").exists()
    assert not pipeline._PIPELINE_LOCK.locked()


def test_missing_key_fails_before_downloading(environment, monkeypatch):
    download = Mock()
    monkeypatch.setattr(pipeline, "download_video", download)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        pipeline.run_pipeline("https://youtu.be/test", 1, replace(environment, gemini_api_key=""))
    download.assert_not_called()


def test_existing_run_rejects_concurrent_work(environment):
    pipeline._PIPELINE_LOCK.acquire()
    try:
        with pytest.raises(pipeline.PipelineBusyError):
            pipeline.run_pipeline("https://youtu.be/test", 1, environment)
    finally:
        pipeline._PIPELINE_LOCK.release()


def test_partial_clips_remain_after_second_render_fails(environment, monkeypatch):
    monkeypatch.setattr(pipeline, "curate", lambda *args: [make_clip(), make_clip(30, 60)])
    original = pipeline.render_clip

    def render(*args):
        if args[4] == 2:
            raise RuntimeError("Sem espaço")
        return original(*args)

    monkeypatch.setattr(pipeline, "render_clip", render)
    with pytest.raises(pipeline.JobError) as error:
        pipeline.run_pipeline("https://youtu.be/test", 2, environment)
    manifest = json.loads((error.value.folder / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["clips"]) == 1
    assert (error.value.folder / manifest["clips"][0]["video"]).exists()
