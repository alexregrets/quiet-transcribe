import os
from pathlib import Path
import shutil
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

import numpy as np

from quiet_transcribe.audio import Audio
from quiet_transcribe.model import Segment

MODEL_NAME = "sherpa-onnx-streaming-t-one-russian-2025-09-08"
MODEL_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{MODEL_NAME}.tar.bz2"
MODEL_FILES = ("model.onnx", "tokens.txt")
SAMPLE_RATE = 8000


def _model_dir() -> Path:
    """Locate the model or download and unpack its two required files."""
    root = Path(os.environ.get("QTR_MODELS_DIR") or Path.home() / ".cache" / "quiet-transcribe")
    root = root.expanduser()
    folder = root / MODEL_NAME
    if all((folder / name).is_file() for name in MODEL_FILES):
        return folder
    if folder.exists():
        raise ValueError(f"Incomplete T-one model in {folder}. Add model.onnx and tokens.txt.")
    root.mkdir(parents=True, exist_ok=True)

    print(f"Downloading T-one model to {folder}", file=sys.stderr)
    with TemporaryDirectory(dir=root) as temporary:
        staging = Path(temporary)
        archive = staging / "model.tar.bz2"
        urlretrieve(MODEL_URL, archive)
        print("Unpacking T-one model", file=sys.stderr)
        unpacked = staging / MODEL_NAME
        unpacked.mkdir()
        with tarfile.open(archive, "r:bz2") as bundle:
            for name in MODEL_FILES:
                member = bundle.getmember(f"{MODEL_NAME}/{name}")
                if not member.isfile():
                    raise ValueError(f"Unexpected T-one archive member: {member.name}")
                with bundle.extractfile(member) as source, (unpacked / name).open("wb") as output:
                    shutil.copyfileobj(source, output)
        try:
            unpacked.rename(folder)
        except OSError:
            if not all((folder / name).is_file() for name in MODEL_FILES):
                raise
    return folder


class ToneEngine:
    name = "t-one"

    def __init__(self):
        """Load T-one's streaming Russian recognizer."""
        import sherpa_onnx

        folder = _model_dir()
        self.recognizer = sherpa_onnx.OnlineRecognizer.from_t_one_ctc(
            tokens=str(folder / "tokens.txt"),
            model=str(folder / "model.onnx"),
            sample_rate=SAMPLE_RATE,
            enable_endpoint_detection=True,
        )

    def transcribe(self, audio: Audio, language: str | None) -> list[Segment]:
        """Resample for telephony and emit one segment per recognizer endpoint."""
        from scipy.signal import resample_poly

        if not audio.samples.size:
            return []
        divisor = np.gcd(SAMPLE_RATE, audio.sample_rate)
        samples = resample_poly(audio.samples, SAMPLE_RATE // divisor, audio.sample_rate // divisor)
        recognizer = self.recognizer
        stream = recognizer.create_stream()
        segments = []
        start = 0.0

        def decode_ready() -> None:
            """Decode all frames currently available in the input buffer."""
            while recognizer.is_ready(stream):
                recognizer.decode_stream(stream)

        step = SAMPLE_RATE // 10
        for offset in range(0, len(samples), step):
            block = samples[offset:offset + step]
            stream.accept_waveform(SAMPLE_RATE, block)
            decode_ready()
            if recognizer.is_endpoint(stream):
                end = min(audio.seconds, (offset + len(block)) / SAMPLE_RATE)
                if phrase := recognizer.get_result(stream):
                    segments.append(Segment(start, end, phrase))
                recognizer.reset(stream)
                start = end

        # Provide right context for the final frames, without extending their timestamps.
        stream.accept_waveform(SAMPLE_RATE, np.zeros(SAMPLE_RATE // 2, dtype=np.float32))
        stream.input_finished()
        decode_ready()
        if phrase := recognizer.get_result(stream):
            segments.append(Segment(start, audio.seconds, phrase))
        return segments
