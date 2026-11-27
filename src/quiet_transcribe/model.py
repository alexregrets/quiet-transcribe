from collections.abc import Iterable
from dataclasses import dataclass, replace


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
