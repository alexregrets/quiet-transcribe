import pytest
pytest.importorskip("pyaudiowpatch", reason="recorder extra is Windows-only")
import av
import numpy as np

from quiet_transcribe.recorder.audio import MP3Encoder, Timeline


def decoded(path):
    with av.open(str(path)) as container:
        frames = list(container.decode(audio=0))
    return sum(frame.samples / frame.sample_rate for frame in frames), frames


def test_five_second_sine(tmp_path):
    path = tmp_path / "sine.mp3"
    rate = 48000
    encoder = MP3Encoder(path, rate)
    for offset in range(0, rate * 5, 4800):
        t = np.arange(offset, offset + 4800) / rate
        encoder.write(0.3 * np.sin(2 * np.pi * 440 * t))
    encoder.close()
    duration, frames = decoded(path)
    assert abs(duration - 5) <= 0.2
    assert path.stat().st_size < 40000
    assert all(frame.sample_rate == 16000 and len(frame.layout.channels) == 1 for frame in frames)
    samples = np.concatenate([frame.to_ndarray().ravel() for frame in frames])
    assert np.sqrt(np.mean(samples ** 2)) > 0.1


def test_crash_readable_before_close(tmp_path):
    path = tmp_path / "live.mp3"
    encoder = MP3Encoder(path, 16000)
    try:
        for _ in range(30):
            encoder.write(np.zeros(1600, dtype=np.float32))
        assert decoded(path)[0] > 2.5
    finally:
        encoder.close()


def test_ten_minute_silent_loopback_is_synchronous():
    class Sink:
        def __init__(self):
            self.count = 0
            self.energy = 0

        def write(self, data):
            self.count += len(data)
            self.energy += np.sum(data * data)

    mic_sink, sys_sink = Sink(), Sink()
    mic = Timeline(16000, mic_sink)
    system = Timeline(48000, sys_sink)
    for tick in range(6000):
        mic.add(tick / 10, np.ones(1600, dtype=np.float32))
        mic.render_to((tick + 1) / 10)
        system.render_to((tick + 1) / 10)
    assert mic_sink.count / 16000 == sys_sink.count / 48000 == 600
    assert mic_sink.energy > 0
    assert sys_sink.energy == 0


def test_timeline_preserves_gaps_and_discards_late_packets():
    class Sink:
        def __init__(self):
            self.chunks = []

        def write(self, data):
            self.chunks.append(data.copy())

    sink = Sink()
    timeline = Timeline(100, sink)
    timeline.add(0.5, np.ones(20, dtype=np.float32))
    timeline.render_to(1)
    timeline.add(0, np.ones(20, dtype=np.float32))
    timeline.add(1.5, np.ones(20, dtype=np.float32))
    timeline.render_to(2)
    data = np.concatenate(sink.chunks)
    assert len(data) == 200
    assert np.all(data[:50] == 0)
    assert np.all(data[50:70] == 1)
    assert np.all(data[70:150] == 0)
    assert np.all(data[150:170] == 1)
