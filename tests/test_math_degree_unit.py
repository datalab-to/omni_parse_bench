"""A math span that ends in a degree sign with a unit letter glued after it reads as the plain `40°C`
(SD:457: a math exponent, a glyph and `<sup>` are one form); a blank between them splits the unit, as it does
in plain text (`40° C` fails: Q:92)."""

import pytest

from omni_parse_bench import chain


def _hit(gold, page, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, k)


POINTS = ["Text", "Cased", "Words"]


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("gold, page", [
    ("40°C", "<p>\\( 40^{\\circ} \\)C</p>"),
    ("40°C", "<p>$40^{\\circ}$C</p>"),
    ("40°F", "<p>$40^{\\circ}$F</p>"),
    ("40°C", "<p>$40^{\\circ}C$</p>"),
    ("40°C", "<p>40°C</p>"),
])
def test_a_degree_span_glued_to_its_unit_reads_as_the_plain_form(gold, page, point):
    assert _hit(gold, page, point)


@pytest.mark.parametrize("point", POINTS)
def test_a_blank_between_the_degree_span_and_the_unit_still_splits_it(point):
    assert not _hit("40°C", "<p>\\( 40^{\\circ} \\) C</p>", point)
