"""1117 (3) on combined 1bc3384 (12:10 C, 11:50(1)): the raised '02' glued after an unlisted word is a Mark in
every form (sup, glyph, math): a repeat Text 'Cardiac' still counts it once. A listed unit keeps its exponent
('m²' is not 'm'). space_charged."""

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def count_ok(text, page, n):
    return R.repeat(R.Repeat(R.Text(text, 0), n), views.html(page))[0]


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
    assert not count_ok("m", "<p>m² and m</p>", 2) or count_ok("m", "<p>m² and m</p>", 1)


def test_digits_after_the_word_still_glue():
    assert not count_ok("Cardiac", "<p>Cardiac02 x</p>", 1)
