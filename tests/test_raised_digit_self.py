"""A raised digit set after a blank never matches a PLAIN gold digit (Name 1 ~ Name <sup>1</sup>), but a page matches itself: the gold's own glyph superscript digit after a blank ('x ² y', 'x ¹⁰ab') is the same
raised form on both sides (09:15 (2)). space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("text", ["x ² y", "x ¹⁰ab", "x ² ¹ y", "Name ¹"])
def test_a_page_with_a_glyph_superscript_after_a_blank_matches_itself(text, point):
    assert at(text, text, point)


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_a_spaced_plain_digit_never_meets_a_spaced_raised_digit(point, k):
    assert not at("Name 1", "Name <sup>1</sup>", point, k)
    assert not at("x 2 y", "x <sup>2</sup> y", point, k)


def test_the_kept_rows():
    assert at("Name 1", "Name<sup>1</sup>", "Words", 1) and not at("Name 1", "Name<sup>1</sup>", "Words", 0)
    assert at("p12", "p<sup>12</sup>", "Text", 1) and at("p12", "p<sup>12</sup>", "Words", 0)
