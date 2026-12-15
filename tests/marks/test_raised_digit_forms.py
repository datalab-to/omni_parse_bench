"""ONE direction: a gold PLAIN digit glued after letters may match
an output RAISED digit (Cased/Words k0, Text 1); an output plain digit NEVER matches a gold raised one
('Cases¹'~'Cases1', 'Smith²'~'Smith2' fail at every k). A footnote Mark after the word stays free to leave
out."""

import pytest

from omni_parse_bench import chain


def least(gold: str, out: str, point: str, top: int = 3):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    if point == "Cased":
        return 0 if chain.match(g, o, point, 0) else None
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Cases1", "Cases<sup>1</sup>"),
        ("Cases1 rose", "Cases<sup>1</sup> rose"),
        ("Smith2", "Smith<sup>2</sup>"),
    ],
)
def test_a_gold_plain_digit_matches_an_output_raised_digit(gold, out):
    assert least(gold, out, "Text") == 1 and least(gold, out, "Cased") == 0 and least(gold, out, "Words") == 0


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
# The glyph is the sup form, so ("Cases1", "Cases¹") now matches (test below)
@pytest.mark.parametrize(
    "gold, out",
    [
        ("Cases2", "Cases<sup>1</sup>"),
        ("Cases2", "Cases¹"),
    ],
)
def test_an_output_plain_digit_never_matches_a_gold_raised_one(gold, out, point):
    assert least(gold, out, point) is None


# superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): an output
# plain digit
# never matched a gold raised one at any point -> it matches at Cased/Words k0 (a changed digit,
# above, still fails);
# at Text it still never matches
@pytest.mark.parametrize(
    "gold, out",
    [
        ("Cases¹", "Cases1"),
        ("Cases¹ rose", "Cases1 rose"),
        ("Smith²", "Smith2"),
    ],
)
def test_an_output_plain_digit_never_matches_a_gold_raised_one_superseded(gold, out):
    assert least(gold, out, "Cased") == 0 and least(gold, out, "Words") == 0
    assert least(gold, out, "Text") is None


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_a_footnote_mark_after_the_word_is_still_free_to_leave_out(point):
    assert least("Cases", "Cases<sup>1</sup>", point) == 0
    assert least("Cases", "Cases¹", point) == 0


@pytest.mark.parametrize("out", ["Cases¹", "Cases<sup>1</sup>", "Cases$^1$", "Cases$^{1}$"])
def test_a_raised_digit_in_every_form_meets_the_gold_plain_digit_alike(out):  # see the superseded note inside
    """Glyph, <sup> and math are one form after a word that is no operand: 1 at
    Text, free from Cased on (one direction only)."""
    g = chain.tokens_of_gold("Cases1")
    o = chain.tokens_of_output(f"<p>{out}</p>")
    assert not chain.match(g, o, "Text", 0)
    assert chain.match(g, o, "Text", 1)
    assert chain.match(g, o, "Cased", 0)
    assert chain.match(g, o, "Words", 0)
    # superseded by the raised-digit rule (a raised digit is the plain digit at Cased/Words): the reverse
    # direction (gold `Cases¹`, output `Cases1`) never matched at Words -> it matches at Words k0
    assert chain.match(
        chain.tokens_of_gold("Cases¹"),
        chain.tokens_of_output("<p>Cases1</p>"),
        "Words",
        0,
    )


@pytest.mark.parametrize(
    "gold, out",
    [
        ("a 10² b", "a 1 0² b"),
    ],
)
def test_a_raised_number_split_by_a_space_is_another_number(gold, out):
    """A blank between two digits is exact also where the digits are rebuilt from a raised number at Cased and
    Words (`1 0²` read as `1 02`): the split number fails at every budget, as `1 0` does for `10`."""
    assert least(gold, out, "Words") is None
    assert least(gold, out, "Text") is None


@pytest.mark.parametrize(
    "gold, out",
    [
        ("8.238×10⁻²", "8.238×1 0⁻²"),
        ("a 10² b", "a 1 0<sup>2</sup> b"),
    ],
)
def test_two_digits_one_per_box_before_a_raised_run_are_the_number_joined(gold, out):
    """`1 0` is a two-box comb, `10`, read joined or as written (reader.md, "Two readings")."""
    assert least(gold, out, "Words") == 0


@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_wrapped_range_beside_a_raised_number_still_joins(point):
    """Only the gaps beside the digits rebuilt from a raised number are read again: a gold's wrapped range
    elsewhere on the line (`90-` then `95%`) keeps its free break."""
    g = chain.tokens_of_gold("x 90-\n95% y z²")
    assert chain.match(g, chain.tokens_of_output("<p>x 90-95% y z²</p>"), point, 0)
