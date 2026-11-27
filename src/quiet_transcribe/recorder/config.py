"""Settings shared by the recorder CLI and tray."""
import json
import os
from pathlib import Path
import sys

from .micwatch import ALLOWLIST, DENYLIST


def config_path() -> Path:
    """Return the user configuration path without touching the filesystem."""
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        root = Path.home() / ".config"
    return root / "quiet-transcribe" / "recorder.json"


def validate_tag(tag: str) -> None:
    """Keep recording tags safe to use as a Windows folder suffix."""
    if (not isinstance(tag, str) or not tag or tag.endswith((" ", "."))
            or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in tag)):
        raise ValueError("A recording tag must be a non-empty folder label without path characters.")


def save_config(config: dict) -> None:
    """Write the settings to a temporary file before replacing the config."""
    from tempfile import NamedTemporaryFile

    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(config, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def load_config() -> dict:
    """Create the defaults on first use and read any user overrides."""
    config = {
        "out_dir": str(Path.home() / "Recordings" / "quiet-transcribe"),
        "tags": ["session"],
        "tag": "session",
        "auto_record": False,
        "start_after_s": 10,
        "stop_after_s": 30,
        "poll_s": 1,
        "allowlist": ALLOWLIST,
        "denylist": DENYLIST,
        "sample_rate": 16000,
        "bitrate": 48000,
    }
    try:
        overrides = json.loads(config_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        save_config(config)
        return config
    if not isinstance(overrides, dict):
        raise ValueError("recorder.json must contain a JSON object.")
    config.update(overrides)
    tags = config["tags"]
    if not isinstance(tags, list) or not tags:
        raise ValueError("Recorder tags must be a non-empty list.")
    for tag in tags:
        validate_tag(tag)
    if "tag" not in overrides:
        config["tag"] = tags[0]
    if config["tag"] not in tags:
        raise ValueError("The selected recording tag must be in tags.")
    if config["sample_rate"] not in (16000, 22050):
        raise ValueError("sample_rate must be 16000 or 22050.")
    if not 0 < config["bitrate"] <= 64000 or config["poll_s"] <= 0:
        raise ValueError("Invalid bitrate or polling interval.")
    return config
