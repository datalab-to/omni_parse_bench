"""A raised digit is the plain digit at Cased and Words (the raised-digit rule): `m²`,
`m<sup>2</sup>`, `m$^2$`, `${}^2$`, `<math><msup>` and `m2` are one form against each other, on either
side, after any base (a letter, a unit, a reserved word, a number: `10²` is `102`). The raising itself is
checked by the format family. What stays exact: a unit's letter case (`M²` is not `m²`) and an exponent's
sign (`x²` is not `x⁻²`).

Metamorphic relation: replacing every raised form of a text by its plain digits never turns a text-family pass
into a fail, and vice versa."""

import itertools

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import text_claims as TC

SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"
BASES = ["x", "m", "MA", "K", "kg/m", "W/m", "10", "H", "5 m", "cm", "R"]
DIGITS = "26"


def present(gold: str, page: str, k: int = 0) -> bool:
    return R.present(TC.Present(TC.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


def forms(base: str, d: str) -> dict[str, str]:
    return {
        "plain": f"{base}{d}",
        "glyph": f"{base}{SUP[int(d)]}",
        "sup": f"{base}<sup>{d}</sup>",
        "math": f"{base}$^{{{d}}}$",
        "math_bare": f"{base}$^{d}$",
        "math_empty_base": f"{base}${{}}^{d}$",
    }


@pytest.mark.parametrize("base,d", itertools.product(BASES, DIGITS))
def test_every_raised_form_meets_every_other_and_the_plain_digit(base, d):
    f = forms(base, d)
    for gold_form in ("plain", "glyph"):
        for page_form, page in f.items():
            assert present(f"a {f[gold_form]} b", f"a {page} b"), (gold_form, page_form)


@pytest.mark.parametrize("base,d", itertools.product(BASES, DIGITS))
def test_metamorphic_plain_for_raised_keeps_the_verdict(base, d):
    f = forms(base, d)
    for gold in ("plain", "glyph"):  # the page's raised form for its plain digits
        for raised in ("glyph", "sup", "math"):
            same = present(f"a {f[gold]} b", f"a {f['plain']} b")
            assert present(f"a {f[gold]} b", f"a {f[raised]} b") == same
    for page in f.values():  # the gold's raised glyph for its plain digits
        assert present(f"a {f['glyph']} b", f"a {page} b") == present(f"a {f['plain']} b", f"a {page} b")


@pytest.mark.parametrize("page", ["x⁻²", "x<sup>-2</sup>", "$x^{-2}$", "$x^-2$"])
def test_the_sign_of_an_exponent_stays_exact(page):
    assert present("x⁻²", page)
    for k in (0, 1):
        assert not present("x²", page, k) and not present("x⁻²", "x²", k)
    assert not present("$x^2$", page, 1)


@pytest.mark.parametrize("gold,page", [("5 M²", "5 m²"), ("5 m²", "5 M<sup>2</sup>")])
def test_a_units_letter_case_stays_exact(gold, page):
    # Expected-flip: decision (a): a 1-3 letter run adjacent to a number is part of the quantity and its
    # case is exact at every level, so a changed letter case fails (reader.md `qty_spaced_suffix`)
    assert not present(gold, page)


def test_a_letter_run_not_beside_a_number_folds_case():
    # Option A2 + P12: no unit dictionary; Words folds case (exact_case still enforces case)
    assert present("10⁵·K⁻¹", "10⁵·k⁻¹")


def test_a_changed_digit_still_fails():
    for page in ("x³", "x<sup>3</sup>", "$x^3$", "x2"[:1] + "3"):
        assert not present("x²", page)


def test_a_raised_digit_at_text_is_one_edit_per_run_at_most():
    gold, out = chain.tokens_of_gold("a x² b"), chain.tokens_of_output("<p>a x2 b</p>")
    assert not chain.match(gold, out, chain.TEXT, 0)
