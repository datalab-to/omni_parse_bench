"""The 'gen mass' rows: no window edge inside a hyphen-wrapped word, also when the
wrap falls on a block boundary (`hydro-</p><p>gen mass`). A hyphen-wrapped word still matches whole, a real
compound keeps its verdict. space_charged."""

import pytest

from omni_parse_bench import chain

PAGES = ["<p>the hydro-</p>\n<p>gen mass transfer</p>", "<p>the hydro-</p><p>gen mass transfer</p>"]


def _hit(gold, page, point):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)


@pytest.fixture
def rules_on():
    yield


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("page", PAGES)
def test_window_does_not_start_inside_a_word_wrapped_at_a_block_end(rules_on, point, page):
    assert not _hit("gen mass", page, point)
    assert not _hit("gen mass transfer", page, point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("page", PAGES)
def test_window_does_not_end_inside_a_word_wrapped_at_a_block_end(rules_on, point, page):
    assert not _hit("the hydro", page, point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("page", PAGES)
def test_windows_around_the_wrapped_word_still_match(rules_on, point, page):
    assert _hit("mass transfer", page, point)
    assert _hit("the", page, point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_line_wrap_unchanged(rules_on, point):
    p = "<p>the hydro-\ngen mass transfer</p>"
    assert _hit("gen mass", p, point)  # P1: a hyphen is a word edge
    assert _hit("hydrogen mass", p, point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_real_compound_keeps_its_verdict(rules_on, point):
    assert _hit("bar baz", "<p>foo-bar baz</p>", point)  # P1: a hyphen is a word edge
    assert not _hit("bar baz", "<p>foobar baz</p>", point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_capital_after_a_block_end_hyphen_is_no_wrap(rules_on, point):
    assert _hit("Gen mass", "<p>the Hydro-</p><p>Gen mass transfer</p>", point)
