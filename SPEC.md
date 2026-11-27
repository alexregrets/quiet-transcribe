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
`engines/groq.py`: порт `~/.claude/skills/transcribe/scripts/transcribe.py` (чанки по 600 с в ogg/opus, `verbose_json`, ретраи 429 по `retry-after`, сдвиг таймкодов на смещение чанка, `prompt` из хвоста предыдущего текста). Опция `model="whisper-large-v3-turbo"`. Без ключа → понятная ошибка, не трейсбек.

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
