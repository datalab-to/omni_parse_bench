"""A Unicode case fraction (a raised numerator, `/` or U+2044 with no blank, a lowered denominator:
`¹/₄`, `<sup>1</sup>/<sub>4</sub>`) is one Fraction `1/4`: equal to `1/4` and to the vulgar glyph `¼`, in
either direction (docs/scoring/reader.md, the vulgar fraction U9). After a digit it is a mixed number
(`1¹/₄` is `1 1/4`, `1¼`). Digits only, raised numerator and lowered denominator: an exponent
(`m<sup>2</sup>/s`, `x²/₄`) is none."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


# every spelling of one quarter (and of one and a quarter) is the same value
QUARTER = [
    "1/4",
    "¼",
    "¹/₄",
    "¹⁄₄",
    "<sup>1</sup>/<sub>4</sub>",
    "<sup>1</sup>⁄<sub>4</sub>",
    "$\\frac{1}{4}$",
]
MIXED = ["1 1/4", "1¼", "1¹/₄", "1<sup>1</sup>/<sub>4</sub>", "1<sup>1</sup>⁄<sub>4</sub>"]


@pytest.mark.parametrize("gold", ["1/4", "¼", "¹/₄", "¹⁄₄"])
@pytest.mark.parametrize("page", QUARTER)
@pytest.mark.parametrize("k", [0, 2])
def test_the_spellings_of_a_quarter_are_one_value(gold, page, k):
    assert present(f"das Endglied {gold} so lang", f"das Endglied {page} so lang", k)


@pytest.mark.parametrize("gold", MIXED[:3])
@pytest.mark.parametrize("page", MIXED)
def test_a_mixed_number_has_the_same_value_in_every_spelling(gold, page):
    assert present(f"a {gold} b", f"a {page} b")


def test_a_longer_case_fraction_is_one_fraction():
    assert present("a 12/34 b", "a ¹²/₃₄ b")
    assert present("a ¹²/₃₄ b", "a <sup>12</sup>/<sub>34</sub> b")
    assert present("a ¹²/₃₄ b", "a 12/34 b")


@pytest.mark.parametrize(
    "gold,page",
    [
        ("a 1/4 b", "a ¹/₅ b"),  # a changed denominator
        ("a 1/4 b", "a ²/₄ b"),  # a changed numerator
        ("a ¹/₄ b", "a <sup>1</sup>/<sub>5</sub> b"),
        ("a 1 1/4 b", "a 1<sup>1</sup>/<sub>5</sub> b"),
        ("a 1 1/4 b", "a 2<sup>1</sup>/<sub>4</sub> b"),
        ("a 1/4 b", "a ³/₄ b"),
    ],
)
def test_a_changed_digit_is_a_changed_value(gold, page):
    assert not present(gold, page)


def test_an_exponent_over_a_unit_keeps_its_verdict():
    assert present("a m²/s b", "a m<sup>2</sup>/s b")
    assert present("a x²/y b", "a x<sup>2</sup>/y b")
    assert not present("a m²/s b", "a m<sup>3</sup>/s b")


@pytest.mark.parametrize(
    "page",
    ["a x²/₄ b", "a m<sup>2</sup>/<sub>4</sub> b", "a ¹ /₄ b", "a ¹/ ₄ b", "a ¹/4 b"],
)
def test_it_is_narrow(page):
    # a numerator glued to a word, a blank inside, or a plain denominator is no case fraction
    assert not present("a 1/4 b", page)
