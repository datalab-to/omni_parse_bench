"""Ruling 14:55: a block seam after a hyphen (`hydro-</p><p>gen`) is a BLANK, not a Wrap: it costs what the
table-cell seam costs. A <br> and a newline wrap stay free (13:10 (3)). space_charged."""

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


P = "<p>the hydro-</p><p>gen mass x</p>"
D = "<div>the hydro-</div><div>gen mass x</div>"
TD = "<table><tr><td>the hydro-</td><td>gen mass x</td></tr></table>"


@pytest.mark.parametrize(
    "page", [P, D, "<p>the hydro‐</p><p>gen mass x</p>", "<p>the hydro‑</p><p>gen mass x</p>"],
)
def test_block_seam_costs_two_for_the_joined_word(rules_on, page):
    assert _cost("hydrogen mass", page, "Words") == 2
    assert _cost("hydrogen mass", page, "Text") == 2
    assert _cost("hydrogen mass", page, "Cased") is None


@pytest.mark.parametrize("page", [P, D])
def test_block_seam_costs_one_for_the_hyphenated_word(rules_on, page):
    assert _cost("hydro-gen mass", page, "Words") == 1
    assert _cost("hydro-gen mass", page, "Cased") is None


def test_capital_after_the_seam_costs_two(rules_on):
    assert _cost("hydrogen mass", "<p>the Hydro-</p><p>Gen mass x</p>", "Words") == 2


@pytest.mark.parametrize("page", [P, D])
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_no_window_starts_inside_the_wrapped_word(rules_on, page, point):
    assert not any(
        chain.match(chain.tokens_of_gold("gen mass"), chain.tokens_of_output(page), point, k)
        for k in ([0] if point == "Cased" else range(4))
    )


@pytest.mark.parametrize("page", ["<p>the hydro-\ngen mass x</p>", "<p>the hydro-<br>gen mass x</p>"])
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_line_wraps_stay_free(rules_on, page, point):
    assert _cost("hydrogen mass", page, point) == 0
    assert _cost("hydro-gen mass", page, point) == 0


def test_cell_seam_costs_stay(rules_on):
    assert _cost("hydrogen mass", TD, "Words") == 2
    assert _cost("hydro-gen mass", TD, "Words") == 1


def test_one_letter_block_seam_is_no_match(rules_on):
    assert _cost("ab", "<p>a-</p><p>b</p>", "Words") != 0


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_plain_block_seam_is_still_free(rules_on, point):
    assert _cost("foo bar", "<p>foo</p><p>bar</p>", point) == 0


@pytest.mark.parametrize("text", ["well-", "Head-", "re-"])
@pytest.mark.parametrize("extra", ["known", "quarters", "done"])
@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_gold_ending_in_the_hyphen_may_end_before_the_seam(rules_on, text, extra, point):
    """M22b: a window may end right after the hyphen, before the seam blank."""
    assert _cost(text, f"<p>{text}</p><p>{extra}</p>", point) == 0
    assert _cost(f"x {text}", f"<p>x {text}</p><p>{extra} y</p>", point) == 0


def test_the_hyphen_is_still_no_window_start(rules_on):
    assert _cost("-", "<p>the hydro-</p><p>gen mass x</p>", "Words") != 0
