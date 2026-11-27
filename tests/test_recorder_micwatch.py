from quiet_transcribe.recorder.micwatch import AutoState, active_apps


def test_active_apps():
    snapshot = {
        r"NonPackaged\C:#Apps#chrome.exe": {"LastUsedTimeStart": 123, "LastUsedTimeStop": 0},
        r"NonPackaged\C:#Apps#firefox.exe": {"LastUsedTimeStart": 123, "LastUsedTimeStop": 456},
        "Microsoft.Telemost_123": {"LastUsedTimeStart": 123, "LastUsedTimeStop": 0},
        "vk_inactive": {"LastUsedTimeStart": 0, "LastUsedTimeStop": 0},
        "vk_missing_stop": {"LastUsedTimeStart": 123},
        "unknown.exe": {"LastUsedTimeStart": 123, "LastUsedTimeStop": 0},
    }
    assert active_apps(snapshot) == ["Microsoft.Telemost_123", r"NonPackaged\C:#Apps#chrome.exe"]


def test_denied_and_own_process():
    names = ["python.exe", "pythonw.exe", "claude.exe", "obs64.exe",
             r"NonPackaged\C:#Tools#recorder.exe", "CHROME.EXE"]
    snapshot = {name: {"LastUsedTimeStart": 1, "LastUsedTimeStop": 0} for name in names}
    assert active_apps(snapshot, allowlist=[".exe"], own_exe=r"C:\Tools\recorder.exe") == ["CHROME.EXE"]


def test_casefold_and_custom_lists():
    snapshot = {"VK.EXE": {"LastUsedTimeStart": 1, "LastUsedTimeStop": 0}}
    assert active_apps(snapshot, denylist=["vk"]) == []
    assert active_apps(snapshot, allowlist=[]) == []


def test_auto_start_stop_exact_thresholds():
    state = AutoState()
    assert state.update(0, ["chrome.exe"]) is None
    assert state.update(9.99, ["chrome.exe"]) is None
    assert state.update(10, ["chrome.exe"]) == "start"
    state.started()
    assert state.update(12, []) is None
    assert state.update(41.99, []) is None
    assert state.update(42, []) == "stop"
    state.stopped()
    assert not state.recording


def test_interrupted_activity_restarts_timer():
    state = AutoState()
    state.update(0, ["chrome"])
    state.update(8, [])
    assert state.update(10, ["chrome"]) is None
    assert state.update(18, ["chrome"]) is None
    assert state.update(20, ["chrome"]) == "start"
    state.started()
    state.update(21, [])
    state.update(40, ["chrome"])
    state.update(42, [])
    assert state.update(71, []) is None
    assert state.update(72, []) == "stop"


def test_manual_and_disabled():
    state = AutoState()
    state.started(manual=True)
    assert state.update(0, []) is None
    assert state.update(1000, []) is None
    state.stopped()
    assert state.update(1001, ["chrome"], enabled=False) is None
    assert state.update(1100, ["chrome"]) is None
    assert state.update(1110, ["chrome"]) == "start"
