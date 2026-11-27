import argparse
from pathlib import Path
import sys

from quiet_transcribe import engines
from quiet_transcribe.audio import decode
from quiet_transcribe.model import Transcript, normalize_segments


def main(argv: list[str] | None = None) -> int:
    """Parse CLI options, transcribe the file, and write the selected format."""
    parser = argparse.ArgumentParser(description="Transcribe an audio or video file.")
    parser.add_argument("file", nargs="?", type=Path, help="input audio or video file")
    parser.add_argument("--engine", default="faster-whisper", help="transcription engine")
    parser.add_argument("--lang", help="audio language code")
    parser.add_argument("--format", choices=("md", "json", "srt", "vtt"), default="md")
    parser.add_argument("--out", type=Path, help="output file path")
    parser.add_argument("--model", help="engine model name")
    parser.add_argument("--list-engines", action="store_true", help="list engines and exit")
    args = parser.parse_args(argv)

    if args.list_engines:
        print("\n".join(engines.available_engines()))
        return 0
    if args.file is None or not args.file.is_file():
        message = "An input file is required." if args.file is None else f"File not found: {args.file}"
        print(message, file=sys.stderr)
        return 2

    try:
        print(f"Decoding {args.file}", file=sys.stderr)
        audio = decode(args.file)
        options = {} if args.model is None else {"model": args.model}
        engine = engines.get_engine(args.engine, **options)
        print(f"Transcribing with {engine.name}", file=sys.stderr)
        segments = engine.transcribe(audio, args.lang)
        transcript = Transcript(
            segments=normalize_segments(segments, audio.seconds),
            duration=audio.seconds,
            engine=engine.name,
            language=args.lang,
        )

        from quiet_transcribe import formats

        render, extension = formats.FORMATS[args.format]
        output = args.out or args.file.with_name(args.file.name + extension)
        content = render(transcript, title=args.file.stem) if args.format == "md" else render(transcript)
        output.write_text(content, encoding="utf-8", newline="\n")
    except Exception as error:
        message = error.args[0] if isinstance(error, KeyError) else str(error)
        print(f"Error: {message}", file=sys.stderr)
        return 1

    print(output)
    return 0


def main_entry() -> None:
    """Run the CLI and return its exit status to the shell."""
    sys.exit(main())
