"""Tray controller. Audio work runs on a worker and transcription in a child process."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

from .audio import Recording
from .config import config_path, save_config
from .micwatch import AutoState, active_apps, read_snapshot

log = logging.getLogger(__name__)


def setup_logging():
    """Keep a rotating recorder log next to the user config."""
    handler = RotatingFileHandler(config_path().with_name("recorder.log"), maxBytes=1024 * 1024,
                                  backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)


class Tray:
    def __init__(self, config):
        """Build the tray UI and its command queue."""
        import pystray
        from PIL import Image, ImageDraw

        self.config = config
        self.recording = None
        self.last_recording = None
        self.transcription = None
        self.state = AutoState(config["start_after_s"], config["stop_after_s"])
        self.commands = queue.Queue()
        self.quit = threading.Event()
        self.listener = None
        self.images = []
        for color in ("#888888", "#df3030"):
            image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            ImageDraw.Draw(image).ellipse((8, 8, 56, 56), fill=color)
            self.images.append(image)
        item = pystray.MenuItem

        def action(command, value=None):
            """Queue work for the controller without blocking the GUI."""
            return lambda icon, entry: self.commands.put((command, value))

        def checked_tag(tag):
            """Return a callback that marks the selected tag."""
            return lambda entry: self.config["tag"] == tag

        menu = pystray.Menu(
            item("Recording tag", pystray.Menu(*[
                item(tag, action("tag", tag), checked=checked_tag(tag), radio=True)
                for tag in config["tags"]])),
            item("Start recording", action("start", "manual"), enabled=lambda entry: self.recording is None),
            item("Stop recording", action("stop"), enabled=lambda entry: self.recording is not None),
            item("Auto-record", action("auto"), checked=lambda entry: self.config["auto_record"]),
            item("Transcribe last recording", action("transcribe"),
                 enabled=lambda entry: self.last_recording is not None and self.transcription is None),
            item("Open recordings folder", action("open")),
            item("Exit", action("quit")),
        )
        self.icon = pystray.Icon("quiet-transcribe", self.images[0], "Quiet Transcribe: idle", menu)

    def notify(self, text):
        """Show a Windows notification without interrupting recording if it fails."""
        try:
            self.icon.notify(str(text), "Quiet Transcribe")
        except Exception:
            log.exception("Tray notification failed")

    def start(self, trigger):
        """Start a recording using the selected tag and update the tray."""
        if self.recording:
            return
        recording = Recording(self.config, self.config["tag"], trigger)
        recording.start()
        self.recording = recording
        self.state.started(manual=trigger != "auto")
        self.icon.icon = self.images[1]
        self.icon.title = "Quiet Transcribe: recording"
        self.icon.update_menu()
        self.notify(f"Recording started: {recording.folder}")

    def stop(self, auto=False):
        """Stop capture and remember the recording folder for transcription."""
        if self.recording:
            recording = self.recording
            try:
                folder = recording.stop(auto_stop=auto)
                self.last_recording = folder
                self.notify(f"Recording saved: {folder}" +
                            (f"\nError: {recording.error}" if recording.error else ""))
            finally:
                self.recording = None
                self.state.stopped()
                self.icon.icon = self.images[0]
                self.icon.title = "Quiet Transcribe: idle"
                self.icon.update_menu()

    def transcribe(self):
        """Run the qtr lesson entry point in the same Python environment."""
        if self.last_recording is None or self.transcription is not None:
            return
        folder = self.last_recording.resolve()
        log_path = folder / "transcribe.log"
        with log_path.open("ab") as output:
            process = subprocess.Popen(
                [sys.executable, "-X", "utf8", "-c", "from quiet_transcribe.cli import main_entry; main_entry()",
                 "lesson", str(folder)],
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        self.transcription = (process, folder)
        self.notify(f"Transcribing: {folder}")

    def check_transcription(self):
        """Report completion once the background transcription exits."""
        if self.transcription is None:
            return
        process, folder = self.transcription
        status = process.poll()
        if status is None:
            return
        self.transcription = None
        if status == 0:
            self.notify(f"Transcript saved: {folder / 'transcript.md'}")
        else:
            self.notify(f"Transcription failed. See {folder / 'transcribe.log'}")
        self.icon.update_menu()

    def handle(self, command, value):
        """Execute one queued tray command on the controller thread."""
        if command == "start":
            self.start(value)
        elif command == "stop":
            self.stop()
        elif command == "toggle":
            self.stop() if self.recording else self.start("hotkey")
        elif command == "tag":
            self.config["tag"] = value
            save_config(self.config)
        elif command == "auto":
            self.config["auto_record"] = not self.config["auto_record"]
            save_config(self.config)
        elif command == "transcribe":
            self.transcribe()
        elif command == "open":
            folder = Path(self.config["out_dir"]).expanduser()
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        elif command == "quit":
            self.quit.set()
        self.icon.update_menu()

    def _run(self):
        """Process commands, watch microphone activity, and close capture on exit."""
        next_poll = 0
        try:
            while not self.quit.is_set():
                try:
                    try:
                        command, value = self.commands.get(timeout=0.1)
                        self.handle(command, value)
                    except queue.Empty:
                        pass
                    self.check_transcription()
                    if self.recording and self.recording.error:
                        self.stop()
                    now = time.monotonic()
                    if now >= next_poll:
                        next_poll = now + self.config["poll_s"]
                        enabled = self.config["auto_record"]
                        apps = active_apps(read_snapshot(), self.config["allowlist"],
                                           self.config["denylist"]) if enabled else []
                        action = self.state.update(now, apps, enabled)
                        if action == "start":
                            self.start("auto")
                        elif action == "stop":
                            self.stop(auto=True)
                except Exception as exc:
                    log.exception("Recorder controller failed")
                    # Reset timers so a failed device does not create a retry storm.
                    self.state.active_since = self.state.inactive_since = None
                    self.notify(f"Recorder error: {exc}")
        finally:
            try:
                self.stop()
            finally:
                if self.listener:
                    self.listener.stop()
                self.icon.stop()

    def run(self):
        """Run the icon and register Ctrl+Alt+R for manual recording."""
        from pynput.keyboard import GlobalHotKeys

        def setup(icon):
            """Start the control thread after the icon becomes visible."""
            icon.visible = True
            try:
                self.listener = GlobalHotKeys({"<ctrl>+<alt>+r": lambda: self.commands.put(("toggle", None))})
                self.listener.start()
            except Exception as exc:
                log.exception("Hotkey registration failed")
                self.notify(f"Hotkey unavailable: {exc}")
            self.thread = threading.Thread(target=self._run, name="controller", daemon=True)
            self.thread.start()

        try:
            self.icon.run(setup)
        finally:
            self.quit.set()
            if hasattr(self, "thread"):
                self.thread.join()
