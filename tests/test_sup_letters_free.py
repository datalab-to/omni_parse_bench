"""1117 fix list (d): raised letters the page glues after a word (`Smith<sup>D.J.u</sup>`, `<sup>abc</sup>`, also in a cell) are an inserted Mark: free to leave out from Cased on, a
price per character at Text. space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize("out", ["<p>Smith<sup>abc</sup> et al</p>", "<p>Smith<sup>D.J.u</sup> et al</p>", "<table><tr><td>Smith<sup>abc</sup> et al</td></tr></table>"])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_raised_letters_after_a_word_are_free_to_leave_out(out, point):
    assert at("Smith et al", out, point)


def test_at_text_they_cost_a_character_each():
    out = "<p>Smith<sup>abc</sup> et al</p>"
    assert not at("Smith et al", out, "Text", 2) and at("Smith et al", out, "Text", 3)


def test_a_spaced_raised_word_is_no_mark():
    assert not at("Smith et al", "<p>Smith <sup>abc</sup> et al</p>", "Cased")
