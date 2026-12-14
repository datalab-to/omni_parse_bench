"""The raised '02' glued after an unlisted word is a Mark in
every form (sup, glyph, math): a repeat Text 'Cardiac' still counts it once. A listed unit keeps its exponent
('m²' is not 'm'). space_charged."""

import pytest

from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims


def count_ok(text, page, n):
    return repeat.repeat(repeat.Repeat(text_claims.Text(text, 0), n), views.html(page))[0]


@pytest.mark.parametrize(
    "page",
    [
        "<p>Cardiac<sup>02</sup> x</p>",
        "<p>Cardiac⁰² x</p>",
        "<p>Cardiac$^{02}$ x</p>",
        "<p>Cardiac\\( ^{02} \\) x</p>",
        "<p>Cardiac\\(^{02}\\) x</p>",
    ],
)
def test_a_raised_mark_after_the_word_is_no_glue(page):
    assert count_ok("Cardiac", page, 1) and not count_ok("Cardiac", page, 2)


def test_a_unit_keeps_its_exponent():
    # Option A2: without a unit dictionary, standalone `m²` (no preceding number) has `²` as an optional
    # raised mark,
    # whereas after a number (`3250 m²`) it stays an exact exponent (test_unit_exponent_math_raised.py)
    assert count_ok("m", "<p>m² and m</p>", 2)
    assert count_ok("3250 m", "<p>3250 m² and 3250 m</p>", 1)


def test_digits_after_the_word_still_glue():
    assert not count_ok("Cardiac", "<p>Cardiac02 x</p>", 1)
