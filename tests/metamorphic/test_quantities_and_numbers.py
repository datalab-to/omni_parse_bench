"""Quantities, numbers, units, and signs (`present-number.md`, `chain.md`, `repeat.md`): exact digits,
separators, sign roles, currencies, unit exponents, fractions, non-ASCII numerals, and breaks."""

import html as _html
import random
import re
from types import SimpleNamespace

import pytest
import unicodedata2 as unicodedata
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from support.verdicts import number as _nc_number
from support.verdicts import para
from support.verdicts import present as _nc_present
from support.witness import witness_check

from metamorphic.common import (
    CELL_DIGIT,
    NUMBER,
    ORDER_DIGIT,
    REPEAT_NUMBER,
    answer_page,
    escaped,
    passes,
    unit_case_is_exact,
)
from metamorphic.common import (
    cell_passes as _fs_cell_passes,
)
from metamorphic.common import (
    cell_test as _fs_cell_test,
)
from metamorphic.common import (
    reads as _fs_reads,
)
from metamorphic.common import (
    rows_html as _fs_rows_html,
)
from metamorphic.common import (
    ru_a as _ru_a,
)
from metamorphic.common import (
    ru_parse as _ru_parse,
)
from metamorphic.common import (
    td as _fs_td,
)
from metamorphic.test_cross_type_invariances import claim_verdicts
from metamorphic.test_scripts_and_optional import _says_what_it_recorded
from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.reading.classes import VULGAR_FRACTIONS
from omni_parse_bench.reading.reader import numtext as number_claims
from omni_parse_bench.scorers.unit_tests import (
    format_marks as layout_format,
)
from omni_parse_bench.scorers.unit_tests import (
    repeat,
    runners,
    schema,
    table_cells,
    text_claims,
)

# --- test_numbers


def one_digit_changed(s: str) -> list[str]:
    """`s` with one decimal digit (of any script) replaced by another digit of the same script, every way."""
    out = []
    for i, c in enumerate(s):
        if c.isdecimal():
            zero = ord(c) - unicodedata.digit(c)
            out += [s[:i] + chr(zero + d) + s[i + 1 :] for d in range(10) if chr(zero + d) != c]
    return out


SEPARATORS = {",": ",", ".": ".", " ": " ", "\u202f": " "}  # a space of any width is a space


def one_separator_changed(s: str) -> list[str]:
    """`s` with one separator of its number (`,`, `.` or a space) dropped or swapped for another, or one added
    between two of its digits, every way."""
    s = s.strip()
    body = number_claims.NUMBER.match(s)
    a, z = body.start("body"), body.end("body")
    out = []
    for i in range(a, z):
        if s[i] in SEPARATORS:
            out += [s[:i] + s[i + 1 :]] + [s[:i] + o + s[i + 1 :] for o in ",. " if o != SEPARATORS[s[i]]]
        elif i + 1 < z and s[i].isdecimal() and s[i + 1].isdecimal():
            # (a blank between the two digits of a two-digit number is a comb, read joined: `1 0` is `10`, not
            # a changed separator; pinned in test_two_boxes_of_a_number_are_the_number)
            comb = (i == a or s[i - 1] not in "-+\u2212") and (i + 2 == z or not s[i + 2].isalnum())
            out += [s[: i + 1] + o + s[i + 1 :] for o in ",. " if not (o == " " and comb)]
    return out


def one_digit_glued(s: str) -> list[str]:
    """`s` with a digit glued before and after the digits of its number (inside its sign and percent)."""
    s = s.strip()
    body = number_claims.NUMBER.match(s)
    a, z = body.start("body"), body.end("body")
    zero = ord(s[a]) - unicodedata.digit(s[a])
    return [x for d in range(10) for x in (s[:a] + chr(zero + d) + s[a:], s[:z] + chr(zero + d) + s[z:])]


@given(st.sampled_from(NUMBER), st.data())
def test_changing_one_digit_of_a_number_fails_its_test(t, data):
    """A number test passes on its number as written and fails with any one of its digits changed.
    Why it matters for a score: a misread digit is the error a number test exists to catch."""
    # Given a number test: it passes on its number as written
    s = t.params.content.text
    assert passes(t.params, f"<p>{escaped(s)}</p>")
    # When one digit is changed to another of its script; Then it fails
    changed = data.draw(st.sampled_from(one_digit_changed(s)))
    assert not passes(t.params, f"<p>{escaped(changed)}</p>"), changed


@given(st.sampled_from(NUMBER), st.data())
def test_a_digit_glued_to_a_number_fails_its_test(t, data):
    """A number test fails on its number with one more digit glued before or after it.
    Why it matters for a score: '1,240' must not pass on '11,240' or '1,2405'."""
    # Given a number test; When a digit is glued before or after its digits; Then it fails
    glued = data.draw(st.sampled_from(one_digit_glued(t.params.content.text)))
    assert not passes(t.params, f"<p>{escaped(glued)}</p>"), glued


@given(
    st.tuples(st.integers(1, 999), st.integers(1, 99)).map(lambda x: f"{x[0]}.{x[1]}"),
    st.sampled_from(".,"),
    st.integers(0, 9),
    st.sampled_from(["", "x ", "see "]),
)
def test_a_decimal_followed_by_a_point_and_a_digit_is_not_found(n, sep, d, before):
    """A decimal number (`12.5`) passes alone, before `.`, `,`, ` 7`, `, 7` or `. 7`, and in parentheses, and
    is not found where `.` or `,` and one or two digits follow it at once (`12.5.7`, `12.5,77`).
    Why it matters for a score: '12.5' cut out of '12.5.7' is a different number; '12.5.' ending a sentence is
    not."""
    p = schema.Present(schema.Number(n))
    # Given the number alone, or followed by a clean tail: it passes
    assert passes(p, f"<p>{before}{n}</p>")
    for tail in (".", ",", " 7", ", 7", ". 7"):
        with witness_check(locals()):
            assert passes(p, f"<p>{before}{n}{tail}</p>"), tail
    assert passes(p, f"<p>({n})</p>")
    # When a point or a comma and one or two digits follow it at once; Then it fails: a separator between two
    # digits joins them into one number (reader.md, digits of one script with `.`, `,` or `'` between two
    # digits), so `12.5,7` is another number, not `12.5` and a list comma
    assert not passes(p, f"<p>{before}{n}{sep}{d}</p>")
    assert not passes(p, f"<p>{before}{n}{sep}{d}{d}</p>")


@given(
    st.integers(10, 10**7),
    st.sampled_from([",", ".", " ", ""]),
    st.sampled_from(["", ".5", ",25", ".125"]),
    st.sampled_from(["", "-"]),
    st.sampled_from(["", "%"]),
    st.data(),
)
def test_a_number_fails_with_one_separator_dropped_added_or_swapped(whole, sep, frac, sign, pct, data):
    """A number test passes on its number with its separators as written, and fails with one separator
    (`,`, `.` or a space) dropped, swapped for another, or added between two of its digits (`1,240` fails on
    `1240`, `1.240`, `1 240` and `1,2,40`).
    Why it matters for a score: a number printed with other punctuation is not the number the page prints."""
    # Given a number gold that loads; it passes on its number as written
    groups = [str(whole)[max(0, i - 3) : i] for i in range(len(str(whole)), 0, -3)][::-1]
    gold = f"{sign}{sep.join(groups)}{frac}{pct}"
    assume(number_claims.number(gold) is not None and frac[:1] != sep)
    p = schema.Present(schema.Number(gold))
    assert passes(p, f"<p>{escaped(gold)}</p>")
    # When one separator is dropped, swapped or added; Then it fails
    changed = data.draw(st.sampled_from(one_separator_changed(gold)))
    assert not passes(p, f"<p>{escaped(changed)}</p>"), changed


def test_three_boxes_of_a_number_are_the_number():
    """A number written one digit per box (`1 0 0`, three or more boxes of one spacing) is the number: the
    boxes are a comb, read joined and as written, and a positive claim passes on either; two boxes (`1 0`)
    are a pair of numbers, no comb, and are not `10`.
    Why it matters for a score: a form field drawn as one box per digit is the number it holds."""
    with witness_check(locals()):
        assert not passes(schema.Present(schema.Number("10")), "<p>1 0</p>")
    for gold, page in [("100", "1 0 0"), ("425", "4 2 5")]:
        with witness_check(locals()):
            assert passes(schema.Present(schema.Number(gold)), f"<p>{escaped(page)}</p>"), (
                gold,
                page,
            )


# --- test_repeat_number


FILLER = ["foo", "bar", "baz"]


@st.composite
def numbers(draw):
    """A number gold that loads: 1 to 8 digits whole, grouped by `,`, `.`, a space or not, perhaps a decimal
    part, a sign (-, a true minus or an en dash), a currency sign, parentheses and a percent sign."""
    whole = str(draw(st.integers(1, 10**7)))
    sep = draw(st.sampled_from([",", ".", " ", ""]))
    frac = draw(st.sampled_from(["", ".5", ",25", ".125", ".0472"]))
    groups = [whole[max(0, i - 3) : i] for i in range(len(whole), 0, -3)][::-1]
    sign = draw(st.sampled_from(["", "-", "\u2212", "\u2013"]))
    cur = draw(st.sampled_from(["", "", "$", "\u20ac"]))
    body = f"{sign}{cur}{sep.join(groups)}{frac}{draw(st.sampled_from(['', '%']))}"
    gold = f"({body})" if draw(st.booleans()) and not sign else body
    assume(number_claims.number(gold) is not None and frac[:1] != sep)
    return gold


def page(items: list[str], rnd: random.Random) -> str:
    """The items and three filler words, each in a paragraph of its own, shuffled."""
    items = [*items, *(rnd.choice(FILLER) for _ in range(3))]
    rnd.shuffle(items)
    return "".join(f"<p>{escaped(x)}</p>" for x in items)


@given(numbers(), st.integers(1, 4), st.randoms(use_true_random=False))
def test_a_number_repeat_test_needs_exactly_its_count(gold, n, rnd):
    """A repeat test of a number, n copies expected, passes on a page with its number written n times, and
    fails with n + 1 or n - 1 copies.
    Why it matters for a score: the count of a repeated number (a total, a dose, a value in several cells)
    is what a merged or invented cell changes, just as for text."""
    # Given a repeat test of n for a number; When the page writes it n times, among filler; Then it passes
    r = repeat.Repeat(schema.Number(gold), n)
    assert passes(r, page([gold] * n, rnd))
    # When it writes it n + 1 or n - 1 times; Then it fails
    assert not passes(r, page([gold] * (n + 1), rnd))
    assert not passes(r, page([gold] * (n - 1), rnd))


@given(numbers(), st.integers(1, 3), st.integers(1, 3), st.data(), st.randoms(use_true_random=False))
def test_a_number_written_with_other_separators_is_not_a_copy(gold, k, j, data, rnd):
    """A repeat test of a number, k copies expected, passes on a page with k copies as written and j more
    written with one separator (`,`, `.` or a space) dropped, swapped or added between two digits, and fails
    when it expects k + j (`1,240` does not count `1240`, `1.240`, `1 240` or `1,2,40`).
    Why it matters for a score: a model that reprints a figure with other punctuation has not copied it."""
    # Given k copies as written; When j others are written with a changed separator; Then only the k count
    assume(one_separator_changed(gold))  # a single digit has no separator to change
    others = data.draw(st.lists(st.sampled_from(one_separator_changed(gold)), min_size=j, max_size=j))
    pg = page([gold] * k + others, rnd)
    assert passes(repeat.Repeat(schema.Number(gold), k), pg), (gold, others)
    assert not passes(repeat.Repeat(schema.Number(gold), k + j), pg), (gold, others)


@given(numbers(), st.integers(1, 3), st.integers(1, 3), st.data(), st.randoms(use_true_random=False))
def test_a_number_with_a_digit_glued_on_is_not_a_copy(gold, k, j, data, rnd):
    """A repeat test of a number, k copies expected, passes on a page with k copies and j more with a digit
    glued before or after the number's digits, and fails when it expects k + j (`1,240` does not count
    `91,240` or `1,2409`).
    Why it matters for a score: a figure with a digit added or run into its neighbor is another figure."""
    # Given k copies; When j others have a digit glued on; Then only the k count
    others = data.draw(st.lists(st.sampled_from(one_digit_glued(gold)), min_size=j, max_size=j))
    pg = page([gold] * k + others, rnd)
    assert passes(repeat.Repeat(schema.Number(gold), k), pg), (gold, others)
    assert not passes(repeat.Repeat(schema.Number(gold), k + j), pg), (gold, others)


@given(st.integers(1, 999), st.integers(1, 9999), st.integers(1, 3), st.randoms(use_true_random=False))
def test_a_decimal_with_a_trailing_zero_added_or_dropped_is_not_a_copy(whole, frac, k, rnd):
    """A repeat test of a decimal number (`8.455`, `0.50`), k copies expected, passes on a page with k copies
    and others with a zero added to or dropped from the end of its decimals (`8.455` has `8.4550` and
    `8.45500`, `0.50` has `0.500` and `0.5`), and fails when it expects one more.
    Why it matters for a score: precision is part of a figure; `8.4550` is not `8.455`, so a model that
    normalizes its decimals has not copied them."""
    # Given a decimal with k copies; When others have a zero added to, or dropped from, its decimals
    digits = str(frac).rstrip("0") or "1"
    gold = f"{whole}.{digits}0" if rnd.random() < 0.5 else f"{whole}.{digits}"
    assume(number_claims.number(gold) is not None)
    others = [f"{gold}0", f"{gold[:-1]}" if gold.endswith("0") else f"{gold}00"]
    assume(all(o.rstrip(".") != gold and not o.endswith(".") for o in others))
    pg = page([gold] * k + others, rnd)
    # Then only the k copies count
    assert passes(repeat.Repeat(schema.Number(gold), k), pg), (gold, others)
    assert not passes(repeat.Repeat(schema.Number(gold), k + 1), pg), (gold, others)


# A currency sign binds into the Quantity (qty_atomic, docs/scoring/chain.md#the-distance), so `$1` is one
# Quantity and no copy of the Number `1`: the currency wrappings are not in this list (the next test
# pins them).
WRAPS = ["{}", "({})", "{}.", "{},", "{}, then", "see {}", "{}. Next", " {} "]


@given(numbers(), st.lists(st.sampled_from(WRAPS), min_size=1, max_size=4), st.randoms(use_true_random=False))
def test_what_present_ignores_around_a_number_leaves_the_count_alone(gold, wraps, rnd):
    """A repeat test of a number passes on a page with as many copies as it expects, each written plain, in
    parentheses, after a currency sign, before a full stop or a comma, or in a sentence, and fails with one
    more.
    Why it matters for a score: a copy in a sentence or a cell with a currency sign or parentheses is a copy
    (`present` finds it there), and counting it differently would let a test pass where `present` fails."""
    # Given a repeat test of n; When each copy is written in one of the wrappings; Then it passes
    n = len(wraps)
    items = [w.format(gold) for w in wraps]
    r = repeat.Repeat(schema.Number(gold), n)
    assert passes(r, page(items, rnd)), items
    # When one copy more is written; Then it fails
    assert not passes(r, page([*items, gold], rnd)), items


@given(numbers(), st.sampled_from(["${}", "€{}"]), st.randoms(use_true_random=False))
def test_a_number_after_a_currency_sign_is_one_quantity_and_its_number_part_is_a_copy(gold, wrap, rnd):
    """A repeat test of a number with no currency sign of its own counts a copy written after one (`$1` is one
    Quantity whose number part is the Number `1`, rule `number_in_qty`), as `present` finds it, and counts the
    plain copies beside it.
    Why it matters for a score: repeat counts the places `present` finds, so a figure printed with
    its currency sign is a copy of the figure (`docs/scoring/present-number.md`)."""
    assume(not any(c in gold for c in "$€"))
    # Given a number written plain once and after a currency sign once; Then both copies count for a
    # bare number
    # (or one in parentheses), only the plain one for a gold with a sign, a percent sign or a unit
    counted = 2 if gold.startswith("(") or re.fullmatch(r"\(?\d[\d.,\s\u202f\u2009]*", gold) else 1
    page_of_copy = views.html(f"<p>{wrap.format(gold)}</p>")
    if counted == 1 and text_claims.present(schema.Present(schema.Number(gold)), page_of_copy)[0]:
        counted = 2  # repeat counts the places `present` finds (a signed number after a currency sign)
    pg = page([gold, wrap.format(gold)], rnd)
    assert passes(repeat.Repeat(schema.Number(gold), counted), pg), gold
    assert not passes(repeat.Repeat(schema.Number(gold), counted + 1), pg), gold


@given(
    st.tuples(st.integers(1, 999), st.integers(1, 99)).map(lambda x: f"{x[0]}.{x[1]}"),
    st.integers(1, 3),
    st.sampled_from(".,"),
    st.integers(0, 9),
    st.randoms(use_true_random=False),
)
def test_a_decimal_followed_by_a_point_and_a_digit_is_not_a_copy(gold, k, sep, d, rnd):
    """A repeat test of a decimal number (`12.5`), k copies expected, passes on a page with k copies and
    others where a `.` and one or two digits follow it at once (`12.5.7`), and fails when it expects one more;
    where a `,` and digits follow (`12.5,77`) they are another number too and count for no copy.
    Why it matters for a score: '12.5' cut out of '12.5.7' is a different number; the chain reads
    `12.5.7` as one Quantity, but `12.5,77` as the Quantity 12.5, a comma and 77, so repeat (the places
    `present` finds, non-overlapping) counts it."""
    # Given k copies, some with clean tails (`12.5.`, `12.5, then`); When others have a point or comma, digits
    tails = ([".", ", then", ""] * 2)[:k]
    pg = page([f"{gold}{t}" for t in tails] + [f"{gold}{sep}{d}", f"{gold}{sep}{d}{d}"], rnd)
    # Then only the k copies count: a separator between two digits joins them into another number (reader.md)
    counted = k
    assert passes(repeat.Repeat(schema.Number(gold), counted), pg), pg
    assert not passes(repeat.Repeat(schema.Number(gold), counted + 1), pg), pg


_REPEAT_NUMBER_CASES = REPEAT_NUMBER or [SimpleNamespace(params=repeat.Repeat(schema.Number("42"), 2))]


@given(st.sampled_from(_REPEAT_NUMBER_CASES), st.randoms(use_true_random=False))
def test_a_loaded_number_repeat_test_needs_exactly_its_count(t, rnd):
    """The same holds for each loaded repeat test with a number and its own number and count."""
    # Given a loaded repeat test with a number; When its number is written exactly its count of times, or one
    # more or fewer
    # Then it passes, then fails twice
    p = t.params
    n, c = p.content.text, p.expected_count
    assert passes(p, page([n] * c, rnd))
    assert not passes(p, page([n] * (c + 1), rnd))
    assert not passes(p, page([n] * (c - 1), rnd))


@given(st.integers(1, 999), st.integers(100, 999), st.randoms(use_true_random=False))
def test_a_group_of_digits_is_not_counted_across_a_cell_a_paragraph_or_a_space(a, g, rnd):
    """A repeat test of a number of three digits, one copy expected, passes on a page holding it in a cell of
    its own after a cell of another number (`12 | 500`); a copy after a space (`Total 12 500`, `1 000 000`)
    counts too, as the chain reads a space between digit runs as two Quantities and `present` finds either; a
    test of a number grouped by a space (`12 500`) fails on a page that writes its groups in two cells or
    paragraphs, and passes across a line break (`<br>`), which stays free.
    Why it matters for a score: repeat counts the places `present` finds, so a block break between two digit
    runs is a charged blank and a figure is not counted across two cells that merely sit side by side."""
    assume(a != g)
    gold = str(g)
    # Given the number in a cell of its own beside another: one copy
    cells = f"<table><tr><td>{a}</td><td>{gold}</td></tr></table>"
    assert passes(repeat.Repeat(schema.Number(gold), 1), cells)
    # When a copy of it follows a number on its line ("Total 12 500") and another stands alone, both count
    pg = f"<p>Total {a} {gold}</p><p>Fee {gold}</p>"
    assert passes(repeat.Repeat(schema.Number(gold), 2), pg), pg
    assert not passes(repeat.Repeat(schema.Number(gold), 1), pg), pg
    # When a number grouped by a space is written in two cells or two paragraphs; Then it is not found
    grouped = f"{a}\u00a0{gold}"  # a no-break space groups; an ASCII blank between digits groups nothing
    assert not passes(repeat.Repeat(schema.Number(grouped), 1), f"<p>{a}</p><p>{gold}</p>")
    assert not passes(repeat.Repeat(schema.Number(grouped), 1), cells)
    assert passes(repeat.Repeat(schema.Number(grouped), 1), f"<p>{a}<br>{gold}</p>")  # a line break is free
    # And written on one line it is found
    assert passes(repeat.Repeat(schema.Number(grouped), 1), f"<p>{grouped}</p>")


NUMBER_TOKENS = [
    "1,240",
    "12",
    "500",
    "12 500",
    "$1,240",
    "(4.8)",
    "-4.8",
    "4.8%",
    "1 000",
    "10",
    "5,5",
    "x",
    "see",
    "1.240",
    "1240",
    "<sup>2</sup>",
    "[1]",
    "<br>",
    "</p><p>",
    "&nbsp;",
]


@given(
    st.sampled_from(["1,240", "12", "500", "12 500", "4.8", "-4.8", "1 000", "10", "1240"]),
    st.lists(st.sampled_from(NUMBER_TOKENS), max_size=10),
)
def test_a_number_repeat_copy_is_one_present_finds(gold, tokens):
    """A number that a repeat test counts at least once on a page is found by a present test for it: repeat is
    never more lenient than present (it also leaves out the digits of a footnote mark or a list, and counts
    line by line).
    Why it matters for a score: a page cannot pass a count of one for a number that a presence test fails."""
    # Given a page of numbers, marks and breaks; When repeat finds a copy; Then present finds it too
    page_html = "<p>" + " ".join(tokens) + "</p>"
    if not repeat.repeat(repeat.Repeat(schema.Number(gold), 0), views.html(page_html))[0]:
        assert passes(schema.Present(schema.Number(gold)), page_html), page_html


# --- test_number_guard


_NG_BUDGETS = [0, 1, 2, 3]


def text_test(s: str, md: int) -> schema.Present:
    return schema.Present(schema.Text(s, md))


def _ng_order_test(before: str, after: str, md: int) -> text_claims.Order:
    return text_claims.Order(before, after, md)


def cell_test(cell: str, md: int, **relations) -> table_cells.TableCell:
    return table_cells.TableCell(cell, relations, md)


def _rn_one_digit_changed(page: str, k: int) -> str:
    """`page` with its k-th digit of text (a digit in a tag or a character reference is not
    counted) another digit (of any script, the new one an ASCII digit)."""
    inside, places = False, []  # inside a tag or a character reference (`&#x27;`)
    for i, c in enumerate(page):
        inside = c in "<&" or (inside and c not in ">;")
        if c.isdigit() and not inside:
            places.append(i)
    i = places[k % len(places)]
    return page[:i] + str((unicodedata.digit(page[i]) + 1) % 10) + page[i + 1 :]


@given(st.sampled_from(ORDER_DIGIT), st.integers(0, 100))
def test_changing_one_digit_of_an_order_string_fails_the_test(t, k):
    """An `order` test with a digit in one of its strings passes on the page that writes them and
    fails when any
    one digit of the page is another digit, at every budget.
    Why it matters for a score: a budget is for a misread letter, not a misread figure; `present`
    already keeps
    its numbers exact (digits-exact), and `order` read `1982` for `1983` at one edit before this."""
    # Given an order test with a digit; the page that writes it passes
    page = answer_page(t.params)
    assert passes(t.params, page)
    # When one digit of the page is changed; Then it fails
    assert not passes(t.params, _rn_one_digit_changed(page, k)), _rn_one_digit_changed(page, k)


@given(st.sampled_from(CELL_DIGIT), st.integers(0, 100))
def test_changing_one_digit_of_a_table_cell_test_fails_the_test(t, k):
    """A `table_cell` test with a digit in its cell, a neighbor, a heading, a section or a row group
    passes on the
    table that writes them and fails when any one digit of that table is another digit, at every
    budget.
    Why it matters for a score: the cell match is a similarity ratio that let a digit slip at one
    edit (`1,240`
    read `1,420`); a number is now exact, as in `present`."""
    page = answer_page(t.params)
    assert passes(t.params, page)
    assert not passes(t.params, _rn_one_digit_changed(page, k)), _rn_one_digit_changed(page, k)


# A gold and what it reads as in each type: a figure with a sign, and a figure that holds a hyphen.
SIGNED = [
    ("net -5 total", "net 5 total", "net -5 total"),
    ("temp −5 C", "temp 5 C", "temp −5 C"),
    ("x = -12.5 kg", "x = 12.5 kg", "x = –12.5 kg"),
    ("(-5) margin", "(5) margin", "(-5) margin"),
    ("loss -$1,234 ok", "loss $1,234 ok", "loss −$1,234 ok"),
]
UNSIGNED = [
    ("see A-12 and B-7", "see A12 and B-7"),
    ("pages 1-2 here", "pages 1 2 here"),
    ("COVID-19 cases", "COVID19 cases"),
]


def verdicts(gold: str, page: str, md: int) -> list[bool]:
    """Whether the page passes, for each of the three types, the test of the gold with `md` edits."""
    cell, escaped = f"<table><tr><td>{_html.escape(page)}</td></tr></table>", _html.escape(page)
    return [
        passes(text_test(gold, md), f"<p>{escaped}</p>"),
        passes(_ng_order_test(gold, "zzzz", md), f"<p>{escaped}</p><p>zzzz</p>"),
        passes(cell_test(gold, md), cell),
    ]


def test_a_lost_or_added_minus_sign_fails_at_any_budget():
    """A minus sign directly before a number, after white space, a bracket or the start of the string, must be
    written and cannot be added: in `present`, `order` and `table_cell`, a test whose gold has `-5`
    fails on `5`,
    a test whose gold has `5` fails on `-5`, and `-`, `−` and the en dash are one sign, at budgets 0
    to 3.
    Why it matters for a score: a minus is not a letter; `present` passed `-5` on `5` at one edit (69% of
    sign edits on the published tests), and `order` and `table_cell` more.
    Credit: ParseBench-2 (arXiv 2611.17400, A.2, CC BY 4.0): minus added or lost."""
    for gold, lost, same in SIGNED:
        for md in _NG_BUDGETS:
            # Given the gold; Then the page that writes it, the sign in another spelling, passes in all three
            with witness_check(locals()):
                assert all(verdicts(gold, gold, md)), (gold, md)
            with witness_check(locals()):
                assert all(verdicts(gold, same, md)), (gold, same, md)
            # And the sign lost fails in all three, and the sign added to the unsigned gold fails too
            with witness_check(locals()):
                assert not any(verdicts(gold, lost, md)), (gold, lost, md)
            with witness_check(locals()):
                assert not any(verdicts(lost, gold, md)), (lost, gold, md)


def test_a_hyphen_between_figures_or_after_a_letter_is_not_a_sign():
    """A hyphen after a letter or a digit (`2026-11-26`, `A-12`, `1-2`, `COVID-19`) is a hyphen, not a minus
    sign: dropping it or making it a space costs an edit, which a budget of one pays, in `present`,
    `order` and `table_cell`; and the
    same page with a digit changed still fails.
    Why it matters for a score: the sign rule must not turn dates, ids and ranges into signed
    numbers; its cost
    is that a minus written after a letter (`x-5`) reads as a hyphen too.
    Credit: ParseBench-2 (arXiv 2611.17400, A.2, CC BY 4.0): hyphenated ids and dates beside signs."""
    for gold, dropped in UNSIGNED:
        for md in (1, 2, 3):
            with witness_check(locals()):
                assert all(verdicts(gold, dropped, md)), (gold, dropped, md)
            digit = _rn_one_digit_changed(dropped, 0)
            with witness_check(locals()):
                assert not any(verdicts(gold, digit, md)), (gold, digit, md)
        with witness_check(locals()):
            assert not any(verdicts(gold, dropped, 0)), (gold, dropped)
    # no date is read (reader.md): a hyphen made a space between digit runs is one substitution
    with witness_check(locals()):
        assert not any(verdicts("table 2026-11-26 ok", "table 2026 11-26 ok", 0))
    for md in (1, 2, 3):
        with witness_check(locals()):
            assert all(verdicts("table 2026-11-26 ok", "table 2026 11-26 ok", md))


def test_a_letter_edit_within_the_budget_keeps_the_verdict_and_a_digit_edit_does_not():
    """A gold with a figure passes on the page with one letter changed or dropped, in `present`, `order` and
    `table_cell`, when the budget allows one edit, and fails on that page with a digit of the figure also
    changed.
    Why it matters for a score: the guard takes digits and signs out of the budget and nothing else; a misread
    letter is still what a budget pays for. Credit: ParseBench-2 (arXiv 2611.17400, A.2, CC BY 4.0): typos
    beside numbers."""
    for gold in [
        "Total due 1,240 units",
        "ratio of 3.5 to 12 cells",
        "year 1982 report",
        "dose -4.8 mg daily",
    ]:
        letter = next(i for i, c in enumerate(gold) if c.isalpha())
        edits = [
            gold[:letter] + ("z" if gold[letter] != "z" else "y") + gold[letter + 1 :],
            gold[:letter] + gold[letter + 1 :],
        ]
        for md in (1, 2, 3):
            for edited in edits:
                with witness_check(locals()):
                    assert all(verdicts(gold, edited, md)), (gold, edited, md)
                digit = _rn_one_digit_changed(edited, 0)
                with witness_check(locals()):
                    assert not any(verdicts(gold, digit, md)), (gold, digit, md)


SEPARATORS = [
    ("rate 1.2 per", "rate 1,2 per"),
    ("rate 1,2 per", "rate 1.2 per"),
    ("rate 1.2 per", "rate 12 per"),
    ("rate 12 per", "rate 1.2 per"),
    ("rate 1.2 per", "rate 1 2 per"),
    ("rate 1.25 per", "rate 12.5 per"),
    ("sum 1,240 here", "sum 1.240 here"),
    ("sum 1,240 here", "sum 1240 here"),
    ("area .5 ha", "area 5 ha"),
    ("area 5 ha", "area .5 ha"),
]


def test_a_budget_never_pays_for_a_separator_inside_a_number():
    """A number's `.` or `,` between its digits (and a leading `.`) is part of the number: a gold
    passes on the
    page that writes it, and fails when the page replaces, drops, inserts or moves one separator, at budgets 0
    to 3, in `present`, `order` and `table_cell`; `1,240` is not `1240`, as in `present`'s digit rule.
    Why it matters for a score: `1.2` read as `1,2` (a different quantity) cost one edit, which a budget paid.
    Credit: found in review of this change."""
    for gold, page in SEPARATORS:
        for md in _NG_BUDGETS:
            with witness_check(locals()):
                assert all(verdicts(gold, gold, md)), (gold, md)
            with witness_check(locals()):
                assert not any(verdicts(gold, page, md)), (gold, page, md)


PLUS = [
    ("dose +1.55 mg", "dose 1.55 mg"),
    ("dose ±0.3 mg", "dose 0.3 mg"),
    ("(+5) and", "(5) and"),
    ("x = +5 ok", "x = 5 ok"),
    ("net +$5 total", "net $5 total"),
]


def test_a_lost_or_added_plus_or_plus_minus_sign_fails_at_any_budget():
    """A `+` or `±` directly before a number, after white space, a bracket or the start of the
    string (not after
    a letter or a digit: `1+1`), must be written and cannot be added, at budgets 0 to 3, in `present`, `order`
    and `table_cell`.
    Why it matters for a score: dropping a plus sign (`+1.55` read `1.55`) is a misreading, as a
    lost minus is."""
    for gold, lost in PLUS:
        for md in _NG_BUDGETS:
            with witness_check(locals()):
                assert all(verdicts(gold, gold, md)), (gold, md)
            with witness_check(locals()):
                assert not any(verdicts(gold, lost, md)), (gold, lost, md)
            with witness_check(locals()):
                assert not any(verdicts(lost, gold, md)), (lost, gold, md)


COMMA = [("CI (1.13, 3.99) here", "CI (1.13,3.99) here"), ("[-100, -60, 80,10]", "[-100, -60, 80, 10]")]


def test_a_space_after_a_comma_between_numbers_is_free_but_a_dropped_comma_is_not():
    """A space added or dropped after a comma between two numbers (`(1.13, 3.99)` and `(1.13,3.99)`) keeps the
    verdict in `present`, `order` and `table_cell`, in both directions; a comma replaced or dropped
    (`1,240` for
    `1240` or `1, 240`, `1.2` for `1,2`) fails at budgets 1 to 3.
    Why it matters for a score: the digits and the numbers are the same, only the white space moved;
    the number
    guard must not turn that into a number change."""
    for gold, page in COMMA:
        for md in (1, 2, 3):
            with witness_check(locals()):
                assert all(verdicts(gold, page, md)), (gold, page, md)
            with witness_check(locals()):
                assert all(verdicts(page, gold, md)), (page, gold, md)
    # law qty_atomic (present-text.md, case txt-comma-space-date): the dropped space joins two
    # numbers into one
    for gold, page in [
        ("on 12, 19 November 2012", "on 12,19 November 2012"),
        ("on 12,19 November 2012", "on 12, 19 November 2012"),
        ("sum 1,240 here", "sum 1240 here"),
        ("sum 1,240 here", "sum 1, 240 here"),
        ("rate 1.2 per", "rate 1, 2 per"),
        ("rate 1.2 per", "rate 1,2 per"),
        ("rate 1,2 per", "rate 1.2 per"),
    ]:
        for md in (1, 2, 3):
            with witness_check(locals()):
                assert not any(verdicts(gold, page, md)), (gold, page, md)


LISTS = [
    ("meet C&MS Items 630,", "meet C&MS Items 630, 632, 633 and"),
    ("A 630", "A 630, 632"),
    ("pages 5 and 7", "pages 5 and 7, 9"),
    ("Items 630, 632", "see Items 630, 632, 633"),
]


def test_a_gold_that_stops_inside_a_list_of_numbers_passes():
    """A gold that ends at a number of a list (`Items 630,`, `pages 5 and 7`) passes on a page that
    prints the list
    on (`Items 630, 632, 633`), in `present` and `order`, at budgets 0 to 3: a comma and a space end
    a number.
    Why it matters for a score: a number guard that joined a list into one number would fail
    faithful pages."""
    for gold, page in LISTS:
        for md in _NG_BUDGETS:
            escaped = _html.escape(page)
            with witness_check(locals()):
                assert passes(text_test(gold, md), f"<p>{escaped}</p>"), (gold, page, md)
            with witness_check(locals()):
                assert passes(_ng_order_test(gold, "zzzz", md), f"<p>{escaped}</p><p>zzzz</p>"), (
                    gold,
                    page,
                    md,
                )


# --- test_number_reading_edges


SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"
DIGITS = st.text(alphabet="0123456789", min_size=1, max_size=5)
LETTERS = st.text(alphabet="ABKXcm", min_size=1, max_size=4)
RAISED = st.one_of(
    st.just("$^{{{d}}}$"),
    st.just("<sup>{d}</sup>"),
    st.just("{g}"),
    st.just("$^{{{d}}}$ "),
    st.just(" $^{{{d}}}$"),
)


def _raise(form: str, d: str) -> str:
    return form.format(d=d, g=SUP[int(d)])


@example("KK", "", "000", 0, "$^{{{d}}}$", "x - ", "Center - ", False)  # the page that raised ValueError
@settings(max_examples=25, deadline=None)
@given(
    LETTERS,
    DIGITS,
    DIGITS,
    st.integers(0, 9),
    RAISED,
    st.sampled_from(["", "x - ", ": ", "ab - "]),
    st.sampled_from(["", "x - ", "Center - ", ": "]),
    st.booleans(),
)
def test_a_raised_digit_never_raises_an_error(letters, head, tail, d, form, page_lead, gold_lead, glyph_gold):
    """A gold and a page made of letters and digit runs, either with a digit written raised
    (`$^{0}$`, `<sup>0</sup>`,
    a superscript glyph), are read by `present`, `repeat`, `order` and `absent` without an error, whichever is
    the gold and whichever the page (a page with another lead-in than the gold included); the raised
    `0` inside a
    digit run after a hyphen is read as the page reads any raised digit.
    Why it matters for a score: a page that raised an error would score no test at all."""
    plain = f"{gold_lead}{letters}{head}{d}{tail}"
    raised = f"{page_lead}{letters}{head}" + _raise(form, str(d)) + tail
    gold = (
        plain
        if not glyph_gold
        else raised.replace("$^{" + str(d) + "}$", SUP[d]).replace(f"<sup>{d}</sup>", SUP[d])
    )
    for page in (f"<p>{plain}</p>", f"<p>{raised}</p>", f"<p>{gold}</p>"):
        for g in (gold, plain, "a"):
            passes(schema.Present(schema.Text(g, 0)), page)
            passes(repeat.Repeat(schema.Text(g, 0), 1), page)
            passes(text_claims.Order(g, "Zed", 0), f"{page}<p>Zed</p>")
            passes(schema.Absent(schema.Text(g, 0)), page)


def test_the_raised_zero_in_a_digit_run_is_the_plain_zero():
    """`Centre - KK0000` is found in `Centre - KK$^{0}$000` and `: Matulya Centre - KKBK0000638` in
    `: Matulya Centre - KKBK$^{0}$000638`, as in every claim; a different digit is not found.
    Why it matters for a score: the first read raised a ValueError."""
    for gold, page in (
        ("Centre - KK0000", "Centre - KK$^{0}$000"),
        (": Matulya Centre - KKBK0000638", ": Matulya Centre - KKBK$^{0}$000638"),
    ):
        with witness_check(locals()):
            assert passes(schema.Present(schema.Text(gold, 0)), f"<p>{page}</p>")
        with witness_check(locals()):
            assert not passes(schema.Present(schema.Text(gold, 0)), f"<p>{page.replace('^{0}', '^{1}')}</p>")


_CURRENCY = ["€", "$", "£", "USD", "EUR"]
GROUPED = ["12 345", "10 000", "1 132 650", "106 000", "1.234,5", "1.234.567,8", "12.480.000,0"]


@given(st.sampled_from(GROUPED), st.sampled_from(_CURRENCY), st.sampled_from([" ", ""]))
def test_a_grouped_number_is_found_before_a_trailing_currency(gold, cur, blank):
    """A gold number grouped by blanks (`12 345`) or by dots and a comma (`1.234,5`) is found in the same
    number written before a currency sign or code (`12 345 €`, `10 000€`, `1.234,5 USD`), by `present`,
    `repeat`, `order`, a number claim and `table_cell` alike; the number is matched whole: a longer last group
    (`12 3456 €`, `1.234,56 €`) is another number.
    Why it matters for a score: `12 345` before `€` is the number the gold names, as before `kg` or `%`."""
    page = f"<p>{gold}{blank}{cur}</p>"
    # Expected flip: no unit dictionary, see reader.md (bare number matches Sc symbol or spaced word, not
    # glued letters `12 345USD`)
    want = not (blank == "" and cur.isalpha())
    assert set(claim_verdicts(gold, page).values()) == {want}, page
    longer = f"<p>{gold}6{blank}{cur}</p>"
    assert set(claim_verdicts(gold, longer).values()) == {False}, longer


_NRE_UNITS = [("g L", 1), ("W m", 2), ("m s", 2), ("L h", 1), ("5 g L", 1), ("mol L", 1), ("g L", 3)]
SUP = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
RAISED_FORMS = ["{u}<sup>\u2212{e}</sup>", "{u}<sup>-{e}</sup>", "{u}\u207b{g}", "{u}$^{{-{e}}}$"]


@given(st.sampled_from(_NRE_UNITS), st.sampled_from(RAISED_FORMS))
def test_a_signed_exponent_after_a_unit_word_reads_alike_plain_and_raised(unit, form):
    """A unit word with a signed exponent written plain (`g L\u22121`) and the same written raised
    (`g L<sup>\u22121</sup>`,
    `g L<sup>-1</sup>`, `g L\u207b\u00b9`, `g L$^{-1}$`) are found in each other, in every claim, whether the
    first unit is a word of several letters (`mol L`) or one letter (`g L`, `W m`); another exponent digit is
    another exponent (`g L\u22122` is not found in `g L<sup>\u22121</sup>`).
    Why it matters for a score: the exponent of a concentration or a rate is the same unit however it is
    typeset; the gold read the sign of two one-letter units as a code's and dropped it."""
    base, e = unit[0], unit[1]
    raised = form.format(u=base, e=e, g=SUP[e])
    plain = f"{base}\u2212{e}"
    assert set(claim_verdicts(plain, f"<p>{raised}</p>").values()) == {True}, (plain, raised)
    if "\u207b" in form:  # the glyph form written as the gold, the plain form the page
        assert set(claim_verdicts(raised, f"<p>{plain}</p>").values()) == {True}, (raised, plain)
    other = f"{base}\u2212{e % 9 + 1}"
    assert set(claim_verdicts(other, f"<p>{raised}</p>").values()) == {False}, (other, raised)


CHAINS = [
    "M−1 s−1",
    "J mol−1 K−1",
    "μmol m−2 s−1",
    "mol L−1 s−1",
    "M−1 cm−1",
    "kg m−1 s−1",
    "5 mg L−1 h−1",
    "M−1s−1",
    "kon (M−1s−1)",
]
CHAIN_FORMS = [
    "<sup>−{d}</sup>",
    "<sup>-{d}</sup>",
    "⁻{g}",
    "$^{{-{d}}}$",
    " $^{{-{d}}}$",
    " \\( ^{{-{d}}} \\)",
]
_EXP = re.compile(r"−(\d)")


def _raised_chain(chain: str, form: str, mask: tuple[bool, ...]) -> str:
    """The chain with the exponents the mask selects written in `form`."""
    it = iter(mask)
    return _EXP.sub(
        lambda m: form.format(d=m.group(1), g=SUP[int(m.group(1))]) if next(it) else m.group(0), chain
    )




CASED_CHAINS = CHAINS + ["5 S·m²·mol⁻¹", "0.005 88 S·m²·mol⁻¹", "W m−2 K−1"]


def _swaps(s: str) -> list[str]:
    """`s` with the case of each of its cased letters swapped, one letter at a time."""
    return [
        s[:k] + s[k].swapcase() + s[k + 1 :]
        for k, c in enumerate(s)
        if c.swapcase() != c and len(c.swapcase()) == 1 and c.swapcase().swapcase() == c
    ]


def _cased(text: str) -> schema.Present:
    return schema.Present(schema.Text(text, 0, (), True))




COLON_PAIRS = [("48", "105-9."), ("1", "2"), ("85", "1851-6."), ("7", "300"), ("12", "5"), ("13", "3")]
_NRE_TIMES = [("12", "30"), ("9", "05"), ("23", "59"), ("1", "15")]


def test_the_blank_after_a_colon_between_numbers_is_free_but_a_time_is_one_quantity():
    """The blank after a colon between two numbers is free, as after a semicolon (`48: 105-9.` and
    `48:105-9.`,
    `1: 2` and `1:2`), in every claim and a table cell, either side the gold; a changed digit fails
    and the blank
    after a comma (`1, 2`) stays exact. An hour and its two-digit minutes (`12:30`) are one time,
    one quantity:
    `12: 30` is not `12:30`.
    Why it matters for a score: a page that spaces a reference `48: 105-9.` the way the source
    prints it is the
    reference; a time is not respaced."""
    for a, b in COLON_PAIRS:
        tight, spaced = f"{a}:{b}", f"{a}: {b}"
        for gold, page in [(tight, spaced), (spaced, tight), (spaced, spaced)]:
            with witness_check(locals()):
                assert set(claim_verdicts(gold, f"<p>{page}</p>").values()) == {True}, (gold, page)
        with witness_check(locals()):
            assert set(claim_verdicts(tight, f"<p>{a}: {b}9</p>").values()) == {False}
        with witness_check(locals()):
            assert set(claim_verdicts(spaced, f"<p>{int(a) + 1}:{b}</p>").values()) == {False}
        with witness_check(locals()):
            assert set(claim_verdicts(f"{a},{b}", f"<p>{a}, {b}</p>").values()) == {False}
        with witness_check(locals()):
            assert set(claim_verdicts(f"{a}, {b}", f"<p>{a},{b}</p>").values()) == {False}
    for h, m in _NRE_TIMES:
        with witness_check(locals()):
            assert set(claim_verdicts(f"{h}:{m}", f"<p>{h}: {m}</p>").values()) == {False}, (h, m)
        with witness_check(locals()):
            assert set(claim_verdicts(f"{h}: {m}", f"<p>{h}:{m}</p>").values()) == {False}, (h, m)
        with witness_check(locals()):
            assert set(claim_verdicts(f"{h}:{m}", f"<p>{h}:{m}</p>").values()) == {True}, (h, m)


# --- test_fraction_glyph_after_word


GLYPHS = list(VULGAR_FRACTIONS)
LEADS = ["x1", "a12", "x", "Ab7", "1", "12", "x 1", ""]
FORMS = ["<sup>2</sup>", "²", "$^{2}$"]


@given(st.sampled_from(GLYPHS), st.sampled_from(LEADS))
def test_a_raised_two_after_a_fraction_glyph_is_a_script_in_every_form_and_a_plain_two_is_not(glyph, lead):
    """The superscript test on a `2` written right after `lead + glyph` passes on the `<sup>`, on the glyph
    `²` and on the maths form alike, and fails on the plain `2`, whatever stands before the glyph (a word that
    ends in digits too: `½`'s own denominator `2` does not make `x1½` another case).
    Why it matters for a score: `x1¼<sup>2</sup>` must read as `x1¼²`, whichever fraction it is."""
    p = layout_format.Format(f"{lead}{glyph}", "2", None, 0, ("sup",), ())
    for form in FORMS:
        with witness_check(locals()):
            assert passes(p, f"<p>{escaped(lead + glyph)}{form}</p>"), (lead, glyph, form)
    assert not passes(p, f"<p>{escaped(lead + glyph)}2</p>"), (lead, glyph)


# --- test_doc_contradictions
def reads(gold: str, page: str) -> bool:
    return passes(
        schema.Present(schema.Text(gold, 0)),
        page if page.startswith("<") else f"<p>{escaped(page)}</p>",
    )


NUM = st.integers(min_value=1000, max_value=999999)


def test_a_line_break_matches_the_blank_between_a_number_and_its_unit():
    """A gold `N unit` (`10 kg`, `5 m/s`, `50 W/kg`) passes on a page that writes the blank as a source line
    break; another unit across the break fails, and so does the unit in the next paragraph.
    A `<br>` inside a block is the same blank.
    Why it matters for a score: a page wrapped between a number and its unit has the same quantity."""

    @given(st.integers(1, 999), st.sampled_from([("kg", "mg"), ("m/s", "m/h"), ("W/kg", "W/g")]))
    def check(n, units):
        unit, other = units
        gold = f"{n} {unit}"
        assert reads(gold, f"<p>{n}\n{unit}</p>"), gold
        assert not reads(gold, f"<p>{n}\n{other}</p>"), gold
        assert not reads(gold, f"<p>{n}</p><p>{unit}</p>"), gold
        assert reads(gold, f"<p>{n}<br>{unit}</p>"), gold  # an in-block <br> is one blank

    check()


def test_a_break_between_two_numbers_is_the_gold_blank():
    """A gold that writes two numbers with a blank (`AB 12 14 CD`) passes on a page that puts a
    paragraph, a list
    item, a div, a `<br>` or a source newline between them, for a _dc_present claim and for the `before`
    and `after`
    texts of an order claim; a gold that writes them glued (`AB 1214 CD`) and a page whose second number has
    another digit fail.
    Why it matters for a score: a page that sets two numbers of one line in separate paragraphs reads as the
    gold reads; a break is a blank, as it is for any other neighbor."""
    seps = ("</p><p>", "<br>", "\n", "</div><div>", "</li><li>")

    @given(st.integers(1, 999999), st.integers(1, 999999))
    def check(a, b):
        # `12 500` is one grouped number, which a paragraph break must not join: not a group-shaped pair
        assume(not (len(str(a)) <= 3 and len(str(b)) == 3))
        # two single digits spaced by a blank are a comb (rule `comb_runs`: `1 1` is also `11`), not
        # two numbers
        assume(not (a < 10 and b < 10))
        gold = f"AB {a} {b} CD"
        for sep in seps:
            page = (
                f"<p>AB {a}{sep}{b} CD</p>"
                if sep not in ("</p><p>", "</div><div>", "</li><li>")
                else (
                    {
                        "</p><p>": f"<p>AB {a}</p><p>{b} CD</p>",
                        "</div><div>": f"<div>AB {a}</div><div>{b} CD</div>",
                        "</li><li>": f"<ul><li>AB {a}</li><li>{b} CD</li></ul>",
                    }[sep]
                )
            )
            with chain.page_run():
                assert reads(gold, page), (gold, page)
                assert passes(text_claims.Order(f"AB {a} {b}", "CD", 0), page), (gold, page)
                assert not reads(f"AB {a}{b} CD", page), (gold, page)
                changed = page.replace(f"{b} CD", f"{b + 1} CD")
                assert not reads(gold, changed), (gold, changed)

    check()


def test_a_break_between_a_currency_sign_and_its_number_is_the_gold_blank():
    """A gold that writes a currency sign, a blank and a number (`$ 422,091`) passes on a page that
    puts a cell
    boundary, a paragraph, a div or a list item between the sign and the number, for a present claim, for
    repeat claim counting every copy, and in an order claim; a gold that writes them glued
    (`$422,091`) passes across a cell boundary, which is free both ways, and fails across a block
    break; a page
    with another amount or another currency sign, and a `<br>` between them fail.
    Why it matters for a score: a table that sets the sign and the amount in two cells is the amount the gold
    reads; a break is a blank, as it is between two numbers."""
    shapes = (
        "<table><tr><td>{s}</td><td>{n}</td></tr></table>",
        "<p>{s}</p><p>{n}</p>",
        "<div>{s}</div><div>{n}</div>",
        "<ul><li>{s}</li><li>{n}</li></ul>",
    )

    @given(st.sampled_from("$€£¥"), st.integers(1, 9999999), st.booleans())
    def check(sign, amount, grouped):
        n = f"{amount:,}" if grouped else str(amount)
        other = "€" if sign != "€" else "$"
        gold = f"{sign} {n}"
        for shape in shapes:
            page = shape.format(s=sign, n=n)
            assert reads(gold, page), (gold, page)
            assert passes(text_claims.Order(f"{sign} {n}", "x", 0), page + "<p>x</p>"), (gold, page)
            copies = repeat.Repeat(schema.Text(gold, 0), 2)
            assert passes(copies, page + page), (gold, page)
            assert not passes(copies, page + page + page), (gold, page)
            # a glued gold finds the sign and the number across a cell seam (free both ways), not
            # across a block
            assert reads(f"{sign}{n}", page) is shape.startswith("<table>"), (gold, page)
            assert not reads(gold, shape.format(s=sign, n=f"{amount + 1:,}" if grouped else str(amount + 1)))
            assert not reads(gold, shape.format(s=other, n=n)), (gold, page)
        assert not reads(gold, f"<p>{sign}<br>{n}</p>")

    check()


def test_a_break_after_a_list_separator_between_numbers_is_the_gold_blank():
    """A gold that writes two numbers with a comma, a semicolon or a colon and a blank (`1, 2`, `1.5; 2.5`)
    passes on a page that puts a paragraph, a div, a list item or a `<br>` after the separator, for a present
    claim, for a repeat claim counting every copy, and in an order claim; a gold with no blank after
    a comma or
    a colon (`1,2`) and a page with another digit fail.
    Why it matters for a score: a page that sets the items of a list of numbers one to a paragraph
    reads as the
    gold reads; a break is a blank, as it is between two numbers with no separator."""
    shapes = (
        "<p>{a}{s}</p><p>{b}</p>",
        "<div>{a}{s}</div><div>{b}</div>",
        "<ul><li>{a}{s}</li><li>{b}</li></ul>",
        "<p>{a}{s}<br>{b}</p>",
    )

    @given(st.sampled_from(",;:"), st.integers(1, 9999), st.integers(1, 9999), st.booleans())
    def check(sep, a, b, decimal):
        a, b = (f"{a}.5", f"{b}.5") if decimal else (str(a), str(b))
        gold = f"{a}{sep} {b}"
        for shape in shapes:
            page = shape.format(a=a, s=sep, b=b)
            assert reads(gold, page), (gold, page)
            assert passes(text_claims.Order(gold, "x", 0), page + "<p>x</p>"), (gold, page)
            copies = repeat.Repeat(schema.Text(gold, 0), 2)
            assert passes(copies, page + page), (gold, page)
            assert not passes(copies, page + page + page), (gold, page)
            assert not reads(gold, shape.format(a=a, s=sep, b=f"{b}1")), (gold, page)
            if sep == ",":  # the blank after a `;` or `:` is free, whereas `,` is not
                assert not reads(f"{a}{sep}{b}", page), (gold, page)
            elif sep == ":" and not (len(b.split(".")[0]) == 2 and not decimal and int(a) < 25):
                assert reads(f"{a}{sep}{b}", page), (
                    gold,
                    page,
                )  # a time (hour:two digits) stays one quantity

    check()




# --- test_fold_steps_and_table_rules












def _fs_cell_reads(gold: str, page: str) -> bool:
    return _fs_cell_passes(_fs_cell_test(gold), _fs_rows_html([[_fs_td(page)]]))


def _fs_both_claims(gold: str, page: str) -> bool:
    """Whether a text test and a table_cell test of `gold` agree on `page`, and which verdict."""
    a, b = _fs_reads(gold, page), _fs_cell_reads(gold, page)
    assert a is b, (gold, page)
    return a


_DEC_NUMBER = st.from_regex(r"[1-9][0-9]{0,2}\.[0-9]{2}", fullmatch=True)


@settings(max_examples=12, deadline=None)
@given(_DEC_NUMBER, _DEC_NUMBER)
def test_blanks_around_a_plus_minus_sign_between_numbers_are_free(a, b):
    """`a ±b`, `a± b`, `a±b` and `a ± b` pass each other in a text test and in a table_cell test, whichever
    side is the gold; a changed digit in either number fails.
    Why it matters for a score: OCR spaces `2.14 ± 0.14` any way it likes, and the value is the same."""
    forms = [f"{a} ±{b}", f"{a}± {b}", f"{a}±{b}", f"{a} ± {b}"]
    for gold in forms:
        for page in forms:
            with witness_check(locals()):
                assert _fs_both_claims(gold, page), (gold, page)
        for changed in (f"{a}±{b[:-1]}{'0' if b[-1] != '0' else '1'}",):
            with witness_check(locals()):
                assert not _fs_both_claims(gold, changed), (gold, changed)


@settings(max_examples=12, deadline=None)
@given(st.integers(10, 99), st.integers(100, 999), st.sampled_from("-–—"))
def test_a_range_dash_with_a_blank_on_each_side_is_the_dash_with_none(a, b, dash):
    """`a - b`, `a – b` and `a-b` pass each other in a text test and in a table_cell test; a dash
    with a blank on
    one side only (`a -b`, `a- b`) is not read as the symmetric form, and a minus sign still costs the blank
    between it and its number (`−0.018` is not `− 0.018`).
    Why it matters for a score: a range of figures is the same range spaced or tight, but `a -b` is a
    negative number."""
    tight, spaced = f"{a}-{b}", f"{a} {dash} {b}"
    for gold, page in [(tight, spaced), (spaced, tight), (spaced, f"{a} - {b}")]:
        with witness_check(locals()):
            assert _fs_both_claims(gold, page), (gold, page)
    assert not _fs_both_claims(tight, f"{a} -{b}")
    assert not _fs_both_claims(spaced, f"{a} -{b}")
    assert not _fs_both_claims(f"{a} -{b}", tight)
    assert not _fs_both_claims(f"{a}-{b}", f"{a + 1}-{b}")
    assert not _fs_both_claims("−0.018", "− 0.018")
    assert not _fs_both_claims("− 0.018", "−0.018")




# --- test_number_classes_relations
ROMAN = {
    chr(0x2160 + i): letters
    for i, letters in enumerate(
        ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "L", "C", "D", "M"]
    )
}

LABEL_PAIRS = [
    ("1234", "|1|2|3|4|"),
    ("10²", "10^2"),
    ("kg^{-1}", "kg<sup>-1</sup>"),
    ("kg⁻¹", "kg<sup>-1</sup>"),
    ("λόγος", "λόγοσ"),
    ("Name¹", "Name<sup>1</sup>"),
    ("Name", "Name¹"),
    ("Name", "Name<sup>1234</sup>"),
    ("Name here", "Name ____ here"),
    ("x ≤ 5", "$x \\le 5$"),
    ("ABC", "A B C"),
    ("Name :", "Name&nbsp;:"),
    ("Name", "Vu<br>Name"),
]


def _default_ignorables() -> list[str]:
    import sys

    import regex

    return regex.findall(r"\p{Default_Ignorable_Code_Point}", "".join(map(chr, range(sys.maxunicode + 1))))


FRACTION_FORMS = [
    ("{a} {b}/{c}", "{a}{b}/{c}"),
    ('{a} {b}/{c}"', '{a}{b}/{c}"'),
    ("w {a} {b}/{c} in", "w {a}{b}/{c} in"),
    ("{a} / {b} / 19{c}{c}", "{a}{b} / {b} / 19{c}{c}"),
    ("{a} {b} / {c} {a}", "{a}{b} / {c}{a}"),
]

CARET_GOLDS = ["e^x", "e^-x", "e^2 ab", "m^-1", "x^y", "n^ab", "a^2", "2^-x", "t^12 s"]


def _caret_insertions(gold: str) -> list[str]:
    """The gold with a letter or a digit put at every place inside its caret exponent or right after the caret
    (`e^-x`: `e^q-x`, `e^-qx`, `e^-xq`, and with `7`)."""
    caret = gold.index("^")
    end = caret + 1
    while end < len(gold) and gold[end] not in " ":
        end += 1
    # (a raised digit put before the sign, `e^7-x`, is the glyph `e⁷-x`: a footnote mark glued to a
    # word and a hyphen, free,
    # as `x²-y` is; only a letter, a `<sup>` run, makes the run text there)
    return [
        gold[:i] + ch + gold[i:]
        for ch in "q7"
        for i in range(caret + 1, end + 1)
        if not (ch == "7" and i == caret + 1 and gold[i : i + 1] == "-")
    ]


PROSE_WORDS = ["d'Avaray", "Smith", "the comte", "Louis", "Kodak"]

MARK_FORMS = ["⁵", "<sup>5</sup>", "<sup>a</sup>", "^5", "<sup>†</sup>"]


def _cell(gold: str, cell: str, budget: int = 0) -> bool:
    from metamorphic.common import runners
    from omni_parse_bench.scorers.unit_tests.table_cells import TableCell

    claim = TableCell(
        cell=gold,
        relations={"left_heading": "Row"},
        max_diffs=budget,
        headings=("Col",),
        section=None,
        row_groups=(),
        shapes={},
    )
    page = f"<table><tr><th></th><th>Col</th></tr><tr><td>Row</td><td>{cell}</td></tr></table>"
    return runners.TYPES["table_cell"][1](claim, views.html(page))[0]


CODE_SHAPES = ["DL", "LD", "DLD", "LDL", "DLDL", "LDLD", "DLDLD", "LDLDL", "DLDLDL"]

CODE_RUNS = [("A", "B", "C"), ("AB", "CD", "EF"), ("ABC", "DEF", "GHI")]

CODE_DIGITS = ("9", "12", "305")


def _code_words(shape: str, letters: tuple[str, ...]) -> str:
    """A code of the shape (`D` a digit group, `L` a letter run), its runs taken in turn from `letters`."""
    runs, digits = iter(letters * 2), iter(CODE_DIGITS * 3)
    return "".join(next(digits) if ch == "D" else next(runs) for ch in shape)


RAISED_HOSTS = ["Quartile", "Total", "Nutrient Quartile"]

RAISED_GOLDS = ["2", "23", "e", "ab", "e2", "x9"]  # a plain run of digits, of letters, of both

RAISED_EXTRAS = [
    ("7{g}", "a digit before"),
    ("{g}7", "a digit after"),
    ("q{g}", "a letter before"),
    ("{g}q", "a letter after"),
]


def _raised(gold: str, html: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), f"<p>{html}</p>")


ORDINAL_FORMS = [
    "{a}",
    "{a} to {b}",
    "{a}–{b}",
    "{a}-{b}",
    "{a} – {b}",
    "the {a}–{b} day",
    "{a}, {b}",
    "{a}/{b}",
]

ORDINAL_PAIRS = [
    ("1st", "2nd"),
    ("2nd", "3rd"),
    ("3rd", "4th"),
    ("10th", "100th"),
    ("21st", "22nd"),
    ("5th", "1st"),
]

DATE_FORMS = ["{d}.{m}.{y}", "{d}/{m}/{y}", "{y}-{m}-{d}"]

EXP_UNITS = ["kg", "m", "s", "mol", "L", "mol·kg", "m s", "x 5 m", "kg m"]

EXP_GLYPHS = ["⁻¹", "⁻²", "²", "⁻³"]

WRAPPERS = ["{}", "<sub>{}</sub>", "<sup>{}</sup>", "<sub><b>{}</b></sub>"]


@given(
    st.sampled_from(
        [
            "٠١٢٣٤٥٦٧٨٩",
            "۰۱۲۳۴۵۶۷۸۹",
            "०१२३४५६७८९",
            "০১২৩৪৫৬৭৮৯",
            "០១២៣៤៥៦៧៨៩",
            "೦೧೨೩೪೫೬೭೮೯",
            "๐๑๒๓๔๕๖๗๘๙",
            "0123456789",
        ]
    ),
    st.sampled_from(["123", "507", "908"]),
)
def test_a_number_argument_is_matched_in_the_digit_script_it_is_written_in(digits, claim):
    """A number argument is one digit script, matched as spelled: it passes on its own spelling and
    fails on the same number in the ASCII digits or in another script, and the loader refuses a
    claim that mixes two scripts.
    Why it matters for a score: `int("٣")` is 3, so a value comparison would credit a page that
    writes another script's digits for the gold's (principle P11); 413 gold number arguments are
    native digits."""
    own = "".join(digits[int(c)] for c in claim)
    assert number_claims.number(own) is not None and _nc_number(own, para(own))
    for other in ["0123456789", "٠١٢٣٤٥٦٧٨٩", "०१२३४५६७८९"]:
        spelled = "".join(other[int(c)] for c in claim)
        if spelled != own:
            with witness_check(locals()):
                assert not _nc_number(own, para(spelled)), (own, spelled)
    assert number_claims.number(own[0] + "٣" if digits != "٠١٢٣٤٥٦٧٨٩" else own[0] + "3") is None


@given(st.sampled_from(["、", "､", "﹑"]), st.integers(min_value=1, max_value=4))
def test_an_ideographic_comma_is_a_thousands_comma_before_exactly_three_digits(glyph, count):
    """An ideographic `、`, a half-width `､` or a small ideographic `﹑` comma between two digits is
    its own mark between two digits, whatever the digit count (`1、234` is not `1,234`), in a text claim and a
    number claim (law: Script punctuation equals its Latin counterpart at folded and differs at cased).
    Why it matters for a score: a model that writes the comma of a CJK page copied the number;
    but a list `1、2` is two items, and folding it would credit the wrong text."""
    tail = "1234"[:count]
    assert _nc_present(f"1,{tail}", para(f"1{glyph}{tail}")) is False
    assert _nc_present(f"1{glyph}{tail}", para(f"1,{tail}")) is False
    assert not _nc_number("1,234", para(f"1{glyph}234"))
    # (the tokens read it so too, as the real string `6 楼 613、614 室` shows: the
    # covered-by-its-tokens check of
    # test_reader folds the written side the same way)
    from omni_parse_bench.reading import reader

    read = "".join(t.text for t in reader.tokenize(f"6 楼 61{glyph}{tail} 室"))
    assert f"61,{tail}" not in read, read




def test_a_changed_letter_of_a_digit_letter_code_is_never_free():
    """A code (`9A1B`, `A1B2`, `305ABC12DEF`) is read letter by letter: a letter of it changed to
    another letter fails at
    budget 0, wherever its run sits (the start, a middle run, the end), and so does a middle run
    written in the other case; the
    code against itself passes. Only the final run of a documented unit after a number folds (`775
    nm` is `775 NM`).
    Why it matters for a score: letters glued after a number are exact (chain.md, "Units are exact,
    letter by letter"); a unit
    fold that took its tail from the end of the token let a middle run of a code take the final
    run's letters (`9A1B` was found in
    `9q1B`)."""
    for shape in CODE_SHAPES:
        for letters in CODE_RUNS:
            code = _code_words(shape, letters)
            with witness_check(locals()):
                assert _nc_present(code, para(code)), code
            for i, ch in enumerate(code):
                if not ch.isalpha():
                    continue
                for other in ("q", "z", "Q", "X"):
                    if other.lower() == ch.lower():
                        continue
                    changed = code[:i] + other + code[i + 1 :]
                    with witness_check(locals()):
                        assert not _nc_present(code, para(changed)), (code, changed)
                    with witness_check(locals()):
                        assert not _nc_present(changed, para(code)), (changed, code)
                    with witness_check(locals()):
                        assert not _nc_present(f"Dept. {code}, 34", para(f"Dept. {changed}, 34")), (
                            code,
                            changed,
                        )
    # a spaced unit is a word that folds at Words; a glued one joins the number and keeps its case
    assert _nc_present("775 nm", para("775 NM")) and not _nc_present("10nm", para("10NM"))


def test_an_ordinal_suffix_folds_in_a_range_and_a_glued_unit_stays_exact():
    """A gold with ordinals (`10th`, `10th–100th`, `the 3rd-4th day`) is found, at budget 0, in the
    page written in
    upper, lower or swapped case; a glued unit that is no ordinal stays exact (`10nm–20nm` is not
    `10NM–20NM`).
    Why it matters for a score: an ordinal suffix is a word's letters whatever the case
    (present-number.md, `num-ordinal`);
    `10th–100th` read the second suffix as the unit `TH`, exact, and failed on `10TH–100TH`."""
    for form in ORDINAL_FORMS:
        for a, b in ORDINAL_PAIRS:
            gold = form.format(a=a, b=b)
            for change in (str.upper, str.lower, str.swapcase):
                changed = change(gold)
                # Expected flip: a 1-3 letter run after a number keeps its case (1-3 letter run after a number
                # keeps its case at Words)
                if changed != gold:
                    with witness_check(locals()):
                        assert not _nc_present(gold, para(changed)), (gold, change.__name__)
                else:
                    with witness_check(locals()):
                        assert _nc_present(gold, para(changed)), (gold, change.__name__)
    for gold in ("10nm", "10nm–20nm", "10nm-20nm", "5kg–10kg"):
        # Expected flip: a 1-3 letter run after a number keeps its case
        with witness_check(locals()):
            assert not _nc_present(gold, para(gold.upper())), gold


def test_a_code_after_a_date_folds_as_after_a_number():
    """`13.02.1999 all` is found in `13.02.1999 ALL` as `5 all` is in `5 ALL`: what follows a date
    folds as what follows
    a number does.
    Why it matters for a score: the date path read the code as an exact unit, so a page in
    capitals lost the line."""
    for form in DATE_FORMS:
        date = form.format(d="13", m="02", y="1999")
        for word in ("all", "usd", "try", "more"):
            for gold_w, page_w in ((word, word.upper()), (word.upper(), word)):
                after_number = _nc_present(f"5 {gold_w}", para(f"5 {page_w}"))
                after_date = _nc_present(f"{date} {gold_w}", para(f"{date} {page_w}"))
                with witness_check(locals()):
                    assert after_date == after_number, (date, gold_w, page_w)
                # a spaced word folds at Words, whatever its length
                with witness_check(locals()):
                    assert after_date is True, (date, gold_w, page_w)


def test_a_word_after_a_degree_sign_and_a_blank_is_a_word():
    """A word after `45\u00b0 ` is a word, found in either case (`45\u00b0 Min` is `45\u00b0 min`);
    glued `45\u00b0C` stays exact.
    Why it matters for a score: a blank is granted between a number and its unit alone
    (chain.md), so `min` was read as a unit."""
    for word in ("min", "max", "north", "C", "F", "Fahrenheit"):
        for a, b in ((word, word.upper()), (word.upper(), word), (word.capitalize(), word.lower())):
            with witness_check(locals()):
                assert _nc_present(f"45° {a}", para(f"45° {b}")), (a, b)
    # Expected flip: a 1-3 letter run after a number keeps its case
    assert not _nc_present("45°C", para("45°c"))


@given(st.sampled_from(EXP_UNITS), st.sampled_from(EXP_GLYPHS), st.sampled_from(WRAPPERS))
def test_a_glyph_exponent_reads_the_same_bare_or_inside_a_raised_or_lowered_run(unit, exp, wrapper):
    """A unit with a superscript-glyph exponent (`kg⁻¹`) is found in the page that writes it inside
    a `<sub>`, `<sup>` or both marks, as in the page that writes it bare (the sign is never read
    twice), and not in the page whose exponent differs.
    Why it matters for a score: a page that sets whole words in a lowered run (every word marked)
    changed no verdict of any other test, and read `kg⁻¹` as `kg--1`."""
    gold = f"{unit}{exp}"
    assert _nc_present(gold, f"<p>{wrapper.format(gold)}</p>"), (gold, wrapper)
    for other in EXP_GLYPHS:
        if other != exp:
            with witness_check(locals()):
                assert not _nc_present(gold, f"<p>{wrapper.format(unit + other)}</p>"), (gold, other, wrapper)
    # a number before the unit and a word after it, all inside the run (num-raised-lowered: a
    # lowered digit is the same text)
    for lead in ("0.010 ", "5.5 ", ""):
        with witness_check(locals()):
            assert _nc_present(f"{lead}{gold} z", f"<p>{wrapper.format(f'{lead}{gold} z')}</p>"), (
                lead,
                gold,
                wrapper,
            )
        with witness_check(locals()):
            assert _nc_present(f"z {lead}{gold}", f"<p>{wrapper.format(f'z {lead}{gold}')}</p>"), (
                lead,
                gold,
                wrapper,
            )


# --- test_reader_uniform




OPERATOR_PAIRS = [
    ("Cannabis (n=22464)", "Cannabis (n = 22464)"),
    ("n=5", "n = 5"),
    ("a=5", "a = 5"),
    ("60+ 5432", "60 + 5432"),
    ("60+5432", "60 + 5432"),
    ("x<3", "x < 3"),
    ("kg=40", "kg = 40"),
]




@given(
    st.sampled_from(["-5", "-4.8", "12 500", "3 000 000", "7"]),
    st.sampled_from(["−", "–", "—", "-"]),
    st.sampled_from([" ", " ", " "]),
)
def test_repeat_counts_a_number_across_the_dash_and_space_forms(number, dash, space):
    """`repeat` counts a number the same whichever minus (U+2212, en dash, em dash, hyphen) and
    whichever group space (space, no-break, narrow no-break) the page writes: the typography fold of
    the reader, not a table of its own.
    Why it matters for a score: one fold for every claim type."""
    from omni_parse_bench.scorers.unit_tests import repeat as repeat_mod
    from omni_parse_bench.scorers.unit_tests import schema

    page = number.replace("-", dash).replace(" ", space)
    # a narrow space joins the digits (one number), a blank ends the run (two numbers): the claim is written
    # with the same kind of space as the page (laws: narrow space between digits)
    written = number.replace(" ", "\u2009") if space == "\u202f" else number
    claim = repeat_mod.Repeat(schema.Number(written), 1)
    assert (
        repeat_mod.repeat(claim, views.html(f"<p>{page}</p>"))[0]
        and repeat_mod.repeat(claim, views.html(f"<p>{written}</p>"))[0]
    ), (number, page)


@given(st.integers(1, 9999), st.sampled_from(["nm", "nM"]), st.booleans())
def test_an_all_caps_unit_reads_as_every_member_of_its_case_fold_set_and_a_mixed_case_one_as_itself(
    n, unit, struck
):
    """A positive claim with the spaced unit `nm` or `nM` passes on the page's `NM` and on the other case:
    a spaced run is an ordinary word whose case folds at Words, and the gold's `mm` never meets `NM`;
    glued to the number, the letters join it and keep their case.
    Why it matters for a score: a spaced unit has no case to compare; a glued one is part of its number."""
    extra = "<del>old</del> " if struck else ""
    other = "nM" if unit == "nm" else "nm"

    def present(gold, page):
        return runners.run("present", _ru_parse("present", {"content": _ru_a(gold)}), views.html(page))[0]

    with witness_check(locals()):
        assert present(f"{n} {unit}", f"<p>{extra}{n} NM</p>"), (n, unit)
    with witness_check(locals()):
        assert runners.run(
            "table_cell",
            _ru_parse("table_cell", {"cell": _ru_a(f"{n} {unit}")}),
            views.html(f"<table><tr><td>{n} NM</td></tr></table>"),
        )[0], (n, unit)
    assert present(f"{n} {unit}", f"<p>{n} {other}</p>")
    assert not present(f"{n} mm", f"<p>{n} NM</p>")
    assert not present(f"{n}{unit}", f"<p>{extra}{n}NM</p>")  # glued, the case is the number's


@pytest.mark.explain
@given(
    st.sampled_from(["I", "x", "go", "q", "Tab", "pH", "R"]),
    st.integers(1, 999),
    st.sampled_from(["-", "\u2212"]),
)
def test_a_minus_after_a_blank_is_a_sign_never_dropped_by_the_letters_before_it(word, n, minus):
    """The gold `I -5` is found on `I -5` and fails on `I5`, `I 5` and `I-5` as it does at any other
    spacing of the
    letter, sign and digit; adding the digits' sign is never free.
    Why it matters for a score: a dropped sign is a wrong number (`I -5` for `I5`)."""
    gold = f"{word} {minus}{n}"

    def passes_on(page: str) -> bool:
        return runners.run(
            "present", _ru_parse("present", {"content": _ru_a(gold)}), views.html(f"<p>{page}</p>")
        )[0]

    assert passes_on(gold)
    for page in (f"{word}{n}", f"{word} {n}"):
        with witness_check(locals()):
            assert not passes_on(page), (gold, page)

    assert not _says_what_it_recorded(["text-sign-after-blank-dropped", "text-sign-after-blank-word"])
    for page in ("x-4\u03b2", "m\u00b2-4\u03b2", "a-4\u03b2", "1-4\u03b2"):
        assert not passes(schema.Present(schema.Text("-4\u03b2", 0)), f"<p>{page}</p>"), page
    for page in ("x -4\u03b2", "(a)-4\u03b2"):
        assert passes(schema.Present(schema.Text("\u22124\u03b2", 0)), f"<p>{page}</p>"), page


@given(st.integers(1, 9), st.integers(2, 9), st.integers(1, 9))
def test_a_case_fraction_and_a_typed_signed_exponent_are_what_they_spell(a, b, n):
    """`\\frac{a}{b}` is found in `a/b`, `<sup>a</sup>/<sub>b</sub>` and the glyph case fraction,
    and not in another
    fraction; `x^{-n}` is found in `x^-n`, `x⁻ⁿ` (digits) and `x<sup>-n</sup>`, and not in another
    exponent.
    Why it matters for a score: ½ = 1/2 = 1⁄2 = `\\frac{1}{2}` extends to the case form, and
    `m^-1` is `m⁻¹`."""
    sup, sub = (
        str.maketrans("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"),
        str.maketrans("0123456789", "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"),
    )

    def found(tex, page):
        return text_claims.found(schema.Latex(tex), views.html(f"<p>{page}</p>"))[0]

    def fractions(num, den):
        return (
            f"{num}/{den}",
            f"<sup>{num}</sup>/<sub>{den}</sub>",
            f"{num}".translate(sup) + "/" + f"{den}".translate(sub),
        )

    frac = rf"\frac{{{a}}}{{{b}}}"
    for page, other in zip(fractions(a, b), fractions(a, b % 9 + 1), strict=True):
        with witness_check(locals()):
            assert found(frac, page), (frac, page)
        with witness_check(locals()):
            assert not found(frac, other), (frac, other)
    exp = rf"x^{{-{n}}}"
    pages = lambda k: (f"x^-{k}", f"x<sup>-{k}</sup>", "x\u207b" + f"{k}".translate(sup))
    for page, other in zip(pages(n), pages(n % 9 + 1), strict=True):
        with witness_check(locals()):
            assert found(exp, page), (exp, page)
        with witness_check(locals()):
            assert not found(exp, other), (exp, other)


@given(
    st.sampled_from(["", "a", "Total", "x"]),
    st.sampled_from([("¹/₄", "1/4"), ("³/₄", "3/4"), ("<sup>1</sup>/<sub>4</sub>", "1/4")]),
)
def test_a_case_fraction_is_one_whatever_stands_before_it(before, pair):
    """A raised numerator, a `/` and a lowered denominator is the fraction its number says, found by
    `present`, `order` and `list_markers`... as `¼` is, after a word as at the start of a text:
    `1/4` is found in `a¹/₄`; a raised numerator over a plain denominator (`x²/y`,
    `m<sup>2</sup>/s`) is no fraction.
    Why it matters for a score: a fraction written in the glued form is not another number when a
    letter stands before it."""
    glyph, plain = pair
    page = f"{before}{glyph}"
    assert runners.run(
        "present", _ru_parse("present", {"content": _ru_a(plain)}), views.html(f"<p>{page}</p>")
    )[0], (
        plain,
        page,
    )
    assert runners.run(
        "present",
        _ru_parse("present", {"content": _ru_a(glyph if "<" not in glyph else plain)}),
        views.html(f"<p>{page}</p>"),
    )[0], (glyph, page)
    assert not runners.run(
        "present", _ru_parse("present", {"content": _ru_a("1/4")}), views.html(f"<p>{before}x²/y</p>")
    )[0]
    assert not runners.run(
        "present",
        _ru_parse("present", {"content": _ru_a("2/4")}),
        views.html(f"<p>{before}m<sup>2</sup>/s</p>"),
    )[0]




@given(st.sampled_from(OPERATOR_PAIRS), st.booleans())
def test_a_blank_beside_an_operator_before_a_number_is_free_in_present_and_in_a_cell(pair, reverse):
    """`n=22464` is found in `n = 22464` and the reverse, `60+ 5432` in `60 + 5432`, in `present`
    and in a `table_cell` value; the blank between a word and a number (`Total 40`, `Total40`) is
    not free.
    Why it matters for a score: a blank beside an operator sign is typography (laws
    `space_charged_words`, `operator_blanks`); a page that spaces its equals sign is the same
    text."""
    gold, page = pair[::-1] if reverse else pair
    for kind, params, shell in (
        ("present", _ru_parse("present", {"content": _ru_a(gold)}), "<p>{}</p>"),
        ("table_cell", _ru_parse("table_cell", {"cell": _ru_a(gold)}), "<table><tr><td>{}</td></tr></table>"),
    ):
        with witness_check(locals()):
            assert runners.run(kind, params, views.html(shell.format(page)))[0], (kind, gold, page)
    for kind, params, shell in (
        ("present", _ru_parse("present", {"content": _ru_a("Total 40")}), "<p>{}</p>"),
        (
            "table_cell",
            _ru_parse("table_cell", {"cell": _ru_a("Total 40")}),
            "<table><tr><td>{}</td></tr></table>",
        ),
    ):
        with witness_check(locals()):
            assert not runners.run(kind, params, views.html(shell.format("Total40")))[0], kind


# --- test_release_defects
def _rd_region(text: str, page: str) -> bool:
    return passes(schema.Present(schema.Text(text, 0)), page)


def _rd_present(gold: str, page: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), f"<p>{page}</p>")


FRACTIONS = st.sampled_from([("¼", "1/4"), ("½", "1/2"), ("¾", "3/4"), ("⅓", "1/3"), ("⅛", "1/8")])

WHOLES = st.sampled_from(["1974", "12", "7", "250"])

HYPHENS = st.sampled_from(["-", "–"])

GAPS = st.sampled_from(["{h}", " {h} ", "{h} "])


def _rd_repeated(content, count: int, page: str) -> bool:
    return passes(repeat.Repeat(content, count), page)


@given(WHOLES, FRACTIONS, HYPHENS, GAPS, st.booleans())
def test_a_fraction_after_a_hyphen_is_read_as_after_a_hyphen_between_numbers(
    whole, fraction, hyphen, gap, glyph_in_gold
):
    """A text test that writes a number, a hyphen glued to it and a fraction (`1974-¾`) passes the
    page that writes the fraction
    as digits (`1974-3/4`, `1974 - 3/4`, `1974- 3/4`), and the test written with digits passes the
    page that writes the glyph, as the hyphen between two
    whole numbers (`1974-5`) is read.
    Why it matters for a score: a hyphen after a digit is the separator of a range or a date,
    never the sign of the fraction after it."""
    glyph, digits = fraction
    glued = f"{whole}{hyphen}"
    gold = glued + (glyph if glyph_in_gold else digits)
    page = whole + gap.format(h=hyphen) + (digits if glyph_in_gold else glyph)
    assert _rd_present(gold, glued + (glyph if glyph_in_gold else digits)), gold
    assert _rd_present(gold, page), (gold, page)
    assert _rd_present(gold, glued + (digits if glyph_in_gold else glyph)), (gold, glued)


@given(WHOLES, FRACTIONS, HYPHENS, st.integers(0, 2))
def test_a_fraction_after_a_hyphen_is_no_other_quantity(whole, fraction, hyphen, how):
    """The same test fails the page with another fraction, another whole number, and the page that
    leaves the hyphen out.
    Why it matters for a score: reading the hyphen as a separator must not make a different quantity equal."""
    glyph, digits = fraction
    other = "7/8" if digits != "7/8" else "1/8"
    gold = f"{whole}{hyphen}{glyph}"
    page = {0: f"{whole}{hyphen}{other}", 1: f"{int(whole) + 1}{hyphen}{digits}", 2: f"{whole} {digits}"}[how]
    assert not _rd_present(gold, page), (gold, page)


@given(
    st.sampled_from(["J-1", "K-1", "W-1", "m-3"]),
    st.sampled_from(["a2", "B7", "x12", "Q3"]),
    st.sampled_from(["2", "12"]),
)
def test_a_code_before_a_unit_exponent_label_never_lends_it_its_digits(label, code, number):
    """A text test of a label that ends in a unit with its exponent (`J-1`) passes the page that
    writes a code of a letter and digits (`a2`, `B7`) before it, as it passes the page without the
    code; with a plain number before it (`2 J-1`) the two are one quantity and the label alone is
    not found.
    Why it matters for a score: `a2` is one token (law `field_number`); its digits are no number
    of a quantity."""
    claim = schema.Present(schema.Text(label, 0))
    assert passes(claim, f"<p>{label}</p>")
    assert passes(claim, f"<p>{code} {label}</p>"), code
    # a window of letters inside a quantity is found like `kg` in `5 kg`
    assert passes(claim, f"<p>{number} {label}</p>"), number
    assert not passes(schema.Present(schema.Text("-1", 0)), f"<p>{number} {label}</p>"), number


@given(
    st.sampled_from(["ppm", "nm", "ms", "kg", "mg", "Hz"]),
    st.sampled_from(["-", "+", "\u00b1", "\u2212"]),
    st.integers(1, 999),
    st.sampled_from([str.upper, str.capitalize, lambda u: u]),
    st.booleans(),
)
def test_a_sign_before_a_number_does_not_change_how_its_unit_reads_in_another_case(
    unit, sign, number, case, flip
):
    """A text test of `<sign><number><unit>` (the unit glued) gets the verdict on the page that
    writes the unit in another case that the same test without the sign gets, and fails when a digit
    changes, whichever of the two is the gold and the page.
    Why it matters for a score: `-5ppm` and `5ppm` are quantities with a unit alike (chain.md,
    "Units are exact, letter by letter"); a sign is no reason for the letters to be read
    otherwise."""
    gold, page = (f"x {number}{unit}", f"x {number}{case(unit)}")
    if flip:
        gold, page = page, gold
    signed = (gold.replace("x ", f"x {sign}", 1), page.replace("x ", f"x {sign}", 1))
    assert passes(schema.Present(schema.Text(signed[0], 0)), f"<p>{signed[1]}</p>") == passes(
        schema.Present(schema.Text(gold, 0)), f"<p>{page}</p>"
    ), (signed, gold, page)
    other = signed[1].replace(str(number), str(number + 1), 1)
    assert not passes(schema.Present(schema.Text(signed[0], 0)), f"<p>{other}</p>"), (signed, other)


@pytest.mark.parametrize("unit", ["pcr", "nm", "kg", "uk", "ml"])
def test_number_adjacent_unit_letters_are_exact_while_spaced_units_fold_case(unit):
    """Glued units stay case-exact even beside unspaced scripts and at any budget, while spaced units fold
    case (`chain.md`)."""
    for gold, output in (("40°C上昇", "40°c上昇"), ("40°c上昇", "40°C上昇")):
        assert unit_case_is_exact(gold)
        assert not passes(schema.Present(schema.Text(gold, 0)), f"<p>{output}</p>")
    for gold, output in (("7kg", "7kG"), ("7kG", "7kg")):
        for k in range(4):
            assert not passes(schema.Present(schema.Text(gold, k)), f"<p>{output}</p>")
    for gold, output in (("7 kg", "7 kG"), ("7 kG", "7 kg")):
        assert passes(schema.Present(schema.Text(gold, 0)), f"<p>{output}</p>")

    other = "w" if unit != "w" else "v"
    numbers = ["2", "12", "2020", "3.5", "-4"]
    forms = ["<p>{}</p>", "<p>Table {}</p>", "<table><tr><td>Row {}</td></tr></table>"]
    for n in numbers:
        for form in forms:
            gold = f"{n} {unit}"
            assert passes(schema.Present(schema.Text(gold, 0)), form.format(f"{n} {unit}"))
            assert passes(schema.Present(schema.Text(gold, 0)), form.format(f"{n} {unit.upper()}"))
            assert not passes(schema.Present(schema.Text(gold, 0)), form.format(f"{n} {other}"))
            assert passes(
                schema.Present(schema.Text(f"{gold} more", 0)),
                form.format(f"{n} {unit.upper()} more"),
            )


@pytest.mark.parametrize(
    "text",
    [
        "68,550 원",
        "68,550원",
        "원 68,550",
        "원68,550",
        "-100 원",
        "+50 원",
        "12.5 원",
    ],
)
def test_hangul_currency_matches_equally_in_nfc_and_nfd(text):
    """Korean won currency (`원`, U+C6D0) composed (NFC) and decomposed into 3 Jamo code points (NFD)
    tokenizes identically as a single `Qty` and grades identically in `present` on either side.
    Why it matters for a score: the `unicode_nfd` probe flipped 6 MinerU2.5-Pro and 7 dots.mocr tests
    because currency scanning ran on raw NFD before NFC composition."""
    import unicodedata

    from omni_parse_bench.reading import reader

    nfc = unicodedata.normalize("NFC", text)
    nfd = unicodedata.normalize("NFD", text)
    assert nfc != nfd
    tc = reader.tokenize(nfc)
    td = reader.tokenize(nfd)
    assert [(t.cls, t.canon, t.sign_after) for t in tc] == [
        (t.cls, t.canon, t.sign_after) for t in td
    ]
    assert len(tc) == 1 and tc[0].cls.value == "Qty"
    assert passes(schema.Present(schema.Text(nfc, 0)), f"<p>{nfd}</p>")
    assert passes(schema.Present(schema.Text(nfd, 0)), f"<p>{nfc}</p>")
