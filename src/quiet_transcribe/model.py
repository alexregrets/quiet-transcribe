from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from unicodedata import category


_HALLUCINATIONS = {
    "thank you",
    "thanks for watching",
    "thank you for watching",
    "продолжение следует",
    "субтитры сделал dimatorzok",
    "субтитры создавал dimatorzok",
    "редактор субтитров асемкин корректор аегорова",
    "you",
    "bye",
}


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str
    speaker: str | None = None


@dataclass(frozen=True)
class Transcript:
    segments: tuple[Segment, ...]
    duration: float
    engine: str
    language: str | None = None


def normalize_segments(segments: Iterable[Segment], duration: float) -> tuple[Segment, ...]:
    """Clean and clamp segments, then trim their ends to remove overlaps."""
    normalized = []
    for segment in sorted(segments, key=lambda segment: segment.start):
        text = segment.text.strip()
        if not text:
            continue
        start = min(duration, max(0.0, segment.start))
        end = min(duration, max(start, segment.end))
        normalized.append(Segment(start, end, text, segment.speaker))

    for index, next_segment in enumerate(normalized[1:]):
        segment = normalized[index]
        if segment.end > next_segment.start:
            normalized[index] = replace(segment, end=next_segment.start)
    return tuple(normalized)


def merge_tracks(tracks: list[tuple[str, Sequence[Segment]]]) -> tuple[Segment, ...]:
    """Label each track and sort by start, preserving overlaps and track order on ties."""
    labeled = (replace(segment, speaker=speaker) for speaker, track in tracks for segment in track)
    return tuple(sorted(labeled, key=lambda segment: segment.start))


def drop_hallucinations(segments: Iterable[Segment]) -> list[Segment]:
    """Drop known filler phrases and phrases with four or more identical words."""
    result = []
    for segment in segments:
        cleaned = "".join(char for char in segment.text.casefold() if not category(char).startswith("P"))
        words = cleaned.split()
        if " ".join(words) in _HALLUCINATIONS or (len(words) >= 4 and len(set(words)) == 1):
            continue
        result.append(segment)
    return result
