"""The HTML layer of the reader: what the walk hands the token layer is exactly what the page draws.

Laws: What the page shows (D2: "every character shown by a browser belongs to exactly one token, including
spacing accents; no shown text is dropped or duplicated"), One reading for everything (A1), Same input, same
verdict (D1). The oracle is html5lib's own tree (`oracle.py`), read without the reader's walk.
"""

from __future__ import annotations

import time

import unicodedata2 as unicodedata
from hypothesis import assume, example, given
from hypothesis import strategies as st

from omni_parse_bench.reading import classes, fold, reader
from omni_parse_bench.reading.reader.records import BULLET_TAG

from . import oracle, recorder
from . import pagegen as g

WS = "\x00ws"
# the named drop of the walk: a strike or underline overlay is a mark of the letter it sits on
# (`markmap.char_marks`), not a character of the text
OVERLAY = frozenset(classes.FORMAT_OVERLAYS)


def units(seq) -> list[str]:
    """Characters with a boundary (SEP for a line or cell edge, WS for a blank run) between runs of them;
    a boundary that opens or closes the stream is no boundary."""
    out: list[str] = []
    pending: str | None = None
    for x in seq:
        if x == oracle.SEP:
            pending = oracle.SEP
        elif len(x) == 1 and classes.is_blank(x):
            pending = pending or WS
        elif x in OVERLAY:
            continue
        else:
            if pending and out:
                out.append(pending)
            pending = None
            out.append(x)
    return out


def handed(events) -> list[str]:
    """What the walk gave the token layer as page text: the number an `<ol>` item is printed with is the
    reader's own addition (a browser draws it, the tree does not hold it), so it is not the page's text."""
    seq: list[str] = []
    for e in events:
        if e.kind == "text" and BULLET_TAG in e.markup:
            continue
        if e.kind == "text":
            seq.extend(e.text)
        elif e.kind == "image":
            seq.append(" ")  # an image is one blank to the reader, as the oracle draws it
        else:
            seq.append(oracle.SEP)
    return seq


def cell_text(events) -> list[str]:
    by_cell: dict = {}
    for e in events:
        if e.kind == "text" and e.cell is not None and BULLET_TAG not in e.markup:
            by_cell.setdefault(e.cell, []).extend(e.text)
    return sorted("".join(c for c in u if len(c) == 1) for u in (units(v) for v in by_cell.values()) if u)


PAGES = st.tuples(g.page(), g.STYLES)


@example(
    (
        (g.E("p", (), (g.T("A"), g.E("canvas", (), ()), g.T("A"))),),
        g.Style(
            entity="literal",
            upper_tags=False,
            single_quotes=False,
            self_close=False,
            drop_end_tags=False,
            wide_space=False,
            tbody=False,
            seed=0,
        ),
    )
)
@given(PAGES)
def test_the_walk_hands_over_every_drawn_character_once_in_order(pair):
    """(D2) The characters the walk gives the token layer are the characters html5lib's tree draws, once
    each and in order, with a line edge where the page breaks and a blank where it has one."""
    src = g.render(*pair)
    _, events = recorder.record(src)
    drawn = oracle.drawn(src)
    assert units(handed(events)) == units(drawn.items), src


@given(PAGES)
def test_every_drawn_character_of_a_table_cell_lands_in_that_cell(pair):
    """(D2, A2) A character drawn in a cell is read in that cell and in no other, and a character drawn
    outside every cell is read in none."""
    src = g.render(*pair)
    _, events = recorder.record(src)
    drawn = oracle.drawn(src)
    # Noncharacters are dropped before reading
    # (docs/scoring/reader.md).
    want = sorted(
        "".join(c for c in u if len(c) == 1)
        for u in (units([c.translate(classes.NONCHARACTER_DROP) for c in cell]) for cell in drawn.cells)
        if u
    )
    assert cell_text(events) == want, src


@given(PAGES)
def test_a_cell_carries_a_cell_and_nothing_else_does(pair):
    """(A2) A token has a cell exactly when it lies in a cell block; a cell names a table, a row and a
    column."""
    src = g.render(*pair)
    doc = reader.read(src)
    blocks = {i: b for i, b in enumerate(doc.blocks)}
    for t in doc.tokens:
        b = blocks.get(t.block)
        if t.cell is not None:
            assert b is not None and b.cell == t.cell, src
            assert all(isinstance(v, int) and v >= 0 for v in t.cell) and t.cell[0] >= 1, src


@given(PAGES)
def test_table_cells_do_not_overlap_and_cover_their_tokens(pair):
    """(A2, D2) Each table's cells have unique (row, col) anchors, and every token tagged with a cell lies
    within that cell's token slice."""
    src = g.render(*pair)
    doc = reader.read(src)
    by_coord = {}
    for tbl in doc.tables:
        assert tbl.id >= 1, src
        for c in tbl.cells:
            assert c.table == tbl.id, src
            assert c.row >= 0 and c.col >= 0 and c.rowspan >= 1 and c.colspan >= 1, src
            assert 0 <= c.first <= c.last and c.last <= len(doc.tokens), src
            assert (c.table, c.row, c.col) not in by_coord, (c, src)
            by_coord[(c.table, c.row, c.col)] = c
    for idx, t in enumerate(doc.tokens):
        if t.cell is not None:
            c = by_coord[t.cell]
            assert c.first <= idx < c.last, (t, c, src)


@given(PAGES)
def test_tokens_tile_the_text(pair):
    """(A1) The tokens are the text, end to end: each starts where the last ended, none overlaps, none is
    empty but a bullet, and the text is their texts joined (a bullet's own blank apart)."""
    doc = reader.read(g.render(*pair))
    at, prev = 0, None
    for t in doc.tokens:
        gap = doc.text[at : t.start]
        # the one blank the text holds that no token has: the one a bullet's printed number is followed by
        assert t.start == at or (prev is not None and prev.cls == "Bullet" and gap.isspace()), (t, at)
        assert t.start <= t.end and (t.end > t.start or t.cls in ("Bullet", "Image")), t
        assert t.cls == "Bullet" or doc.text[t.start : t.end] == t.text, t
        at, prev = t.end, t
    assert at == len(doc.text)


@given(PAGES)
def test_a_read_is_total_deterministic_and_bounded(pair):
    """(D1, D7) A page of this census is read: it never raises, reads the same twice, and in bounded time."""
    src = g.render(*pair)
    t0 = time.process_time()
    a = reader.read(src)
    spent = time.process_time() - t0
    b = reader.read(src)
    assert [(t.cls, t.text, t.canon, t.start, t.end, t.markup, t.cell) for t in a.tokens] == [
        (t.cls, t.text, t.canon, t.start, t.end, t.markup, t.cell) for t in b.tokens
    ]
    assert a.text == b.text
    assert spent < 10 + len(src) / 500, (spent, len(src))


def letters(s: str) -> str:
    """The letters, digits and marks of `s` as one reading has them: composed (NFKC), digits as their value,
    case folded, the Persian and Arabic yeh and kaf by their word position. Punctuation and symbols are
    not in it: the fold rewrites them (a dash, a quote, a point, a script form); its own tests hold those."""
    out = []
    for c in unicodedata.normalize("NFKC", fold.arabic_joining(s)):
        if unicodedata.category(c)[0] in "LNM":
            d = unicodedata.decimal(c, None)
            out.append(str(d) if d is not None else c.casefold())
    return "".join(out)


@given(PAGES)
def test_every_drawn_letter_digit_and_mark_lands_in_a_token(pair):
    """(D2: "Every character shown by a browser belongs to exactly one token ... no shown text is dropped or
    duplicated") What the walk hands the token layer line by line, folded as the reader folds, has the same
    letters, digits and marks as the tokens: none is lost, none made up. A page with maths is left
    out: a maths span is read as its source, which the walk does not cut by line."""
    src = g.render(*pair)
    doc, events = recorder.record(src)
    handed_text = "".join(e.text for e in events if e.kind == "text")
    assume("$" not in handed_text and "\\" not in handed_text)
    chunks: list[list[str]] = [[]]
    for e in events:
        if e.kind != "text":
            chunks.append([])
        elif BULLET_TAG not in e.markup:  # the number an <ol> item is printed with is the reader's, not text
            chunks[-1].append(e.text)
    want = "".join(letters(fold.fold_gap("".join(c), line_start=True)) for c in chunks)
    got = letters("".join(t.canon for t in doc.tokens if t.cls not in ("Break", "Bullet")))
    assert want == got, src
