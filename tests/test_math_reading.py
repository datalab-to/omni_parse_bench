"""09:10 (c)/(d), 09:15 (3) (1117): the text reading of a math span resolves symbol commands (\\alpha, \\leq)
and a MathML <msup> reads like $x^2$ (08:37: a <math> with MathML children reads as that MathML); a blank
aligned against, or inside, a math span's text reading is not content: it costs 0 at every point, both
ways."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def least(gold: str, out: str, point: str, top: int = 2):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    if point == "Cased":
        return 0 if chain.match(g, o, point, 0) else None
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


ALIGNED = "$$\\begin{aligned} a &= b \\\\ c &= d \\end{aligned}$$"


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("α + β", "$\\alpha + \\beta$"),
        ("α + β", "$\\alpha+\\beta$"),
        ("α+β", "$\\alpha + \\beta$"),
        ("≤ 5", "$\\leq 5$"),
        ("α ≤ β", "$\\alpha \\leq \\beta$"),
        ("x + y", "$x+y$"), ("x+y", "$x + y$"), ("a = b c", ALIGNED), ("a =b", ALIGNED),
        ("x²", "<math><msup><mi>x</mi><mn>2</mn></msup></math>"), ("x²", "$x^2$"),
    ],
)
def test_a_math_span_reads_its_symbols_and_its_blanks_are_not_content(gold, out, point):
    assert least(gold, out, point) == 0


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_x2_passes_a_subscript(point):
    assert least("x2", "$x_2$", point) is not None


def test_a_blank_outside_a_math_span_is_still_content():
    assert least("a + b", "a+b", "Words") == 2


FORMS = ["x²", "x<sup>2</sup>", "$x^2$", "<math><msup><mi>x</mi><mn>2</mn></msup></math>"]


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("out", FORMS)
@pytest.mark.parametrize("gold", ["x²", "$x^2$"])
def test_a_glyph_a_sup_and_a_math_exponent_are_one_form_at_every_point(gold, out, point):
    """1117 10:14 / 09:15 (a): k0 at every point incl. Text, the gold a glyph or a math span, the page in any
    of the three forms."""
    assert least(gold, out, point, top=0) == 0
