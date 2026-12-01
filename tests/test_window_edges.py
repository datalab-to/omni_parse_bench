"""Spec 03:10, window edges inside a Code: an edge may fall at a letter|non-letter boundary, never inside a
digit run.

What stands between two edges is read by its own roles, with the character before the cut as left context:
`-5` in `x-5` is a Sign and a Number, `¾` in `a¾` is a fraction. A digit glued to a letter stays glued (Q38),
so a part that starts at a letter or a digit is no cut reading.
"""

from __future__ import annotations

import html

import pytest

from omni_parse_bench import chain, reader, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def found(gold: str, out: str, point: str = "Words", k: int = 0) -> bool:
    page = f"<p>{html.escape(out, quote=False)}</p>"
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, k)


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    ("gold", "out"),
    [
        ("−5", "sr−5"),
        ("-1", "kg-1"),
        ("¾", "a¾"),
        ("¾", "B¾"),
        ("¾", "sr¾"),
        ("¾", "USD¾"),
    ],
)
def test_a_part_between_two_letter_edges_reads_by_its_own_roles(gold, out, point):
    assert found(gold, out, point)


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    ("gold", "out"),
    [
        ("-5", "ab-57"),  # the edge would fall inside the digit run 57
        ("-5", "a5-5"),  # the sign follows a digit: no letter edge before it
        ("5", "a5"),  # a digit glued to a letter stays glued (Q38)
        ("5", "ab-5xyz"),
        ("-5", "x-57"),
        # a leading dot after a letter is no number's dot (R3): the cut keeps its left context
        (".5", "see Fig.5 here"),
    ],
)
def test_no_edge_falls_inside_a_digit_run_and_a_glued_digit_stays_glued(gold, out, point):
    assert not found(gold, out, point)


def test_the_rule_has_its_own_switch():
    with switches.using(window_edges=False):
        assert not found("¾", "a¾")
    assert found("¾", "a¾")


def test_the_page_keeps_a_fraction_glyph_glued_to_a_letter_as_the_text_it_is():
    """The fold's `3/4` took the `3` into the word (`a3`, `/`, `¾`); the glyph stays, so the text is the
    source's."""
    doc = reader.read("<p>a¾</p>")
    assert doc.text == "a¾"
    assert [t.text for t in doc.tokens] == ["a", "¾"]



@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    ("gold", "out"),
    [("-5", "x-5"), ("-5", "the x-5 jet"), ("-3", "model m-3 here"), ("-16", "the F-16 jet")],
)
def test_a_cut_at_a_letter_and_a_dash_invents_no_sign(gold, out, point):
    """Option B (03:10, signed R16/B14): the dash after a letter is no Sign of a cut part; the bare digits
    stay found."""
    assert not found(gold, out, point) and found(gold[1:], out, point)


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_cut_dash_before_a_digit_run_glued_to_letters_finds_neither(point):
    assert not found("-5", "ab-5xyz", point)
