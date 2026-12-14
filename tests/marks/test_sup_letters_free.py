"""Raised letters the page glues after a word (`Smith<sup>A.J</sup>`, `<sup>abc</sup>`, also in a cell) are
an inserted Mark: free to leave out from Cased on, a price per character at Text. Only a run of at most 3
characters is a mark; a longer one is page text, free only as one word after a struck run.
space_charged."""

import pytest

from omni_parse_bench import chain


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize(
    "out",
    [
        "<p>Smith<sup>abc</sup> et al</p>",
        "<p>Smith<sup>A.J</sup> et al</p>",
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
    """A blank-separated raised run is an inserted Mark as well (it
    was no Mark when only the glued form was ruled)."""
    assert at("Smith et al", "<p>Smith <sup>abc</sup> et al</p>", "Cased")


@pytest.mark.parametrize("sup", ["A.J", "x", "Dr"])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_blank_separated_raised_run_is_an_inserted_mark_too(sup, point):
    """`the <sup>A.J</sup> ninth` ~ gold `the ninth` (the glued forms already
    pass); the blank before the run goes with it."""
    assert at("apples on the ninth of", f"<p>apples on the <sup>{sup}</sup> ninth of</p>", point)


@pytest.mark.parametrize("sup", ["D.J.u", "Dr Ju", "wrong text"])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_raised_run_of_more_than_three_characters_is_read_as_text_and_as_a_mark(sup, point):
    """A raised run of any length has two readings, as a mark (removed) and as page text, and a positive claim
    passes on either: the gold without the run passes, and the gold with it passes (M572)."""
    assert at("apples on the ninth of", f"<p>apples on the <sup>{sup}</sup> ninth of</p>", point)
    assert at("Smith et al", f"<p>Smith<sup>{sup}</sup> et al</p>", point)
    assert at(f"Smith{sup} et al", f"<p>Smith<sup>{sup}</sup> et al</p>", point)
