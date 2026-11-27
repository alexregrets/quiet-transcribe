from io import BytesIO
import os
import sys
import time

import numpy as np

from quiet_transcribe.audio import Audio
from quiet_transcribe.model import Segment

CHUNK_SECONDS = 600
MAX_ATTEMPTS = 6
TRANSCRIPTIONS_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


def _encode_ogg(samples: np.ndarray, sample_rate: int) -> bytes:
    """Encode a mono chunk as Ogg Opus in memory."""
    import av

    buffer = BytesIO()
    with av.open(buffer, "w", format="ogg") as container:
        stream = container.add_stream("libopus", rate=48000, layout="mono")
        stream.bit_rate = 32000

        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="flt", layout="mono")
        frame.sample_rate = sample_rate
        resampler = av.AudioResampler(format="s16", layout="mono", rate=48000)
        frames = resampler.resample(frame) + resampler.resample(None)
        for output in frames:
            for packet in stream.encode(output):
                container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return buffer.getvalue()


class GroqEngine:
    name = "groq"

    def __init__(self, model: str = "whisper-large-v3-turbo"):
        """Read the Groq API key when this engine is selected."""
        self.api_key = os.environ.get("GROQ_API_KEY", "").strip()
        if not self.api_key:
            raise ValueError("Set GROQ_API_KEY to use the Groq engine.")
        self.model = model

    def transcribe(self, audio: Audio, language: str | None) -> list[Segment]:
        """Send 10-minute chunks and shift timestamps to the original timeline."""
        segments = []
        step = CHUNK_SECONDS * audio.sample_rate
        total = (len(audio.samples) + step - 1) // step
        for index, start in enumerate(range(0, len(audio.samples), step), start=1):
            print(f"Groq: chunk {index}/{total}", file=sys.stderr)
            offset = start / audio.sample_rate
            prompt = " ".join(segment.text for segment in segments[-5:])[-300:]
            ogg = _encode_ogg(audio.samples[start:start + step], audio.sample_rate)
            for segment in self._transcribe_chunk(ogg, language, prompt):
                segments.append(Segment(
                    start=offset + segment["start"],
                    end=offset + segment["end"],
                    text=segment["text"].strip(),
                ))
        return segments

    def _transcribe_chunk(self, ogg: bytes, language: str | None, prompt: str) -> list[dict]:
        """Request timestamped segments and retry transient errors."""
        import requests

        data = {"model": self.model, "response_format": "verbose_json", "temperature": "0"}
        if language:
            data["language"] = language
        if prompt:
            data["prompt"] = prompt

        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = requests.post(
                    TRANSCRIPTIONS_URL,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    files={"file": ("chunk.ogg", ogg, "audio/ogg")},
                    data=data,
                    timeout=300,
                )
            except (requests.ConnectionError, requests.Timeout) as error:
                if attempt == MAX_ATTEMPTS:
                    raise RuntimeError(f"Groq request failed after {attempt} attempts: {error}") from error
                print("Groq connection failed. Retrying in 10 seconds.", file=sys.stderr)
                time.sleep(10)
                continue

            if response.status_code == 429 and attempt < MAX_ATTEMPTS:
                wait = float(response.headers.get("retry-after", 30))
                print(f"Groq rate limit reached. Retrying in {wait:g} seconds.", file=sys.stderr)
                time.sleep(wait)
                continue

            response.raise_for_status()
            return response.json().get("segments", [])
