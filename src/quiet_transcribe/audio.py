from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np

SAMPLE_RATE = 16000


@dataclass(frozen=True)
class Audio:
    samples: np.ndarray
    sample_rate: int = SAMPLE_RATE

    @property
    def seconds(self) -> float:
        """Return the duration of the decoded samples."""
        return len(self.samples) / self.sample_rate


def decode(path: str | Path) -> Audio:
    """Decode the first audio stream and resample it to 16 kHz mono."""
    import av

    samples = []
    bad_packets = 0
    with av.open(str(path)) as container:
        if not container.streams.audio:
            raise ValueError("The input has no audio stream.")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
        for packet in container.demux(audio=0):
            try:
                frames = packet.decode()
            except av.error.InvalidDataError:
                bad_packets += 1
                continue
            for frame in frames:
                samples.extend(output.to_ndarray().reshape(-1) for output in resampler.resample(frame))
        samples.extend(output.to_ndarray().reshape(-1) for output in resampler.resample(None))

    if bad_packets:
        print(f"Warning: skipped {bad_packets} corrupt audio packet(s).", file=sys.stderr)
    if not samples:
        raise ValueError("The input contains no decodable audio.")
    pcm = np.concatenate(samples)
    np.clip(pcm, -1.0, 1.0, out=pcm)
    return Audio(pcm)
