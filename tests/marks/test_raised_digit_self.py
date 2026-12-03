"""A raised digit set after a blank is the gold's plain digit where the gold has that digit (`Name 1` meets
`Name <sup>1</sup>`, `Name $^{1}$` and `Name ¹`; Hunter 2026-12-03, as `a. 2 Au` does); another digit or a
digit of a longer number does not meet it, and a mark the gold does not write stays free. A page also matches
itself: the gold's own glyph superscript digit after a blank ('x ² y', 'x ¹⁰ab') is the same raised form on
both sides (raised digits are values). space_charged."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells as TCELL


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("text", ["x ² y", "x ¹⁰ab", "x ² ¹ y", "Name ¹"])
def test_a_page_with_a_glyph_superscript_after_a_blank_matches_itself(text, point):
    assert at(text, text, point)


@pytest.mark.parametrize("page", [
    "Name <sup>1</sup>", "Name $^{1}$", "Name \u00b9",
])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_a_spaced_plain_digit_meets_the_same_raised_digit(page, k):
    # Hunter 2026-12-03: a raised digit where the gold has that digit reads as the digit
    assert at("Name 1", page, "Words", k)
    assert at("x 2 y", "x <sup>2</sup> y", "Words", k)


@pytest.mark.parametrize("k", [0, 1])
def test_a_spaced_plain_digit_never_meets_another_raised_digit_or_a_longer_number(k):
    assert not at("Name 1", "Name <sup>2</sup>", "Words", k)
    assert not at("Name 12", "Name <sup>1</sup>2", "Words", k)
    assert not at("Name 12", "Name <sup>1</sup>", "Words", k)
    assert not at("Name 1", "Name <sup>12</sup>", "Words", 0)


def test_a_footnote_mark_the_gold_does_not_write_stays_free():
    assert at("Name", "Name <sup>1</sup>", "Words", 0)


def test_the_kept_rows():
    assert at("Name 1", "Name<sup>1</sup>", "Words", 1) and not at("Name 1", "Name<sup>1</sup>", "Words", 0)
    assert at("p12", "p<sup>12</sup>", "Text", 1) and at("p12", "p<sup>12</sup>", "Words", 0)


def cell(gold, page):
    html = views.html(f"<table><tr><td>{page}</td></tr></table>")
    return TCELL.table_cell(TCELL.TableCell(gold, {}, 0), html)[0]


@pytest.mark.parametrize("page", ["Name <sup>1</sup>", "Name $^{1}$", "Name \u00b9"])
def test_the_same_in_a_table_cell(page):
    assert cell("Name 1", page)
    assert not cell("Name 1", page.replace("1", "2").replace("\u00b9", "\u00b2"))
    assert not cell("Name 12", page)
    assert cell("Name", page)
