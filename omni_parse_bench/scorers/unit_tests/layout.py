"""Layout test-family runners: block label and absence checks."""

from collections.abc import Sequence
from typing import NamedTuple

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema
from omni_parse_bench.scorers.unit_tests.schema import Mark

MIN_PLACE_COVER = 0.5
COVER_EPS = 1e-9
AREA_EPS = 1e-9


class LayoutKind(NamedTuple):
    content: tuple  # Text claim; its place says where; its text is shown to a reader, never compared
    kind: str  # one of views.LABELS


def layout_kind(t: LayoutKind, blocks: Sequence[views.Block]) -> Mark:
    """Every block that holds the content's place (`holders`) is labeled `kind`; for `text`, a list or form
    block is text too (`schema.label_le`). The holders are the blocks of least area covering the place, so
    the verdict does not depend on the order the blocks are listed in."""
    held = holders(t.content.place, blocks)
    if not held:
        return False, f"no block covers {MIN_PLACE_COVER:.0%} of its place"
    for b in held:
        if not schema.label_le(b.label, t.kind):
            return False, f"its block is labeled {b.label!r}, not {t.kind!r}: {b.text[:60]!r}"
    return True, ""


class LayoutAbsent(NamedTuple):
    kinds: tuple[str, ...]  # labels of views.LABELS no block may carry; never "text"


def layout_absent(t: LayoutAbsent, blocks: Sequence[views.Block]) -> Mark:
    """No block of the output, anywhere on the page, is labeled one of `kinds`. A label is compared as
    written: `text` is never a kind, since `page_near_empty` reads text. Every other block, its text and its
    box are ignored. See docs/scoring/layout_absent.md."""
    bad = [b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]
    if not bad:
        return True, ""
    b = bad[0]
    box = ", ".join(f"{x:.2f}" for x in b.bbox)
    more = f" (and {len(bad) - 1} more)" if len(bad) > 1 else ""
    article = "an" if b.label == "equation" else "a"
    return False, f"{article} {b.label} block at [{box}]: {b.text[:60]!r}{more}"


def holders(place: Sequence[views.Box], blocks: Sequence[views.Block]) -> list[views.Block]:
    """The blocks of least area among those covering at least MIN_PLACE_COVER of the place's area (equal
    areas within a relative `AREA_EPS` tie, and all of them hold the place), or none.

    Note: coverage of the place, not IoU, since a vendor's block may rightly be larger than our place (a list
    for an item), and the smallest is the most specific."""
    total = sum(box_area(x) for x in place)
    if total <= 0:
        return []
    held = [
        b
        for b in blocks
        if sum(box_area(box_intersection(x, b.bbox)) for x in place) / total >= MIN_PLACE_COVER - COVER_EPS
    ]
    if not held:
        return []
    least = min(box_area(b.bbox) for b in held)
    return [b for b in held if box_area(b.bbox) <= least * (1 + AREA_EPS)]


def box_area(b: Sequence[float]) -> float:
    x0, y0, x1, y1 = b
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def box_intersection(a: Sequence[float], b: Sequence[float]) -> views.Box:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
