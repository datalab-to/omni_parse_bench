"""Typed and rendered maths read alike: prose, degrees, family matrix, roots, bars, signs, and scripts."""

import itertools

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from omni_parse_bench import chain
from omni_parse_bench.reading import fold, reader, views
from omni_parse_bench.scorers.unit_tests import compare, ops, schema, text_claims
from omni_parse_bench.scorers.unit_tests import tests as T

_HYP_EXAMPLES = 20
_POINTS = ("Cased", "Words")
_MULTISCRIPT_LETTERS = ("a", "b", "x", "y", "m", "α", "β", "γ", "δ", "λ", "é", "ü")
_DEGREE_UNITS = ("C", "F", "K", "Ф", "Δ", "")
_DEGREE_FORMS = (r"^\circ", "°", r"^{\circ}")
_RELATIONS = ("=", "<", ">")
_DIGITS = tuple("0123456789")
_NONZERO_DIGITS = tuple("123456789")
_SUP_GLYPHS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUB_GLYPHS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def found(claim: str, page: str, point: str = "Words", k: int = 0) -> bool:
    return bool(ops.match(chain.tokens_of_gold(claim), chain.tokens_of_output(f"<p>{page}</p>"), point, k))


def at(gold: str, out: str, point: str = "Words", k: int = 0) -> bool:
    return bool(chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k))


def present(gold: str, html: str, k: int = 0) -> bool:
    t = T.test(
        "p",
        {
            "id": "x",
            "test_type": "present",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"content": {"text": gold, "max_diffs": k}},
            "settings": {},
        },
    )
    return compare.score({"html": html}, [t])[0].result == "pass"


def present_text(claim: str, html: str, exact_case: bool = True) -> bool:
    text = schema.Text(claim, 0, exact_case=exact_case)
    return text_claims.present(schema.Present(text), views.html(html))[0]


def numbers(tex: str) -> list[str]:
    return [t.text for t in chain.tokens_of_output(f"<p>${tex}$</p>") if t.cls == "Qty"]


# ------------------------------------------------------------------ rendered span reads as prose (@given)


@settings(max_examples=_HYP_EXAMPLES, deadline=None)
@given(
    digit=st.sampled_from(_NONZERO_DIGITS),
    letter=st.sampled_from(_MULTISCRIPT_LETTERS),
    point=st.sampled_from(_POINTS),
)
@example(digit="7", letter="a", point="Cased")
@example(digit="7", letter="a", point="Words")
@example(digit="3", letter="α", point="Cased")
@example(digit="5", letter="λ", point="Words")
def test_a_claim_of_both_atoms_is_found_in_the_glued_writing(digit, letter, point):
    claim = f"{digit}{letter}"
    for page in (f"${digit}{letter}$", f"${digit} {letter}$", claim):
        assert found(claim, page, point), (claim, page, point)


@settings(max_examples=_HYP_EXAMPLES, deadline=None)
@given(
    digit=st.sampled_from(_NONZERO_DIGITS),
    letter=st.sampled_from(_MULTISCRIPT_LETTERS),
    point=st.sampled_from(_POINTS),
)
@example(digit="7", letter="a", point="Cased")
@example(digit="7", letter="a", point="Words")
@example(digit="4", letter="β", point="Words")
def test_a_claim_of_one_atom_is_not_found_in_the_glued_span_as_in_prose(digit, letter, point):
    prose = f"{digit}{letter}"
    for page in (f"${digit}{letter}$", f"${digit} {letter}$"):
        assert found(digit, page, point) is found(digit, prose, point)


@settings(max_examples=_HYP_EXAMPLES, deadline=None)
@given(
    lhs=st.sampled_from(_MULTISCRIPT_LETTERS),
    rhs=st.sampled_from(_MULTISCRIPT_LETTERS),
    rel=st.sampled_from(_RELATIONS),
    point=st.sampled_from(_POINTS),
)
@example(lhs="x", rhs="y", rel="=", point="Cased")
@example(lhs="x", rhs="y", rel="=", point="Words")
@example(lhs="α", rhs="β", rel="=", point="Cased")
@example(lhs="δ", rhs="λ", rel="<", point="Words")
def test_the_spacing_around_a_relation_is_the_blank_of_prose(lhs, rhs, rel, point):
    claim = f"{lhs} {rel} {rhs}"
    for page in (f"${lhs}{rel}{rhs}$", f"${lhs} {rel} {rhs}$", f"${lhs}   {rel}   {rhs}$", claim):
        assert found(claim, page, point), (claim, page, point)
        assert not found(f"{lhs}{rhs}", page, point)


@pytest.mark.parametrize("point", _POINTS)
def test_the_centred_dot_is_not_the_product_dot_maths_draws_unless_declared(point):
    assert found("x⋅y", r"$x\cdot y$", point)
    assert not found("x·y", r"$x\cdot y$", point)


@pytest.mark.parametrize("space", [r"\;", r"\quad", r"\qquad", r"\ ", "~", r" \; ", r" \quad "])
def test_a_space_of_the_width_of_a_semicolon_space_or_more_parts_two_digits_into_two_numbers(space):
    assert numbers(f"2{space}2") == ["2", "2"]
    assert not found("22", f"$2{space}2$")


@pytest.mark.parametrize("space", [r"\,", r"\:"])
def test_a_space_narrower_than_a_semicolon_space_groups_two_digits_as_one_number(space):
    assert numbers(f"2{space}2") == ["22"]
    assert found("22", f"$2{space}2$")


def test_a_negative_space_between_two_digits_joins_them():
    assert numbers(r"2\!2") == ["22"]
    assert found("22", r"$2\!2$")


@pytest.mark.parametrize("space", [r"\,", r"\:", r"\!"])
def test_a_script_ends_the_number_and_a_narrow_space_after_it_draws_nothing(space):
    assert found("$2^22$", f"$2^2{space}2$") and found(f"$2^2{space}2$", "$2^22$")


@pytest.mark.parametrize("space", [r"\;", "~", r"\ ", r"\quad"])
def test_a_script_ends_the_number_and_a_blank_after_it_is_a_blank(space):
    assert not found("$2^22$", f"$2^2{space}2$") and not found(f"$2^2{space}2$", "$2^22$")
    assert found(f"$2^2{space}2$", f"$2^2{space}2$")


@pytest.mark.parametrize(
    "a, b, same",
    [
        (r"2_x\;2_y", "2_x2_y", True),
        (r"2_x\,2_y", r"2_x\;2_y", True),
        (r"2^i\;2", "2^i2", True),
        (r"2^i\,2", r"2^i\;2", True),
        ("2_x2", "2_x~2", True),
        ("x_22", r"x_2\;2", True),
        (r"x_2\,2", r"x_2\;2", True),
        (r"\sqrt{2}2", r"\sqrt{2}\;2", True),
        (r"\sqrt{2}\,2", r"\sqrt{2}\;2", True),
        ("2^y2", r"2^y\quad2", True),
        ("2_22", r"2_2\,2", True),
        ("2_22", r"2_2\;2", False),
        ("2_22", r"2_2\quad2", False),
        (r"2_2\,2", r"2_2\;2", False),
    ],
)
def test_a_wide_space_ends_digits_only_of_a_number_not_of_a_letter_or_a_root(a, b, same):
    assert ops.match_math(a, f"<p>${b}$</p>")[0] is same and ops.match_math(b, f"<p>${a}$</p>")[0] is same


# ------------------------------------------------------------------ degree sign rendered (@given + @example)


@settings(max_examples=_HYP_EXAMPLES, deadline=None)
@given(
    value=st.integers(min_value=0, max_value=360),
    unit=st.sampled_from(_DEGREE_UNITS),
    form=st.sampled_from(_DEGREE_FORMS),
    point=st.sampled_from(_POINTS),
)
@example(value=40, unit="C", form=r"^\circ", point="Cased")
@example(value=40, unit="C", form=r"^\circ", point="Words")
@example(value=40, unit="C", form="°", point="Cased")
@example(value=40, unit="C", form="°", point="Words")
@example(value=40, unit="C", form=r"^{\circ}", point="Cased")
@example(value=40, unit="C", form=r"^{\circ}", point="Words")
def test_a_degree_drawn_by_maths_is_the_degree_sign(value, unit, form, point):
    gold = f"{value}°{unit}"
    page = f"<p>${value}{form}${unit}</p>"
    assert chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), point, 0)


# ------------------------------------------------------------------ math family matrix (@given + @example)


@settings(max_examples=_HYP_EXAMPLES, deadline=None)
@given(
    base=st.sampled_from(_MULTISCRIPT_LETTERS),
    digit=st.sampled_from(_DIGITS),
    form=st.sampled_from(("sup", "sub")),
)
@example(base="x", digit="2", form="sup")
@example(base="H", digit="2", form="sub")
@example(base="α", digit="3", form="sup")
@example(base="λ", digit="4", form="sub")
def test_scripted_digit_in_html_and_tex_reads_as_plain_text_with_script_mark(base, digit, form):
    op = "^" if form == "sup" else "_"
    glyph = digit.translate(_SUP_GLYPHS if form == "sup" else _SUB_GLYPHS)
    for body in (f"{base}<{form}>{digit}</{form}>", f"${base}{op}{digit}$", f"{base}{glyph}"):
        page = f"<p>{body}</p>"
        claim = schema.Present(schema.Text(f"{base}{digit}", 0))
        assert text_claims.present(claim, views.html(page))[0]
        marked = fold.tokens_to_marked(reader.read(page).tokens)
        assert marked.text == f"{base.casefold()}{digit}"
        assert form in marked.marks[1]


@pytest.mark.parametrize(
    "body, equation, superscript",
    [
        ("x²", True, True),
        ("x<sup>2</sup>", None, True),
        ("$x^2$", True, True),
        ("<math><msup><mi>x</mi><mn>2</mn></msup></math>", True, True),
        ("x2", False, False),
    ],
    ids=["unicode", "html", "tex", "mathml", "plain"],
)
def test_raised_digit_has_each_familys_reading(body, equation, superscript):
    page = f"<p>{body}</p>"
    assert text_claims.present(schema.Present(schema.Text("x2", 0)), views.html(page))[0]
    if equation is not None:
        assert ops.match_math("x^2", page)[0] is equation
    marked = fold.tokens_to_marked(reader.read(page).tokens)
    assert marked.text == "x2"
    assert ("sup" in marked.marks[1]) is superscript


@pytest.mark.parametrize(
    "body, equation, subscript",
    [
        ("H₂O", True, True),
        ("H<sub>2</sub>O", None, True),
        ("$H_2O$", True, True),
        ("<math><msub><mi>H</mi><mn>2</mn></msub><mi>O</mi></math>", True, True),
        ("H2O", False, False),
    ],
    ids=["unicode", "html", "tex", "mathml", "plain"],
)
def test_lowered_digit_has_each_familys_reading(body, equation, subscript):
    page = f"<p>{body}</p>"
    assert text_claims.present(schema.Present(schema.Text("H2O", 0)), views.html(page))[0]
    if equation is not None:
        assert ops.match_math("H_2O", page)[0] is equation
    marked = fold.tokens_to_marked(reader.read(page).tokens)
    assert marked.text == "h2o"
    assert ("sub" in marked.marks[1]) is subscript


@pytest.mark.parametrize("gold, body", [("x^2", "x<sup>2</sup>"), ("H_2O", "H<sub>2</sub>O")])
def test_standalone_html_script_is_an_equation_witness(gold, body):
    assert ops.match_math(gold, f"<p>{body}</p>")[0]


# ------------------------------------------------------------------ roots and bars


@pytest.mark.parametrize(
    "gold,tex",
    [
        ("√x", r"\sqrt{x}"),
        ("√x", r"\sqrt x"),
        ("√2", r"\sqrt{2}"),
        ("∛x", r"\sqrt[3]{x}"),
        ("∜x", r"\sqrt[4]{x}"),
        ("x̄", r"\bar{x}"),
        ("x̄", r"\bar x"),
        ("x̄", r"\overline{x}"),
        ("x̂", r"\hat{x}"),
        ("ȳ", r"\bar{y}"),
    ],
)
@pytest.mark.parametrize("wrap", ["<p>a ${}$ b</p>", "<p>a \\({}\\) b</p>"])
@pytest.mark.parametrize("point", _POINTS)
def test_a_root_or_bar_in_math_is_its_glyph(gold, tex, wrap, point):
    assert at(f"a {gold} b", wrap.replace("{}", tex), point)


@pytest.mark.parametrize(
    "gold,out",
    [
        ("√x", "<p><math><msqrt><mi>x</mi></msqrt></math></p>"),
        ("√2", "<p><math><msqrt><mn>2</mn></msqrt></math></p>"),
        ("a/b", "<p><math><mfrac><mi>a</mi><mi>b</mi></mfrac></math></p>"),
    ],
)
def test_mathml_roots_and_fractions_read_as_glyphs(gold, out):
    assert at(gold, out)


@pytest.mark.parametrize(
    "gold,tex",
    [
        ("√x", r"\sqrt{y}"),
        ("∛x", r"\sqrt{x}"),
        ("√x", r"\sqrt[3]{x}"),
        ("x̄", r"\hat{x}"),
        ("x̄", r"\bar{y}"),
        ("√x", r"x"),
    ],
)
def test_a_different_root_or_bar_still_fails(gold, tex):
    assert not at(f"a {gold} b", f"<p>a ${tex}$ b</p>")


def test_a_root_of_a_sum_keeps_its_brackets():
    assert at("√(x+1)", "<p>$\\sqrt{x+1}$</p>")
    assert not at("√x+1", "<p>$\\sqrt{x+1}$</p>")


# ------------------------------------------------------------------ signs and leading raised digits


SIGN_AND_RAISED_PAIRS = [
    ("-70°F", "$-70^{\\circ}F$"),
    ("5kg⁻¹", "$5\\ kg^{-1}$"),
    ("0.010 mol⋅kg⁻¹", "$0.010 \\text{ mol}\\cdot\\text{kg}^{-1}$"),
    ("-3′", "$-3^{\\prime}$"),
    ("² Contact us", "$^{2}$ Contact us"),
    ("² Contact us", "<sup>2</sup> Contact us"),
    ("² Contact us", "² Contact us"),
    ("-70 °F", "$-70 ^{\\circ}F$"),
]


@pytest.mark.parametrize("gold,page", SIGN_AND_RAISED_PAIRS)
@pytest.mark.parametrize("k", [0, 1])
def test_the_forms_meet(gold, page, k):
    assert present(gold, f"<p>{page}</p>", k)


def test_a_spaced_claim_is_not_a_glued_page_and_a_blank_costs_one():
    assert not present("5 kg⁻¹", "<p>$5\\ kg^{-1}$</p>")


@pytest.mark.parametrize(
    "gold,page",
    [("-70°F", "$-60^{\\circ}F$"), ("5 kg⁻¹", "$5 kg^{-2}$"), ("² Contact us", "$^{3}$ Contact us")],
)
def test_a_different_value_is_not_found(gold, page):
    assert not present(gold, f"<p>{page}</p>")


# ------------------------------------------------------------------ script span after a word

SCRIPT_BASES = ["US", "AB", "x", "a", "Na", "H"]
SCRIPT_GAPS = ["", " "]
SCRIPT_SPECS = [("_1", "₁"), ("^2", "²"), ("_{12}", "₁₂"), ("_{n}", "ₙ")]


@pytest.mark.parametrize(
    "base, gap, script", list(itertools.product(SCRIPT_BASES, SCRIPT_GAPS, SCRIPT_SPECS))
)
def test_a_span_of_only_a_script_is_the_script_of_the_word_before_it(base, gap, script):
    tex, glyphs = script
    page = f"<p>{base}{gap}${tex}$</p>"
    assert present_text(f"{base}{gap}{glyphs}", page), (page, glyphs)
    plain = glyphs.translate(str.maketrans("₁₂ₙ²", "12n2"))
    assert not present_text(f"{base}{gap}{plain}", page), (page, plain)
