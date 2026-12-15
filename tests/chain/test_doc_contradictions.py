"""Eight readings where the code contradicted a documented law (docs/scoring/chain.md, present-text.md,
present-latex.md): a spaced comma in a joined field, a colon, a degree sign or a range inside a math span, a
unit across a source line break, a unit's exponent in math, and the `\\( \\)` delimiters. Each
fixed form passes; its neighbor that must keep failing is beside it."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, text_claims as T


def passes(gold: str, html: str, k: int = 0) -> bool:
    return runners.present(T.Present(T.Text(gold, k)), views.html(html))[0]


# A joined field's blanks beside its comma: whatever the page writes there is free, the gold's digits are not
@pytest.mark.parametrize(
    "html",
    [
        "<p>878519,878520</p>",
        "<p>878519, 878520</p>",
        "<p>878519 ,878520</p>",
        "<p>878519 , 878520</p>",
        "<p>878519 ,  878520</p>",
        "<p>878519,&nbsp; 878520</p>",
    ],
)
def test_a_gold_with_a_spaced_comma_meets_every_spacing_of_it(html):
    assert passes("878519 , 878520", html)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("878519 , 878520", "<p>878519, 878521</p>"),
        ("878519 , 878520", "<p>878519 878520</p>"),
        ("878519 , 878520", "<p>878519; 878520</p>"),
        ("Seal Numbers: 878519 , 878520 , 878521", "<p>Seal Numbers: 878519, 878520, 878521</p>"),
    ],
)
def test_a_spaced_comma_gold_still_needs_its_digits_and_its_separator(gold, html):
    assert passes(gold, html) is gold.startswith("Seal")


@pytest.mark.parametrize(
    "gold, html",
    [
        ("32,24,22", "<p>32, 24, 22</p>"),
        ("1,240", "<p>1, 240</p>"),
        ("878519, 878520", "<p>878519 ,878520</p>"),
    ],
)
def test_a_gold_with_no_blank_beside_its_comma_stays_exact(gold, html):
    assert not passes(gold, html)


# A colon, a degree sign and a range inside a math span read as they do in plain text
@pytest.mark.parametrize(
    "gold, html",
    [
        ("1:22", "<p>$1:22$</p>"),
        ("9:28", "<p>$9:28$</p>"),
        ("a 1:22", "<p>a $1:22$</p>"),
        ("09° 15", "<p>$09^\\circ 15$</p>"),
        ("09° x", "<p>$09^\\circ x$</p>"),
        ("09°", "<p>$09^\\circ$</p>"),
        ("x 12-34", "<p>$\\text{x 12-34}$</p>"),
        ("2020-2030", "<p>$2020-2030$</p>"),
    ],
)
def test_a_math_span_reads_its_colon_degree_and_range_as_plain_text_does(gold, html):
    assert passes(gold, html)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("1:22", "<p>$1:23$</p>"),
        ("1:22", "<p>$1;22$</p>"),
        ("1:22", "<p>$122$</p>"),
        ("09° 15", "<p>$09^\\circ 16$</p>"),
        ("09° 15", "<p>$09 15$</p>"),
        ("x 12-34", "<p>$\\text{x 12-35}$</p>"),
        ("x 12-34", "<p>$\\text{x 12 34}$</p>"),
        ("0: 0", "<p>$00: 0$</p>"),
    ],
)
def test_a_math_span_with_another_digit_or_separator_still_fails(gold, html):
    assert not passes(gold, html)


# A source line break matches the gold's blank (a `<br>` stays a break, pinned by W2a) between a
# number and its unit
@pytest.mark.parametrize(
    "gold, html",
    [
        ("50 W/kg", "<p>50\nW/kg</p>"),
        ("10 kg", "<p>10\nkg</p>"),
        ("5 m/s", "<p>5\nm/s</p>"),
        ("5 m away", "<p>5\nm away</p>"),
    ],
)
def test_a_line_break_matches_the_blank_between_a_number_and_its_unit(gold, html):
    assert passes(gold, html)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("10 kg", "<p>10\nmg</p>"),
        ("10 kg", "<p>10</p><p>kg</p>"),
        ("50 W/kg", "<p>50\nW/g</p>"),
        ("10 mg", "<p>10\nkg</p>"),
        ("10 kg", "<p>10\nkgs</p>"),
        ("10 kg", "<p>10<br>kg</p>"),
        # Option A2 (within-a-line rule, same as `10<br>kg`, docs/scoring/reader.md:166,185; no
        # RESERVED dict):
        ("5 W", "<p>5<br>W</p>"),
    ],
)
def test_a_unit_across_a_break_is_still_exact_letter_by_letter(gold, html):
    assert not passes(gold, html)


# A listed unit's exponent in math reads as the text `kg-1` and `kg<sup>-1</sup>` do
@pytest.mark.parametrize(
    "gold, html",
    [
        ("24 h−1", "<p>24 $h^{-1}$</p>"),
        ("24 h−1", "<p>24 h<sup>−1</sup></p>"),
        ("24 h−1", "<p>24 $ h^{{-1}} $</p>"),
        ("kg−1", "<p>$kg^{-1}$</p>"),
        ("24 kg−1", "<p>24 $kg^{-1}$</p>"),
        ("24 m−1", "<p>24 $m^{-1}$</p>"),
        ("g−1", "<p>$g^{-1}$</p>"),
        ("m−1", "<p>$m^{-1}$</p>"),
        ("kg-1", "<p>$kg^{-1}$</p>"),
    ],
)
def test_a_math_unit_exponent_is_the_exponent_of_the_text_form(gold, html):
    assert passes(gold, html)


@pytest.mark.parametrize(
    "gold, html",
    [
        ("24 h−2", "<p>24 $h^{-1}$</p>"),
        ("24 h−2", "<p>24 $ h^{{-1}} $</p>"),
        ("24 kg−1", "<p>24 $kg^{-2}$</p>"),
        ("kg−2", "<p>$kg^{-1}$</p>"),
        ("24 h−1", "<p>24 $g^{-1}$</p>"),
        ("kg1", "<p>$kg^{-1}$</p>"),
        ("24 mg−1", "<p>24 $kg^{-1}$</p>"),
    ],
)
def test_a_math_unit_exponent_with_another_digit_or_unit_still_fails(gold, html):
    assert not passes(gold, html)


# The `\( \)` delimiters are no TeX command: a number inside them is a window of its own, as inside `$`
@pytest.mark.parametrize(
    "html",
    [
        "<p>\\( r = -0.23^b \\)</p>",
        "<p>$r = -0.23^b$</p>",
        "<p>\\(r = -0.23^{b}\\)</p>",
        "<p>\\[ r = -0.23^b \\]</p>",
        "<td>\\( r = -0.23^b \\)</td>",
    ],
)
def test_a_number_inside_math_delimiters_is_found_whatever_the_delimiter(html):
    assert passes("r = −0.23", html)


@pytest.mark.parametrize(
    "html",
    [
        "<p>\\( r = -0.24^b \\)</p>",
        "<p>\\( r = -0.2^b \\)</p>",
        "<p>\\( r = \\alpha -0.23 \\)</p>",
    ],
)
def test_a_number_inside_math_delimiters_keeps_its_digits_exact(html):
    assert not passes("r = −0.23", html)


# A run of two glued units, each with its exponent, reads as the text run `M−1s−1`
@pytest.mark.parametrize(
    "gold, html",
    [
        ("M−1s−1", "<p>$M^{-1}s^{-1}$</p>"),
        ("M−1s−1", "<p>M<sup>−1</sup>s<sup>−1</sup></p>"),
        ("(M−1s−1)", "<p>(M$^{-1}$s$^{-1}$)</p>"),
        ("(M−1s−1)", "<p>$(M^{-1}s^{-1})$</p>"),
        ("kon (M−1s−1)", "<p>$k_{on} (M^{-1}s^{-1})$</p>"),
        ("g−1h−2", "<p>$g^{-1}h^{-2}$</p>"),
    ],
)
def test_a_run_of_math_unit_exponents_is_the_run_of_the_text_form(gold, html):
    assert passes(gold, html)


@pytest.mark.parametrize(
    "gold, html, want",
    [
        ("M−1s−2", "<p>$M^{-1}s^{-1}$</p>", False),
        ("M−1s−1", "<p>$M^{-1}$</p>", False),
        ("M−2s−1", "<p>$M^{-1}s^{-1}$</p>", False),
        ("(M−1s−1)", "<p>(M$^{-1}$s$^{-2}$)</p>", False),
        ("M−1s−1", "<p>$M^{-1}s^{-1}x$</p>", False),
        ("M−1s−1", "<p>$M^{-1}$ s</p>", False),
    ],
)
def test_a_run_of_math_unit_exponents_with_another_digit_or_a_missing_unit_fails(gold, html, want):
    assert passes(gold, html) is want
