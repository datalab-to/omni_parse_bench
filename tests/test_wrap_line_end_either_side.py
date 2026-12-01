"""c3.4: a Wrap at a line end is free in EITHER direction at Cased/Words (spec v1.5f/v1.5m): a gold that
carries a line-end hyphen (`pri-\\nmary`) matches the page word without it, and a mark (Bengali vowel sign)
before the page's hyphen does not stop the Wrap. The nearby cases stay as they were: a hyphen mid-word,
between letters of different case or script, or across a table cell is no Wrap."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture
def rules_on():
    with switches.set_all(True):
        yield


def _cost(gold, page, point):
    for k in [0] if point == "Cased" else range(6):
        if chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, k):
            return k
    return None


HY = ["-", "‐", "‑"]


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("hy", HY)
def test_a_gold_line_end_hyphen_is_free_against_the_joined_page_word(rules_on, point, hy):
    assert _cost(f"pri{hy}\nmary school", "<p>primary school</p>", point) == 0
    assert _cost(f"pri{hy}\nmary school", "<p>pri-mary school</p>", point) == 0
    assert _cost("primary school", f"<p>pri{hy}\nmary school</p>", point) == 0
    assert _cost(f"well{hy}\nknown method", "<p>wellknown method</p>", point) == 0


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_gold_line_end_hyphen_matches_a_page_wrap_either_way(rules_on, point):
    assert _cost("well-\nknown method", "<p>well-<br>known method</p>", point) == 0
    assert _cost("well-\nknown method", "<p>well-\nknown method</p>", point) == 0
    assert _cost("wellknown method", "<p>well-\nknown method</p>", point) == 0


@pytest.mark.parametrize("gold, page", [
    ("pri-mary", "primary"),  # a hyphen mid-line in the gold is a hyphen
    ("primary", "pri-mary"),
    ("pri- mary", "pri-mary x"),
])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_hyphen_inside_a_line_is_no_wrap(rules_on, gold, page, point):
    assert _cost(gold, f"<p>{page}</p>", point) != 0 or gold == "pri- mary"


@pytest.mark.parametrize("gold, page", [
    ("Foo-\nBar", "<p>FooBar</p>"),
    ("foo-\nBar", "<p>fooBar</p>"),
    ("FOO-\nbar", "<p>FOObar</p>"),
    ("foo-\nβar", "<p>fooβar</p>"),
])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_line_end_hyphen_between_letters_of_different_case_or_script_is_no_wrap(
    rules_on, gold, page, point
):
    assert _cost(gold, page, point) != 0


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_gold_wrap_never_joins_across_table_cells(rules_on, point):
    """R9: a wrap never joins across cells; neither does the gold's."""
    assert _cost("primary", "<table><tr><td>pri-</td><td>mary</td></tr></table>", point) != 0
    # the seam is the gold's break, as before
    assert _cost("pri-\nmary", "<table><tr><td>pri-</td><td>mary</td></tr></table>", point) == 0
    assert _cost("primary", "<table><tr><td>pri</td><td>mary</td></tr></table>", point) != 0


def test_a_gold_line_end_hyphen_is_still_an_edit_at_text(rules_on):
    assert _cost("pri-\nmary", "<p>primary</p>", "Text") != 0


def test_the_gold_wrap_is_off_with_wrap_free_off():
    with switches.set_all(True), switches.using(wrap_free=False):
        assert _cost("pri-\nmary school", "<p>primary school</p>", "Words") != 0


BENGALI = "পঢ়ি"  # a word ending in a vowel sign (a Mark)
BENGALI_REST = "বলৈ"


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("sep", ["-\n", "-<br>", "‐\n"])
def test_a_mark_before_the_hyphen_does_not_stop_a_page_wrap(rules_on, point, sep):
    page = f"<p>{BENGALI}{sep}{BENGALI_REST}</p>"
    assert _cost(BENGALI + BENGALI_REST, page, point) == 0
    assert _cost(f"{BENGALI}-\n{BENGALI_REST}", page, point) == 0


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_bengali_gold_line_end_hyphen_is_free(rules_on, point):
    assert _cost(f"{BENGALI}-\n{BENGALI_REST}", f"<p>{BENGALI}{BENGALI_REST}</p>", point) == 0


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_mark_before_the_hyphen_and_another_script_after_is_no_wrap(rules_on, point):
    assert _cost(BENGALI + "bar", f"<p>{BENGALI}-\nbar</p>", point) != 0
    assert _cost(f"{BENGALI}-\nbar", f"<p>{BENGALI}bar</p>", point) != 0
