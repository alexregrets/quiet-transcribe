import json
import os
import subprocess
import sys

import numpy as np
import pytest

from quiet_transcribe import cli, engines
from quiet_transcribe.audio import SAMPLE_RATE, Audio, decode
from quiet_transcribe.model import Segment

from conftest import FIXTURES


# ---------- audio ----------

def test_decode_resamples_to_16k_mono(tone_wav):
    a = decode(tone_wav)
    assert isinstance(a, Audio)
    assert a.sample_rate == SAMPLE_RATE == 16000
    assert a.samples.ndim == 1 and a.samples.dtype == np.float32
    assert abs(a.seconds - 3.0) < 0.05
    assert 0.2 < float(np.abs(a.samples).max()) <= 1.0


# ---------- engines ----------

class FakeEngine:
    name = "fake"

    def __init__(self, **options):
        self.options = options

    def transcribe(self, audio, language):
        # намеренно грязный выход: перекрытие, пробелы, пустой, за границей длины
        return [
            Segment(1.0, 2.5, "  второй "),
            Segment(0.0, 1.5, "первый"),
            Segment(2.0, 2.2, "   "),
            Segment(2.5, audio.seconds + 5, f"lang={language} model={self.options.get('model')}"),
        ]


class BrokenEngine:
    name = "broken"

    def transcribe(self, audio, language):
        raise RuntimeError("движок упал")


@pytest.fixture(autouse=True)
def fake_engines():
    engines.register_engine("fake", FakeEngine)
    engines.register_engine("broken", lambda **o: BrokenEngine())
    yield


def test_builtin_engines_listed():
    names = engines.available_engines()
    assert {"faster-whisper", "groq"} <= set(names)
    assert names == sorted(names)


def test_unknown_engine_message():
    with pytest.raises(KeyError) as e:
        engines.get_engine("nope")
    assert "faster-whisper" in str(e.value)


def test_groq_without_key_is_clear_error(monkeypatch, tone_wav):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    code = cli.main([str(tone_wav), "--engine", "groq"])
    assert code == 1


# ---------- cli ----------

def test_cli_default_md_next_to_file(tone_wav, capsys):
    code = cli.main([str(tone_wav), "--engine", "fake", "--lang", "ru"])
    assert code == 0
    out = tone_wav.with_name(tone_wav.name + ".md")
    assert out.is_file()
    assert capsys.readouterr().out.strip() == str(out)
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# tone\n")
    assert "[00:00:00] первый" in text
    assert "lang=ru" in text


def test_cli_json_is_normalized(tone_wav, tmp_path):
    dst = tmp_path / "x.json"
    code = cli.main([str(tone_wav), "--engine", "fake", "--format", "json",
                     "--out", str(dst), "--model", "tiny"])
    assert code == 0
    data = json.loads(dst.read_text(encoding="utf-8"))
    segs = data["segments"]
    assert [s["text"] for s in segs][:2] == ["первый", "второй"]
    assert segs[0]["end"] <= segs[1]["start"]
    assert segs[-1]["end"] <= data["duration"]
    assert "model=tiny" in segs[-1]["text"]
    assert data["engine"] == "fake" and data["language"] is None


def test_cli_missing_file(tmp_path, capsys):
    assert cli.main([str(tmp_path / "nope.mp3"), "--engine", "fake"]) == 2
    assert capsys.readouterr().err.strip()


def test_cli_engine_error_no_traceback(tone_wav, capsys):
    assert cli.main([str(tone_wav), "--engine", "broken"]) == 1
    err = capsys.readouterr().err
    assert "движок упал" in err and "Traceback" not in err


def test_cli_list_engines(capsys):
    assert cli.main(["--list-engines"]) == 0
    assert "faster-whisper" in capsys.readouterr().out


def test_import_is_light():
    # пакет и --help не тянут тяжёлые зависимости
    code = ("import sys, quiet_transcribe.cli;"
            "bad=[m for m in ('faster_whisper','requests','ctranslate2') if m in sys.modules];"
            "print(bad); sys.exit(1 if bad else 0)")
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


# ---------- e2e на настоящей модели (QTR_E2E=1) ----------

@pytest.mark.skipif(os.environ.get("QTR_E2E") != "1", reason="QTR_E2E=1 для живой модели")
def test_e2e_faster_whisper_russian(tmp_path):
    src = FIXTURES / "ru_phrase.wav"
    dst = tmp_path / "ru.json"
    code = cli.main([str(src), "--engine", "faster-whisper", "--model", "tiny",
                     "--lang", "ru", "--format", "json", "--out", str(dst)])
    assert code == 0
    text = " ".join(s["text"] for s in json.loads(dst.read_text(encoding="utf-8"))["segments"]).lower()
    assert "транскри" in text or "тест" in text, text
