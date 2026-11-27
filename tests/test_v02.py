"""Приёмка v0.2: новые движки, две дорожки, папка урока, подкоманды."""
import json
import os

import pytest

from quiet_transcribe import cli, engines
from quiet_transcribe.model import Segment, drop_hallucinations, merge_tracks

from conftest import FIXTURES, write_tone


# ---------- модель ----------

def test_merge_tracks_keeps_overlap_and_labels():
    a = (Segment(0, 5, "привет"), Segment(6, 7, "как дела"))
    b = (Segment(3, 4, "угу"),)
    out = merge_tracks([("Саша", a), ("Соня", b)])
    assert [(s.speaker, s.text) for s in out] == [("Саша", "привет"), ("Соня", "угу"), ("Саша", "как дела")]
    assert out[0].end == 5, "перекрытие разных спикеров не режется"


def test_drop_hallucinations():
    segs = [Segment(0, 1, "Thanks for watching!"), Segment(1, 2, "Продолжение следует..."),
            Segment(2, 3, "да да да да"), Segment(3, 4, "нормальная фраза")]
    assert [s.text for s in drop_hallucinations(segs)] == ["нормальная фраза"]


# ---------- реестр ----------

def test_new_engines_registered():
    assert {"faster-whisper", "groq", "vosk", "t-one", "openai-compat"} <= set(engines.available_engines())


# ---------- openai-compat: проверяем сформированный запрос ----------

class FakeResponse:
    status_code = 200
    headers = {}

    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload

    def raise_for_status(self):
        pass


def test_openai_compat_request(monkeypatch, tone_wav, tmp_path):
    import requests
    calls = []

    def fake_post(url, **kw):
        calls.append((url, kw))
        return FakeResponse({"segments": [{"start": 0.0, "end": 1.0, "text": " hi "}], "text": "hi"})

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setenv("QTR_OPENAI_API_KEY", "sk-test")
    dst = tmp_path / "o.json"
    code = cli.main([str(tone_wav), "--engine", "openai-compat", "--base-url", "http://localhost:9000/v1/",
                     "--model", "whisper-1", "--lang", "en", "--format", "json", "--out", str(dst)])
    assert code == 0
    url, kw = calls[0]
    assert url == "http://localhost:9000/v1/audio/transcriptions"
    assert kw["headers"]["Authorization"] == "Bearer sk-test"
    assert kw["data"]["model"] == "whisper-1" and kw["data"]["language"] == "en"
    assert kw["data"]["response_format"] == "verbose_json"
    assert "file" in kw["files"]
    assert json.loads(dst.read_text(encoding="utf-8"))["segments"][0]["text"] == "hi"


def test_openai_compat_text_only_response(monkeypatch, tone_wav, tmp_path):
    # серверы без verbose_json отдают только text: один сегмент на всю запись
    import requests
    monkeypatch.setattr(requests, "post", lambda url, **kw: FakeResponse({"text": "whole"}))
    dst = tmp_path / "o.json"
    assert cli.main([str(tone_wav), "--engine", "openai-compat", "--base-url", "http://x/v1",
                     "--format", "json", "--out", str(dst)]) == 0
    seg = json.loads(dst.read_text(encoding="utf-8"))["segments"]
    assert len(seg) == 1 and seg[0]["text"] == "whole" and seg[0]["start"] == 0.0


def test_openai_compat_needs_base_url(monkeypatch, tone_wav):
    monkeypatch.delenv("QTR_OPENAI_BASE_URL", raising=False)
    assert cli.main([str(tone_wav), "--engine", "openai-compat"]) == 1


# ---------- две дорожки и папка урока ----------

class EchoEngine:
    """Один сегмент на дорожку, текст = длительность дорожки: видно, какая дорожка куда ушла."""
    name = "echo"

    def __init__(self, **o):
        pass

    def transcribe(self, audio, language):
        return [Segment(0.5, 1.0, f"len={audio.seconds:.0f}")]


@pytest.fixture(autouse=True)
def echo_engine():
    engines.register_engine("echo", EchoEngine)


def test_two_tracks_with_speakers(tmp_path):
    a = write_tone(tmp_path / "a.wav", seconds=2)
    b = write_tone(tmp_path / "b.wav", seconds=4)
    dst = tmp_path / "t.json"
    code = cli.main([str(a), "--track2", str(b), "--speakers", "Me,Them", "--engine", "echo",
                     "--format", "json", "--out", str(dst)])
    assert code == 0
    data = json.loads(dst.read_text(encoding="utf-8"))
    assert {(s["speaker"], s["text"]) for s in data["segments"]} == {("Me", "len=2"), ("Them", "len=4")}
    assert data["duration"] == pytest.approx(4, abs=0.05)


def test_lesson_folder(tmp_path):
    lesson = tmp_path / "2026-11-27_18-00_session"
    lesson.mkdir()
    write_tone(lesson / "mic.wav", seconds=2)
    write_tone(lesson / "sys.wav", seconds=3)
    # рекордер пишет mp3, но папка с wav тоже должна читаться: ищем mic.* и sys.*
    code = cli.main(["lesson", str(lesson), "--engine", "echo", "--speakers", "Teacher,Student"])
    assert code == 0
    md = (lesson / "transcript.md").read_text(encoding="utf-8")
    assert "**Teacher:** len=2" in md and "**Student:** len=3" in md


def test_lesson_folder_missing_tracks(tmp_path):
    assert cli.main(["lesson", str(tmp_path), "--engine", "echo"]) == 2


def test_record_subcommand_has_help(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["record", "--help"])
    assert e.value.code == 0
    assert "--seconds" in capsys.readouterr().out


def test_file_named_like_subcommand_still_works(tmp_path):
    # файл с именем «record» в текущей папке не должен ломать обычный режим
    f = write_tone(tmp_path / "record.wav")
    assert cli.main([str(f), "--engine", "echo"]) == 0


# ---------- живые локальные движки (QTR_E2E=1) ----------

E2E = pytest.mark.skipif(os.environ.get("QTR_E2E") != "1", reason="QTR_E2E=1 для живых моделей")


@E2E
@pytest.mark.parametrize("engine", ["vosk", "t-one"])
def test_e2e_local_russian(engine, tmp_path):
    dst = tmp_path / "r.json"
    code = cli.main([str(FIXTURES / "ru_phrase.wav"), "--engine", engine, "--lang", "ru",
                     "--format", "json", "--out", str(dst)])
    assert code == 0
    text = " ".join(s["text"] for s in json.loads(dst.read_text(encoding="utf-8"))["segments"]).lower()
    assert "тест" in text or "запись" in text, text
