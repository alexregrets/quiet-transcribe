from io import BytesIO
import os
import wave

import numpy as np

from quiet_transcribe.audio import Audio
from quiet_transcribe.model import Segment

DEFAULT_MODEL = "whisper-1"
REQUEST_TIMEOUT = 600


def _encode_wav(samples: np.ndarray, sample_rate: int) -> bytes:
    """Encode mono float32 samples as a 16-bit PCM WAV in memory."""
    pcm = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
    pcm = (pcm * 32767.0).astype("<i2")

    buffer = BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


class OpenAICompatEngine:
    name = "openai-compat"

    def __init__(self, base_url: str | None = None, model: str = DEFAULT_MODEL, api_key: str | None = None):
        """Resolve the server URL and API key when this engine is selected."""
        url = (base_url or os.environ.get("QTR_OPENAI_BASE_URL") or "").strip().rstrip("/")
        if not url:
            raise ValueError(
                "Set --base-url or QTR_OPENAI_BASE_URL to use the openai-compat engine."
            )
        self.base_url = url
        self.model = model
        key = api_key if api_key is not None else os.environ.get("QTR_OPENAI_API_KEY")
        self.api_key = (key or "").strip()

    def transcribe(self, audio: Audio, language: str | None) -> list[Segment]:
        """Post the recording to the OpenAI-compatible transcriptions endpoint."""
        import requests

        wav = _encode_wav(audio.samples, audio.sample_rate)
        data = {"model": self.model, "response_format": "verbose_json"}
        if language:
            data["language"] = language

        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        response = requests.post(
            f"{self.base_url}/audio/transcriptions",
            headers=headers,
            files={"file": ("audio.wav", wav, "audio/wav")},
            data=data,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()

        segments = payload.get("segments") or []
        if segments:
            return [
                Segment(
                    start=float(segment["start"]),
                    end=float(segment["end"]),
                    text=segment["text"],
                )
                for segment in segments
            ]
        return [Segment(0.0, audio.seconds, payload.get("text", ""))]
