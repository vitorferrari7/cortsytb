from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.config import Settings
from src.storage import write_json
from tests.test_core import make_clip


def test_home_and_invalid_form_do_not_crash():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "src/app.py"))
    app.run(timeout=30)
    assert not app.exception
    assert len(app.tabs) == 2
    assert any(widget.label == "Modelo Whisper" for widget in app.selectbox)
    assert [widget.label for widget in app.text_input] == ["Link do vídeo"]
    app.button[0].click().run(timeout=30)
    assert not app.exception
    assert len(app.error) >= 1


def test_results_and_history_can_show_same_job_without_duplicate_widgets(tmp_path, monkeypatch):
    settings = Settings(output_dir=tmp_path / "output")
    monkeypatch.setattr(Settings, "load", classmethod(lambda cls: settings))
    folder = settings.output_dir / "sample"
    folder.mkdir(parents=True)
    (folder / "clip_01.mp4").write_bytes(b"test")
    (folder / "clip_01.srt").write_text("test", encoding="utf-8")
    write_json(
        folder / "manifest.json",
        {
            "id": "sample",
            "status": "completed",
            "source": {"title": "Teste"},
            "warnings": [],
            "clips": [
                {**make_clip().model_dump(), "video": "clip_01.mp4", "subtitles": "clip_01.srt"}
            ],
        },
    )
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "src/app.py"))
    app.session_state["current_job"] = str(folder)
    app.run(timeout=30)
    assert not app.exception
    assert len(app.checkbox) == 2
    uploads = [button for button in app.button if button.label == "↗ Publicar no YouTube"]
    assert len(uploads) == 2
    assert all(button.disabled for button in uploads)
