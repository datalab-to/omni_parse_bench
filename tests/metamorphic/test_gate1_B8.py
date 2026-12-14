"""Gate 1, row B8: a vulgar fraction after a digit is a number of its own: `1½` = `1 1/2` (normalize
Note 224), in
present and order, at Cased and Words, and the other way (`1 1/2` is found in `1½`). The number of
the fraction
stays exact: `1½` is not `1 1/3`, `1¼`, `½` alone or `11/2`."""

import pytest

from metamorphic.gate1 import at, order, para, present

pytestmark = pytest.mark.row("B8")

PAIRS = [
    ("1½", "1 1/2"),
    ("2¾ cups", "2 3/4 cups"),
    ("3⅓ m", "3 1/3 m"),
    ("5⅞ in", "5 7/8 in"),
    ("10½%", "10 1/2%"),
    ("1 1/2", "1½"),
    ("2 3/4 cups", "2¾ cups"),
    ("1 ½", "1½"),
    ("1½", "1 ½"),
    ("½", "1/2"),
    ("1/2", "½"),
]


@pytest.mark.parametrize("gold, out", PAIRS)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B8_a_fraction_written_either_way_is_the_same_number(gold, out, point):
    assert at(gold, para(out), point)


@pytest.mark.parametrize("gold, out", PAIRS)
def test_gate1_B8_present_and_order(gold, out):
    assert present(gold, para(out))
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}")
    assert order(gold, "omega", f"{para(out)}<p>omega</p>")


@pytest.mark.parametrize(
    "gold, out",
    [
        ("1½", "1 1/3"),
        ("1½", "1¼"),
        ("1½", "½"),
        ("1½", "2½"),
        ("1½", "11/2"),
        ("1½", "1.5"),
        ("1½", "1 1/22"),
        ("1 1/2", "1¼"),
        ("2¾ cups", "2 3/5 cups"),
        ("2¾ cups", "3¾ cups"),
        ("½", "1/3"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B8_one_changed_digit_of_a_fraction_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


# spec v1 (§2.3, §8): a bare vulgar fraction and its ASCII form are equivalent already at Text
# (mixed numbers are not asserted at Text)
@pytest.mark.parametrize(
    "gold, out", [("½", "1/2"), ("1/2", "½"), ("¾", "3/4"), ("3/4", "¾"), ("about ½ left", "about 1/2 left")]
)
def test_gate1_B8_spec_a_bare_fraction_glyph_equals_its_ascii_form_at_text(gold, out):
    assert at(gold, para(out), "text", 0)
