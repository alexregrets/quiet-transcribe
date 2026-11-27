import argparse
import math
from pathlib import Path
import sys

from quiet_transcribe import engines
from quiet_transcribe.audio import decode
from quiet_transcribe.model import Transcript, drop_hallucinations, merge_tracks, normalize_segments


def _transcription_options(parser: argparse.ArgumentParser, speakers: str) -> None:
    """Add the options shared by file and lesson transcription."""
    parser.add_argument("--engine", default="faster-whisper", help="transcription engine")
    parser.add_argument("--lang", help="audio language code")
    parser.add_argument("--format", choices=("md", "json", "srt", "vtt"), default="md")
    parser.add_argument("--model", help="engine model name or path")
    parser.add_argument("--base-url", help="OpenAI-compatible API base URL")
    parser.add_argument("--speakers", default=speakers, help="two comma-separated speaker names")


def _lesson_tracks(folder: Path) -> list[Path]:
    """Find each recording track in the supported formats, preferring MP3."""
    tracks = []
    for stem in ("mic", "sys"):
        candidates = (folder / f"{stem}.{ext}" for ext in ("mp3", "wav", "ogg", "m4a"))
        track = next((path for path in candidates if path.is_file()), None)
        if track is None:
            raise ValueError(f"Missing {stem} track in {folder} (expected MP3, WAV, OGG or M4A).")
        tracks.append(track)
    return tracks


def _transcribe(args: argparse.Namespace, paths: list[Path], lesson_dir: Path | None = None) -> int:
    """Transcribe each input independently before merging labeled segments."""
    for path in paths:
        if not path.is_file():
            print(f"File not found: {path}", file=sys.stderr)
            return 2
    speakers = [speaker.strip() for speaker in args.speakers.split(",")]
    if len(paths) == 2 and (len(speakers) != 2 or not all(speakers)):
        print("--speakers requires two comma-separated names.", file=sys.stderr)
        return 2

    options = {}
    if args.model is not None:
        options["model"] = args.model
    if args.base_url is not None:
        options["base_url"] = args.base_url
    if args.engine == "vosk" and args.lang is not None:
        options["lang"] = args.lang

    duration = 0.0
    tracks = []
    for speaker, path in zip(speakers, paths):
        print(f"Decoding {path}", file=sys.stderr)
        audio = decode(path)
        if not tracks:
            engine = engines.get_engine(args.engine, **options)
        print(f"Transcribing with {engine.name}", file=sys.stderr)
        segments = drop_hallucinations(engine.transcribe(audio, args.lang))
        tracks.append((speaker, normalize_segments(segments, audio.seconds)))
        duration = max(duration, audio.seconds)
    segments = merge_tracks(tracks) if len(tracks) == 2 else tracks[0][1]
    transcript = Transcript(segments, duration, engine.name, args.lang)

    from quiet_transcribe import formats

    render, extension = formats.FORMATS[args.format]
    if lesson_dir is not None:
        output, title = lesson_dir / f"transcript{extension}", lesson_dir.name or "Lesson"
    else:
        source = paths[0]
        output = args.out or source.with_name(source.name + extension)
        title = source.stem
    content = render(transcript, title=title) if args.format == "md" else render(transcript)
    output.write_text(content, encoding="utf-8", newline="\n")
    print(output)
    return 0


def _lesson(argv: list[str]) -> int:
    """Resolve a lesson folder to its microphone and system tracks."""
    parser = argparse.ArgumentParser(prog="qtr lesson", description="Transcribe both tracks of a recording.")
    parser.add_argument("directory", type=Path)
    _transcription_options(parser, "Me,Them")
    args = parser.parse_args(argv)
    try:
        tracks = _lesson_tracks(args.directory)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    return _transcribe(args, tracks, lesson_dir=args.directory)


def _record_or_tray(command: str, argv: list[str]) -> int:
    """Parse recording options before loading the Windows recorder."""
    parser = argparse.ArgumentParser(prog=f"qtr {command}", description="Record two audio tracks on Windows.")
    if command == "record":
        parser.add_argument("--seconds", type=float, help="recording duration (default: until Ctrl+C)")
        parser.add_argument("--out-dir", type=Path, help="override the recording directory")
        parser.add_argument("--tag", help="override the recording tag")
    args = parser.parse_args(argv)
    if command == "record" and args.seconds is not None:
        if not math.isfinite(args.seconds) or args.seconds <= 0:
            parser.error("--seconds must be a positive, finite number")
    if sys.platform != "win32":
        raise RuntimeError("Recording requires Windows and WASAPI loopback.")
    from quiet_transcribe import recorder

    if command == "tray":
        recorder.run_tray()
    else:
        recorder.record(args.seconds, args.out_dir, args.tag)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Dispatch subcommands and report runtime failures without a traceback."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv and argv[0] in ("lesson", "record", "tray") and not Path(argv[0]).is_file():
            if argv[0] == "lesson":
                return _lesson(argv[1:])
            return _record_or_tray(argv[0], argv[1:])

        parser = argparse.ArgumentParser(
            description="Transcribe an audio or video file.",
            epilog="Subcommands: lesson DIR, record, tray. Run qtr COMMAND --help for details.",
        )
        parser.add_argument("file", nargs="?", type=Path, help="input audio or video file")
        _transcription_options(parser, "Speaker 1,Speaker 2")
        parser.add_argument("--out", type=Path, help="output file path")
        parser.add_argument("--track2", type=Path, help="second audio or video file")
        parser.add_argument("--list-engines", action="store_true", help="list engines and exit")
        args = parser.parse_args(argv)
        if args.list_engines:
            print("\n".join(engines.available_engines()))
            return 0
        if args.file is None:
            print("An input file is required.", file=sys.stderr)
            return 2
        paths = [args.file] if args.track2 is None else [args.file, args.track2]
        return _transcribe(args, paths)
    except Exception as error:
        message = error.args[0] if isinstance(error, KeyError) else str(error)
        print(f"Error: {message}", file=sys.stderr)
        return 1


def main_entry() -> None:
    """Run the CLI and return its exit status to the shell."""
    sys.exit(main())
