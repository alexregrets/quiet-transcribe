# quiet-transcribe: спека tracer bullet v0.1

Open-source CLI-транскрибер. Установка: `pipx install git+<repo>`. Запуск: `qtr <файл>`.
Этот файл и `tests/` пишет тимлид. Исполнители их не меняют.

## Модули (`src/quiet_transcribe/`)

`model.py`
- `@dataclass(frozen=True) Segment(start: float, end: float, text: str, speaker: str | None = None)`
- `@dataclass(frozen=True) Transcript(segments: tuple[Segment, ...], duration: float, engine: str, language: str | None = None)`
- `normalize_segments(segments, duration) -> tuple[Segment, ...]`: сортировка по `start`; `text` через `strip()`, пустые выкинуть; `start` и `end` обрезать в `[0, duration]`; `end < start` → `end = start`; перекрытие с следующим → `end = next.start`.

`audio.py`
- `SAMPLE_RATE = 16000`
- `@dataclass(frozen=True) Audio(samples: np.ndarray, sample_rate: int = 16000)`; `samples` float32 моно в `[-1, 1]`; свойство `seconds`.
- `decode(path) -> Audio`: любой формат через PyAV (без ffmpeg), ресемпл в 16 кГц моно; битые пакеты пропускать с предупреждением в stderr.

`engines/base.py`
- `class Engine(Protocol)`: атрибут `name: str`, метод `transcribe(audio: Audio, language: str | None) -> list[Segment]`.

`engines/__init__.py`
- `register_engine(name: str, factory: Callable[..., Engine])`
- `get_engine(name: str, **options) -> Engine`; неизвестное имя → `KeyError` с перечнем доступных.
- `available_engines() -> list[str]`, отсортированный.
- Встроенные: `faster-whisper` (локально, по умолчанию, без ключа), `groq` (ключ `GROQ_API_KEY` из окружения).
- Импорт тяжёлых зависимостей (faster_whisper, requests) только внутри фабрики/метода, чтобы `import quiet_transcribe` и `qtr --help` работали без них.

`engines/faster_whisper.py`: опции `model="small"`, `device="cpu"`, `compute_type="int8"`; `vad_filter=True`.
`engines/groq.py`: порт (чанки по 600 с в ogg/opus, `verbose_json`, ретраи 429 по `retry-after`, сдвиг таймкодов на смещение чанка, `prompt` из хвоста предыдущего текста). Опция `model="whisper-large-v3-turbo"`. Без ключа → понятная ошибка, не трейсбек.

`formats.py` (пишет DeepSeek)
- `to_markdown(t: Transcript, title: str) -> str`
- `to_json(t: Transcript) -> str`
- `to_srt(t: Transcript) -> str`
- `to_vtt(t: Transcript) -> str`
- `FORMATS: dict[str, tuple[Callable, str]]`: имя → (функция, расширение): `md` → `.md`, `json` → `.json`, `srt` → `.srt`, `vtt` → `.vtt`. `to_markdown` в словаре вызывается с `title`, остальные без; CLI передаёт `title` только для `md`.

Точный вид каждого формата задан golden-файлами в `tests/fixtures/golden.*`. Любой формат кончается ровно одним переводом строки. Время: миллисекунды через `round(sec * 1000)`, затем раскладка на чч:мм:сс,ммм (в md только чч:мм:сс от `int(start)`).

JSON-схема (версия 1):
```json
{"version": 1, "engine": "...", "language": "ru", "duration": 12.5,
 "segments": [{"start": 0.0, "end": 2.5, "text": "...", "speaker": null}]}
```
`ensure_ascii=False`, `indent=2`, числа как есть (float).

`cli.py`: `main(argv: list[str] | None = None) -> int`; `main_entry()` = `sys.exit(main())`, это entry point `qtr`.
```
qtr FILE [--engine faster-whisper] [--lang ru|en|it|...] [--format md|json|srt|vtt]
         [--out PATH] [--model NAME]
qtr --list-engines
```
- Выход по умолчанию: рядом с файлом, `<FILE><ext>` (например `talk.mp3.md`).
- Прогресс и ошибки в stderr, путь результата одной строкой в stdout.
- Нет файла → код 2 и сообщение; ошибка движка → код 1 и сообщение без трейсбека.
- Пайплайн: `decode` → `engine.transcribe` → `normalize_segments` → `Transcript` → формат → файл.

## Не входит в v0.1
Две дорожки, URL, микрофон, T-one, Gladia, bench, CI. Это следующие заходы.

## Нельзя
Ключи, `.env`, личные записи в репо. Править `tests/`, `SPEC.md`, `pyproject.toml` секцию `[tool.pytest.ini_options]`.

# v0.2: новые движки, две дорожки, рекордер

Приёмка: `tests/test_v02.py`, `tests/test_recorder_*.py` плюс всё из v0.1. Живые модели: `QTR_E2E=1`.

## model.py, дополнения
- `merge_tracks(tracks: list[tuple[str, Sequence[Segment]]]) -> tuple[Segment, ...]`: каждому сегменту ставится `speaker` своей дорожки, всё сортируется по `start` (при равенстве по порядку дорожек). Перекрытия разных спикеров НЕ режутся. Каждую дорожку до этого прогоняют через `normalize_segments` отдельно.
- `drop_hallucinations(segments) -> list[Segment]`: выкидывает типовые галлюцинации Whisper. Сравнение после casefold и удаления пунктуации. Список: "thank you", "thanks for watching", "thank you for watching", "продолжение следует", "субтитры сделал dimatorzok", "субтитры создавал dimatorzok", "редактор субтитров а.семкин корректор а.егорова", "you", "bye"; плюс любая фраза из 4+ слов, где все слова одинаковые. CLI применяет его всегда, до `normalize_segments`.

## Движки
- `vosk` (локально, Apache-2.0): опции `model` = путь к распакованной модели или None; `lang` берётся из `--lang` (по умолчанию "ru"). Без пути: `vosk.Model(lang=...)` сам качает маленькую модель. Сегменты собираются из слов (`SetWords(True)`), одна фраза Vosk = один сегмент (start первого слова, end последнего). Импорт vosk только внутри движка.
- `t-one` (локально, русский, Apache-2.0, через sherpa-onnx): `sherpa_onnx.OnlineRecognizer.from_t_one_ctc(tokens=..., model=..., sample_rate=8000, enable_endpoint_detection=True)`. Модель: папка `sherpa-onnx-streaming-t-one-russian-2025-09-08` (model.onnx, tokens.txt) в `QTR_MODELS_DIR` или `~/.cache/quiet-transcribe/`. Нет папки → скачать `https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-t-one-russian-2025-09-08.tar.bz2` и распаковать (stdlib urllib + tarfile, прогресс в stderr). Аудио ресемплить 16k → 8k (`resample_poly` из scipy или простое прореживание с фильтром numpy). Сегменты по эндпоинтам распознавателя; таймкоды из позиции сэмплов на момент эндпоинта.
- `openai-compat` (`engines/openai_compat.py`, пишет DeepSeek): любой сервер с `POST {base_url}/audio/transcriptions` (локальный whisper.cpp server, speaches, LocalAI, облака). Класс `OpenAICompatEngine(base_url=None, model="whisper-1", api_key=None)`; `base_url` по умолчанию из `QTR_OPENAI_BASE_URL`, нет → `ValueError` с понятным текстом; ключ из `QTR_OPENAI_API_KEY`, без ключа заголовок Authorization не шлётся. Хвостовой `/` у base_url срезается. Тело multipart: `file` (wav 16k моно PCM16, собрать через stdlib `wave`), `data` = model, response_format="verbose_json", language если задан. Ответ с `segments` → сегменты; только `text` → один сегмент `[0, audio.seconds]`. `requests.post(url, headers=..., files=..., data=..., timeout=600)`, импорт requests внутри метода.

## CLI
- Новые флаги обычного режима: `--base-url URL` (передаётся движку как `base_url`), `--track2 FILE`, `--speakers "A,B"` (по умолчанию "Speaker 1,Speaker 2").
- `--track2`: обе дорожки декодируются и транскрибируются отдельно, `merge_tracks`, длительность = максимум двух.
- Подкоманды по первому аргументу, только если он точно равен имени подкоманды И такого файла нет: `lesson`, `record`, `tray`.
- `qtr lesson DIR [--engine] [--lang] [--speakers] [--format] [--model] [--base-url]`: ищет в DIR `mic.*` и `sys.*` (mp3, wav, ogg, m4a). Нет любой → код 2. Пишет `DIR/transcript.<ext>`, спикеры по умолчанию "Me,Them" (mic = первый).
- `qtr record [--seconds N] [--out-dir DIR] [--tag TAG]`: запись микрофона и системного звука (WASAPI loopback) в две дорожки до Ctrl+C или N секунд; в конце печатает папку и подсказку `qtr lesson <папка>`.
- `qtr tray`: трей-приложение с автозаписью при занятом микрофоне.

## Рекордер (`src/quiet_transcribe/recorder/`, только Windows)
Порт `lesson-recorder` (исходник положен в `vendor_src/lesson-recorder/` только для чтения, в git не идёт): `audio.py`, `micwatch.py`, `tray.py`. Тесты `tests/test_recorder_*.py` импортируют `quiet_transcribe.recorder.audio` (`MP3Encoder`, `Timeline`) и `quiet_transcribe.recorder.micwatch` (`AutoState`, `active_apps`) с теми же сигнатурами.
- Убрать всё личное: никаких путей пользователя, имён учеников, тегов по людям. Конфиг: `%APPDATA%\quiet-transcribe\recorder.json` (на других ОС `~/.config/quiet-transcribe/recorder.json`), создаётся с дефолтами при первом запуске. `out_dir` по умолчанию `~/Recordings/quiet-transcribe`. Тег по умолчанию `session`; список тегов в конфиге (`tags: ["session"]`), меню трея строится из него.
- В трее после остановки записи пункт «Transcribe last recording» запускает `qtr lesson` по последней папке в фоне.
- Зависимости рекордера в extra `record` (sounddevice, pyaudiowpatch, pystray, pynput, Pillow), импорт только внутри подкоманд: `qtr --help` и обычная транскрипция работают без них.
