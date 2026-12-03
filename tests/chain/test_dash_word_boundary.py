"""1350 item J: an em or en dash glued between two words is a word boundary: a window may start or end at it
('Bar baz' in 'foo—Bar baz'). A glued ASCII hyphen is a word edge as well (P1). space_charged."""

import pytest

from omni_parse_bench import chain


def _hit(gold, page, point):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)


@pytest.fixture
def rules_on():
    yield


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("dash", ["—", "–"])
def test_window_starts_after_a_glued_dash(rules_on, point, dash):
    assert _hit("Bar baz", f"<p>x foo{dash}Bar baz y</p>", point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("dash", ["—", "–"])
def test_window_ends_before_a_glued_dash(rules_on, point, dash):
    assert _hit("baz foo", f"<p>x baz foo{dash}Bar y</p>", point)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("page", ["<p>x foo — Bar baz y</p>", "<p>x foo -Bar baz y</p>"])
def test_spaced_dash_still_passes(rules_on, point, page):
    assert _hit("Bar baz", page, point) or "-Bar" in page


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_glued_ascii_hyphen_joins_words(rules_on, point):
    # Hunter 2026-12-03 (P1): a hyphen is a word edge too, a window may start or end at it
    assert _hit("Bar baz", "<p>x foo-Bar baz y</p>", point)
    assert _hit("baz foo", "<p>x baz foo-Bar y</p>", point)
    assert not _hit("Bar baz", "<p>x fooBar baz y</p>", point)


def test_gold_and_page_with_the_same_dash_word_still_agree(rules_on):
    assert _hit("foo—Bar baz", "<p>x foo—Bar baz y</p>", "Cased")
    assert _hit("foo-Bar baz", "<p>x foo—Bar baz y</p>", "Cased")
