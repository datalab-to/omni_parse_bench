"""Window edges inside a Code: an edge may fall at a letter|non-letter boundary, never inside a
digit run.

What stands between two edges is read by its own roles, with the character before the cut as left context:
`-5` in `x-5` is a Sign and a Number, `¾` in `a¾` is a fraction. A digit glued to a letter stays glued,
so a part that starts at a letter or a digit is no cut reading.
"""

import html

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import reader


def found(gold: str, out: str, point: str = "Words", k: int = 0) -> bool:
    page = f"<p>{html.escape(out, quote=False)}</p>"
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, k)


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    ("gold", "out", "want"),
    [
        # Expected-flip: reader.md:186,190 (uniform context rule, same shape, same verdict (A2)):
        # standalone `sr−5` and `kg-1` have no unit context, so their dash is a hyphen (not a signed exponent)
        ("−5", "sr−5", False),
        ("-1", "kg-1", False),
        ("−5", "5 sr−5", True),
        ("-1", "5 kg-1", True),
        ("¾", "a¾", True),
        ("¾", "B¾", True),
        ("¾", "sr¾", True),
        ("¾", "USD¾", True),
    ],
)
def test_a_part_between_two_letter_edges_reads_by_its_own_roles(gold, out, want, point):
    assert found(gold, out, point) is want


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    ("gold", "out"),
    [
        ("-5", "ab-57"),  # the edge would fall inside the digit run 57
        ("-5", "a5-5"),  # the sign follows a digit: no letter edge before it
        ("5", "a5"),  # a digit glued to a letter stays glued
        ("5", "ab-5xyz"),  # Option A2: `-5xyz` is `ab`, `-`, `5xyz` (bare `5` not in `5xyz` -> False)
        ("-5", "x-57"),
        # a leading dot after a letter is no number's dot (R3): the cut keeps its left context
        (".5", "see Fig.5 here"),
    ],
)
def test_no_edge_falls_inside_a_digit_run_and_a_glued_digit_stays_glued(gold, out, point):
    assert not found(gold, out, point)


def test_a_fraction_glyph_glued_to_a_letter_is_found():
    assert found("¾", "a¾")


def test_the_page_keeps_a_fraction_glyph_glued_to_a_letter_as_the_text_it_is():
    """The fold's `3/4` took the `3` into the word (`a3`, `/`, `¾`); the glyph stays, so the text is the
    source's."""
    doc = reader.read("<p>a¾</p>")
    assert doc.text == "a¾"
    assert [t.text for t in doc.tokens] == ["a", "¾"]


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    ("gold", "out", "want_signed"),
    [
        ("-5", "x-5", False),
        # Expected-flip: reader.md:186,190 (same shape, same verdict (A2)): `the x-5 jet` has the same
        # 1-3 letter space-adjacent shape as `kg m-2` with no dictionary
        ("-5", "the x-5 jet", True),
        ("-3", "model m-3 here", False),
        ("-16", "the F-16 jet", False),
    ],
)
def test_a_cut_at_a_letter_and_a_dash_invents_no_sign(gold, out, want_signed, point):
    """The dash after a letter is no Sign of a cut part outside unit context; the bare digits
    stay found."""
    # Expected-flip: A2, reader.md:186
    assert (found(gold, out, point) is want_signed) and (found(gold[1:], out, point) is (not want_signed))


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_cut_dash_before_a_digit_run_glued_to_letters_finds_neither(point):
    assert not found("-5", "ab-5xyz", point)
