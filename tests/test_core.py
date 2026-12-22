import pytest
from pydantic import ValidationError

from src.curator import rank_clips, transcript_windows
from src.downloader import validate_url
from src.editor import clean_subtitle, srt_time, subtitle_cues, write_srt
from src.models import Clip, Segment, Transcript, Word


def make_clip(start=0, end=30, score=90):
    return Clip(
        start=start,
        end=end,
        title="Um bom momento",
        caption="Uma história completa.",
        hashtags=["#Shorts"],
        reason="Gancho e conclusão.",
        score=score,
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://youtube.com/watch?v=abc",
        "https://youtu.be/abc",
        "https://www.twitch.tv/videos/123",
        "https://kick.com/user/videos/abc",
        "https://vimeo.com/123",
    ],
)
def test_supported_platforms(url):
    assert validate_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://youtube.com/watch?v=a",
        "https://youtube.com.evil.org/a",
        "https://localhost/a",
        "https://127.0.0.1/a",
        "https://youtube.com@evil.org/a",
        "https://user:pass@youtube.com/a",
        "https://youtube.com:80/a",
        "https://youtube.com:bad/a",
    ],
)
def test_invalid_source_rejected(url):
    with pytest.raises(ValueError):
        validate_url(url)


@pytest.mark.parametrize("start,end", [(0, 24), (0, 61), (10, 2), (-1, 30), (0, float("inf"))])
def test_invalid_clip_rejected(start, end):
    with pytest.raises(ValidationError):
        make_clip(start, end)


def test_ranking_drops_overlap_and_out_of_bounds():
    candidates = [
        make_clip(0, 30, 80),
        make_clip(10, 40, 95),
        make_clip(40, 70, 70),
        make_clip(80, 110, 100),
    ]
    result = rank_clips(candidates, duration=100, count=3)
    assert [(c.start, c.end) for c in result] == [(10, 40), (40, 70)]


def test_srt_rounding_and_hours():
    assert srt_time(59.9996) == "00:01:00,000"
    assert srt_time(3661.123) == "01:01:01,123"
    assert srt_time(-1) == "00:00:00,000"


def test_subtitles_are_relative_and_clipped(tmp_path):
    transcript = Transcript(
        language="pt",
        duration=100,
        segments=[
            Segment(
                start=9,
                end=40,
                text="Olá mundo!",
                words=[
                    Word(start=9.5, end=11, text=" Olá"),
                    Word(start=11, end=12, text=" mundo!"),
                    Word(start=34, end=38, text=" Final"),
                    Word(start=39, end=40, text=" fora"),
                ],
            )
        ],
    )
    clip = make_clip(10, 35)
    cues = subtitle_cues(transcript, clip)
    assert cues[0] == (0, 2, "Olá mundo!")
    assert cues[-1] == (24, 25, "Final")
    write_srt(tmp_path / "clip.srt", transcript, clip)
    text = (tmp_path / "clip.srt").read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:02,000" in text
    assert "fora" not in text


def test_subtitles_do_not_overlap_and_strip_markup():
    transcript = Transcript(
        language="pt",
        duration=40,
        segments=[
            Segment(start=0, end=5, text="<i>Oi</i> {\\an8} teste"),
            Segment(start=4, end=8, text="Próximo"),
        ],
    )
    cues = subtitle_cues(transcript, make_clip())
    assert cues[0] == (0, 5, "Oi teste")
    assert cues[1][0] == 5
    assert clean_subtitle("oi\n --> ali") == "oi → ali"


def test_empty_subtitles_are_not_rendered(tmp_path):
    with pytest.raises(ValueError, match="não contém legendas"):
        write_srt(
            tmp_path / "empty.srt", Transcript(language="pt", duration=40, segments=[]), make_clip()
        )


def test_long_transcript_window_context_is_retained():
    transcript = Transcript(
        language="pt",
        duration=1000,
        segments=[
            Segment(start=i * 5, end=i * 5 + 4, text="Uma frase longa para segmentar o prompt.")
            for i in range(100)
        ],
    )
    windows = transcript_windows(transcript, budget=1800)
    assert len(windows) > 1
    assert all(len(window) < 2100 for window in windows)
    assert '"start": 0.0' in windows[0]
    assert '"start": 495.0' in windows[-1]
    first_lines = set(windows[0].splitlines())
    assert first_lines.intersection(windows[1].splitlines())
