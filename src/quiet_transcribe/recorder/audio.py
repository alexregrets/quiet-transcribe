"""Bounded capture queues and clock-driven streaming MP3 output."""
from __future__ import annotations

from datetime import datetime
from fractions import Fraction
import json
import logging
from pathlib import Path
import queue
import threading
import time

import av
import numpy as np

log = logging.getLogger(__name__)


class MP3Encoder:
    """Append mono float PCM, resample in PyAV, mux and flush every packet."""

    def __init__(self, path, input_rate, sample_rate=16000, bitrate=48000):
        """Open a streaming mono MP3 output with a resampler."""
        self.path = Path(path)
        self.input_rate = input_rate
        self.samples = 0
        self.closed = False
        self.file = self.path.open("wb", buffering=0)
        try:
            # No seek-dependent Xing header: completed frames survive a crash.
            self.container = av.open(self.file, mode="w", format="mp3",
                                     options={"write_xing": "0", "flush_packets": "1"})
            self.stream = self.container.add_stream("libmp3lame", rate=sample_rate)
            self.stream.layout = "mono"
            self.stream.bit_rate = bitrate
            self.resampler = av.AudioResampler(format="fltp", layout="mono", rate=sample_rate)
        except BaseException:
            self.file.close()
            raise

    def _encode(self, frames):
        """Encode and flush completed frames so the file is readable live."""
        for frame in frames:
            for packet in self.stream.encode(frame):
                self.container.mux(packet)
                self.file.flush()

    def write(self, samples):
        """Append samples and advance the encoder's sample clock."""
        data = np.asarray(samples, dtype=np.float32).reshape(1, -1)
        if not data.size:
            return
        frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(data), format="fltp", layout="mono")
        frame.sample_rate = self.input_rate
        frame.time_base = Fraction(1, self.input_rate)
        frame.pts = self.samples
        self.samples += data.size
        self._encode(self.resampler.resample(frame))

    def close(self):
        """Flush the resampler and encoder, then close the file."""
        if self.closed:
            return
        self.closed = True
        try:
            self._encode(self.resampler.resample(None))
            for packet in self.stream.encode(None):
                self.container.mux(packet)
            self.container.close()
        finally:
            self.file.close()


class Timeline:
    """Place timestamped capture blocks on a monotonic sample timeline.

    Missing loopback packets become zeros. Late packets never extend the file or
    shift later speech. Both tracks are rendered to exactly the same wall time.
    """

    def __init__(self, rate, encoder):
        """Track queued blocks and the next sample to render."""
        self.rate = rate
        self.encoder = encoder
        self.cursor = 0
        self.pending = []

    def add(self, start_s, samples):
        """Queue samples at their capture offset."""
        self.pending.append((round(start_s * self.rate), samples))

    def render_to(self, seconds):
        """Write up to the target time, filling gaps with silence."""
        target = max(self.cursor, round(seconds * self.rate))
        while self.cursor < target:
            end = min(target, self.cursor + max(1, self.rate // 10))
            block = np.zeros(end - self.cursor, dtype=np.float32)
            remaining = []
            for start, samples in self.pending:
                stop = start + len(samples)
                lo, hi = max(start, self.cursor), min(stop, end)
                if hi > lo:
                    block[lo - self.cursor:hi - self.cursor] = samples[lo - start:hi - start]
                if stop > end:
                    remaining.append((start, samples))
            self.pending = remaining
            self.encoder.write(block)
            self.cursor = end


class Recording:
    def __init__(self, config, tag, trigger):
        """Set up the shared capture queue and recording state."""
        self.config, self.tag, self.trigger = config, tag, trigger
        self.folder = None
        self.events = queue.Queue(maxsize=500)
        self.stop_event = threading.Event()
        self.error = None
        self.pa = self.mic = self.system = self.worker = None
        self.encoders = []
        self.lock = threading.Lock()
        self.stopped = False

    def _fail(self, exc):
        """Report the first capture failure to the controller."""
        if self.error is None:
            self.error = exc
            log.error("Audio capture failed: %s", exc)

    def _enqueue(self, track, data, rate, channels, start=None):
        """Convert a capture block to mono and queue it without waiting."""
        if self.stop_event.is_set():
            return
        try:
            samples = np.asarray(data, dtype=np.float32).reshape(-1, channels).mean(axis=1)
            timestamp = start if start is not None else time.monotonic() - len(samples) / rate
            self.events.put_nowait((track, timestamp - self.origin, samples))
        except Exception as exc:
            self._fail(exc)

    def start(self):
        """Open the default microphone and WASAPI loopback and start both streams."""
        import sounddevice as sd
        import pyaudiowpatch as pa

        try:
            self.pa = pa.PyAudio()
            loop = self.pa.get_default_wasapi_loopback()
            sys_rate = int(loop["defaultSampleRate"])
            channels = int(loop["maxInputChannels"])
            mic_rate = int(sd.query_devices(kind="input")["default_samplerate"])
            self.started_at = datetime.now().astimezone()
            root = Path(self.config["out_dir"]).expanduser()
            root.mkdir(parents=True, exist_ok=True)
            base = self.started_at.strftime("%Y-%m-%d_%H-%M") + "_" + self.tag
            self.folder = root / base
            counter = 1
            while True:
                try:
                    self.folder.mkdir()
                    break
                except FileExistsError:
                    self.folder = root / f"{base}_{counter:02d}"
                    counter += 1
            for name, rate in (("mic", mic_rate), ("sys", sys_rate)):
                self.encoders.append(MP3Encoder(self.folder / f"{name}.mp3", rate,
                                     self.config["sample_rate"], self.config["bitrate"]))
            self.timelines = [Timeline(mic_rate, self.encoders[0]), Timeline(sys_rate, self.encoders[1])]
            self._metadata(None)

            def mic_callback(data, frames, timing, status):
                """Queue microphone audio using the driver's input timestamp."""
                if status:
                    self._fail(RuntimeError(f"Microphone: {status}"))
                latency = max(0, timing.currentTime - timing.inputBufferAdcTime)
                self._enqueue(0, data, mic_rate, 1, time.monotonic() - latency)

            def sys_callback(data, frames, timing, status):
                """Queue loopback audio and keep its callback stream running."""
                if status:
                    self._fail(RuntimeError(f"Loopback status: {status}"))
                self._enqueue(1, np.frombuffer(data, dtype=np.float32), sys_rate, channels)
                return (None, pa.paContinue)

            self.mic = sd.InputStream(samplerate=mic_rate, channels=1, dtype="float32",
                                      blocksize=0, callback=mic_callback)
            self.system = self.pa.open(format=pa.paFloat32, channels=channels, rate=sys_rate,
                                      input=True, input_device_index=int(loop["index"]),
                                      frames_per_buffer=1024, stream_callback=sys_callback,
                                      start=False)
            self.origin = time.monotonic()
            self.worker = threading.Thread(target=self._write, name="mp3-writer", daemon=True)
            self.worker.start()
            self.system.start_stream()
            self.mic.start()
            log.info("Recording started: %s trigger=%s", self.folder, self.trigger)
            return self.folder
        except BaseException:
            self.stop()
            raise

    def _drain(self):
        """Move queued capture blocks into their track timelines."""
        while True:
            try:
                track, timestamp, samples = self.events.get_nowait()
            except queue.Empty:
                return
            self.timelines[track].add(timestamp, samples)

    def _write(self):
        """Render both tracks on the shared clock with a small latency buffer."""
        try:
            while not self.stop_event.wait(0.05):
                self._drain()
                # Hold 350 ms to accommodate capture scheduling/driver latency.
                horizon = max(0, time.monotonic() - self.origin - 0.35)
                for timeline in self.timelines:
                    timeline.render_to(horizon)
        except Exception as exc:
            log.exception("MP3 writer failed")
            self._fail(exc)

    def _metadata(self, duration, auto_stop=False):
        """Write recording details, including the final duration when available."""
        data = {"start": self.started_at.isoformat(),
                "end": datetime.now().astimezone().isoformat() if duration is not None else None,
                "duration_s": duration, "tag": self.tag, "trigger": self.trigger}
        if auto_stop and duration is not None and duration < 180:
            data["short"] = True
        if self.error:
            data["error"] = str(self.error)
        temporary = self.folder / "meta.json.tmp"
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.folder / "meta.json")

    def stop(self, auto_stop=False):
        """Close capture and flush both tracks through the same endpoint."""
        with self.lock:
            if self.stopped:
                return self.folder
            self.stopped = True
            duration = time.monotonic() - self.origin if hasattr(self, "origin") else 0
            # Stop delivery before draining, then render the same endpoint for both.
            for stream in (self.mic, self.system):
                if stream is not None:
                    try:
                        if stream is self.mic:
                            stream.stop()
                        else:
                            stream.stop_stream()
                    except Exception as exc:
                        self._fail(exc)
                    try:
                        stream.close()
                    except Exception as exc:
                        self._fail(exc)
            self.stop_event.set()
            if self.worker:
                self.worker.join()
            try:
                if hasattr(self, "timelines"):
                    self._drain()
                    for timeline in self.timelines:
                        timeline.render_to(duration)
            except Exception as exc:
                self._fail(exc)
            finally:
                for encoder in self.encoders:
                    try:
                        encoder.close()
                    except Exception as exc:
                        self._fail(exc)
                if self.pa:
                    self.pa.terminate()
                if self.folder:
                    self._metadata(duration, auto_stop)
            log.info("Recording stopped: %s duration=%.3fs", self.folder, duration)
            return self.folder
