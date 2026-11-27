import json
import os
from pathlib import Path

from quiet_transcribe.audio import Audio
from quiet_transcribe.model import Segment


def _cached_model(lang: str) -> Path | None:
    """Find an unpacked small model, giving the configured cache priority."""
    roots = [Path.home() / ".cache" / "quiet-transcribe"]
    if configured := os.environ.get("QTR_MODELS_DIR"):
        roots.insert(0, Path(configured).expanduser())
    language_prefix = f"vosk-model-small-{lang}-"
    for root in roots:
        if root.is_dir():
            for folder in sorted(root.iterdir()):
                if folder.name.startswith(language_prefix) and folder.is_dir():
                    return folder
    return None


class VoskEngine:
    name = "vosk"

    def __init__(self, model: str | None = None, lang: str = "ru"):
        """Use an explicit model path, a cached model, or Vosk's language lookup."""
        from vosk import KaldiRecognizer, Model, SetLogLevel

        SetLogLevel(-1)

        path = Path(model).expanduser() if model is not None else _cached_model(lang)
        self.model = Model(str(path)) if path is not None else Model(lang=lang)
        self.recognizer_class = KaldiRecognizer

    def transcribe(self, audio: Audio, language: str | None) -> list[Segment]:
        """Collect complete phrases with timestamps from the first and last words."""
        recognizer = self.recognizer_class(self.model, audio.sample_rate)
        recognizer.SetWords(True)
        pcm = (audio.samples * 32767).astype("<i2").tobytes()
        segments = []

        def append_phrase(result: str) -> None:
            """Skip empty recognizer results, which have no word timing."""
            phrase = json.loads(result)
            words = phrase.get("result")
            if words:
                segments.append(Segment(words[0]["start"], words[-1]["end"], phrase["text"]))

        for offset in range(0, len(pcm), 8000):
            if recognizer.AcceptWaveform(pcm[offset:offset + 8000]):
                append_phrase(recognizer.Result())
        append_phrase(recognizer.FinalResult())
        return segments
