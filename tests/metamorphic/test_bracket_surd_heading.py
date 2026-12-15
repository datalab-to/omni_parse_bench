"""Relations of a number list in a bracket the gold leaves open (M432 and M433; law
`bracket_decimal`), of `\\surd` and
spacing (M434 and M435; law `spacing_is_free`), and of a section number before a heading (M436 and M437; law
`heading_number`)."""

import re

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, passes, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import headings, text_claims
from support.shard import pool_shard

# ------------------------------------------------------------------------------ M432, M433: a
# number list, a bracket left open

LISTS = st.sampled_from(["7, 8", "1000, 2500", "29.7, 30.2", "1993, 2000", "3, 5, 9"])
LEAD = st.sampled_from(["", "see ", "(Medina et al., ", "weighing (Mr "])
TAIL = st.sampled_from(["", " and", " and 5000 cd", "). Consistently,"])


def present(gold: str, page: str) -> bool:
    return passes(
        text_claims.Present(text_claims.Text(gold, 0)),
        "<p>" + page.replace("&", "&amp;").replace("<", "&lt;") + "</p>",
    )


@relation(
    HOLDS,
    domain="5 number lists written with blanks, 4 lead-ins (two with an open bracket), 4 tails (one closing "
    "it), the gold cut at a word boundary to leave a bracket open or closed unmatched",
    pool=None,
)
@given(LISTS, LEAD, TAIL)
def test_closing_or_opening_a_bracket_around_a_gold_never_changes_the_verdict(items, lead, tail):
    """A present text test whose string is part of a page, with a number list `N, N` and a bracket
    that it opens or closes
    unmatched, passes the page that closes the bracket, whenever it passes the page as written: `(7,
    8` in `(7, 8)`, `7, 8) and`
    in `(7, 8) and`. [M432]
    Why it matters for a score: a gold cut from a passage keeps half of a bracket, and the page
    may close it."""
    # an opened bracket that the page closes
    opened = f"({items}"
    assert present(opened, f"{lead}{opened}")
    assert present(opened, f"{lead}({items}){tail}"), (opened, lead, tail)
    # a closed bracket that the page opened
    closed = f"{items}) and"
    assert present(closed, f"{lead}({items}) and"), closed
    assert present(closed, f"{lead}{items}) and")


@relation(
    HOLDS,
    domain="the number lists, lead-ins and tails of M432; a number of the list changed, or a word between "
    "the list's numbers",
    pool=None,
)
@given(LISTS, LEAD, st.integers(0, 1))
def test_a_changed_number_in_the_closed_bracket_still_fails(items, lead, how):
    """The same test fails the page whose list has another number, or a list that a word splits. [M433]
    Why it matters for a score: only the bracket is free; the numbers and their order are not."""
    opened = f"({items}"
    first = items.split(",")[0]
    page_items = {
        0: items.replace(first, str(int(float(first)) + 1), 1)
        if first.replace(".", "").isdigit()
        else items + "1",
        1: items.replace(", ", ", x ", 1),
    }[how]
    assert not present(opened, f"{lead}({page_items})"), (opened, page_items)


@every_real_test(
    {"M432": "exact text", "M433": "exact text"},
    note="every real text test whose string has a number list `N, N` that passes its own string also "
    "passes it with a bracket closed after it, and fails with a number changed",
)
def test_every_real_text_with_a_number_list_ignores_a_bracket_closed_after_it():
    """Every real present text test whose string holds a list `N, N` and no bracket, that passes its
    own string, passes the page
    that writes the string inside a closed bracket opened before it, and the page with the list's
    last number changed fails.
    [M432, M433]
    Why it matters for a score: as above, over the dataset's own strings."""
    from metamorphic.test_fold_and_case import EXACT

    bad, n = [], 0
    pattern = re.compile(r"\d+, \d+$")
    for t in pool_shard(EXACT):
        text = t.params.content.text
        if (
            not isinstance(t.params, text_claims.Present)
            or "(" in text
            or ")" in text
            or "\n" in text
            or not pattern.search(text)
        ):
            continue
        if not present(text, text):
            continue
        n += 1
        if not present(text, f"({text})"):
            bad.append(t.id + " (closed)")
        if present(text, f"({text[:-1]}{(int(text[-1]) + 1) % 10})"):
            bad.append(t.id + " (changed)")
    assert not bad, f"{len(bad)} of {n} real text tests read a closed bracket wrongly: {bad[:6]}"


# ------------------------------------------------------------------------------ M434, M435: \surd and spacing

RADICANDS = st.sampled_from(["2", "q", "x", "{x+1}", "n"])
SPACES = st.sampled_from(["\\,", "\\;", "\\:", "\\quad", "\\ ", "\\qquad", "\\!"])
SYMBOLS = st.sampled_from(["\\surd", "\\sqrt"])
LEFT = st.sampled_from(["a ", "x + ", "f = "])
RIGHT = st.sampled_from(["= 0", "+ 1", ""])


def eq(gold: str, page: str) -> bool:
    return passes(text_claims.Present(text_claims.Latex(gold)), f"<p>$${page}$$</p>")


@relation(
    HOLDS,
    domain="2 root signs (`\\surd`, `\\sqrt`), 5 radicands, 7 spacing commands, 3 left parts, 3 right "
    "parts; a spacing after the root sign's radicand, between sign and radicand (a blank), or "
    "a full stop, comma, semicolon or colon after it",
    pool=None,
)
@given(SYMBOLS, RADICANDS, SPACES, LEFT, RIGHT, st.integers(0, 2))
def test_spacing_or_a_stop_beside_a_root_never_changes_an_equation_verdict(
    sym, rad, space, left, right, where
):
    """An equation test passes the page that writes the same equation with a spacing command after
    the radicand of a root
    sign (`a \\surd 2 \\, = 0`), a stop after the last radicand, or a blank between the sign and the
    radicand (`\\surd\\ 2`),
    for `\\surd` as for `\\sqrt`. [M434]
    Why it matters for a score: spacing is free in every other equation symbol, and a root sign
    is no exception."""
    if right == "" and where == 0:
        return
    gold = f"{left}{sym} {rad} {right}".strip()
    if where == 0:
        page = f"{left}{sym} {rad} {space} {right}".strip()
    elif where == 1:
        page = f"{left}{sym}{space} {rad} {right}".strip() if sym == "\\surd" else None
    else:
        page = f"{left}{sym} {rad} {right} .".strip()
    if page is None or (where == 2 and rad == "2"):
        return  # `2 .` is a decimal point's number, not a stop (for `\\sqrt` too)
    assert eq(gold, gold)
    assert eq(gold, page), (gold, page)
    assert eq(page, gold), (page, gold)


@relation(
    HOLDS,
    domain="the root signs, radicands and parts of M434, with the radicand changed or the root sign changed "
    "to another symbol",
    pool=None,
)
@given(SYMBOLS, RADICANDS, SPACES, LEFT, RIGHT, st.integers(0, 1))
def test_a_changed_radicand_or_symbol_still_fails_beside_spacing(sym, rad, space, left, right, how):
    """The same test fails the page with another radicand or another symbol, whatever spacing stands
    beside it. [M435]
    Why it matters for a score: the spacing is free, the equation's symbols are not."""
    gold = f"{left}{sym} {rad} {right}".strip()
    other_rad = "k" if rad != "k" else "m"
    page = (
        f"{left}{sym} {other_rad} {space} {right}".strip()
        if how == 0
        else f"{left}\\partial {rad} {space} {right}".strip()
    )
    assert not eq(gold, page), (gold, page)


@every_real_test(
    {"M434": "latex tests", "M435": "latex tests"},
    note="every real equation test that writes `\\surd` passes its own latex with a thin space after "
    "its last symbol",
)
def test_every_real_surd_equation_ignores_a_spacing_after_it():
    """Every real equation test whose latex writes `\\surd`, that passes its own latex, also passes
    it with `\\,` appended, and
    fails it with the root's following symbol changed. [M434, M435]
    Why it matters for a score: as above, over the dataset's own strings."""
    from metamorphic.common import of

    bad, n = [], 0
    for t in pool_shard(of(text_claims.Present)):
        c = t.params.content
        if not isinstance(c, text_claims.Latex) or "\\surd" not in c.latex or not eq(c.latex, c.latex):
            continue
        n += 1
        if not eq(c.latex, c.latex + " \\,"):
            bad.append(t.id + " (spacing)")
        # the root sign changed to another symbol (M435): an appended term (`+ 7`) is not covered,
        # an equation read with a trailing
        # operator and term passes by the appears rule (nothing continues it AFTER but a letter,
        # digit or script)
        if eq(c.latex, c.latex.replace("\\surd", "\\partial", 1)):
            bad.append(t.id + " (changed)")
    assert not bad, f"{len(bad)} of {n} real surd equations read spacing wrongly: {bad[:6]}"


# ------------------------------------------------------------------------------ M436, M437: a
# section number before a heading

TITLE = st.text("abcdefghijklmnopqrstuvwxyz", min_size=4, max_size=9)
NUMBERS = st.sampled_from(
    ["3.2 ", "1 ", "2.1.3 ", "§ 4 ", "1. ", "12 ", "4.5. ", "IV. ", "(a) ", "a) ", "1) "]
)
OUTSIDE = st.sampled_from(["Chapter 3 ", "Part 1 ", "1234567890123 ", "3.2.1.4.5.6.7 ", "No. 4 "])


@relation(
    HOLDS,
    domain="2 to 5 distinct heading titles at 2 depths, a heading number from 11 forms (section numbers, "
    "list markers) before every title in the output, the same or different for each heading",
    pool=None,
)
@given(
    st.lists(TITLE, min_size=2, max_size=5, unique=True),
    st.lists(NUMBERS, min_size=5, max_size=5),
    st.lists(st.integers(0, 1), min_size=5, max_size=5),
)
def test_a_number_before_every_heading_never_changes_the_verdict(titles, numbers, depths):
    """A heading_levels test passes an output whose headings carry a section number (`3.2 `, `1 `,
    `2.1.3 `, `§ 4 `) or a list marker
    before their text, whenever it passes the output without. [M436]
    Why it matters for a score: documents number their headings, and a gold heading is its text."""
    n = len(titles)
    ds = depths[:n]
    if len(set(ds)) < 2:
        ds = [0, *([1] * (n - 1))]
    levels = [lv + 1 for lv in ds]
    gold = headings.HeadingLevels(tuple(titles), tuple(ds))
    plain = "".join(f"<h{lv}>{t}</h{lv}>" for t, lv in zip(titles, levels, strict=True))
    numbered = "".join(
        f"<h{lv}>{numbers[i]}{t}</h{lv}>" for i, (t, lv) in enumerate(zip(titles, levels, strict=True))
    )
    assert headings.heading_levels(gold, views.html(plain))[0]
    assert headings.heading_levels(gold, views.html(numbered))[0], numbered


@relation(
    HOLDS,
    domain="the titles of M436, a prefix of 13 characters or more, or one with a letter run (`Chapter "
    "3 `), before a heading; or the numbered headings at levels that do not follow the depths",
    pool=None,
)
@given(st.lists(TITLE, min_size=2, max_size=4, unique=True), OUTSIDE, st.integers(0, 1))
def test_a_prefix_outside_the_rule_or_wrong_levels_still_fail(titles, prefix, how):
    """The same test fails an output whose heading has a prefix of 13 characters or more or one
    holding a letter run, and one
    whose numbered headings are at levels that contradict the depths. [M437]
    Why it matters for a score: a section number is free; text before the heading is not, and the
    levels still decide."""
    n = len(titles)
    gold = headings.HeadingLevels(tuple(titles), (0, *([1] * (n - 1))))
    if how == 0:
        out = f"<h1>{prefix}{titles[0]}</h1>" + "".join(f"<h2>{t}</h2>" for t in titles[1:])
    else:
        out = f"<h2>3.2 {titles[0]}</h2>" + "".join(
            f"<h1>3.{i} {t}</h1>" for i, t in enumerate(titles[1:], 1)
        )
    assert not headings.heading_levels(gold, views.html(out))[0], out
