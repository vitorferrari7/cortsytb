import shutil
import subprocess

import pytest

from src.editor import render_clip
from src.media import probe, run_media
from src.models import Segment, Transcript
from tests.test_core import make_clip


@pytest.mark.integration
@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="FFmpeg e FFprobe ausentes"
)
def test_real_vertical_video_and_burned_subtitles(tmp_path):
    source = tmp_path / "source.mp4"
    run_media(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=navy:s=640x360:r=30:d=27",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=27",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            "-shortest",
            str(source),
        ],
        timeout=60,
    )
    transcript = Transcript(
        language="pt",
        duration=27,
        segments=[
            Segment(start=0, end=27, text="Legenda de integração: ação, coração e informação."),
        ],
    )
    output, srt = render_clip(source, transcript, make_clip(1, 26), tmp_path / "render", 1)
    metadata = probe(output)
    video = next(s for s in metadata["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert video["codec_name"] == "h264"
    assert abs(float(metadata["format"]["duration"]) - 25) < 0.15
    assert any(s["codec_type"] == "audio" for s in metadata["streams"])
    assert "ação" in srt.read_text(encoding="utf-8")
    # The source is solid navy. Bright pixels in the output prove text was burned in.
    frame = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            "1",
            "-i",
            str(output),
            "-frames:v",
            "1",
            "-pix_fmt",
            "gray",
            "-f",
            "rawvideo",
            "pipe:1",
        ],
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout
    assert sum(pixel > 220 for pixel in frame) > 100
