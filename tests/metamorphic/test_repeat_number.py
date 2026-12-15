"""Relations of repeat tests with a number arg: the count is exact (M34a), a number written with other
separators or with a digit glued on is no copy (M34b, M34c), what `present` ignores around a number leaves the
count alone (M34d), a decimal is no copy where more of its digits follow (M34e) or with a zero added or
dropped (M34f), a group of digits is not counted across a cell, paragraph or space (M34g), a copy `repeat`
counts is one `present` finds (M35), and the same holds for the loaded tests (M34a)."""

import random
import re

import pytest
from hypothesis import assume, example, given
from hypothesis import strategies as st
from metamorphic.test_numbers import one_digit_glued, one_separator_changed

from metamorphic.common import HOLDS, REPEAT_NUMBER, escaped, more_evidence, passes, relation
from omni_parse_bench.reading import views

from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import numbers as number_claims
from omni_parse_bench.scorers.unit_tests import text_claims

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


@relation(HOLDS)
@given(numbers(), st.integers(1, 4), st.randoms(use_true_random=False))
def test_a_number_repeat_test_needs_exactly_its_count(gold, n, rnd):
    """A repeat test of a number, n copies expected, passes on a page with its number written n times, and
    fails with n + 1 or n - 1 copies. [M34a]
    Why it matters for a score: the count of a repeated number (a total, a dose, a value in several cells)
    is what a merged or invented cell changes; M5 states the same for text."""
    # Given a repeat test of n for a number; When the page writes it n times, among filler; Then it passes
    r = repeat.Repeat(text_claims.Number(gold), n)
    assert passes(r, page([gold] * n, rnd))
    # When it writes it n + 1 or n - 1 times; Then it fails
    assert not passes(r, page([gold] * (n + 1), rnd))
    assert not passes(r, page([gold] * (n - 1), rnd))


@relation(HOLDS)
@given(numbers(), st.integers(1, 3), st.integers(1, 3), st.data(), st.randoms(use_true_random=False))
def test_a_number_written_with_other_separators_is_not_a_copy(gold, k, j, data, rnd):
    """A repeat test of a number, k copies expected, passes on a page with k copies as written and j more
    written with one separator (`,`, `.` or a space) dropped, swapped or added between two digits, and fails
    when it expects k + j (`1,240` does not count `1240`, `1.240`, `1 240` or `1,2,40`). [M34b]
    Why it matters for a score: a model that reprints a figure with other punctuation has not copied it."""
    # Given k copies as written; When j others are written with a changed separator; Then only the k count
    assume(one_separator_changed(gold))  # a single digit has no separator to change
    others = data.draw(st.lists(st.sampled_from(one_separator_changed(gold)), min_size=j, max_size=j))
    pg = page([gold] * k + others, rnd)
    assert passes(repeat.Repeat(text_claims.Number(gold), k), pg), (gold, others)
    assert not passes(repeat.Repeat(text_claims.Number(gold), k + j), pg), (gold, others)


@relation(HOLDS)
@given(numbers(), st.integers(1, 3), st.integers(1, 3), st.data(), st.randoms(use_true_random=False))
def test_a_number_with_a_digit_glued_on_is_not_a_copy(gold, k, j, data, rnd):
    """A repeat test of a number, k copies expected, passes on a page with k copies and j more with a digit
    glued before or after the number's digits, and fails when it expects k + j (`1,240` does not count
    `91,240` or `1,2409`). [M34c]
    Why it matters for a score: a figure with a digit added or run into its neighbor is another figure."""
    # Given k copies; When j others have a digit glued on; Then only the k count
    others = data.draw(st.lists(st.sampled_from(one_digit_glued(gold)), min_size=j, max_size=j))
    pg = page([gold] * k + others, rnd)
    assert passes(repeat.Repeat(text_claims.Number(gold), k), pg), (gold, others)
    assert not passes(repeat.Repeat(text_claims.Number(gold), k + j), pg), (gold, others)


@relation(HOLDS)
@given(st.integers(1, 999), st.integers(1, 9999), st.integers(1, 3), st.randoms(use_true_random=False))
def test_a_decimal_with_a_trailing_zero_added_or_dropped_is_not_a_copy(whole, frac, k, rnd):
    """A repeat test of a decimal number (`8.455`, `0.50`), k copies expected, passes on a page with k copies
    and others with a zero added to or dropped from the end of its decimals (`8.455` has `8.4550` and
    `8.45500`, `0.50` has `0.500` and `0.5`), and fails when it expects one more. [M34f]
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
    assert passes(repeat.Repeat(text_claims.Number(gold), k), pg), (gold, others)
    assert not passes(repeat.Repeat(text_claims.Number(gold), k + 1), pg), (gold, others)


# A currency sign binds into the Quantity (qty_atomic, docs/scoring/chain.md:33), so `$1` is one
# Quantity and no copy of the Number `1`: the currency wrappings are not in this list (the next test
# pins them).
WRAPS = ["{}", "({})", "{}.", "{},", "{}, then", "see {}", "{}. Next", " {} "]


@relation(HOLDS)
@given(numbers(), st.lists(st.sampled_from(WRAPS), min_size=1, max_size=4), st.randoms(use_true_random=False))
def test_what_present_ignores_around_a_number_leaves_the_count_alone(gold, wraps, rnd):
    """A repeat test of a number passes on a page with as many copies as it expects, each written plain, in
    parentheses, after a currency sign, before a full stop or a comma, or in a sentence, and fails with one
    more. [M34d]
    Why it matters for a score: a copy in a sentence or a cell with a currency sign or parentheses is a copy
    (`present` finds it there), and counting it differently would let a test pass where `present` fails."""
    # Given a repeat test of n; When each copy is written in one of the wrappings; Then it passes
    n = len(wraps)
    items = [w.format(gold) for w in wraps]
    r = repeat.Repeat(text_claims.Number(gold), n)
    assert passes(r, page(items, rnd)), items
    # When one copy more is written; Then it fails
    assert not passes(r, page([*items, gold], rnd)), items


@relation(HOLDS)
@given(numbers(), st.sampled_from(["${}", "€{}"]), st.randoms(use_true_random=False))
def test_a_number_after_a_currency_sign_is_one_quantity_and_its_number_part_is_a_copy(gold, wrap, rnd):
    """A repeat test of a number with no currency sign of its own counts a copy written after one (`$1` is one
    Quantity whose number part is the Number `1`, rule `number_in_qty`), as `present` finds it, and counts the
    plain copies beside it. [M240]
    Why it matters for a score: as for M34d, repeat counts the places `present` finds, so a figure
    printed with
    its currency sign is a copy of the figure (docs/scoring/present-number.md)."""
    assume(not any(c in gold for c in "$€"))
    # Given a number written plain once and after a currency sign once; Then both copies count for a
    # bare number
    # (or one in parentheses), only the plain one for a gold with a sign, a percent sign or a unit
    counted = 2 if gold.startswith("(") or re.fullmatch(r"\(?\d[\d.,\s\u202f\u2009]*", gold) else 1
    pg = page([gold, wrap.format(gold)], rnd)
    assert passes(repeat.Repeat(text_claims.Number(gold), counted), pg), gold
    assert not passes(repeat.Repeat(text_claims.Number(gold), counted + 1), pg), gold


@relation(HOLDS)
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
    where a `,` and digits follow (`12.5,77`) those two count too, as `present` finds the number there. [M34e]
    Why it matters for a score: as for M20, '12.5' cut out of '12.5.7' is a different number; the chain reads
    `12.5.7` as one Quantity, but `12.5,77` as the Quantity 12.5, a comma and 77, so repeat (the places
    `present` finds, non-overlapping) counts it."""
    # Given k copies, some with clean tails (`12.5.`, `12.5, then`); When others have a point or comma, digits
    tails = ([".", ", then", ""] * 2)[:k]
    pg = page([f"{gold}{t}" for t in tails] + [f"{gold}{sep}{d}", f"{gold}{sep}{d}{d}"], rnd)
    # Then the copies `present` finds count: only the k, but for a comma the two with digits after it as well
    counted = k + (2 if sep == "," else 0)
    assert passes(repeat.Repeat(text_claims.Number(gold), counted), pg), pg
    assert not passes(repeat.Repeat(text_claims.Number(gold), counted + 1), pg), pg


@pytest.mark.skipif(not REPEAT_NUMBER, reason="no number-repeat test in this set of tests")
@more_evidence(pool="repeat number")
@given(st.sampled_from(REPEAT_NUMBER or [None]), st.randoms(use_true_random=False))
def test_a_loaded_number_repeat_test_needs_exactly_its_count(t, rnd):
    """The same holds for each loaded repeat test with a number and its own number and count. [M34a]
    Why it matters for a score: as for M34a, on the numbers the tests really hold."""
    # Given a loaded repeat test with a number; When its number is written exactly its count of times, or one
    # more or fewer
    # Then it passes, then fails twice
    p = t.params
    n, c = p.content.number, p.expected_count
    assert passes(p, page([n] * c, rnd))
    assert not passes(p, page([n] * (c + 1), rnd))
    assert not passes(p, page([n] * (c - 1), rnd))


@relation(HOLDS)
@given(st.integers(1, 999), st.integers(100, 999), st.randoms(use_true_random=False))
def test_a_group_of_digits_is_not_counted_across_a_cell_a_paragraph_or_a_space(a, g, rnd):
    """A repeat test of a number of three digits, one copy expected, passes on a page holding it in a cell of
    its own after a cell of another number (`12 | 500`); a copy after a space (`Total 12 500`, `1 000 000`)
    counts too, as the chain reads a space between digit runs as two Quantities and `present` finds either; a
    test of a number grouped by a space (`12 500`) fails on a page that writes its groups in two cells or
    paragraphs, and passes across a line break (`<br>`), which stays free. [M34g]
    Why it matters for a score: repeat counts the places `present` finds, so a block break between two digit
    runs is a charged blank and a figure is not counted across two cells that merely sit side by side."""
    assume(a != g)
    gold = str(g)
    # Given the number in a cell of its own beside another: one copy
    cells = f"<table><tr><td>{a}</td><td>{gold}</td></tr></table>"
    assert passes(repeat.Repeat(text_claims.Number(gold), 1), cells)
    # When a copy of it follows a number on its line ("Total 12 500") and another stands alone, both count
    pg = f"<p>Total {a} {gold}</p><p>Fee {gold}</p>"
    assert passes(repeat.Repeat(text_claims.Number(gold), 2), pg), pg
    assert not passes(repeat.Repeat(text_claims.Number(gold), 1), pg), pg
    # When a number grouped by a space is written in two cells or two paragraphs; Then it is not found
    grouped = f"{a} {gold}"
    assert not passes(repeat.Repeat(text_claims.Number(grouped), 1), f"<p>{a}</p><p>{gold}</p>")
    assert not passes(repeat.Repeat(text_claims.Number(grouped), 1), cells)
    assert passes(
        repeat.Repeat(text_claims.Number(grouped), 1), f"<p>{a}<br>{gold}</p>"
    )  # a line break is free
    # And written on one line it is found
    assert passes(repeat.Repeat(text_claims.Number(grouped), 1), f"<p>{grouped}</p>")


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


@relation(HOLDS)
# Note: a marker dropped between the groups of "12 500" joined them, and repeat counted what present did not
@example(gold="12 500", tokens=["12", "<sup>2</sup>", "500"])
@given(
    st.sampled_from(["1,240", "12", "500", "12 500", "4.8", "-4.8", "1 000", "10", "1240"]),
    st.lists(st.sampled_from(NUMBER_TOKENS), max_size=10),
)
def test_a_number_repeat_copy_is_one_present_finds(gold, tokens):
    """A number that a repeat test counts at least once on a page is found by a present test for it: repeat is
    never more lenient than present (it also leaves out the digits of a footnote mark or a list, and counts
    line by line). [M35]
    Why it matters for a score: a page cannot pass a count of one for a number that a presence test fails."""
    # Given a page of numbers, marks and breaks; When repeat finds a copy; Then present finds it too
    page_html = "<p>" + " ".join(tokens) + "</p>"
    if not repeat.repeat(repeat.Repeat(text_claims.Number(gold), 0), views.html(page_html))[0]:
        assert passes(text_claims.Present(text_claims.Number(gold)), page_html), page_html
