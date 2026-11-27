import math
import wave
from pathlib import Path

import numpy as np
import pytest

from quiet_transcribe.model import Segment, Transcript

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_transcript() -> Transcript:
    return Transcript(
        segments=(
            Segment(0.0, 2.5, "Привет, это тест."),
            Segment(2.5, 65.25, "Second line", "Саша"),
            Segment(3661.007, 3662.5, "Третья"),
        ),
        duration=3700.0,
        engine="fake",
        language="ru",
    )


def write_tone(path: Path, seconds: float = 3.0, rate: int = 44100, channels: int = 2) -> Path:
    """Синус 440 Гц, стерео 44.1 кГц: decode обязан привести к 16 кГц моно."""
    n = int(seconds * rate)
    t = np.arange(n) / rate
    mono = (0.3 * np.sin(2 * math.pi * 440 * t) * 32767).astype(np.int16)
    frames = np.repeat(mono[:, None], channels, axis=1).reshape(-1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames.tobytes())
    return path


@pytest.fixture
def tone_wav(tmp_path) -> Path:
    return write_tone(tmp_path / "tone.wav")
