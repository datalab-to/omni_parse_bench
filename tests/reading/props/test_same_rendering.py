"""Same rendering, same stream: two sources that draw the same thing read to the same tokens.

Laws: Same drawing, same score (A2: "the same rendered content gives the same tokens regardless of markup"),
What the page shows (D2), One reading for everything (A1). A pair is one tree written two ways (entity or
literal, tag case, quotes, white space, optional end tags, an implied `<tbody>`) or a tree and a rewrite of it
that draws the same (`<b>` as `<strong>`, an inert wrapper, a text node split by a comment, a doubled mark).
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from omni_parse_bench.reading import reader

from . import pagegen as g

PAGE = g.page()
BLANKS = frozenset({"Space", "Break"})  # a blank is drawn in no mark: where a tag starts changes nothing


def same(a: str, b: str, *, marks_only: bool = False) -> None:
    """Both sources read to one stream, or say which tokens differ and the two sources."""
    x, y = stream(a, marks_only=marks_only), stream(b, marks_only=marks_only)
    if x == y:
        return
    at = next(
        (i for i, (p, q) in enumerate(zip(x[0], y[0], strict=False)) if p != q), min(len(x[0]), len(y[0]))
    )
    raise AssertionError(
        f"\nA = {a!r}\nB = {b!r}\ntokens from {at}:\n  A {x[0][at : at + 3]}\n  B {y[0][at : at + 3]}"
    )


def stream(source: str, *, marks_only: bool = False):
    """What a read is: the tokens with their classes, spellings, marks and cells, and the blocks' kinds. The
    offsets follow from the tokens, and `soft` (a Space that was a source line break) is a property of how the
    blank was written, not of what is drawn."""
    doc = reader.read(source)
    return (
        [
            (
                t.cls,
                t.canon,
                None if marks_only or t.cls in BLANKS else t.markup,
                (
                    None
                    if t.cls in BLANKS
                    else (
                        t.marks
                        if marks_only
                        else tuple(m & {"inserted"} for m in t.marks)
                        if isinstance(t.marks, tuple)
                        else t.marks
                    )
                ),
                t.cell,
                t.script,
                t.math,
            )
            for t in doc.tokens
        ],
        [(b.kind, b.cell) for b in doc.blocks if b.first != b.last],
        [(h.level, h.last - h.first) for h in doc.headings],
        [(x.kind, x.start) for x in doc.lists],
    )


@given(PAGE, g.STYLES, g.STYLES)
def test_a_tree_written_two_ways_reads_the_same(tree, a, b):
    """(A2) Entities, tag case, quote marks, white space, omitted end tags and an implied tbody change how a
    page is written and not what it draws."""
    same(g.render(tree, a), g.render(tree, b))


@pytest.mark.parametrize("name", sorted(g.REWRITES))
@given(PAGE, g.STYLES, st.integers(0, 5))
def test_a_rewrite_that_draws_the_same_reads_the_same(name, tree, style, seed):
    """(A2) `<b>` as `<strong>`, a text node inside an inert wrapper, a text node split by a comment, an
    inline mark written twice: the marks and the characters are the same, so are the tokens."""
    other = g.REWRITES[name](tree, seed)
    same(g.render(tree, style), g.render(other, style), marks_only=name in g.MARKS_ONLY)
