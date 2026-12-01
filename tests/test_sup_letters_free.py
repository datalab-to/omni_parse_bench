"""1117 fix list (d): raised letters the page glues after a word (`Smith<sup>D.J.u</sup>`, `<sup>abc</sup>`,
also in a cell) are an inserted Mark: free to leave out from Cased on, a price per character at Text.
space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize(
    "out",
    [
        "<p>Smith<sup>abc</sup> et al</p>",
        "<p>Smith<sup>D.J.u</sup> et al</p>",
        "<table><tr><td>Smith<sup>abc</sup> et al</td></tr></table>",
    ],
)
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_raised_letters_after_a_word_are_free_to_leave_out(out, point):
    assert at("Smith et al", out, point)


def test_at_text_they_cost_a_character_each():
    out = "<p>Smith<sup>abc</sup> et al</p>"
    assert not at("Smith et al", out, "Text", 2) and at("Smith et al", out, "Text", 3)


def test_a_spaced_raised_word_is_a_mark_too():
    """Restated (1117 (2) on combined 1bc3384): a blank-separated raised run is an inserted Mark as well (it
    was no Mark when only the glued form was ruled)."""
    assert at("Smith et al", "<p>Smith <sup>abc</sup> et al</p>", "Cased")


@pytest.mark.parametrize("sup", ["D.J.u", "x", "Dr Ju"])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_blank_separated_raised_run_is_an_inserted_mark_too(sup, point):
    """1117 (2) on combined 1bc3384: `the <sup>D.J.u</sup> ninth` ~ gold `the ninth` (the glued forms already
    pass); the blank before the run goes with it."""
    assert at("apples on the ninth of", f"<p>apples on the <sup>{sup}</sup> ninth of</p>", point)
