"""Equation fold symmetry, plain-text equation matching, and price-dollar isolation
(docs/scoring/present-latex.md)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from support.answers import TESTS, answer

from omni_parse_bench.math import katexread
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import ops, schema, text_claims


@pytest.mark.parametrize(
    "latex, plain",
    [
        ("3\\sigma", True),
        ("\\alpha = 0.05", True),
        ("x^2 + y^2", True),
        ("H_2O", True),
        ("\\frac{a}{b}", True),
        ("2\\sqrt{\\alpha\\beta}", False),
        ("e^{-Knt_0}", False),
        ("\\hat{Y}_t", False),
        ("n", False),
    ],
)
def test_plain_is_equations_text_writes_without_loss(latex, plain):
    assert katexread.is_plain_text(latex) is plain


def test_latex_accepts_the_plain_text_of_a_plain_equation():
    assert text_claims.found(schema.Latex("\\alpha = 0.05"), views.html("<p>p at α = 0.05</p>"))[0]
    assert text_claims.found(schema.Latex("\\frac{a}{b}"), views.html("<p>a/b</p>"))[0]
    assert not text_claims.found(schema.Latex("\\frac{a+b}{c}"), views.html("<p>a+b/c</p>"))[0]


@given(
    st.sampled_from([r"\top", "T", r"\intercal", r"\mathsf{T}"]),
    st.sampled_from([r"\top", "T", r"\intercal", r"\mathsf{T}"]),
    st.sampled_from(["||x||", r"\|x\|", r"\lVert x\rVert"]),
    st.sampled_from(["||x||", r"\|x\|", r"\lVert x\rVert"]),
)
def test_transpose_and_norm_equivalence_is_symmetric_and_preserves_existing_matches(a, b, norm, other):
    left, right = f"A^{{{a}}}+{norm}", f"A^{{{b}}}+{other}"
    assert katexread.symbols(left) is not None and katexread.symbols(right) is not None
    assert ops.match_math(left, f"${right}$")[0]
    assert ops.match_math(right, f"${left}$")[0]
    assert ops.match_math(left, f"${left}$")[0]


@given(
    st.sampled_from(
        [
            (r"x\leq y", r"x\le y"),
            (r"A^{T}", r"A^T"),
            (r"\|x\|", r"\lVert x\rVert"),
            (r"|a||b|", r"\lvert a\rvert\lvert b\rvert"),
        ]
    )
)
def test_equation_forms_equal_before_these_folds_remain_equal(pair):
    left, right = pair
    assert katexread.symbols(left) is not None and katexread.symbols(right) is not None
    assert ops.match_math(left, f"${right}$")[0]
    assert ops.match_math(right, f"${left}$")[0]


@given(
    st.sampled_from(
        [
            (r"\bar{x}", r"\overline{x}"),
            (r"\vec{x}", r"\overrightarrow{x}"),
            ("a⟶b", "a→b"),
            ("⋃_i", "∪_i"),
            (r"\Sigma_{i=1}", r"\sum_{i=1}"),
            ("a⊲b", "a◃b"),
            ("a⫅b", "a⊆b"),
            ("W⟦z⟧", "W[[z]]"),
        ]
    )
)
def test_each_new_equation_fold_is_symmetric(pair):
    left, right = pair
    assert katexread.symbols(left) is not None and katexread.symbols(right) is not None
    assert ops.match_math(left, f"${right}$")[0]
    assert ops.match_math(right, f"${left}$")[0]


@given(
    st.sampled_from(
        [
            (r"\left<x\right>", r"\langle x\rangle"),
            ("ℝ", r"\mathbb{R}"),
            ("𝔤", r"\mathfrak{g}"),
            ("𝑥", "x"),
            ("x″", "x''"),
            ("5%+3", r"5\%+3"),
            ("ϱ", r"\rho"),
            ("ϰ", r"\kappa"),
            (r"\iint f", r"\int\!\int f"),
            (r"x^{}", "x"),
            (r"\mbox{hi}", r"\text{hi}"),
            (r"\mathds{R}", r"\mathbb{R}"),
        ]
    )
)
def test_more_math_forms_are_symmetric_and_preserve_their_own_match(pair):
    left, right = pair
    assert katexread.symbols(left, True) is not None and katexread.symbols(right, True) is not None
    assert ops.match_math(left, f"$${right}$$")[0]
    assert ops.match_math(right, f"$${left}$$")[0]
    assert ops.match_math(left, f"$${left}$$")[0]


def test_a_long_price_paragraph_before_math_does_not_take_the_maths_dollar():
    found = [t for t in TESTS if "html" in answer(t) and "$U$" in answer(t)["html"]]
    assert found, "no math test with $U$ in HTML_TESTS"
    t = found[0]
    [v] = scorer.score({"html": f"<p>$5.00 {'a' * 100}</p>" + answer(t)["html"]}, [t])
    assert v.result == "pass", v.why
