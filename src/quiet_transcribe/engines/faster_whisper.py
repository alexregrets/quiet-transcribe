from quiet_transcribe.audio import Audio
from quiet_transcribe.model import Segment


class FasterWhisperEngine:
    name = "faster-whisper"

    def __init__(self, model: str = "small", device: str = "cpu", compute_type: str = "int8"):
        """Load the local Whisper model when this engine is selected."""
        from faster_whisper import WhisperModel

        self.model = WhisperModel(model, device=device, compute_type=compute_type)

    def transcribe(self, audio: Audio, language: str | None) -> list[Segment]:
        """Run local inference with voice activity detection enabled."""
        segments, _ = self.model.transcribe(audio.samples, language=language, vad_filter=True)
        return [Segment(segment.start, segment.end, segment.text) for segment in segments]
