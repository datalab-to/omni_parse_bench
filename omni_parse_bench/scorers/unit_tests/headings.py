"""The heading hierarchy test of the format family: headings keep their relative levels
(docs/scoring/heading_levels.md)."""

import itertools
from typing import NamedTuple

from omni_parse_bench import page
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import Mark


class HeadingLevels(NamedTuple):
    headings: tuple[str, ...]  # the texts of the headings, in the gold's reading order
    depths: tuple[int, ...]  # each one's depth in the gold: 0 is the highest; equal depths are one level


def _same(a: int, b: int) -> int:
    return (a > b) - (a < b)


def _starts(stretch, gold_text: str) -> bool:
    """Whether the `stretch` (a heading's or a line's reading) begins with the gold's text as `present` finds
    it (`ops.opens_with`), behind no text but a leading run of markers (symbols, written markers, section
    numbers such as `3.2 `), of any length."""
    return ops.opens_with(stretch, gold_text, page.opens_heading_text) is not None


def _fits(levels: list[int], depths: tuple[int, ...]) -> tuple[int, int] | None:
    """The first pair of headings (indexes into `levels`) whose levels relate otherwise than their depths."""
    for i, j in itertools.combinations(range(len(levels)), 2):
        if _same(levels[i], levels[j]) != _same(depths[i], depths[j]):
            return i, j
    return None


def _matching(allowed: list[list[int]]) -> list[int] | None:
    """One distinct heading block for each gold heading, from `allowed[i]` (the blocks heading `i` may be), by
    augmenting paths; None when there is no such assignment."""
    owner: dict[int, int] = {}

    def place(i: int, seen: set[int]) -> bool:
        for k in allowed[i]:
            if k in seen:
                continue
            seen.add(k)
            if k not in owner or place(owner[k], seen):
                owner[k] = i
                return True
        return False

    for i in range(len(allowed)):
        if not place(i, set()):
            return None
    out = [0] * len(allowed)
    for k, i in owner.items():
        out[i] = k
    return out


def _first_pick(cands: list[list[int]]) -> tuple[int, ...] | None:
    """The first choice of distinct blocks in reading order of the copies (the last gold heading's copy
    changing fastest), for the reason text; None when no two-by-two distinct choice exists."""
    n = len(cands)
    capped = [c[:n] for c in cands]
    if _matching(capped) is None:
        return None
    pick: list[int] = []
    for i, c in enumerate(capped):
        for k in c:
            if k in pick:
                continue
            rest = [[x for x in later if x != k and x not in pick] for later in capped[i + 1 :]]
            if _matching(rest) is not None:
                pick.append(k)
                break
    return tuple(pick)


def heading_levels(t: HeadingLevels, v) -> Mark:
    """Each gold heading is a heading of the output (an `<h1>` to `<h6>` that begins with its text), and the
    levels of those headings relate as the gold's depths do: a heading of a smaller depth has a smaller
    h-number, equal depths have equal numbers, and the numbers themselves are never read. A text the output
    holds only outside a heading fails. When a text has several headings, some choice of them must fit: a
    strictly increasing map from the gold's depths to the levels 1 to 6, and distinct heading blocks of that
    level for the gold headings (a matching), tried exactly, with no cap on the copies.
    See docs/scoring/heading_levels.md."""
    found = page.headings(v)
    stretches = [page.line_reading(v, ln) for _, ln in found]
    wants = list(t.headings)
    cands = [[k for k, frag in enumerate(stretches) if _starts(frag, w)] for w in wants]
    for n, c in enumerate(cands):
        if not c:
            plain = any(_starts(page.line_reading(v, ln), wants[n]) for ln in page.lines(v))
            return False, (
                f"[heading] {t.headings[n][:40]!r} is written but not as a heading"
                if plain
                else f"[heading] {t.headings[n][:40]!r} is not a heading of the page"
            )
    levels = [lvl for lvl, _ in found]
    depths = sorted(set(t.depths))
    if len(depths) <= len(page.HEADING_LEVELS):
        cap = len(wants)
        for f in itertools.combinations(page.HEADING_LEVELS, len(depths)):  # increasing: depth -> level
            level_of = dict(zip(depths, f, strict=True))
            want = [level_of[d] for d in t.depths]
            allowed = [[k for k in c if levels[k] == w][:cap] for c, w in zip(cands, want, strict=True)]
            if _matching(allowed) is not None:
                return True, ""
    pick = _first_pick(cands)
    if pick is None:
        return False, "[heading] two of the texts are one heading of the page"
    i, j = _fits([levels[k] for k in pick], t.depths)
    a, b = t.headings[i][:30], t.headings[j][:30]
    want = {-1: "above", 0: "at the level of", 1: "below"}[_same(t.depths[i], t.depths[j])]
    return False, (f"[heading] {a!r} (h{levels[pick[i]]}) is not {want} {b!r} (h{levels[pick[j]]})")
