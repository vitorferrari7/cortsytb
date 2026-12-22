import re
import textwrap
from pathlib import Path

from src.media import run_media
from src.models import Clip, Transcript


def srt_time(seconds: float) -> str:
    value = max(0, round(seconds * 1000))
    hours, value = divmod(value, 3600000)
    minutes, value = divmod(value, 60000)
    secs, millis = divmod(value, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"


def clean_subtitle(text: str) -> str:
    # Strip subtitle markup/control sequences from untrusted transcription text.
    text = re.sub(r"<[^>]*>|\{[^}]*\}", "", text)
    return " ".join(text.replace("\\", " ").split()).replace("-->", "→")


def subtitle_cues(transcript: Transcript, clip: Clip) -> list[tuple[float, float, str]]:
    cues = []
    for segment in transcript.segments:
        if segment.end <= clip.start or segment.start >= clip.end:
            continue
        if segment.words:
            group = []
            for word in segment.words:
                if word.end <= clip.start or word.start >= clip.end:
                    continue
                if group and (len(group) >= 6 or word.end - group[0].start > 2.5):
                    cues.append((group[0].start, group[-1].end, "".join(w.text for w in group)))
                    group = []
                group.append(word)
            if group:
                cues.append((group[0].start, group[-1].end, "".join(w.text for w in group)))
        else:
            cues.append((segment.start, segment.end, segment.text))
    result = []
    previous_end = 0.0
    for start, end, text in sorted(cues):
        start = max(previous_end, start - clip.start, 0)
        end = min(end - clip.start, clip.end - clip.start)
        text = clean_subtitle(text)
        if end - start >= 0.001 and text:
            result.append((start, end, textwrap.fill(text, width=28)))
            previous_end = end
    return result


def write_srt(path: Path, transcript: Transcript, clip: Clip) -> None:
    cues = subtitle_cues(transcript, clip)
    if not cues:
        raise ValueError("O trecho escolhido não contém legendas. Verifique a curadoria.")
    path.write_text(
        "\n\n".join(
            f"{index}\n{srt_time(start)} --> {srt_time(end)}\n{text}"
            for index, (start, end, text) in enumerate(cues, 1)
        )
        + "\n",
        encoding="utf-8",
    )


def render_clip(
    video: Path, transcript: Transcript, clip: Clip, folder: Path, index: int, timeout: int = 1800
) -> tuple[Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    srt = folder / f"clip_{index:02}.srt"
    output = folder / f"clip_{index:02}.mp4"
    temporary = folder / f"clip_{index:02}.partial.mp4"
    write_srt(srt, transcript, clip)
    # Relative, generated SRT filename avoids Windows drive/colon and quote escaping.
    filters = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,setsar=1,"
        f"subtitles=filename={srt.name}:force_style='FontName=DejaVu Sans,"
        "FontSize=19,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,"
        "BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=55'"
    )
    try:
        run_media(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-y",
                "-ss",
                f"{clip.start:.3f}",
                "-i",
                str(video.resolve()),
                "-t",
                f"{clip.end - clip.start:.3f}",
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-vf",
                filters,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                "-r",
                "30",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-ar",
                "48000",
                "-movflags",
                "+faststart",
                "-map_metadata",
                "-1",
                str(temporary.resolve()),
            ],
            timeout=timeout,
            cwd=folder.resolve(),
        )
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return output, srt
