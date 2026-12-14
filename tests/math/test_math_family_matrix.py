"""The same mathematical forms through text, equation and format scoring.

The projections intentionally differ: equations require a math witness and format does
not read markup inside a MathML tree (docs/scoring/present-latex.md, format.md).
"""

import pytest

from omni_parse_bench.math import equations
from omni_parse_bench.reading import reader, views
from omni_parse_bench.reading.reader import markmap
from omni_parse_bench.scorers.unit_tests import runners, text_claims


@pytest.mark.parametrize(
    "body, equation, superscript",
    [
        ("x²", True, True),
        ("x<sup>2</sup>", None, True),
        ("$x^2$", True, True),
        ("<math><msup><mi>x</mi><mn>2</mn></msup></math>", True, False),
        ("x2", False, False),
    ],
    ids=["unicode", "html", "tex", "mathml", "plain"],
)
def test_raised_digit_has_each_familys_reading(body, equation, superscript):
    page = f"<p>{body}</p>"
    assert runners.present(text_claims.Present(text_claims.Text("x2", 0)), views.html(page))[0]
    if equation is not None:
        assert equations.appears("x^2", page)[0] is equation
    marked = markmap.tokens_to_marked(reader.read(page).tokens)
    assert marked.text == "x2"
    assert ("sup" in marked.marks[1]) is superscript


@pytest.mark.parametrize(
    "body, equation, subscript",
    [
        ("H₂O", True, True),
        ("H<sub>2</sub>O", None, True),
        ("$H_2O$", True, True),
        ("<math><msub><mi>H</mi><mn>2</mn></msub><mi>O</mi></math>", True, False),
        ("H2O", False, False),
    ],
    ids=["unicode", "html", "tex", "mathml", "plain"],
)
def test_lowered_digit_has_each_familys_reading(body, equation, subscript):
    page = f"<p>{body}</p>"
    assert runners.present(text_claims.Present(text_claims.Text("H2O", 0)), views.html(page))[0]
    if equation is not None:
        assert equations.appears("H_2O", page)[0] is equation
    marked = markmap.tokens_to_marked(reader.read(page).tokens)
    assert marked.text == "h2o"
    assert ("sub" in marked.marks[1]) is subscript


@pytest.mark.xfail(strict=True, reason="standalone HTML scripts are not found as equations")
@pytest.mark.parametrize("gold, body", [("x^2", "x<sup>2</sup>"), ("H_2O", "H<sub>2</sub>O")])
def test_standalone_html_script_is_an_equation_witness(gold, body):
    assert equations.appears(gold, f"<p>{body}</p>")[0]
