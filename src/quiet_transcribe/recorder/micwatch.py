"""Registry access and a deterministic microphone activity state machine."""
from __future__ import annotations

from dataclasses import dataclass
import sys

ALLOWLIST = ["chrome.exe", "msedge.exe", "firefox.exe", "browser.exe", "telemost", "vk"]
DENYLIST = ["python.exe", "pythonw.exe", "claude.exe", "obs64.exe"]
REGISTRY_PATH = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"


def active_apps(snapshot: dict, allowlist=None, denylist=None, own_exe=None) -> list[str]:
    """Return allowed active registry keys; snapshot maps relative key to values.

    Registry NonPackaged executable paths use '#' in place of '\\'. Packaged
    application identities are matched as strings, just like executable paths.
    """
    allow = [s.casefold() for s in (ALLOWLIST if allowlist is None else allowlist)]
    deny = [s.casefold() for s in (DENYLIST if denylist is None else denylist)]
    own = str(own_exe or sys.executable).replace("\\", "/").casefold()
    result = []
    for name, values in snapshot.items():
        normalized = name.replace("#", "/").replace("\\", "/").casefold()
        executable = normalized.removeprefix("nonpackaged/")
        if executable == own or any(s in normalized for s in deny):
            continue
        if not any(s in normalized for s in allow):
            continue
        if values.get("LastUsedTimeStart", 0) and values.get("LastUsedTimeStop") == 0:
            result.append(name)
    return sorted(result)


def read_snapshot() -> dict:
    """Read microphone usage timestamps from the current Windows user's registry."""
    import winreg

    snapshot = {}

    def walk(key, prefix):
        """Collect usage timestamps from this key and its descendants."""
        values = {}
        for value in ("LastUsedTimeStart", "LastUsedTimeStop"):
            try:
                values[value] = winreg.QueryValueEx(key, value)[0]
            except FileNotFoundError:
                pass
        if values:
            snapshot[prefix] = values
        index = 0
        while True:
            try:
                name = winreg.EnumKey(key, index)
            except OSError as exc:
                if exc.winerror == 259:  # ERROR_NO_MORE_ITEMS
                    break
                raise
            index += 1
            with winreg.OpenKey(key, name) as child:
                walk(child, f"{prefix}\\{name}".lstrip("\\"))

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_PATH) as root:
            walk(root, "")
    except FileNotFoundError:
        pass
    return snapshot


@dataclass
class AutoState:
    start_after: float = 10
    stop_after: float = 30
    recording: bool = False
    manual: bool = False
    active_since: float | None = None
    inactive_since: float | None = None

    def started(self, manual=False):
        """Mark capture as active and clear both activity timers."""
        self.recording = True
        self.manual = manual
        self.active_since = self.inactive_since = None

    def stopped(self):
        """Clear capture state and activity timers."""
        self.recording = self.manual = False
        self.active_since = self.inactive_since = None

    def update(self, now: float, apps: list[str], enabled=True) -> str | None:
        """Emit an action once microphone activity passes a configured threshold."""
        if not enabled or self.manual:
            self.active_since = self.inactive_since = None
            return None
        if apps:
            self.inactive_since = None
            if self.active_since is None:
                self.active_since = now
            if not self.recording and now - self.active_since >= self.start_after:
                return "start"
        else:
            self.active_since = None
            if self.inactive_since is None:
                self.inactive_since = now
            if self.recording and now - self.inactive_since >= self.stop_after:
                return "stop"
        return None
