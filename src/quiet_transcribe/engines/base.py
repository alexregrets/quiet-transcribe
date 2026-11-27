from typing import Protocol

from quiet_transcribe.audio import Audio
from quiet_transcribe.model import Segment


class Engine(Protocol):
    name: str

    def transcribe(self, audio: Audio, language: str | None) -> list[Segment]:
        """Transcribe audio into timestamped segments."""
        ...
