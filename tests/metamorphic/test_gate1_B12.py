# ruff: noqa: E501
"""Gate 1, row B12 (the ruling keeps the old guarantee; these tests state the OLD guarantee, views
Notes 47-51, 78; probe `fm-cdata`; metamorphic/test_format_and_style::test_a_stray_less_than_sign_stays_text...): a stray
`<` before a letter in the output text is text, and the text after it stays visible to every text test. Delete or amend
this file if the ruling is a pre-parse escape with other limits."""
import pytest

from metamorphic.gate1 import at, present

pytestmark = pytest.mark.row("B12")

PAGES = [
    ("<p>p <q and Total due</p>", "Total due"), ("<p>p <q and Total due</p>", "p <q and Total due"),
    ("<p>if x <y then</p><p>Total due 40</p>", "Total due 40"), ("<p>if x <y then</p><p>Total due 40</p>", "if x <y then"),
    ("<p>a <b-c d and Total due</p>", "Total due"), ("<p>a <q</p><p>Total due</p>", "a <q"),
    ("<title>x <q</title><p>Total due</p>", "Total due"),
]


@pytest.mark.parametrize("page, gold", PAGES)
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_B12_text_after_a_stray_less_than_sign_is_kept(page, gold, point):
    assert at(gold, page, point)


@pytest.mark.parametrize("page, gold", PAGES)
def test_gate1_B12_present_finds_it(page, gold):
    assert present(gold, page)


@pytest.mark.parametrize("page, gold", [("<p>if x <y then</p><p>Total due 40</p>", "Total due 41"),
                                        ("<p>p <q and Total due</p>", "p <zz and Total due")])  # two edits: one letter is within a budget of 1
@pytest.mark.parametrize("k", [0, 1])
def test_gate1_B12_guard_a_wrong_text_or_digit_after_it_fails(page, gold, k):
    assert not present(gold, page, k)
