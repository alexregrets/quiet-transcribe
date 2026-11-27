"""Windows recording entry points, with audio and UI dependencies loaded on demand."""
from pathlib import Path
import time


def record(seconds: float | None, out_dir: Path | None, tag: str | None) -> None:
    """Record both tracks to a folder until the deadline or Ctrl+C."""
    from .audio import Recording
    from .config import load_config, validate_tag

    config = load_config()
    if out_dir is not None:
        config["out_dir"] = str(out_dir)
    tag = config["tag"] if tag is None else tag
    validate_tag(tag)
    recording = Recording(config, tag, "manual")
    folder = recording.start()
    try:
        deadline = None if seconds is None else recording.origin + seconds
        while recording.error is None:
            remaining = 0.1 if deadline is None else deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(0.1, remaining))
    except KeyboardInterrupt:
        pass
    finally:
        recording.stop()
    print(folder)
    print(f'Next: qtr lesson "{folder}"')
    if recording.error is not None:
        raise recording.error


def run_tray() -> None:
    """Load config, set up logging, and run the tray application."""
    from .config import load_config
    from .tray import Tray, setup_logging

    config = load_config()
    setup_logging()
    Tray(config).run()
