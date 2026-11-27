# quiet-transcribe

Transcribe audio and video from the command line. Requires Python 3.10 or newer.

```sh
pipx install git+https://github.com/alexregrets/quiet-transcribe
```

```sh
qtr talk.mp3
qtr talk.mp3 --lang en --format srt --out talk.srt
qtr --list-engines
qtr talk.mp3 --engine groq --format json
```

The default output is Markdown saved next to the input as `talk.mp3.md`.
Use `--format` for Markdown (`md`), JSON, SRT, or WebVTT (`vtt`).
The CLI prints the output path to stdout and progress to stderr.

- **faster-whisper** runs locally by default using the `small` model. The first
  run may download the model. Use `--model` to select another one.
- **groq** uploads audio chunks to Groq for transcription. Set `GROQ_API_KEY`
  in your environment before running it. The default model is
  `whisper-large-v3-turbo`.

MIT licensed.
