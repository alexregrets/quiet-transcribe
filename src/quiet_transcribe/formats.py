from __future__ import annotations

import json
import math
from collections.abc import Callable

from quiet_transcribe.model import Transcript

__all__ = ["FORMATS", "to_markdown", "to_json", "to_srt", "to_vtt"]


def _ms(sec: float) -> int:
    return int(math.floor(sec * 1000 + 0.5))


def _timestamp(sec: float, ms_sep: str) -> str:
    total_ms = _ms(sec)
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{ms_sep}{millis:03d}"


def _md_clock(sec: float) -> str:
    total = int(sec)
    hours, rem = divmod(total, 3_600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def to_markdown(t: Transcript, title: str) -> str:
    meta = f"_{t.engine}"
    if t.language is not None:
        meta += f" · {t.language}"
    meta += f" · {_md_clock(t.duration)}_"

    lines = [f"# {title}", "", meta]
    if t.segments:
        lines.append("")
        for seg in t.segments:
            if seg.speaker:
                body = f"**{seg.speaker}:** {seg.text}"
            else:
                body = seg.text
            lines.append(f"[{_md_clock(seg.start)}] {body}")

    return "\n".join(lines) + "\n"


def to_json(t: Transcript) -> str:
    data = {
        "version": 1,
        "engine": t.engine,
        "language": t.language,
        "duration": t.duration,
        "segments": [
            {
                "start": seg.start,
                "end": seg.end,
                "text": seg.text,
                "speaker": seg.speaker,
            }
            for seg in t.segments
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def to_srt(t: Transcript) -> str:
    if not t.segments:
        return "\n"

    blocks: list[str] = []
    for index, seg in enumerate(t.segments, start=1):
        text = f"{seg.speaker}: {seg.text}" if seg.speaker else seg.text
        start = _timestamp(seg.start, ",")
        end = _timestamp(seg.end, ",")
        blocks.append(f"{index}\n{start} --> {end}\n{text}")

    return "\n\n".join(blocks) + "\n"


def to_vtt(t: Transcript) -> str:
    if not t.segments:
        return "WEBVTT\n"

    blocks: list[str] = []
    for seg in t.segments:
        text = f"<v {seg.speaker}>{seg.text}" if seg.speaker else seg.text
        start = _timestamp(seg.start, ".")
        end = _timestamp(seg.end, ".")
        blocks.append(f"{start} --> {end}\n{text}")

    return "WEBVTT\n\n" + "\n\n".join(blocks) + "\n"


FORMATS: dict[str, tuple[Callable[..., str], str]] = {
    "md": (to_markdown, ".md"),
    "json": (to_json, ".json"),
    "srt": (to_srt, ".srt"),
    "vtt": (to_vtt, ".vtt"),
}
