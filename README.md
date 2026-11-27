# quiet-transcribe

Quiet Transcribe is an open-source command-line tool that turns an audio or video file into a transcript or subtitles. The `qtr` command uses a local speech model by default. You can choose a different engine, transcribe two synchronized tracks with speaker labels, or use the Windows recorder to capture microphone and system audio into separate files.

| Engine | Where it runs | Free? | Languages | When to use it |
| --- | --- | --- | --- | --- |
| `faster-whisper` | Local | Yes | Multilingual | The default for general recordings and video |
| `vosk` | Local | Yes | Depends on the installed language model | Lightweight, offline transcription on modest hardware |
| `t-one` | Local | Yes | Russian | First choice for Russian telephony and call recordings |
| `groq` | Cloud | Free tier with rate limits | Multilingual | Fast transcription when you have an API key and can upload the audio |
| `openai-compat` | Local or cloud, depending on your server | Depends on the server | Depends on the model | Use a compatible server you already run, such as whisper.cpp server, or a hosted API |

## Install

You'll need Python 3.10 or newer and Git. The installer uses Git to fetch the project. Pipx installs the `qtr` command in its own Python environment.

### Windows

1. Install Python 3.10 or newer with the option to add Python to PATH. Install Git for Windows if `git --version` doesn't work.
2. Open PowerShell and run the following commands.

   ```powershell
   python --version
   python -m pip install --user pipx
   python -m pipx ensurepath
   ```

3. Close and reopen PowerShell. Install all engines and the recorder, then list the engines.

   ```powershell
   pipx install "quiet-transcribe[all] @ git+https://github.com/alexregrets/quiet-transcribe"
   qtr --list-engines
   ```

### macOS and Linux

1. Install Python 3.10 or newer, pip, and Git. Use your system package manager or a Python installer. If your terminal calls Python `python3`, use `python3` in the commands below.
2. Open a terminal and run the following commands.

   ```sh
   python --version
   python -m pip install --user pipx
   python -m pipx ensurepath
   ```

   If your distribution blocks user installs with an `externally-managed-environment` error, install pipx with your system package manager and run `pipx ensurepath`.

3. Close and reopen the terminal, then install the package and list the engines. The recording commands require Windows.

   ```sh
   pipx install "quiet-transcribe[all] @ git+https://github.com/alexregrets/quiet-transcribe"
   qtr --list-engines
   ```

### Install without extras, update, or uninstall

The base install includes faster-whisper, Groq, and openai-compat.

```sh
pipx install "quiet-transcribe @ git+https://github.com/alexregrets/quiet-transcribe"
```

On either platform, update with `pipx upgrade quiet-transcribe`. To refresh a Git install that pipx reports as already up to date, run `pipx reinstall quiet-transcribe`. To remove the command, run `pipx uninstall quiet-transcribe`.

## Your first transcript

Open a terminal in the folder containing your recording and run the command below. Replace `talk.mp3` with your file name. Keep the quotes if the path contains spaces.

```sh
qtr "talk.mp3"
```

The first run may download the Whisper model. When the command finishes, open `talk.mp3.md` in the same folder. The terminal prints the output path. Use `--out` to pick a different location, for example `qtr "talk.mp3" --out notes.md`. Use `--lang ru` or `--lang en` to specify the language of the recording.

## Choose an engine

### faster-whisper

```sh
qtr talk.mp3 --engine faster-whisper --model small
```

The default `small` model runs locally on the CPU and takes around a few hundred MB to download. Faster-whisper stores downloaded models in the Hugging Face Hub cache, usually `~/.cache/huggingface/hub`. For a model already on disk, pass its directory to `--model`.

### Vosk

```sh
qtr talk.mp3 --engine vosk --lang ru
qtr talk.mp3 --engine vosk --model "/path/to/vosk-model-small-ru-0.22"
```

Russian is the default. The small Russian model is about 45 MB. With no explicit `--model`, qtr looks for an unpacked `vosk-model-small-<lang>-*` directory in `QTR_MODELS_DIR` and then in `~/.cache/quiet-transcribe`. If neither cache contains a match, Vosk looks for the language model in its own cache and downloads one if needed.

### T-one

```sh
qtr call.wav --engine t-one --lang ru
```

T-one recognizes Russian speech and processes it at 8 kHz. On first use, qtr downloads the model to `QTR_MODELS_DIR` or, when the variable is unset, `~/.cache/quiet-transcribe`. The model directory is `sherpa-onnx-streaming-t-one-russian-2025-09-08`. It contains `tokens.txt` and `model.onnx`, which is about 138 MB.

### Groq

Create an API key in the [Groq Console](https://console.groq.com/keys). Set `GROQ_API_KEY` in the terminal before running qtr. Use the PowerShell line on Windows or `export` on macOS/Linux.

```powershell
$env:GROQ_API_KEY = "your-key"
qtr talk.mp3 --engine groq
```

```sh
export GROQ_API_KEY="your-key"
qtr talk.mp3 --engine groq
```

Groq receives the audio in chunks and runs `whisper-large-v3-turbo` by default. Use `--model` to choose a different supported Groq model.

### OpenAI-compatible API

Start your compatible server or get the API base URL from your provider. The URL must include any path prefix used by the server, such as `/v1`. qtr appends `/audio/transcriptions`.

```sh
qtr talk.mp3 --engine openai-compat --base-url http://localhost:8080/v1 --model whisper-1
```

You can set the URL in `QTR_OPENAI_BASE_URL` and use `QTR_OPENAI_API_KEY` if the server requires authentication. `--base-url` overrides the environment URL for one command. `--model` defaults to `whisper-1`. For a local server without authentication, leave the key unset. Models live on the server.

### Set a common model directory

`QTR_MODELS_DIR` lets you choose a directory for the Vosk and T-one models.

```powershell
$env:QTR_MODELS_DIR = "$env:USERPROFILE\speech-models"
```

```sh
export QTR_MODELS_DIR="$HOME/speech-models"
```

## Output formats

Choose a format with `--format md|json|srt|vtt`. Each example below comes from the [format fixtures](tests/fixtures).

### Markdown (`md`)

A readable transcript with timestamps and optional speaker labels.

```markdown
# talk

_fake · ru · 01:01:40_

[00:00:00] Привет, это тест.
[00:00:02] **Саша:** Second line
[01:01:01] Третья
```

### JSON (`json`)

Transcript metadata and a list of segments with start and end times in seconds.

```json
{
  "version": 1,
  "engine": "fake",
  "language": "ru",
  "duration": 3700.0,
  "segments": [
    {
      "start": 0.0,
      "end": 2.5,
      "text": "Привет, это тест.",
      "speaker": null
    },
    {
      "start": 2.5,
      "end": 65.25,
      "text": "Second line",
      "speaker": "Саша"
    },
    {
      "start": 3661.007,
      "end": 3662.5,
      "text": "Третья",
      "speaker": null
    }
  ]
}
```

### SubRip (`srt`)

Numbered subtitle cues for video players and editors.

```srt
1
00:00:00,000 --> 00:00:02,500
Привет, это тест.

2
00:00:02,500 --> 00:01:05,250
Саша: Second line

3
01:01:01,007 --> 01:01:02,500
Третья
```

### WebVTT (`vtt`)

Subtitle cues for web video.

```vtt
WEBVTT

00:00:00.000 --> 00:00:02.500
Привет, это тест.

00:00:02.500 --> 00:01:05.250
<v Саша>Second line

01:01:01.007 --> 01:01:02.500
Третья
```

## Transcribe two tracks or a lesson folder

Use tracks that start at the same time. qtr transcribes them independently, labels them, and preserves overlapping speech.

```sh
qtr mic.wav --track2 sys.wav --speakers "Me,Them"
```

With `--track2`, the default labels are `Speaker 1` and `Speaker 2`. The output goes next to the first input unless you set `--out`.

For a recorder session or any folder with a `mic` and `sys` track, use `qtr lesson`. The tracks can be MP3, WAV, OGG, or M4A. The default labels are `Me` for the microphone and `Them` for system audio. qtr writes `transcript.md` inside the folder. Use `--format` to change the extension.

```sh
qtr lesson "path/to/session" --engine t-one --speakers "Teacher,Student"
```

## Record on Windows

### Consent

Record someone only with their consent. Recording laws vary by country. Get consent before starting capture or enabling auto-record.

### Record from the terminal

```powershell
qtr record
qtr record --seconds 30 --out-dir "$env:USERPROFILE\Recordings" --tag interview
```

Without `--seconds`, press Ctrl+C to stop and save. The command prints the session folder and a `qtr lesson` command you can run next.

### Record from the system tray

Run `qtr tray` and look for Quiet Transcribe in the Windows notification area. Right-click the icon and choose **Start recording** or **Stop recording**. Ctrl+Alt+R toggles manual recording. After stopping, choose **Transcribe last recording** to run `qtr lesson` in the background using the default engine. A notification reports the result. If transcription fails, check `transcribe.log` inside the recording folder.

**Auto-record** starts after an allowed app has used the microphone for 10 seconds and stops after 30 seconds of inactivity. It is off by default. Turn it on from the tray or set `"auto_record": true` in the config.

### Recording files and configuration

By default, each session is saved under `~/Recordings/quiet-transcribe` in a timestamped folder ending with its tag. The folder contains `mic.mp3`, `sys.mp3` (WASAPI loopback), and `meta.json`.

The recorder creates `%APPDATA%\quiet-transcribe\recorder.json` on first use. Close the tray before editing it. Set `out_dir` to change where recordings go, `tags` to populate the tray's tag menu, and `tag` to select the default tag (`session` initially). Use `allowlist` and `denylist` to control which microphone users trigger auto-record. The `start_after_s` and `stop_after_s` settings control the delays.

## Troubleshooting

- **A model won't download.** Check your network and proxy settings. For a manual Vosk download, unpack a model from the [Vosk model catalog](https://alphacephei.com/vosk/models) into `QTR_MODELS_DIR` or pass the extracted directory to `--model`. For T-one, unpack the [model archive](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-t-one-russian-2025-09-08.tar.bz2) so its named folder is directly inside `QTR_MODELS_DIR`. For faster-whisper, use `--model` with a downloaded faster-whisper model directory.
- **The terminal can't find `qtr`.** Run `python -m pipx ensurepath`, then close and reopen the terminal. Use `pipx list` to check whether quiet-transcribe is installed.
- **Groq returns HTTP 429.** Your requests hit a rate limit. qtr retries according to the server's `Retry-After` header when it is available. If the request still fails, wait for your quota to reset or choose a local engine.

## Development

Create a virtual environment in the repository and activate it. Use the command for your shell.

```sh
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```sh
source .venv/bin/activate
```

Install the project and run the standard test suite.

```sh
pip install -e ".[all,dev]"
pytest
```

To exercise the real models, set `QTR_E2E=1` and run the tests. This requires local model files or network access to download them.

```powershell
$env:QTR_E2E = "1"
pytest
```

```sh
QTR_E2E=1 pytest
```

## Licenses

Quiet Transcribe is [MIT licensed](LICENSE). Model licenses are separate. T-one and Vosk use Apache-2.0 for the models described here. Whisper uses MIT. Check the license for any other model or service you select.

## По-русски

**Установка.** Поставь Python 3.10+ и Git. В PowerShell, Terminal или Linux-терминале выполни `python -m pip install --user pipx` и `python -m pipx ensurepath`. Если Python доступен как `python3`, используй это имя. Перезапусти терминал и установи пакет.

```sh
pipx install "quiet-transcribe[all] @ git+https://github.com/alexregrets/quiet-transcribe"
```

Для установки без дополнительных движков и рекордера убери `[all]`. Чтобы обновить пакет, выполни `pipx upgrade quiet-transcribe`, при необходимости `pipx reinstall quiet-transcribe`. Для удаления выполни `pipx uninstall quiet-transcribe`.

**Первый запуск.** Выполни `qtr "запись.mp3" --lang ru`. Результат появится рядом как `запись.mp3.md`.

**Движки.** `faster-whisper` работает локально с разными языками. Модель `small` занимает около нескольких сотен МБ и сохраняется в кеш Hugging Face. Для лёгкой офлайн-расшифровки используй `--engine vosk --lang ru` (модель около 45 МБ). Для русской телефонии используй `--engine t-one` (`model.onnx` около 138 МБ). Путь к моделям Vosk и T-one можно задать через `QTR_MODELS_DIR`. По умолчанию T-one загружается в `~/.cache/quiet-transcribe`. Для Groq укажи `--engine groq` и задай `GROQ_API_KEY` из консоли Groq. Для совместимого сервера укажи `--engine openai-compat`, задай `--base-url` или `QTR_OPENAI_BASE_URL` и, если требуется, `QTR_OPENAI_API_KEY`.
