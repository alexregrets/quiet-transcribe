import json

import pytest

from quiet_transcribe import formats
from quiet_transcribe.model import Segment, Transcript

from conftest import FIXTURES


def golden(ext: str) -> str:
    return (FIXTURES / f"golden.{ext}").read_text(encoding="utf-8")


def test_markdown_golden(sample_transcript):
    assert formats.to_markdown(sample_transcript, "talk") == golden("md")


def test_srt_golden(sample_transcript):
    assert formats.to_srt(sample_transcript) == golden("srt")


def test_vtt_golden(sample_transcript):
    assert formats.to_vtt(sample_transcript) == golden("vtt")


def test_json_golden(sample_transcript):
    assert formats.to_json(sample_transcript) == golden("json")


def test_json_roundtrip_schema(sample_transcript):
    data = json.loads(formats.to_json(sample_transcript))
    assert data["version"] == 1
    assert set(data) == {"version", "engine", "language", "duration", "segments"}
    for seg in data["segments"]:
        assert set(seg) == {"start", "end", "text", "speaker"}


def test_registry_has_all_formats():
    assert {name: ext for name, (_, ext) in formats.FORMATS.items()} == {
        "md": ".md", "json": ".json", "srt": ".srt", "vtt": ".vtt",
    }


@pytest.mark.parametrize("name", ["json", "srt", "vtt"])
def test_empty_transcript_is_valid(name):
    t = Transcript(segments=(), duration=0.0, engine="fake", language=None)
    out = formats.FORMATS[name][0](t)
    assert out.endswith("\n") and not out.endswith("\n\n")


def test_markdown_without_language():
    t = Transcript(segments=(Segment(5.0, 6.0, "x"),), duration=6.0, engine="fake")
    assert formats.to_markdown(t, "a") == "# a\n\n_fake · 00:00:06_\n\n[00:00:05] x\n"


def test_millisecond_rounding_srt():
    # 0.0005 с округляется до 1 мс, 59.9996 до 01:00.000: без «60 секунд»
    t = Transcript(segments=(Segment(0.0005, 59.9996, "x"),), duration=61.0, engine="f")
    assert "00:00:00,001 --> 00:01:00,000" in formats.to_srt(t)
