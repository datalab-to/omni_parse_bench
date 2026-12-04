"""Layout and formatting test-family runners."""
from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from omni_parse_bench.math import marks
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema
from omni_parse_bench.scorers.unit_tests.text_claims import Text

Box = views.Box
Block = views.Block
Mark = tuple[bool, str]
MIN_PLACE_COVER = 0.5
COVER_EPS = 1e-9
AREA_EPS = 1e-9
AS_TEXT = frozenset({"text", "list", "form"})


def _mark(passed: bool, why: str) -> Mark:
    return passed, "" if passed else why


class LayoutKind(NamedTuple):
    content: Text   # its place says where; its text is shown to a reader, never compared
    kind: str       # one of views.LABELS


def layout_kind(t: LayoutKind, blocks: Sequence[Block]) -> Mark:
    """The block that holds the content's place (`holder`) is labelled `kind`; for `text`, a list or
    form block is text too (`AS_TEXT`)."""
    b = holder(t.content.place, blocks)
    if b is None: return _mark(False, f"no block covers {MIN_PLACE_COVER:.0%} of its place")
    ok = b.label in AS_TEXT if t.kind == "text" else b.label == t.kind
    return _mark(ok, f"its block is labelled {b.label!r}, not {t.kind!r}: {b.text[:60]!r}")


class LayoutAbsent(NamedTuple):
    kinds: tuple[str, ...]  # labels of views.LABELS no block may carry; never "text"


def layout_absent(t: LayoutAbsent, blocks: Sequence[Block]) -> Mark:
    """No block of the output, anywhere on the page, is labelled one of `kinds`. A label is compared as
    written: `AS_TEXT` is not applied (a list block is a list here), and `text` is never a kind, since
    `page_near_empty` reads text. Every other block, its text and its box are ignored. See
    docs/scoring/layout_absent.md."""
    bad = [b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]
    if not bad:
        return True, ""
    b = bad[0]
    box = ", ".join(f"{x:.2f}" for x in b.bbox)
    more = f" (and {len(bad) - 1} more)" if len(bad) > 1 else ""
    article = "an" if b.label[0] in "aeiou" else "a"
    return False, f"{article} {b.label} block at [{box}]: {b.text[:60]!r}{more}"


def holder(place: Sequence[Box], blocks: Sequence[Block]) -> Block | None:
    """The smallest block covering at least MIN_PLACE_COVER of the place's area, or None; of blocks of equal
    area (within a relative `AREA_EPS`), the first listed.

    Note: coverage of the place, not IoU, since a vendor's block may rightly be larger than our place (a list
    for an item), and the smallest is the most specific."""
    total = sum(_area(x) for x in place)
    if total <= 0: return None
    held = [b for b in blocks
            if sum(_area(_intersection(x, b.bbox)) for x in place) / total >= MIN_PLACE_COVER - COVER_EPS]
    best = None
    for b in held:
        if best is None or _area(b.bbox) < _area(best.bbox) * (1 - AREA_EPS): best = b
    return best


class Format(NamedTuple):
    # Note: before and after are context only, None when the test gives none; the context (before + span +
    # after) is found exactly, so max_diffs is always 0 (a test's args carry it, and the loader refuses more);
    # marks is what every letter or digit of the span must carry (and the ones next to it must not), absent
    # what none of them may.
    before: str | None
    span: str
    after: str | None
    max_diffs: int
    marks: tuple[str, ...]
    absent: tuple[str, ...]


def format_mark(p: Format, v: views.Html) -> Mark:
    """Whether the span carries the marks the page prints on it (`marks`), and not the words around it, or
    none of the marks in `absent`. Reads the output's markup (`marks.read`), never the text view. See
    docs/scoring/format.md."""
    return marks.check(marks.read(v.html), p.before or "", p.span, p.after or "", p.marks, p.absent)


def _area(b: Sequence[float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _intersection(a: Sequence[float], b: Sequence[float]) -> Box:
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])

