"""The equation comparison: what an equation renders to, not how its LaTeX is written."""

import pytest

from omni_parse_bench.math import equations
from omni_parse_bench.reading import markdown, views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import text_claims
from omni_parse_bench.scorers import unit_tests


@pytest.mark.parametrize("mark", [r"\top", "T", r"\mathsf T", r"\intercal", r"\mathrm{T}"])
def test_transpose_marks_match_in_both_directions(mark):
    top, other = r"A^\top", f"A^{{{mark}}}"
    assert equations.symbols(top) == equations.symbols(other)
    assert equations.appears(top, f"${other}$")[0]
    assert equations.appears(other, f"${top}$")[0]


def test_multiple_transposes_and_subscripts_match_in_both_directions():
    top = r"(AB)^\top = B^\top A^\top + C_i^\top"
    other = r"(AB)^T = B^T A^T + C_i^T"
    assert equations.appears(top, f"${other}$")[0]
    assert equations.appears(other, f"${top}$")[0]


@pytest.mark.parametrize(
    "left, right",
    [
        (r"\top \land p", r"T \land p"),
        (r"\top \land p", r"\intercal \land p"),
        (r"T+x", r"\top+x"),
        (r"A^{T_1}", r"A^{\top_1}"),
        (r"A^{x_T}", r"A^{x_\top}"),
        (r"A^{\mathbb{T}x}", r"A^{Tx}"),
        (r"A^{\mathbb{T}}", r"A^{T}"),
        (r"A^{\mathcal{T}}", r"A^{T}"),
        (r"A^{\mathfrak{T}}", r"A^{T}"),
    ],
)
def test_transpose_marks_remain_distinct_elsewhere(left, right):
    assert equations.symbols(left) != equations.symbols(right)
    assert not equations.appears(left, f"${right}$")[0]
    assert not equations.appears(right, f"${left}$")[0]


def test_transpose_through_unit_tests_scorer():
    tests = unit_tests.tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "transpose",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": ["math"],
                    "args": {"content": {"latex": r"x^\top A x"}},
                    "settings": {},
                }
            ]
        },
    )
    assert unit_tests.score({"html": r"<p>$x^T A x$</p>"}, tests)[0].result == "pass"


@pytest.mark.parametrize("left, right", [(r"A^{-T}", r"A^{-\top}"), (r"A^{Tx}", r"A^{\top x}")])
def test_transpose_inside_a_superscript_matches_in_both_directions(left, right):
    assert equations.appears(left, f"${right}$")[0]
    assert equations.appears(right, f"${left}$")[0]


@pytest.mark.parametrize(
    "tex, plain",
    [("x^T", "x<sup>T</sup>"), ("A^T", "Aᵀ"), (r"A^\top", "Aᵀ"), (r"A^{-\top}", "A<sup>-T</sup>")],
)
def test_plain_text_transpose_is_read_like_math(tex, plain):
    assert equations.in_text(tex, f"<p>{plain}</p>")
    assert runners.present(text_claims.Present(text_claims.Latex(tex)), views.html(f"<p>{plain}</p>"))[0]


@pytest.mark.parametrize("other", [r"\|x\|", r"\lVert x\rVert", "‖x‖"])
def test_norm_bars_match_in_both_directions(other):
    assert equations.symbols("||x||") == equations.symbols(other)
    assert equations.appears("||x||", f"${other}$")[0]
    assert equations.appears(other, "$||x||$")[0]


@pytest.mark.parametrize("product", ["|a||b|", r"\lvert a\rvert\lvert b\rvert"])
def test_adjacent_absolute_values_match_themselves_and_each_other(product):
    for other in ("|a||b|", r"\lvert a\rvert\lvert b\rvert"):
        assert equations.appears(product, f"${other}$")[0]


def test_adjacent_absolute_value_bars_can_match_a_double_bar():
    assert equations.appears("|a||b|", r"$|a\|b|$")[0]


@pytest.mark.parametrize("other", ["W[[z]]", r"W[\![z]\!]", "W⟦z⟧"])
def test_double_brackets_match_in_both_directions(other):
    tex = r"W\llbracket z\rrbracket"
    assert equations.symbols(tex) == equations.symbols(other)
    assert equations.appears(tex, f"${other}$")[0]
    assert equations.appears(other, f"${tex}$")[0]


def test_single_brackets_are_not_double_brackets():
    single, double = "[z,w]", "[[z,w]]"
    assert equations.symbols(single) != equations.symbols(double)
    assert equations.appears(single, f"${double}$")[0]  # a nested subexpression
    assert not equations.appears(double, f"${single}$")[0]


def test_nested_commutators_remain_distinct_from_each_other_and_double_brackets():
    left, right, double = "[[x,y],z]", "[x,[y,z]]", r"\llbracket x,y\rrbracket"
    assert equations.appears(left, f"${left}$")[0]
    for a, b in ((left, right), (double, left)):
        assert not equations.appears(a, f"${b}$")[0]
        assert not equations.appears(b, f"${a}$")[0]


@pytest.mark.parametrize(
    "left, right",
    [
        (r"\bar{x}", r"\overline{x}"),
        (r"\vec{x}", r"\overrightarrow{x}"),
        *[(a, b) for a, b in zip("→↦←⇒⇐⇔↔", "⟶⟼⟵⟹⟸⟺⟷", strict=True)],
        *[(f"{a}_i", f"{b}_i") for a, b in zip("∪∩⊕⊗⊙∨∧⊔", "⋃⋂⨁⨂⨀⋁⋀⨆", strict=True)],
        (r"\Sigma_{i=1}^n", r"\sum_{i=1}^n"),
        (r"\Pi_{i=1}^n", r"\prod_{i=1}^n"),
        ("⊲", "◃"),
        ("⊳", "▹"),
        ("⊊", "⫋"),
        ("⊋", "⫌"),
        ("⊆", "⫅"),
        ("⊇", "⫆"),
        (r"a\mid b", r"a\vert b"),
        (r"30^\circ", "30°"),
        (r"\sum_{i\not\in S}x_i", r"\sum_{i\notin S}x_i"),
        (r"\Sigma_{i\not\in S}x_i", r"\sum_{i\notin S}x_i"),
    ],
)
def test_rendered_lookalikes_match_both_directions(left, right):
    assert equations.symbols(left) == equations.symbols(right)
    assert equations.appears(left, f"${right}$")[0]
    assert equations.appears(right, f"${left}$")[0]


@pytest.mark.parametrize(
    "left, right",
    [
        (r"\bar{x}", r"\overline{xy}"),
        (r"\bar{xy}", r"\overline{xy}"),
        (r"\vec{xy}", r"\overrightarrow{xy}"),
        (r"\vec{1}", r"\overrightarrow{1}"),
        (r"\mathcal{A}", "A"),
        (r"\mathbb{A}", "A"),
        (r"\mathfrak{A}", "A"),
        ("v", "υ"),
        ("w", "ω"),
        ("a", "α"),
        ("ı", "ι"),
        ("ε", "∈"),
        (r"\check{x}", r"\breve{x}"),
        ("=", "≡"),
        ("1", "𝟙"),
        ("Δ", "△"),
        (r"\langle x,y\rangle", "<x,y>"),
        ("ℓ", "l"),
        ("·", "•"),
        ("⊴", "⊵"),
        (r"a\cdot b", r"a\bullet b"),
        (r"A\cup B", r"A\bigcup B"),
        (r"\Sigma_{xy}", r"\sum_{xy}"),
        (r"\Pi(x)", r"\prod(x)"),
        (r"\Sigma_i", r"\sum_i"),
        (r"\Sigma^{-1}\mu", r"\sum^{-1}\mu"),
        *[(f"a{a}b", f"a{b}b") for a, b in zip("∪∩⊕⊗⊙∨∧⊔", "⋃⋂⨁⨂⨀⋁⋀⨆", strict=True)],
    ],
)
def test_distinct_symbols_and_composite_accents_stay_distinct(left, right):
    assert equations.symbols(left) != equations.symbols(right)
    assert not equations.appears(left, f"${right}$")[0]
    assert not equations.appears(right, f"${left}$")[0]


@pytest.mark.parametrize(
    "test, output",
    [
        (r"|x|<1", r"\{x\mid|x|<1\}"),
        (r"|x|-1", r"||x|-1|"),
        ("[B,C]", "[A,[B,C]]"),
        ("[A,B]", "[[A,B],C]"),
        ("[0,1]", "[[0,1],[2,3]]"),
        ("|a|", "|a||b|"),
    ],
)
def test_nested_delimiters_preserve_existing_substring_matches(test, output):
    assert equations.appears(test, f"${output}$")[0]


@pytest.mark.parametrize(
    "tex, plain",
    [
        ("[[x]]", "[[x]]"),
        ("||x||", "||x||"),
        ("|a||b|", "|a||b|"),
        (r"\llbracket x\rrbracket", "⟦x⟧"),
        (r"\|x\|", "‖x‖"),
    ],
)
def test_plain_text_keeps_double_delimiters(tex, plain):
    assert equations.in_text(tex, f"<p>{plain}</p>")


@pytest.mark.parametrize(
    "left, right",
    [
        (r"\left<x\right>", r"\langle x\rangle"),
        (r"\bigl<x\bigr>", r"\langle x\rangle"),
        ("〈x〉", r"\langle x\rangle"),
        ("〈x〉", r"\langle x\rangle"),
        ("ℝ", r"\mathbb{R}"),
        ("ℕ", r"\mathbb{N}"),
        ("ℤ", r"\mathbb{Z}"),
        ("ℂ", r"\mathbb{C}"),
        ("ℚ", r"\mathbb{Q}"),
        ("𝟙", r"\mathbb{1}"),
        ("𝔤", r"\mathfrak{g}"),
        ("𝑥", "x"),
        ("𝐱", "x"),
        ("x′", "x'"),
        ("x″", "x''"),
        ("x‴", "x'''"),
        ("x′", r"x^\prime"),
        ("5%+3", r"5\%+3"),
        ("ϱ", r"\rho"),
        ("ϰ", r"\kappa"),
        (r"\iint f", r"\int\!\int f"),
        (r"\iiint f", r"\int\int\int f"),
        (r"x^{}", "x"),
        (r"x_{}", "x"),
        (r"x_{}^2", r"x^2"),
        (r"\mbox{hi}", r"\text{hi}"),
        (r"\mathds{R}", r"\mathbb{R}"),
    ],
)
def test_more_rendered_forms_are_equivalent(left, right):
    assert equations.symbols(left, True) == equations.symbols(right, True)
    assert equations.appears(left, f"${right}$")[0]
    assert equations.appears(right, f"${left}$")[0]


def test_top_level_display_rows_match_an_aligned_environment():
    assert equations.symbols(r"a=b\\c=d", True) == equations.symbols(
        r"\begin{aligned}a&=b\\c&=d\end{aligned}", True
    )
    assert equations.appears(r"\begin{aligned}a&=b\\c&=d\end{aligned}", r"$$a=b\\c=d$$")[0]


def test_percent_comment_falls_back_when_escaping_would_not_render():
    assert equations.symbols("x%}") == equations.symbols("x")


def test_raw_percent_is_read_in_multiline_display_math():
    assert equations.symbols("5%+\n3", True) == equations.symbols(r"5\%+3", True)
    assert equations.appears(r"5\%+3", "$$5%+\n3$$")[0]


def test_equations_previously_matched_across_comments_and_top_level_rows_still_match():
    # a raw percent in the OUTPUT is a printed sign when its escaped form renders, no comment
    # to match across; in the TEST it has both readings, the comment the fallback (a passing gold still does)
    assert equations.appears(r"x=1% \text{.}", r"$x=1$")[0]
    assert equations.appears(r"x=1% \text{.}", r"$x=1\%\text{.}$")[0]  # and as the printed sign
    assert not equations.appears("a+b", "$$a %comment\n + b$$")[0]
    assert equations.appears(r"a=b\\c=d", r"$a=bc=d$")[0]
    assert equations.appears(r"a=b+c", r"$$a=b\\+c$$")[0]


@pytest.mark.parametrize("tex, plain", [(r"a\longrightarrow b", "a ⟶ b"), (r"a\triangleleft b", "a ⊲ b")])
def test_plain_text_reads_math_aliases(tex, plain):
    assert equations.in_text(tex, f"<p>{plain}</p>")


@pytest.mark.parametrize(
    "test, output",
    [
        (r"\frac{a}{b} \leq c", r"<p>$\dfrac{a}{b} \leqslant c$</p>"),
        (r"f: A \to B", r"<p>\(f\colon A \rightarrow B\)</p>"),
        (
            r"\left\{ \begin{aligned} x &= 1 \\ y &= 2 \end{aligned} \right.",
            r"$$\begin{cases} x = 1 \\ y = 2 \end{cases}$$",
        ),
        (r"x_1 + y", '<math display="block">x_{1} +\\, y</math>'),
        (r"X \coloneqq (x_1,\cdots,x_n)", r"$X := (x_1, \dots, x_n)$"),
        (r"a \coloneq b", r"$a := b$"),
        (r"a \coloneq b", r"$a \coloneqq b$"),
        (r"a \Coloneq b", r"$a \Coloneqq b$"),
        (r"x \leqq y", r"$x \le y$"),
        ("x ≦ y", r"$x \le y$"),
        (r"x \geqq y", r"$x \ge y$"),
        ("x ≧ y", r"$x \ge y$"),
        (r"\rho_{AB},\sigma_{A'B'}", r"$\rho_{AB}$, $\sigma_{A'B'}$"),
        (r"\Phi(y)\not\in B", r"$\Phi(y) \notin B$"),
        (r"\varphi_{\mid S_1}", r"$\varphi|_{S_1}$"),
        (r"a^{2}.(2 n-2)", r"$a^{2} \cdot (2n-2)$"),
        (r"\boldsymbol{\mathcal{C}}", r"$\mathcal{C}$"),  # KaTeX renders no bold calligraphic
        (r"x \in \mathbb{R}", r"$x \in \R$"),
        (r"d_{\text{min}}^\mathcal{C}", r"$d_{\min}^{\mathcal{C}} = 6$"),
    ],
)
def test_one_equation_written_two_ways_matches(test, output):
    assert equations.appears(test, output)[0]


@pytest.mark.parametrize(
    "test, output",
    [
        (r"x_{1}+y", r"<p>$x_{2}+y$</p>"),
        (r"a^{2}+b", r"<p>$a+b$</p>"),
        (r"\sum_{i=1}^{n} x_i", r"<p>$\sum_{i=1} x_i$</p>"),
        (r"\mathbb{R}^n", r"$R^n$"),
        (r"A\setminus B", r"$A - B$"),
        (r"\mathcal{Z}", r"$\Z$"),
        (r"d_{\min}^{\mathcal{C}}", r"$d_{\min}^{\mathcal{Q}}$"),
        (r"a :- b", r"$a := b$"),  # Note: the colon-minus is a different symbol, not \coloneq's alias
        (r"a \coloneq b", r"$a :- b$"),
    ],
)
def test_a_different_equation_fails(test, output):
    assert not equations.appears(test, output)[0]


@pytest.mark.parametrize("before", ["Price $5", "Price $5.00 and $6", "Cost: $"])
def test_a_price_before_an_equation_never_pairs_with_its_dollar(before):
    assert equations.appears(r"\frac{a}{b} \leq c", f"<p>{before}</p><p>$$\\frac{{a}}{{b}} \\leq c$$</p>")[0]


def test_inline_math_may_hold_a_line_break_but_not_a_block():
    assert equations.appears("a + b", "<p>$a +<br>b$</p>")[0]
    assert not equations.appears("x y", "<td>$x</td><td>y$</td>")[0]


# A probe of the scorer, through the whole path: markdown, its HTML view, the present test.
@pytest.mark.parametrize(
    "test, output, ok",
    [
        (r"\frac{a}{b}", r"$\frac{b}{a}$", False),
        (r"x_i^2", r"$x_2^i$", False),
        (r"x_{i}^{2}", r"$x^{i}_{2}$", False),
        (r"\sqrt{-d}b", r"$\sqrt{-db}$", False),
        (r"\frac{a}{b}c", r"$\frac{ac}{b}$", False),
        (r"\frac{a}{b+c}", r"$\frac{a}{b}+c$", False),
        (r"\begin{pmatrix}1&2\\3&4\end{pmatrix}", r"$$\begin{pmatrix}3&4\\1&2\end{pmatrix}$$", False),
        (r"y=-x+1", r"$y=x+1$", False),
        (r"x+1=0", r"$-x+1=0$", False),
        (r"a+b", r"$\alpha+b$", False),
        (r"G=(V,E)", r"$\mathcal{G}=(V,E)$", False),
        (r"E=mc", r"$E=mc^2$", False),
        (r"ab", r"Let $a$ be the width and $b$ the height.", False),
        (r"2^{10}", r"The total is 210 units.", False),
        (r"\left(x+y\right)^2", r"$(x+y)^2$", True),
        (r"\big(x+y\big)", r"$(x+y)$", True),
        (r"\frac{a}{b}", r"${a \over b}$", True),
        (r"x\le y", r"$x\leq y$", True),
        (r"x\in\mathbb{R}", r"$x\in R$", False),  # a dropped blackboard font is a difference
        (r"x^2+y_1", r"${x}^{{2}}+{y}_{{1}}$", True),
        (r"\sin x", r"$\operatorname{sin} x$", True),
        (r"E=mc^2 \tag{3}", r"$$E=mc^2$$", True),
        (r"E=mc^2", r"$$E=mc^2 \tag{3}$$", True),
        (r"E=mc^2 \tag{3}", r"$$E=mc^2$$ (3)", True),
        (r"a=b,", r"$a=b$", False),  # inline: the printed comma is missing
        (r"a=b", r"$a=b.$", True),
        (r"\alpha^2\le 1", r"α² ≤ 1", True),
        (r"x\le y", r"$x ≤ y$", True),
        (r"\frac{1}{2}", r"$\dfrac{1}{2}$", True),
        (r"\begin{aligned}a&=b\\c&=d\end{aligned}", "$$a=b$$\n\n$$c=d$$", True),
        (r"\int f(x)\,dx", r"$\int f(x)dx$", True),
        (r"x \text{ if } y", r"$x \mathrm{if} y$", True),
        (r"x_1+x_2", r"\(x_1+x_2\)", True),
        (r"x_1+x_2", "\\[\nx_1+x_2\n\\]", True),
        (r"x^2+y^2=z^2", r"x^2+y^2=z^2", True),
        (r"\frac{a}{b}=c", r"\frac{a}{b}=c", True),
        (r"a=b", "\\begin{equation}\na=b\n\\end{equation}", True),
        (r"a=b", r"$$\begin{equation}a=b\end{equation}$$", True),
        (r"\frac{a}{b}", r"$ \frac{a}{b} $", True),
        (r"\bar{x}", r"$\overline{x}$", True),
        (
            r"f=\begin{cases}1&x>0\\0&x\le0\end{cases}",
            r"$$f=\left\{\begin{array}{ll}1&x>0\\0&x\le0\end{array}\right.$$",
            True,
        ),
        (r"x^2+y", r"$x^2+y \badmacro$", True),
        (r"E=mc^2", r"$E=mc^2 \tag{3}$", True),
        (r"\hat{x}", r"$\widehat{x}$", True),
        (r"x_i^2", r"$x^2_i$", True),
        (r"1+\cdots+n", r"$1+\ldots+n$", True),
        (r"\alpha^2\le 1", r"$α^2 ≤ 1$", True),
        (r"\frac{a}{b}+y", r"$\frac{a}{b}+y \badmacro$", True),
        (r"a=b.", r"$a=b$ and $c$", False),  # inline: the printed full stop is missing
    ],
)
def test_an_equation_is_found_only_as_written(test, output, ok):
    v = views.html(markdown.to_html(output))
    assert runners.present(text_claims.Present(text_claims.Latex(test)), v)[0] is ok


@pytest.mark.parametrize(
    "test, output, ok",
    [
        (r"\mu : S \longrightarrow G", r"$\mu : S \rightarrow G$", True),
        (r"\pi_1: V\longrightarrow W", r"$\pi_1: V\longrightarrow W$", True),
        (r"g \cdot (h \cdot x) = (gh) \cdot x", "g . (h . x) = (gh) . x", False),
        (r"a \cdot b", r"$a.b$", True),
        (r"x \eta=\text { const. }", r"so that $x\eta = $ const., where", True),
        (r"M = \{ m_1 , ..., m_r \}", r"$M = \{m_1, \dots, m_r\}$", True),
        (r"H(Z) = -\sum_{z} P(z) \log P(z)", r"$$H(Z) = -\sum_{z} P(z) \log P(z), \eqno(10)$$", True),
        (r"\mu_1(0)= \mu_2(0)", "with μ_1(0) = μ_2(0) = n, then", True),
        (r"g(X_1 \# X_2) = g(X_1) + g(X_2)", "whether g(X1#X2) = g(X1)+g(X2).", False),
        (r"\mathbf{v}=a\mathbf{u}", r"$\boldsymbol{v}=a\boldsymbol{u}$", True),
        (r"a=b,", r"$$a=b$$", True),
        (r"a=b.", r"\[a = b\] where", True),
        (r"a=b;", r"$$a=b$$ and", True),
        (r"a=b,", r"$a=b$ and", False),
        (r"a=b,c=d", r"$$a=b$$ $$c=d$$", False),
        (r"a=b,", r"$$a=b, \quad \dots \quad (1)$$", True),
        (r"a=b", r"$$a = b \; . \; . \; . \; (2)$$", True),
        (r"a=b \dots (3)", r"$$a=b$$", True),
        (r"a=b,", r"$$a=b \ldots (1)$$", True),
        (r"f(x)=(x+1)", r"$$f(x)=x+1$$", False),
        (r"a=b \dots (1)", r"$a=b \dots (1)$ where", True),
        (r"a=b (1)", r"$$a=b$$", False),
        (r"\angle A = 30^\circ", r"$\angle A = 30°$", True),
        (r"\angle A = 30°", r"$\angle A = 30^{\circ}$", True),
        (r"x^\circ", r"$x$", False),
        (r"a \geqq b", r"$a \geq b$", True),
        (r"a \leq b", r"$a ≦ b$", True),
        (r"a \geq b", r"$a > b$", False),
        (r"R_n = a+b", r"$$R_n = a+b \dots\dots\dots (4)^*.$$", True),
        (r"R_n = a+b.", r"$$R_n = a+b \ldots (4*).$$", True),
        (r"R_n = a+b \dots (4)^*", r"$$R_n = a+b$$", True),
        (
            r"\begin{pmatrix}a&b\\\cdots&\cdots\\c&d\end{pmatrix}",
            r"$$\begin{pmatrix}a&b\\\ldots&\\c&d\end{pmatrix}$$",
            True,
        ),
        (
            r"\begin{array}{cc}a&b\\. . .&. . .\\c&d\end{array}",
            r"$$\begin{array}{cc}a&b\\\cdot\cdot\cdot\cdot&\cdot\cdot\\c&d\end{array}$$",
            True,
        ),
        (
            r"\begin{pmatrix}a&b\\\cdots&\cdots\\c&d\end{pmatrix}",
            r"$$\begin{pmatrix}a&b\\c&d\end{pmatrix}$$",
            False,
        ),
        (r"\begin{pmatrix}a&\cdots&b\end{pmatrix}", r"$$\begin{pmatrix}a&b\end{pmatrix}$$", False),
        (
            r"\begin{pmatrix}a&b\\\vdots&\vdots\\c&d\end{pmatrix}",
            r"$$\begin{pmatrix}a&b\\\vdots& \\c&d\end{pmatrix}$$",
            True,
        ),
        (
            r"\begin{pmatrix}a&b&c\\\vdots&\ddots&\vdots\\d&e&f\end{pmatrix}",
            r"$$\begin{pmatrix}a&b&c\\⋮&⋮&⋮\\d&e&f\end{pmatrix}$$",
            True,
        ),
        (
            r"\begin{pmatrix}a&b\\\vdots&\vdots\\c&d\end{pmatrix}",
            r"$$\begin{pmatrix}a&b\\\cdots&\cdots\\c&d\end{pmatrix}$$",
            False,
        ),
        (
            r"\begin{pmatrix}a&b\\\vdots&\vdots\\c&d\end{pmatrix}",
            r"$$\begin{pmatrix}a&b\\c&d\end{pmatrix}$$",
            False,
        ),
    ],
)
def test_look_alikes_and_prose_count_only_as_decided(test, output, ok):
    v = views.html(markdown.to_html(output))
    assert runners.present(text_claims.Present(text_claims.Latex(test)), v)[0] is ok


def test_a_less_than_before_a_letter_p_in_inline_math_is_not_a_block_tag():
    assert equations.appears(r"0<p\leq 1", "<p>Let $0<p\\leq 1$.</p>")[0]


@pytest.mark.parametrize(
    "test, output",
    [
        (r"a=b \tag{\text{$\dagger$}}", r"$$a=b \tag{†}$$"),
        (r"a=b", r"$$a=b \tag{\text{$\dagger$}}$$"),
        (r"a=b \label{eq:{x}}", r"$$a=b$$"),
    ],
)
def test_a_tag_with_nested_braces_counts_on_neither_side(test, output):
    assert equations.appears(test, output)[0]


@pytest.mark.parametrize(
    "test, output, ok",
    [
        (r"x=2\cdot(3)", r"$x=2$", False),
        (r"x=2\cdot(3)", r"$x=2\cdot(4)$", False),
        (r"x=2\cdot(3)", r"$x=2\cdot(3)$", True),
        (r"a=b \dots (3)", r"$$a=b$$", True),
    ],
)
def test_only_a_number_after_dot_leaders_is_an_equation_number(test, output, ok):
    assert equations.appears(test, output)[0] is ok


def test_an_underline_is_not_an_overline():
    assert not equations.appears(r"\underline{x}", r"$\overline{x}$")[0]
    assert equations.appears(r"\underline{x}", r"$\underline{x}$")[0]


@pytest.mark.parametrize(
    "test, output, ok",
    [
        (r"1,\ldots,n", "<p>for 1, …, n we have</p>", True),
        (r"1,\ldots,n", "<p>for 1, ..., n we have</p>", True),
        (r"x^2", "<p>so x^23 grows</p>", False),
        (r"x_1", "<p>so x_12 grows</p>", False),
        (r"x^{23}", "<p>so x^23 grows</p>", True),
        (r"x^2y", "<p>so x^2y grows</p>", True),
    ],
)
def test_plain_text_reads_ellipses_and_unbraced_scripts(test, output, ok):
    assert runners.present(text_claims.Present(text_claims.Latex(test)), views.html(output))[0] is ok


def test_a_less_than_and_a_space_before_a_letter_p_is_not_a_block_tag():
    assert equations.appears(r"0<p \leq 1", "<p>$0<p \\leq 1$</p>")[0]


@pytest.mark.parametrize(
    "output",
    [
        r"$$\left< \cdot, \cdot \right>_S$$",
        r"$\left< \cdot, \cdot \right>_S$",
        r"\[\left< \cdot, \cdot \right>_S\]",
    ],
)
def test_angle_brackets_in_math_are_not_html_tags(output):
    assert equations.appears(r"\left< \cdot, \cdot \right>_S", output)[0]


@pytest.mark.parametrize("test", [r"\kappa^{<\kappa}>\kappa", r"\mathbb{P}^x(\tau_{B_{r_0}(x_0)}<\infty)>0"])
def test_a_less_than_and_a_greater_than_in_math_are_not_a_tag(test):
    assert equations.appears(test, f"$${test}$$")[0]


def test_an_html_tag_inside_math_is_still_dropped():
    assert equations.appears("a+b", "<p>$a+<span>b</span>$</p>")[0]


@pytest.mark.parametrize(
    "test, output, ok",
    [
        (r"f=g\cdots(x)", r"$$f=g\cdots(y)$$", False),
        (r"a=b \dots (3a)", r"$$a=b$$", True),
    ],
)
def test_an_equation_number_after_dot_leaders_starts_with_a_digit(test, output, ok):
    assert equations.appears(test, output)[0] is ok


@pytest.mark.parametrize(
    "test, output, ok",
    [
        (r"5", r"$5.5$", False),
        (r"5", r"$2.5$", False),
        (r"x=2", r"$x=2.5$", False),
        (r"x^2", "<p>so x^2.5 grows</p>", False),
        (r"x^{2.5}", "<p>so x^2.5 grows</p>", True),
        (r"x=2.5", r"$x=2.5$", True),
    ],
)
def test_a_decimal_point_continues_a_number(test, output, ok):
    v = views.html(markdown.to_html(output)) if output.startswith("$") else views.html(output)
    assert runners.present(text_claims.Present(text_claims.Latex(test)), v)[0] is ok


def test_spaced_dots_in_plain_text_are_an_ellipsis():
    v = views.html("<p>for 1, . . ., n we have</p>")
    assert runners.present(text_claims.Present(text_claims.Latex(r"1,\ldots,n")), v)[0]


@pytest.mark.parametrize(
    "test, output",
    [
        (r"x^2", "<p>x^2.5</p>"),
        (r"x_1", "<p>x_1.5</p>"),
        (r"x^2", r"<p>$x^2.5$</p>"),
        (r"x^2", r"<p>$$x^2.5$$</p>"),
    ],
)
def test_a_script_ending_in_a_digit_is_not_found_before_a_decimal_part(test, output):
    assert not runners.present(text_claims.Present(text_claims.Latex(test)), views.html(output))[0]


def test_widely_spaced_dots_in_plain_text_are_an_ellipsis():
    v = views.html("<p>for 1, .  . ., n we have</p>")
    assert runners.present(text_claims.Present(text_claims.Latex(r"1,\ldots,n")), v)[0]


@pytest.mark.parametrize(
    "tex, want",
    [
        (r"\text{kJ/(kg·K)}", ("k", "J", "/", "(", "k", "g", "·", "K", ")")),
        (r"\text{·}", ("·",)),
        (r"x·y", ("x", "·", "y")),
        (r"\mathrm{kg·K}", ("k", "g", "·", "K")),
        (r"\textit{a·b}", ("a", "·", "b")),
    ],
)
def test_a_literal_middle_dot_renders_in_text_and_in_math(tex, want):
    assert equations.symbols(tex) == want


def test_a_span_with_a_middle_dot_in_text_is_read_not_dropped():
    assert equations.appears(r"\mathrm{kJ/(kg\cdot K)}", "<p>$\\text{kJ/(kg·K)}$</p>")[0]
    assert equations.appears(r"\text{kJ/(kg·K)}", "<p>$\\text{kJ/(kg·K)}$</p>")[0]
    assert not equations.appears(r"\mathrm{kJ/(kg\cdot M)}", "<p>$\\text{kJ/(kg·K)}$</p>")[0]


@pytest.mark.parametrize(
    "left, right",
    [
        (r"{p'}^2", r"p'^2"),
        (r"{p'}^2", r"p^{\prime 2}"),
        (r"{p'}^{2}", r"p'^2"),
        (r"{p''}^2", r"p''^2"),
        (r"{p'''}^n", r"p'''^n"),
        (r"{p'}_n", r"p'_n"),
        (r"{p'}_n", r"p^{\prime}_n"),
        (r"{p'}_i^2", r"p'^2_i"),
        (r"{p'}_i^2", r"p_i^{\prime 2}"),
        (r"p^\prime", "p'"),
        (r"p^{\prime}", "p'"),
        (r"p^{\prime\prime}", "p''"),
        (r"p^{\prime\prime 3}", r"{p''}^3"),
    ],
)
def test_primes_before_a_script_read_alike_braced_or_not(left, right):
    assert equations.symbols(left) == equations.symbols(right)
    assert equations.appears(left, f"${right}$")[0]
    assert equations.appears(right, f"${left}$")[0]


@pytest.mark.parametrize(
    "left, right",
    [
        (r"{p'}^2", r"p'^3"),
        (r"{p'}^2", r"p''^2"),
        (r"{p'}^2", r"p^2"),
        (r"{p'}^2", r"{p'}^{22}"),
        (r"{p'}_n", r"p'_m"),
        (r"{p'}_n", r"p_n"),
        (r"{p^a}^b", r"p^{ab}"),
        (r"{p^a}^b", r"p^a b"),
        (r"p'", "p''"),
    ],
)
def test_primes_before_a_script_keep_other_differences(left, right):
    assert equations.symbols(right) is not None, "the right side renders"
    assert equations.symbols(left) != equations.symbols(right)
    assert not equations.appears(left, f"${right}$")[0]


@pytest.mark.parametrize(
    "left, right",
    [
        (r"{k \atop 1}", r"\substack{k\\1}"),
        (r"{k \atop 1}", r"\genfrac{}{}{0pt}{}{k}{1}"),
        (r"\substack{k\\1}", r"\genfrac{}{}{0pt}{}{k}{1}"),
        (r"a_{{k \atop 1}\cdot{k \atop 2}}", r"a_{\substack{k\\1}\cdot\substack{k\\2}}"),
        (r"\sum_{i<n \atop j<m} x", r"\sum_{\substack{i<n\\j<m}} x"),
    ],
)
def test_stacked_indices_read_alike(left, right):
    assert equations.symbols(left) == equations.symbols(right)
    assert equations.appears(left, f"${right}$")[0]
    assert equations.appears(right, f"${left}$")[0]


@pytest.mark.parametrize(
    "left, right",
    [
        (r"a_{{k \atop 1}\cdot{k \atop 2}}", r"a_{k_1\cdot k_2}"),
        (r"a_{{k \atop 1}\cdot{k \atop 2}}", r"a_{k\cdot k}"),
        (r"\substack{k\\1}", r"\substack{k\\2}"),
        (r"\substack{k\\1}", r"\substack{1\\k}"),
        (r"\substack{k\\1}", "k1"),
    ],
)
def test_stacked_indices_keep_other_differences(left, right):
    assert equations.symbols(left) != equations.symbols(right)
    assert not equations.appears(left, f"${right}$")[0]


@pytest.mark.parametrize(
    "insert",
    [
        r"@{\qquad\qquad}",
        r"@{\quad}",
        r"@{\,}",
        r"@{\;}",
        r"@{\:}",
        r"@{\!}",
        r"@{\hspace{1em}}",
        r"@{\hspace*{2pt}}",
        r"@{\kern 3pt}",
        r"@{}",
        r"!{\quad}",
        r"@{\,\,}",
    ],
)
def test_a_spacing_insert_in_an_array_spec_reads_as_absent(insert):
    plain = r"\begin{array}{lrcl} a & b & = & c \\ d & e & = & f \end{array}"
    spaced = plain.replace("{lrcl}", "{l" + insert + "rcl}")
    assert equations.symbols(spaced) == equations.symbols(plain) is not None
    assert equations.appears(plain, f"$${spaced}$$")[0]
    assert equations.appears(spaced, f"$${plain}$$")[0]


@pytest.mark.parametrize("insert", [":", r"\text{ }", r"\alpha", "x"])
def test_another_insert_in_an_array_spec_keeps_its_behaviour(insert):
    plain = r"\begin{array}{lrcl} a & b & = & c \end{array}"
    spaced = plain.replace("{lrcl}", "{l@{" + insert + "}rcl}")
    assert equations.symbols(spaced) is None
    assert not equations.appears(plain, f"$${spaced}$$")[0]
