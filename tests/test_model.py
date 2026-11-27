import random

from quiet_transcribe.model import Segment, normalize_segments


def check_invariants(segs, duration):
    for s in segs:
        assert 0.0 <= s.start <= s.end <= duration
        assert s.text and s.text == s.text.strip()
    for a, b in zip(segs, segs[1:]):
        assert a.start <= b.start
        assert a.end <= b.start, "сегменты не перекрываются"


def test_sorts_strips_and_drops_empty():
    segs = [Segment(5, 6, "  b "), Segment(1, 2, "a"), Segment(3, 4, "   ")]
    out = normalize_segments(segs, 10)
    assert [s.text for s in out] == ["a", "b"]
    assert isinstance(out, tuple)


def test_clips_to_duration_and_fixes_reversed():
    out = normalize_segments([Segment(-1, 3, "a"), Segment(8, 12, "b"), Segment(5, 4, "c")], 10)
    assert out[0].start == 0.0
    assert out[-1].end == 10.0
    c = next(s for s in out if s.text == "c")
    assert c.end == c.start


def test_overlap_cut_at_next_start():
    out = normalize_segments([Segment(0, 5, "a"), Segment(3, 6, "b")], 10)
    assert out[0].end == 3


def test_keeps_speaker():
    out = normalize_segments([Segment(0, 1, "a", "Соня")], 5)
    assert out[0].speaker == "Соня"


def test_random_property():
    rng = random.Random(7)
    for _ in range(300):
        duration = rng.uniform(0, 100)
        segs = [
            Segment(rng.uniform(-10, 110), rng.uniform(-10, 110), rng.choice(["", " x ", "y", "  "]))
            for _ in range(rng.randint(0, 12))
        ]
        check_invariants(normalize_segments(segs, duration), duration)
