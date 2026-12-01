"""A spaced plus-minus (a blank on both sides) is a separate Sym like a spaced dash: it never binds to the
next number (space_charged; 1117 14:50). A glued one stays a Sign."""

import pytest

from omni_parse_bench import chain, switches


def _hit(gold, page, point):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


POINTS = ["Text", "Cased", "Words"]


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("page", ["x ± 5.88 y", "x ± 5.88", "a ± b 5.88", "98.06 ± 5.88"])
def test_spaced_plus_minus_exposes_the_number(point, page):
    assert _hit("5.88", f"<p>{page}</p>", point)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("page", ["x ±5.88 y", "98.06 ±5.88 N", "98.06±5.88"])
def test_glued_plus_minus_stays_a_sign(point, page):
    assert not _hit("5.88", f"<p>{page}</p>", point)


@pytest.mark.parametrize("point", POINTS)
@pytest.mark.parametrize("page", ["\u00b1 5.88", "x \u2213 5.88 y", "; \u00b1 5.88", "( \u00b1 5.88)"])
def test_spaced_plus_minus_with_no_left_operand_is_a_sign(point, page):
    # SS1 (oracle): a spaced sign after the start, a bracket, a separator, or (for the minus-plus) a Word is a
    # Sign
    assert not _hit("5.88", f"<p>{page}</p>", point)
