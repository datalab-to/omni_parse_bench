"""Relations that pin the high-severity survivors of an adversarial review of the relations (M444 to
M453): a failed claim does not
change the next claim's verdict (README, "score each test independently"), the table-shape tests
judge each table
and read a zero-width cell as empty and an image as filled, an empty output fails the three
table-shape tests unless the
page is blank, heading_levels tries every copy of a heading, folds heading text, and reads an
all-sibling hierarchy,
list_markers reads its items in order and in numbered form, and page_near_empty counts digits and punctuation
(docs/scoring/README.md, empty_cell_ratio.md, max_tables.md, no_block_in_cell.md, heading_levels.md,
list_markers.md,
page_near_empty.md). Each of M445 to M453 fails on the scorer change that the review found it for
(`contest/terra/patches`: A01, A02, A04, A06, A11, A13, A14, A17, A18, A24, A32, A40)."""

import itertools
import re

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from support.answers import answer

from metamorphic.common import HOLDS, TEXT, every_real_test, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    empty_page,
    format_structure,
    headings,
    runners,
    table_shape,
    text_claims,
)
from support.answers import TESTS
from support.shard import pool_shard

WORD = st.text("abcdefghijklmnopqrstuvwxyz", min_size=4, max_size=9)
INVISIBLE = ["​", "‍", "﻿", "­", " ", " ", "⁠"]
IMG = '<img src="a.png" alt="a">'


def grid(cells: list[str], per_row: int = 5) -> str:
    rows = [cells[i : i + per_row] for i in range(0, len(cells), per_row)]
    return (
        "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
    )


def ratio_ok(ratio: float, html: str) -> bool:
    return table_shape.empty_cell_ratio(table_shape.EmptyCellRatio(ratio), views.html(html))[0]


def heading_ok(words, depths, html: str) -> bool:
    return headings.heading_levels(headings.HeadingLevels(tuple(words), tuple(depths)), views.html(html))[0]


def list_ok(items, html: str) -> bool:
    return format_structure.list_markers(format_structure.ListMarkers(tuple(items)), views.html(html))[0]


# ---------------------------------------------------------------------------------------------- batches


@relation(HOLDS, pool="text, order, table_cell")
@given(st.sampled_from(TEXT), st.sampled_from(TEXT))
def test_a_failed_text_claim_does_not_change_the_verdict_of_a_passing_one(a, b):
    """On a page that writes the answer of one text test, that test passes with a failed text test
    scored before it,
    with it after, or alone: the batch gives it the verdict and the reason it has alone. [M444]
    Why it matters for a score: a page's tests are scored together, and a claim that fails (a chain
    mismatch) must
    not make the next claim that holds fail, whatever order the page's tests come in."""
    assume(a.id != b.id)
    page = {"html": answer(b)["html"]}
    [alone] = scorer.score(page, [b])
    assert alone.result == "pass"
    [a_alone] = scorer.score(page, [a])
    assume(a_alone.result == "fail")
    for order in ([a, b], [b, a]):
        got = {v.id: (v.result, v.why) for v in scorer.score(page, order)}
        assert got[b.id] == (alone.result, alone.why), got
        assert got[a.id] == (a_alone.result, a_alone.why), got


# ------------------------------------------------------------------------------- empty_cell_ratio


@relation(
    HOLDS,
    domain="random tables of 20 to 40 cells, a ratio limit, each empty cell written as nothing, white "
    "space or one to three invisible characters, or an image",
)
@given(st.integers(20, 40), st.integers(0, 40), st.sampled_from([0.0, 0.1, 0.25, 0.5]), st.data())
def test_a_cell_with_no_visible_text_is_empty_and_an_image_is_not(n, k, ratio, data):
    """In a table of 20 or more cells, a cell holding only white space or invisible characters (a zero-width
    space, a joiner, a byte-order mark, a soft hyphen, a no-break space) counts as empty exactly as
    one holding nothing
    does, and a cell holding an image does not: the verdict is the one of the table with that cell
    filled. [M445]
    Why it matters for a score: a parser cannot pad a table with cells that look blank to a reader
    and pass, and
    a table of figures is not a table of empty cells."""
    k = min(k, n)
    blank = [data.draw(st.sampled_from(INVISIBLE)) * data.draw(st.integers(1, 3)) for _ in range(k)]
    filled = ["x"] * (n - k)
    nothing = ratio_ok(ratio, grid([""] * k + filled))
    assert ratio_ok(ratio, grid(blank + filled)) is nothing
    assert ratio_ok(ratio, grid([IMG] * k + filled)) is ratio_ok(ratio, grid(["x"] * n))
    assert ratio_ok(ratio, grid([IMG] * k + filled)) is True


@relation(
    HOLDS,
    domain="two tables of 20 cells, one filled and one with 12 or 20 empty cells, in either order, "
    "and a hidden bloated table",
)
@given(st.sampled_from([12, 20]), st.sampled_from([0.1, 0.3, 0.5]))
def test_each_table_of_a_page_is_judged_on_its_own(empty, ratio):
    """On a page with several tables, `empty_cell_ratio` fails exactly when some table fails it on
    its own, whichever
    position that table has, and a hidden table is not read. [M446]
    Why it matters for a score: a good first table cannot hide a bloated second one, and a bloated
    first one is not
    forgiven by the tables after it."""
    good, bloated = grid(["x"] * 20), grid([""] * empty + ["x"] * (20 - empty))
    alone = ratio_ok(ratio, bloated)
    assert alone is (empty <= ratio * 20 + 1e-9)
    assert ratio_ok(ratio, good + bloated) is alone
    assert ratio_ok(ratio, bloated + good) is alone
    assert ratio_ok(ratio, good + good + bloated) is alone
    assert ratio_ok(ratio, good + f"<div hidden>{bloated}</div>") is True


@relation(
    HOLDS,
    domain="each of max_tables (0), empty_cell_ratio (0.5) and no_block_in_cell on an empty output, "
    "on the same with the page's blank flag, and on an output that writes something",
)
@given(
    st.sampled_from(
        [
            ("max_tables", table_shape.MaxTables(0)),
            ("empty_cell_ratio", table_shape.EmptyCellRatio(0.5)),
            ("no_block_in_cell", table_shape.NoBlockInCell()),
        ]
    ),
    st.sampled_from(["", " ", "<p></p>", "<p>​</p>"]),
)
def test_the_table_shape_tests_pass_an_empty_output(named, empty):
    """`max_tables`, `empty_cell_ratio` and `no_block_in_cell` pass an output that writes nothing a
    reader sees,
    on a blank page or not, and pass an output that writes something within their limit. [M447]
    Why it matters for a score: nothing written is nothing wrong written (docs/scoring/README.md,
    "Empty output")."""
    name, params = named
    assert runners.run(name, params, views.html(empty))[0]
    assert runners.run(name, params, views.html(empty), blank=True)[0]
    assert runners.run(name, params, views.html("<p>text</p>"))[0]


# ----------------------------------------------------------------------------------- heading_levels


@relation(
    HOLDS,
    domain="2 to 4 distinct headings at 2 depths, each also written once more at an h6 or at the level "
    "of its parent before the real one, the copies in either order",
)
@given(st.lists(WORD, min_size=2, max_size=4, unique=True), st.integers(1, 3), st.booleans())
def test_a_heading_written_twice_may_be_any_of_its_copies(words, gap, decoys_first):
    """A gold heading written more than once on the page passes when some choice of one copy for
    each gold heading
    keeps the depths; copies of the wrong level written before or after the right one change
    nothing, and when no
    choice keeps them the test fails. [M448]
    Why it matters for a score: a page that repeats a heading (a running title, a table of contents)
    is not failed
    for the copy that came first."""
    depths = [0] + [1] * (len(words) - 1)
    real = "".join(f"<h{1 + gap * d}>{w}</h{1 + gap * d}>" for w, d in zip(words, depths, strict=True))
    decoys = "".join(f"<h1>{w}</h1>" for w in words[1:])  # at the parent's level: a wrong copy of each child
    assert heading_ok(words, depths, real)
    assert heading_ok(words, depths, decoys + real if decoys_first else real + decoys)
    assert not heading_ok(words, depths, f"<h1>{words[0]}</h1>" + decoys)


@relation(
    HOLDS, domain="2 to 4 distinct headings at one depth, written at one level, then one of them at another"
)
@given(st.lists(WORD, min_size=2, max_size=4, unique=True), st.integers(1, 5), st.data())
def test_gold_headings_of_one_depth_must_share_one_level(words, level, data):
    """Gold headings that are all siblings (one depth) pass when the page writes them at one level
    and fail when
    any one of them is written at another level, above or below. [M449]
    Why it matters for a score: a hierarchy that the gold flattens is not satisfied by a page
    that nests it."""
    depths = [0] * len(words)
    same = "".join(f"<h{level}>{w}</h{level}>" for w in words)
    assert heading_ok(words, depths, same)
    i = data.draw(st.integers(0, len(words) - 1))
    other = data.draw(st.sampled_from([x for x in range(1, 7) if x != level]))
    moved = "".join(
        f"<h{other if j == i else level}>{w}</h{other if j == i else level}>" for j, w in enumerate(words)
    )
    assert not heading_ok(words, depths, moved)


@relation(
    HOLDS,
    domain="2 to 4 distinct headings at 2 depths, each written in upper case or mixed case, behind "
    "nothing, a section number or a list marker, and followed by 0 to 3 more words",
)
@given(
    st.lists(WORD, min_size=2, max_size=4, unique=True),
    st.lists(WORD, max_size=3),
    st.sampled_from(["", "3.2 ", "1 ", "(a) ", "iv. "]),
    st.sampled_from(["upper", "title"]),
)
def test_a_heading_is_read_folded_behind_a_marker_and_before_more_text(words, more, prefix, case):
    """A gold heading is found in a page heading whose text begins with it after folding: the page
    may write it in
    upper case, behind a section number or a list marker, and with more words after it; a heading
    that begins with
    other letters is not it. [M450]
    Why it matters for a score: the test asks that the heading is a heading and where it stands, not
    how the page
    cased it or what it added."""
    depths = [0] + [1] * (len(words) - 1)
    form = (lambda w: w.upper()) if case == "upper" else (lambda w: w.title())
    page = "".join(
        f"<h{1 + d}>{prefix}{form(w)}{' ' + ' '.join(more) if more else ''}</h{1 + d}>"
        for w, d in zip(words, depths, strict=True)
    )
    assert heading_ok(words, depths, page)
    wrong = "".join(
        f"<h{1 + d}>{prefix}{form('q' + w)}</h{1 + d}>" for w, d in zip(words, depths, strict=True)
    )
    assert not heading_ok(words, depths, wrong)


# ------------------------------------------------------------------------------------- list_markers

ITEMS = st.lists(WORD, min_size=2, max_size=6, unique=True)


@relation(
    HOLDS,
    domain="random lists of 2 to 6 items written as numbered lines, as an `<ol>`, and the lines in every "
    "other order",
)
@given(ITEMS, st.randoms(use_true_random=False))
def test_list_items_are_read_in_the_gold_order(items, rnd):
    """A list passes `list_markers` when its items stand on lines after one another in the gold's
    order, as numbered
    lines or an `<ol>`; the same items in any other order fail. [M451]
    Why it matters for a score: a list that a system shuffles is not the list the page has, even
    when each item
    is numbered."""
    lines = lambda xs: "".join(f"<p>{i + 1}. {t}</p>" for i, t in enumerate(xs))
    ol = lambda xs: "<ol>" + "".join(f"<li>{t}</li>" for t in xs) + "</ol>"
    assert list_ok(items, lines(items)) and list_ok(items, ol(items))
    shuffled = list(items)
    rnd.shuffle(shuffled)
    assume(shuffled != items)
    assert not list_ok(items, lines(shuffled)) and not list_ok(items, ol(shuffled))


@relation(
    HOLDS,
    domain="random lists of 2 to 6 items written as numbered lines, one item at any place after the first "
    "given a bullet instead of its number",
)
@given(ITEMS, st.sampled_from(["-", "*", "•"]), st.data())
def test_one_bullet_among_numbered_items_fails_the_list(items, bullet, data):
    """A list of numbered items fails `list_markers` when any one item, first or later, is written
    with a bullet
    instead of its number, in lines; one bullet is enough. [M452]
    Why it matters for a score: a list that is only partly numbered is not a numbered list."""
    i = data.draw(st.integers(0, len(items) - 1))
    lines = "".join(f"<p>{bullet if j == i else f'{j + 1}.'} {t}</p>" for j, t in enumerate(items))
    assert not list_ok(items, lines)
    assert list_ok(items, "".join(f"<p>{j + 1}. {t}</p>" for j, t in enumerate(items)))


# ----------------------------------------------------------------------------------- page_near_empty


@relation(HOLDS, domain="a page of 1 to 12 characters of letters, digits and punctuation, a limit of 0 to 12")
@given(st.text("abcxyz0123456789.,;:!?-()", min_size=1, max_size=12), st.integers(0, 12))
def test_a_near_empty_page_counts_digits_and_punctuation(chars, limit):
    """`page_near_empty` counts every character a reader sees outside image alt text, digits and
    punctuation among
    them: the page passes exactly when it holds at most the limit, and a blank (white space, an invisible
    character) is not counted. [M453]
    Why it matters for a score: a page that is blank has no characters; one with a number or a
    stop on it is not."""
    t = empty_page.PageNearEmpty(limit)
    ok = lambda html: empty_page.page_near_empty(t, views.html(html))[0]
    assert ok(f"<p>{chars}</p>") is (len(chars) <= limit)
    assert ok(f"<p>{chars}​  </p>") is (len(chars) <= limit)
    assert ok(f"<p>{chars}.</p>") is (len(chars) + 1 <= limit)
    assert ok(f"<p>{chars}7</p>") is (len(chars) + 1 <= limit)


# ------------------------------------------------------------------------------------ real tests


def of_type(*types):
    return [t for t in TESTS if isinstance(t.params, types)]


def real(types):
    """The real tests of these types, or a clean skip when the dataset holds none (the published
    revision holds no
    heading_levels, list_markers or table-shape test yet)."""

    def deco(fn):
        def run():
            tests = of_type(*types)
            if not tests:
                pytest.skip("no test of these types in this dataset")
            return fn(pool_shard(tests))

        run.__name__, run.__doc__ = fn.__name__, fn.__doc__
        return run

    return deco


@every_real_test(
    {"M448": "heading tests", "M449": "heading tests", "M450": "heading tests"},
    note="every real test passes on a decoy copy of each heading written before its own page, in upper "
    "case, and behind a section number",
)
@real((headings.HeadingLevels,))
def test_every_real_heading_test_reads_copies_and_folds(tests):
    """Every real heading_levels test passes on its own headings in upper case, behind a section
    number where it has no marker of its own, and on the
    same page with a copy of each heading at level 6 written before it; a gold with one depth fails when one
    heading moves a level. [M448, M449, M450]
    Why it matters for a score: over the dataset's own tests."""
    bad = []
    for t in tests:
        w, d = t.params.headings, t.params.depths
        # upper case only where it folds back (Turkish dotless i does not); a heading that already
        # opens with a
        # number or a symbol takes no second prefix (one marker is allowed)
        # (nor a heading with a letter glued to a number, `150mA`, `5a`, `0 h`: the case of a unit is kept)
        cased = [
            s.upper() if s.upper().lower() == s.lower() and not re.search(r"\d\s?[^\W\d_]", s) else s
            for s in w
        ]
        page = "".join(
            f"<h{1 + x}>{'3.2 ' if s[:1].isalpha() and not re.match(r'[A-Z]{3}\b', s) else ''}{c} "
            f"and more</h{1 + x}>"
            for s, c, x in zip(w, cased, d, strict=True)
        )
        # decoy copies of the first three headings only: the scorer reads at most 20,000 choices of
        # copies (`caps.MAX_COMBOS`)
        decoys = "".join(f"<h6>{s}</h6>" for s in w[:3])
        if not (heading_ok(w, d, page) and (len(set(d)) < 2 or heading_ok(w, d, decoys + page))):
            bad.append(t.id)
        if len(set(d)) == 1 and len(w) > 1:
            moved = "".join(f"<h{2 if i == 0 else 1}>{s}</h{2 if i == 0 else 1}>" for i, s in enumerate(w))
            if heading_ok(w, d, moved):
                bad.append(t.id)
    assert not bad, f"{len(bad)} of {len(tests)} real heading tests break it, e.g. {bad[:5]}"


@every_real_test(
    {"M451": "list tests", "M452": "list tests"},
    note="every real test passes its numbered lines, and fails them reversed and with a bullet on one item",
)
@real((format_structure.ListMarkers,))
def test_every_real_list_test_reads_order_and_numbers(tests):
    """Every real list_markers test passes its items as numbered lines, and fails them in reverse
    order and with a
    bullet instead of one item's number. [M451, M452]
    Why it matters for a score: over the dataset's own tests."""
    bad = []
    for t in tests:
        items = t.params.items
        lines = lambda xs, bullet_at=-1: "".join(
            f"<p>{'-' if j == bullet_at else f'{j + 1}.'} {x}</p>" for j, x in enumerate(xs)
        )
        ok = (
            list_ok(items, lines(items))
            and not list_ok(items, lines(items, len(items) - 1))
            and (len(items) < 2 or not list_ok(items, lines(items[::-1])))
        )
        if not ok:
            bad.append(t.id)
    assert not bad, f"{len(bad)} of {len(tests)} real list tests break it, e.g. {bad[:5]}"


@every_real_test(
    {"M446": "table-shape tests", "M447": "table-shape tests"},
    note="every real test passes an empty output and a blank page, and empty_cell_ratio reads each table",
)
@real((table_shape.MaxTables, table_shape.EmptyCellRatio, table_shape.NoBlockInCell))
def test_every_real_table_shape_test_gates_an_empty_output(tests):
    """Every real max_tables, empty_cell_ratio and no_block_in_cell test passes an empty output (a
    test of what the page
    must not hold passes silence) and passes it when the page is blank; each empty_cell_ratio test
    also fails a bloated second table behind a filled one. [M446, M447]
    Why it matters for a score: over the dataset's own tests."""
    bad = []
    for t in tests:
        name = next(k for k, (cls, _) in runners.TYPES.items() if isinstance(t.params, cls))
        empty = views.html("")
        # a test of what the page must not hold passes silence (`negative tests pass silence`,
        # README "Empty output"): nothing written is nothing wrong written
        ok = runners.run(name, t.params, empty)[0] and runners.run(name, t.params, empty, blank=True)[0]
        if isinstance(t.params, table_shape.EmptyCellRatio) and t.params.max_empty_cell_ratio < 1:
            ok &= not ratio_ok(t.params.max_empty_cell_ratio, grid(["x"] * 20) + grid([""] * 20))
        if not ok:
            bad.append(t.id)
    assert not bad, f"{len(bad)} of {len(tests)} real table-shape tests break it, e.g. {bad[:5]}"


@every_real_test(
    {"M444": "present text tests"},
    note="every real present text test passes on its own answer scored after another page's failed test",
)
@real((text_claims.Present,))
def test_every_real_text_test_ignores_a_failed_test_before_it(tests):
    """Every real present text test that passes on its own answer passes the same on a page scored
    with a failed
    text test before it. [M444]
    Why it matters for a score: over the dataset's own tests."""
    texts = [t for t in tests if isinstance(t.params.content, text_claims.Text) and not t.params.absent]
    bad = []
    for a, b in itertools.pairwise(texts):
        page = {"html": answer(b)["html"]}
        got = {v.id: v.result for v in scorer.score(page, [a, b])}
        if got.get(b.id) != "pass":
            bad.append(b.id)
    assert not bad, f"{len(bad)} of {len(texts)} real text tests break it, e.g. {bad[:5]}"
