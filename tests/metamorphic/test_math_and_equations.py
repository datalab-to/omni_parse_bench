"""Math and equation laws (`present-latex.md`, `laws.md`, `reader.md`): text-view vs equation-test
parity, TeX/MathML/KaTeX equivalences, markdown math spans, primes, surds, and `\text{}` groups."""

import re
import string
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from support import tex_symbol_cases as texsymbols
from support.answers import TESTS
from support.shard import pool_shard
from support.witness import witness_check

from metamorphic.common import (
    cell_passes as _fs_cell_passes,
)
from metamorphic.common import (
    cell_test as _fs_cell_test,
)
from metamorphic.common import escaped, passes
from metamorphic.common import (
    rows_html as _fs_rows_html,
)
from metamorphic.common import (
    td as _fs_td,
)
from metamorphic.common import (
    text_test as _fs_text_test,
)
from metamorphic.test_cross_type_invariances import claim_verdicts
from omni_parse_bench import chain
from omni_parse_bench.chain import equiv
from omni_parse_bench.chain import fold_text as fold
from omni_parse_bench.harness import markdown
from omni_parse_bench.math import katexread, mathread, mathspans
from omni_parse_bench.reading import caps, views
from omni_parse_bench.scorers.unit_tests import (
    format_marks as layout_format,
)
from omni_parse_bench.scorers.unit_tests import (
    lint,
    ops,
    repeat,
    schema,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import (
    ops as _ops,
)
from omni_parse_bench.scorers.unit_tests import (
    repeat as repeat_runner,
)
from omni_parse_bench.scorers.unit_tests import tests as T

# --- test_math


def math_read_by_the_text_tests(html: str) -> list[str]:
    """The bodies of the math spans that fold converts to text on this page: it records each body passed to
    fold's two math readers (`mathread._read`, and `_display_or_paren` when it changes the span)."""
    seen, read, display = [], mathread._read, mathread._display_or_paren

    def recording_read(body, *, keep_blanks=False):
        seen.append(body)
        return read(body, keep_blanks=keep_blanks)

    def recording_display(whole, body, *, keep_blanks=False):
        out = display(whole, body, keep_blanks=keep_blanks)
        if out is not None and out != whole:
            seen.append(body)
        return out

    mathread._read, mathread._display_or_paren = recording_read, recording_display
    try:
        fold(views.text(html))
    finally:
        mathread._read, mathread._display_or_paren = read, display
    return seen


def found_by_the_equation_test(body: str, html: str) -> bool:
    """Whether the page's reading holds the rendered symbols of the claim `body`, wherever they sit and
    whatever is glued to them (the equation test's own edge rule is tested with the claims)."""
    squash = lambda t: re.sub(r"\s+", "", t)
    page = squash("".join(t.text for t in chain.tokens_of_output(html)))
    if ops.match_math(body, html)[0]:
        return True
    return any(
        squash("".join(t.text for t in chain.tokens_of_gold(mathspans.delimited(body, display)))) in page
        for display in (False, True)
    )


def assert_both_read_the_same_math(html: str) -> int:
    """Asserts the equation test finds every span the text tests read as math; returns how many they read."""
    bodies = math_read_by_the_text_tests(html)
    # (a page of ambiguous dollars, a price or an unpaired one, is paired by the page's own reading; a span
    # in an image's alt text is not page text)
    ambiguous = html.count("$") % 2 == 1 or re.search(r"\$\s|alt=", html)
    for body in [] if ambiguous else bodies:
        # (a body that renders to nothing, or that holds a delimiter, is no claim a test could make)
        # (a span of only a script, `_1` or `^2`, is the script of the word before it on the page, `US₁`;
        # a claim on a line of its own has no baseline run and reads it as the plain digit, laws.md, so its
        # claim is written with that word)
        if re.match(r"\s*[_^]", body) and (base := re.search(r"(\w+) ?\$[^$]*" + re.escape(body), html)):
            body = base[1] + body
        if katexread.symbols(body) and not re.search(r"\$|\\[()\[\]]", body):
            assert found_by_the_equation_test(body, html), (body, html)
    return len(bodies)




# Complete spans of each kind; no span is inside another.
DOLLARS = ["$x_1$", "$$y^2$$", "$U$", "$\\alpha + 1$", "$ p $", "$5.00", "US$5", "$", "$$"]
BRACKETS = ["\\(a_2\\)", "\\[b^3\\]", "\\(\\alpha\\)"]
ENVIRONMENTS = ["\\begin{align} e &= 1 \\end{align}"]
ELEMENTS = ["<math>c_1</math>", "<math display='block'>d^2</math>", "<math><mi>z</mi></math>"]
SEPARATOR = st.sampled_from([" ", " and ", "&amp;", " word ", "\n"])
BLOCK_BREAK = st.sampled_from(["</p><p>", "<td>", "</td><td>", "</li><li>"])


def chained(spans, between=SEPARATOR):
    """One to five of `spans`, each followed by one of `between`."""
    return st.lists(st.tuples(st.sampled_from(spans), between), min_size=1, max_size=5).map(
        lambda xs: "".join(a + b for a, b in xs)
    )






@example(alt="$q_1$", after="\\($")
@given(st.sampled_from(["$q_1$", "$x", "a$"]), st.sampled_from(["\\($", "$", " $y$ z$", "b$"]))
def test_a_span_starting_in_an_images_alt_text_is_read_the_same(alt, after):
    """When a span starts in an image's alt text and ends after it, every span fold reads as math is also
    found by the equation test (a span with the same body or the same rendered symbols).
    Why it matters for a score: text-view and equation-test parity must hold around images."""
    # Given an image whose alt text opens a span that the text after it closes
    # When both kinds of test read the page; Then the equation test finds each span fold reads as math
    assert_both_read_the_same_math(f"<p><img alt='{alt}'>{after}</p>")


MATH_TOKEN = st.sampled_from(
    [
        "$",
        "$$",
        "\\(",
        "\\)",
        "\\[",
        "\\]",
        "x",
        "_1",
        "^2",
        "\\alpha",
        " ",
        " and ",
        "<math>x_1</math>",
        "<math display='block'>y^2</math>",
        "<math><mi>z</mi></math>",
        "$5",
        "US$",
        "\\$",
        "&amp;",
        "&lt;",
        "word",
        "<br>",
        "</p><p>",
        "<b>",
        "</b>",
        "\\frac{a}{b}",
        "7",
        "$$x$$",
        "$a$",
        "\\(b\\)",
        "<sup>2</sup>",
    ]
)




@example(s="$5.00 \\(a_2\\)&amp;$ ")
@given(
    st.lists(
        st.tuples(st.sampled_from([*DOLLARS, *BRACKETS, *ENVIRONMENTS, *ELEMENTS]), SEPARATOR),
        min_size=1,
        max_size=5,
    ).map(lambda xs: "".join(a + b for a, b in xs))
)
def test_spans_of_mixed_kinds_are_read_the_same(s):
    """On a page that mixes span kinds freely (dollars, `\\(`, `\\[`, `\\begin`, `<math>`), every span
    fold reads as math is also found by the equation test (a span with the same body or the same rendered
    symbols).
    Why it matters for a score: text-view and equation-test parity must hold on pages that mix math
    notations."""
    # Given spans of every kind side by side; When both kinds of test read the page
    # Then the equation test finds each span fold reads as math
    assert_both_read_the_same_math(f"<p>{s}</p>")


@example(s="$5.00<br>$U$<br>$5.00")
@given(
    st.lists(
        st.tuples(st.sampled_from(DOLLARS), st.sampled_from(["<br>", "<br/>", "<br> "])),
        min_size=1,
        max_size=5,
    ).map(lambda xs: "".join(a + b for a, b in xs))
)
def test_a_line_break_between_dollars_is_read_the_same(s):
    """With `<br>` between dollar spans and stray dollars, every span fold reads as math is also found by the
    equation test (a span with the same body or the same rendered symbols).
    Why it matters for a score: text-view and equation-test parity must hold across line breaks."""
    # Given dollar spans and stray dollars with <br> between; When both kinds of test read the page
    # Then the equation test finds each span fold reads as math
    assert_both_read_the_same_math(f"<p>{s}</p>")


@example(s="$$ $x_1$ $$</p><p>$$ ")
@given(chained(DOLLARS, BLOCK_BREAK))
def test_dollars_across_a_block_break_are_paired_the_same(s):
    """With bare block tags (`</p><p>`, `<td>`, `</td><td>`, `</li><li>`, inside one paragraph, not a built
    table or list) between dollar spans and stray dollars, every span fold reads as math is also found by the
    equation test (a span with the same body or the same rendered symbols).
    Why it matters for a score: text-view and equation-test parity must hold across blocks."""
    # Given dollar spans and stray dollars with block breaks between; When both kinds of test read the page
    # Then the equation test finds each span fold reads as math
    assert_both_read_the_same_math(f"<p>{s}</p>")


# ----------------------------------------------------------------------------------- equation forms


# The 8 equations, each with a near miss that must fail: another exponent, swapped arguments, another number.
NEAR_MISS = {
    "x^2": "x^3",
    "x^{2}": "x^{3}",
    "a_1 + b_2": "a_2 + b_1",
    "\\frac{a}{b}": "\\frac{b}{a}",
    "\\dfrac{a+1}{b}": "\\dfrac{b}{a+1}",
    "\\alpha = 0.05": "\\alpha = 0.5",
    "\\sqrt{x}": "\\sqrt{y}",
    "n_{i}^{2}": "n_{i}^{3}",
}


@given(st.sampled_from(list(NEAR_MISS)))
def test_an_equation_in_an_equivalent_form_passes_its_test(tex):
    """An equation test for each of 8 equations passes on its equation in 6 to 8 distinct written forms (6
    delimiters, braces added or dropped on one-character scripts, `\\frac`, `\\dfrac` or `\\tfrac`), and fails
    on a near miss (`x^3` for `x^2`, swapped arguments, `0.5` for `0.05`, `\\sqrt{y}`) and on another
    equation.
    Why it matters for a score: these forms render the same; the test grades the rendered equation."""
    # Given an equation test, and pages that write its equation in each equivalent form
    p = schema.Present(schema.Latex(tex))
    braced, unbraced = re.sub(r"([\^_])(\w)", r"\1{\2}", tex), re.sub(r"([\^_])\{(\w)\}", r"\1\2", tex)
    swapped = [
        tex.replace("\\frac", "\\dfrac"),
        tex.replace("\\dfrac", "\\frac"),
        tex.replace("\\frac", "\\tfrac"),
    ]
    forms = [
        f"${tex}$",
        f"$${tex}$$",
        f"\\({tex}\\)",
        f"\\[{tex}\\]",
        f"<math>{tex}</math>",
        f"<math display='block'>{tex}</math>",
        *(f"${x}$" for x in (braced, unbraced, *swapped)),
    ]
    # When the test runs on each page; Then it passes
    expected_core = {
        f"${tex}$",
        f"$${tex}$$",
        f"\\({tex}\\)",
        f"\\[{tex}\\]",
        f"<math>{tex}</math>",
        f"<math display='block'>{tex}</math>",
    }
    assert expected_core <= set(forms)
    for page in (f"<p>{x}</p>" for x in forms):
        with witness_check(locals()):
            assert passes(p, page), page
    # And it fails on a near miss and on a different equation (so the relation is not vacuous)
    assert not passes(p, f"<p>${NEAR_MISS[tex]}$</p>"), NEAR_MISS[tex]
    assert not passes(p, "<p>$q + z$</p>")


@given(
    st.text(string.ascii_lowercase, min_size=1, max_size=5),
    st.text(string.ascii_lowercase, min_size=1, max_size=5),
    st.sampled_from(["${}$", "$${}$$", "\\({}\\)"]),
)
def test_a_middle_dot_inside_text_in_math_is_kept(left, right, wrapper):
    """A middle dot inside `\\text{}` in math is read as text: text and equation tests for `a·b` pass; the
    text test fails on a page without the dot and on `\\text{ab}` in math, and the equation test fails on
    `\\text{ab}` in math.
    Why it matters for a score: the dot is printed on the page; dropping it would pass a page that lost it."""
    # Given a math span holding \text{left·right}
    tex = f"\\text{{{left}·{right}}}"
    page = f"<p>{wrapper.replace('{}', tex)}</p>"
    # When fold, a text test and an equation test read it; Then all keep the dot
    assert fold(views.text(page)) == f"{left}·{right}"
    assert passes(schema.Present(schema.Text(f"{left}·{right}", 0)), page)
    assert passes(schema.Present(schema.Latex(tex)), page)
    # And the text test fails on a page that dropped the dot (so the relation is not vacuous)
    assert not passes(schema.Present(schema.Text(f"{left}·{right}", 0)), f"<p>{left}{right}</p>")
    without_dot = wrapper.replace("{}", f"\\text{{{left}{right}}}")
    assert not passes(schema.Present(schema.Text(f"{left}·{right}", 0)), f"<p>{without_dot}</p>")
    assert not passes(schema.Present(schema.Latex(tex)), f"<p>{without_dot}</p>")


# --- test_equivalences


# ----------------------------------------------------------------------------------------- equations


def latex(tex: str, page_tex: str, display: bool = False) -> bool:
    """Whether the equation test for `tex` passes on a page that writes `page_tex` as maths."""
    wrapped = f"$${escaped(page_tex)}$$" if display else f"${escaped(page_tex)}$"
    return passes(schema.Present(schema.Latex(tex)), f"<p>{wrapped}</p>")


# One entry per fold: the spellings that render as one answer (a display one needs `$$`).
EQUIVALENT: dict[str, tuple[list[str], bool]] = {
    "transpose": (
        [r"A^\top", "A^T", r"A^\intercal", r"A^{\top}", "A^{T}", r"A^{\mathsf T}", r"A^{\mathrm{T}}"],
        False,
    ),
    "transpose in an exponent": ([r"A^{-T}", r"A^{-\top}", r"A^{-\intercal}"], False),
    "transposes and indices": ([r"(AB)^\top = B^\top A^\top + C_i^\top", "(AB)^T = B^T A^T + C_i^T"], False),
    "double bars": (["||x||", r"\|x\|", r"\lVert x\rVert", "‖x‖"], False),
    "adjacent bars": (["|a||b|", r"\lvert a\rvert\lvert b\rvert"], False),
    "double brackets": (r"W\llbracket z\rrbracket|W[[z]]|W[\![z]\!]|W⟦z⟧".split("|"), False),
    "bar": ([r"\bar{x}", r"\overline{x}"], False),
    "vector arrow": ([r"\vec{x}", r"\overrightarrow{x}"], False),
    "long right arrow": (["→", "⟶", r"\rightarrow", r"\longrightarrow"], False),
    "long maps-to arrow": (["↦", "⟼", r"\mapsto", r"\longmapsto"], False),
    "long left arrow": (["←", "⟵", r"\leftarrow", r"\longleftarrow"], False),
    "long right double arrow": (["⇒", "⟹", r"\Rightarrow", r"\Longrightarrow"], False),
    "long left double arrow": (["⇐", "⟸", r"\Leftarrow", r"\Longleftarrow"], False),
    "long double arrow": (["⇔", "⟺", r"\Leftrightarrow", r"\Longleftrightarrow"], False),
    "long two-way arrow": (["↔", "⟷", r"\leftrightarrow", r"\longleftrightarrow"], False),
    "union with a limit": (["∪_i", "⋃_i", r"\cup_i", r"\bigcup_i"], False),
    "intersection with a limit": (["∩_i", "⋂_i", r"\cap_i", r"\bigcap_i"], False),
    "direct sum with a limit": (["⊕_i", "⨁_i", r"\oplus_i", r"\bigoplus_i"], False),
    "tensor product with a limit": (["⊗_i", "⨂_i", r"\otimes_i", r"\bigotimes_i"], False),
    "circled dot with a limit": (["⊙_i", "⨀_i", r"\odot_i", r"\bigodot_i"], False),
    "sun sign": ([r"M_\odot", "M_{☉}", "M_{⊙}"], False),
    "earth sign": ([r"M_\oplus", "M_{♁}", "M_{🜨}", "M_{⊕}"], False),
    "or with a limit": (["∨_i", "⋁_i", r"\vee_i", r"\bigvee_i"], False),
    "and with a limit": (["∧_i", "⋀_i", r"\wedge_i", r"\bigwedge_i"], False),
    "square union with a limit": (["⊔_i", "⨆_i", r"\sqcup_i", r"\bigsqcup_i"], False),
    "sum with a relation in its limit": (
        [r"\Sigma_{i=1}^n", r"\sum_{i=1}^n", "∑_{i=1}^n", "Σ_{i=1}^n"],
        False,
    ),
    "product with a relation in its limit": (
        [r"\Pi_{i=1}^n", r"\prod_{i=1}^n", "∏_{i=1}^n", "Π_{i=1}^n"],
        False,
    ),
    "sum over a non-member": (
        [r"\sum_{i\not\in S}x_i", r"\sum_{i\notin S}x_i", r"\Sigma_{i\not\in S}x_i"],
        False,
    ),
    "left triangle": (["⊲", "◃"], False),
    "right triangle": (["⊳", "▹"], False),
    "proper subset": (["⊊", "⫋"], False),
    "proper superset": (["⊋", "⫌"], False),
    "subset or equal": (["⊆", "⫅"], False),
    "superset or equal": (["⊇", "⫆"], False),
    "divides": ([r"a\mid b", r"a\vert b"], False),
    "degrees": ([r"30^\circ", "30°"], False),
    "angle fences": ([r"\left<x\right>", r"\bigl<x\bigr>", r"\langle x\rangle", "〈x〉", "⟨x⟩"], False),
    "blackboard R": ([r"\mathbb{R}", "ℝ", r"\mathds{R}"], False),
    "blackboard N": ([r"\mathbb{N}", "ℕ"], False),
    "blackboard one": ([r"\mathbb{1}", "𝟙"], False),
    "fraktur g": ([r"\mathfrak{g}", "𝔤"], False),
    "Unicode maths letters": (["x", "𝑥", "𝐱"], False),
    "prime": (["x'", "x′", r"x^\prime"], False),
    "double prime": (["x''", "x″"], False),
    "triple prime": (["x'''", "x‴"], False),
    "rho": ([r"\rho", "ϱ"], False),
    "kappa": ([r"\kappa", "ϰ"], False),
    "double integral": ([r"\iint f", r"\int\!\int f"], False),
    "triple integral": ([r"\iiint f", r"\int\int\int f"], False),
    "empty superscript": (["x", "x^{}", "x_{}"], False),
    "empty script before a script": ([r"x_{}^2", "x^2"], False),
    "text in a box": ([r"\mbox{hi}", r"\text{hi}"], False),
    "top-level row break": ([r"a=b\\c=d", r"\begin{aligned}a&=b\\c&=d\end{aligned}"], True),
    "raw percent": ([r"5\%+3", "5%+\n3"], True),
}

# Where the fold sits in an equation: alone, after a term, before a relation, inside a call.
CONTEXTS = ["@", "z + @", "@ = 0", "f(@) + 1"]


def in_context(context: str, spelling: str) -> str:
    return context.replace("@", spelling)


# Spellings that look alike but are different symbols, or a different reading: each pair must stay apart.
DISTINCT: list[tuple[str, str]] = [
    (r"A^\top", r"A^{\mathbb{T}}"),
    (r"A^\top", r"A^{\mathcal{T}}"),
    (r"A^\top", r"A^{\mathfrak{T}}"),
    (r"A^{T_1}", r"A^{\top_1}"),
    (r"A^{x_T}", r"A^{x_\top}"),
    (r"\top \land p", r"T \land p"),
    (r"A^{\mathbb{T}x}", r"A^{Tx}"),
    (r"T+x", r"\top+x"),
    ("[[x,y],z]", "[x,[y,z]]"),
    (r"\llbracket x,y\rrbracket", "[[x,y],z]"),
    (r"\bar{x}", r"\overline{xy}"),
    (r"\bar{xy}", r"\overline{xy}"),
    (r"\vec{xy}", r"\overrightarrow{xy}"),
    (r"\vec{1}", r"\overrightarrow{1}"),
    (r"A\cup B", r"A\bigcup B"),
    (r"\pi", "ϖ"),
    (r"x=\pi r", r"x=\varpi r"),
    (r"A\cap B", r"A\bigcap B"),
    (r"A\oplus B", r"A\bigoplus B"),
    (r"A\otimes B", r"A\bigotimes B"),
    ("a∪b", "a⋃b"),
    ("a⊕b", "a⨁b"),
    (r"\Sigma_i", r"\sum_i"),
    (r"\Sigma_{xy}", r"\sum_{xy}"),
    (r"\Pi(x)", r"\prod(x)"),
    (r"\Sigma^{-1}\mu", r"\sum^{-1}\mu"),
    (r"\mathcal{A}", "A"),
    (r"\mathbb{A}", "A"),
    (r"\mathfrak{A}", "A"),
    ("v", "υ"),
    ("w", "ω"),
    ("a", "α"),
    ("ı", "ι"),
    ("ε", "∈"),
    ("=", "≡"),
    ("1", "𝟙"),
    ("Δ", "△"),
    (r"\langle x,y\rangle", "<x,y>"),
    ("ℓ", "l"),
    ("·", "•"),
    ("⊴", "⊵"),
    (r"a\cdot b", r"a\bullet b"),
    (r"\check{x}", r"\breve{x}"),
    ("⊲", "⊳"),
    ("⊊", "⊆"),
    (r"x^2", r"x_2"),
    (r"x^3", r"x^2"),
    ("x'", "x''"),
]
# Pairs where the test for the first must fail on the second, but not the other way: the second holds the
# first as a part (`[z,w]` is a nested sub-expression of `[[z,w]]`), and a test passes on a part of a page.
DISTINCT_ONE_WAY: list[tuple[str, str]] = [
    ("[[z,w]]", "[z,w]"),
    ("30°", "30"),
    (r"\iint f", r"\int f"),
    ("x''", "x'"),
]


def _rewrite(pattern: str, repl: str):
    """A rewrite of a gold equation: `pattern` replaced by `repl`, None when nothing matches."""
    rx = re.compile(pattern)

    def apply(tex: str) -> str | None:
        out = rx.sub(repl, tex)
        return out if out != tex else None

    return apply


def _all(*rewrites):
    def apply(tex: str) -> str | None:
        out = tex
        for r in rewrites:
            out = r(out) or out
        return out if out != tex else None

    return apply


def _empty_script(tex: str) -> str | None:
    """`tex` with an empty subscript after its last symbol, when that symbol carries no script already."""
    last = re.search(r"(?:\\[A-Za-z]+|[A-Za-z0-9])$", tex)
    if not last or "%" in tex or (last.start() and tex[last.start() - 1] in "_^{"):
        return None
    return tex + "_{}"


def _limit(tex: str, at: int) -> str:
    """The lower limit after the operator that ends at `at`: a balanced `{..}`, one character or a command."""
    if tex[at : at + 1] != "_":
        return ""
    at += 1
    if tex[at : at + 1] != "{":
        return re.match(r"\\[A-Za-z]+|.", tex[at:])[0] if tex[at:] else ""
    depth = 0
    for i in range(at, len(tex)):
        depth += {"{": 1, "}": -1}.get(tex[i], 0)
        if depth == 0:
            return tex[at : i + 1]
    return tex[at:]


def _big(command: str, target: str, with_relation: bool):
    r"""A rewrite of `\sum` or `\prod` to Σ or Π: only the operators whose lower limit holds a relation of the
    scorer's list (`with_relation`), or only those whose limit holds none (nor any other relation sign)."""

    def apply(tex: str) -> str | None:
        out, last = [], 0
        for m in re.finditer(rf"\\{command}(?![A-Za-z])", tex):
            limit = _limit(tex, m.end())
            has = bool(re.search(RELATION, limit))
            other = bool(re.search(OTHER_RELATION, limit)) or tex.startswith("\\limits", m.end())
            if has if with_relation else not (has or other):
                out += [tex[last : m.start()], target]
                last = m.end()
        out.append(tex[last:])
        return "".join(out) if last else None

    return apply


NOT_A_LETTER = r"(?![A-Za-z])"
# Not after a delimiter size (`\left\langle` is `\left<`, and `\left‖` is not TeX), nor inside a comment.
NOT_SIZED = "".join(
    f"(?<!\\\\{w}{gap})"
    for gap in ("", " ")
    for w in ("left", "right", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr", "big", "Big", "bigg", "Bigg")
)
# The relations the scorer reads in a sum's or product's lower limit to make Σ and ∑ one symbol:
# `=`, `\neq`, `\in`, `\notin`, `\not\in`, `\leq`, `\geq` (docs/scoring/present-latex.md).
RELATION = r"(?:=|\\(?:neq|ne|in|notin|not|leq|le|geq|ge|leqslant|geqslant|leqq|geqq)(?![A-Za-z]))"
# Not a relation to the scorer, but one to a reader (`<`, `\sim`, `\subset`): left out of the rewrites that
# turn a sum with no relation into Σ, since the verdict there is the scorer's to give.
OTHER_RELATION = (
    r"(?:<|>|\\(?:sim|subset|supset|approx|equiv|to|mid|perp|prec|succ|simeq|cong|propto|l|g|sub|sup)"
    r"(?![A-Za-z]))"
)
# Note: the rewrites below
EQUIVALENT_REWRITES = {
    "a transpose T as \\top": _rewrite(r"\^(?:T|\{T\})(?![A-Za-z0-9_\\{^])", r"^{\\top}"),
    "a transpose \\top as T": _rewrite(r"\^(?:\\top|\{\\top\})(?![A-Za-z0-9_\\{^])", "^{T}"),
    "a transpose as \\intercal": _rewrite(r"\^(?:\\top|\{\\top\})(?![A-Za-z0-9_\\{^])", r"^{\\intercal}"),
    "a double bar as ‖": _rewrite(NOT_SIZED + r"\\\|", "‖"),
    "double brackets as ⟦ ⟧": _all(_rewrite(r"\\llbracket", "⟦"), _rewrite(r"\\rrbracket", "⟧")),
    "\\bar over one symbol as \\overline": _rewrite(r"\\bar\{([A-Za-z0-9])\}", r"\\overline{\1}"),
    "\\overline over one symbol as \\bar": _rewrite(r"\\overline\{([A-Za-z0-9])\}", r"\\bar{\1}"),
    "\\vec over one symbol as \\overrightarrow": _rewrite(r"\\vec\{([A-Za-z0-9])\}", r"\\overrightarrow{\1}"),
    "a long arrow as a short one": _rewrite(
        r"\\long(rightarrow|mapsto|leftarrow|leftrightarrow)" + NOT_A_LETTER, r"\\\1"
    ),
    "a short arrow as a long one": _rewrite(
        r"\\(rightarrow|mapsto|leftarrow|leftrightarrow)" + NOT_A_LETTER, r"\\long\1"
    ),
    "a big operator with a limit as binary": _rewrite(
        r"\\big(cup|cap|oplus|otimes|odot|vee|wedge|sqcup)(?=_)", r"\\\1"
    ),
    "a binary operator with a limit as big": _rewrite(
        r"\\(cup|cap|oplus|otimes|odot|vee|wedge|sqcup)(?=_)", r"\\big\1"
    ),
    "a sum with a relation as Σ": _big("sum", "\\Sigma", True),
    "a product with a relation as Π": _big("prod", "\\Pi", True),
    "\\not\\in as \\notin": _rewrite(r"\\not\\in" + NOT_A_LETTER, r"\\notin"),
    "\\triangleleft as ⊲": _rewrite(r"\\triangleleft" + NOT_A_LETTER, "⊲"),
    "\\subsetneq as ⊊": _rewrite(r"\\subsetneq(?![A-Za-z])", "⊊"),
    "\\supsetneq as ⊋": _rewrite(r"\\supsetneq(?![A-Za-z])", "⊋"),
    "\\subseteq as ⊆": _rewrite(r"\\subseteq(?![A-Za-z])", "⊆"),
    "\\supseteq as ⊇": _rewrite(r"\\supseteq(?![A-Za-z])", "⊇"),
    "\\left< \\right> as \\langle \\rangle": _all(
        _rewrite(r"\\left<", r"\\langle "), _rewrite(r"\\right>", r"\\rangle ")
    ),
    "\\mathbb as a letter": _rewrite(r"\\mathbb\{R\}", "ℝ"),
    "\\mathfrak{g} as 𝔤": _rewrite(r"\\mathfrak\{g\}", "𝔤"),
    "an apostrophe as a prime": _rewrite(r"(?<=[A-Za-z0-9])'(?![A-Za-z'_^])", "′"),
    "\\rho as ϱ": _rewrite(r"\\rho" + NOT_A_LETTER, "ϱ"),
    "\\kappa as ϰ": _rewrite(r"\\kappa" + NOT_A_LETTER, "ϰ"),
    "\\iint as two integrals": _rewrite(r"\\iint" + NOT_A_LETTER, r"\\int\\!\\int "),
    "\\mbox as \\text": _rewrite(r"\\mbox\{", r"\\text{"),
    "\\mid as \\vert": _rewrite(r"\\mid" + NOT_A_LETTER, r"\\vert "),
    "an empty subscript added": lambda tex: _empty_script(tex),
}
# The rewrites that change the symbols, and so must fail the test. (A letter written in place of a command
# is not put after a control word, `\\to\\mathbb{R}` is not `\\toR`: that is another, unknown command.)
DISTINCT_REWRITES = {
    "a transpose T as a blackboard T": _rewrite(r"\^(?:T|\{T\})(?![A-Za-z0-9_\\{^])", r"^{\\mathbb{T}}"),
    "a transpose T as a script T": _rewrite(r"\^(?:T|\{T\})(?![A-Za-z0-9_\\{^])", r"^{\\mathcal{T}}"),
    "a transpose \\top as a fraktur T": _rewrite(
        r"\^(?:\\top|\{\\top\})(?![A-Za-z0-9_\\{^])", r"^{\\mathfrak{T}}"
    ),
    "\\bar over two symbols as \\overline": _rewrite(r"\\bar\{([A-Za-z0-9]{2,})\}", r"\\overline{\1}"),
    "\\overline over two symbols as \\bar": _rewrite(r"\\overline\{([A-Za-z0-9]{2,})\}", r"\\bar{\1}"),
    "\\cup with no limit as \\bigcup": _rewrite(r"\\cup(?![A-Za-z_])", r"\\bigcup"),
    "\\cap with no limit as \\bigcap": _rewrite(r"\\cap(?![A-Za-z_])", r"\\bigcap"),
    "\\bigcup with no limit as \\cup": _rewrite(r"\\bigcup(?![A-Za-z_])", r"\\cup"),
    "\\sum with no relation as Σ": _big("sum", "\\Sigma", False),
    "a blackboard letter as a plain one": _rewrite(r"(?<![A-Za-z])\\mathbb\{([A-Z])\}", r"\1"),
    "a script letter as a plain one": _rewrite(r"(?<![A-Za-z])\\mathcal\{([A-Z])\}", r"\1"),
    "a fraktur letter as a plain one": _rewrite(r"(?<![A-Za-z])\\mathfrak\{([a-zA-Z])\}", r"\1"),
    "\\alpha as a": _rewrite(r"(?<![A-Za-z])\\alpha" + NOT_A_LETTER, "a"),
    "\\ell as l": _rewrite(r"(?<![A-Za-z])\\ell" + NOT_A_LETTER, "l"),
    "\\langle \\rangle as < >": _all(
        _rewrite(NOT_SIZED + r"\\langle" + NOT_A_LETTER, "<"),
        _rewrite(NOT_SIZED + r"\\rangle" + NOT_A_LETTER, ">"),
    ),
    "\\cdot as \\bullet": _rewrite(r"\\cdot" + NOT_A_LETTER, r"\\bullet"),
    # (`ϖ` is the variant form of `π`, as `ϱ` is of `ρ`: the same letter, so no rewrite into another symbol)
}
# One gold equation for each rewrite, so that a run on the fixtures (three equations) is not vacuous.
FIXED_LATEX = [
    r"A^T x + b",
    r"A^{\top} B",
    r"\|x\| + \|y\|",
    r"W\llbracket z \rrbracket",
    r"\bar{x} + \overline{y}",
    r"\vec{v} \cdot \vec{w}",
    r"f \longrightarrow g",
    r"x \mapsto y",
    r"\bigcup_{i} A_i",
    r"\cup_{i} A_i",
    r"\sum_{i=1}^{n} x_i",
    r"\prod_{i=1}^n a_i",
    r"\sum_{i \not\in S} x_i",
    r"a \triangleleft b",
    r"A \subsetneq B",
    r"A \supsetneq B",
    r"A \subseteq B",
    r"A \supseteq B",
    r"\left<x, y\right>",
    r"\mathbb{R}^n",
    r"\mathfrak{g} \otimes V",
    r"f'(x)",
    r"\rho + \pi + \kappa",
    r"\iint f \, dA",
    r"\mbox{hi} x",
    r"a \mid b",
    r"x_1 + y",
    r"A^{\mathcal{T}} + B",
    r"\bar{xy} + \overline{zw}",
    r"A \cup B \cap C",
    r"\sum x_i + \Sigma_y",
    r"\bigcup A",
    r"\mathbb{N} \to \mathcal{A}",
    r"\alpha \ell",
    r"\langle x, y \rangle \cdot z",
]
LATEX = [
    t for t in TESTS if isinstance(t.params, schema.Present) and isinstance(t.params.content, schema.Latex)
]


def _skipped(tex: str) -> bool:
    """A gold the rewrites leave alone: a TeX comment (`%`) hides what follows it, so a symbol after one is
    not on the page."""
    return "%" in tex


def _applies(rewrites: dict, expect: bool):
    """Runs every rewrite on the loaded equations and on FIXED_LATEX, in both directions (the gold rewritten,
    the page rewritten); returns how many rewrites ran and the failures."""
    ran, bad = 0, []
    golds = [(t.id, t.params.content.latex) for t in pool_shard(LATEX)] + [
        (f"fixed {i}", g) for i, g in enumerate(FIXED_LATEX)
    ]
    for name, rewrite in rewrites.items():
        for tid, tex in golds:
            alt = None if _skipped(tex) else rewrite(tex)
            if alt is None:
                continue
            ran += 1
            original = schema.Present(schema.Latex(tex))
            both = (
                passes(schema.Present(schema.Latex(alt)), f"<p>$${escaped(tex)}$$</p>"),
                passes(original, f"<p>$${escaped(alt)}$$</p>"),
            )
            if both != (expect, expect):
                bad.append((name, tid, tex[:60], alt[:60], both))
    return ran, bad


def _fixed_cover(rewrites: dict) -> int:
    """How many of the rewrites apply to some equation of FIXED_LATEX (every one should)."""
    return sum(any(rw(g) is not None for g in FIXED_LATEX) for rw in rewrites.values())


# ------------------------------------------------------------------------------------ raised decimals

# What may stand before a leading raised decimal: the start, a space, an opening bracket, a sign, a currency
# symbol, a relation or an operator, a quote. After a letter, a digit or a closing bracket the dot separates.
BEFORE_A_DECIMAL = [
    "",
    " ",
    "(",
    "[",
    "{",
    "+",
    "-",
    "−",
    "±",
    "$",
    "£",
    "€",
    "¥",
    "<",
    "=",
    "≈",
    "~",
    "×",
    "/",
    ":",
    '"',
    "%",
    "p<",
    "r=",
    " p = ",
]
BEFORE_A_SEPARATOR = ["A", "(a)", "x)", "x]", "x}", "ab", "太原", "Ö", "Vol"]
DIGITS = st.text(string.digits, min_size=1, max_size=8)
SHOWN = st.text(string.ascii_lowercase, min_size=3, max_size=6)


def text_test(text: str, max_diffs: int = 0):
    return schema.Present(schema.Text(text, max_diffs))


# ------------------------------------------------------------------------------------- maths scripts

BASES = ["V", "x", "LC", "T", "H", "W"]
_EQ_WORDS = st.text(string.ascii_lowercase, min_size=3, max_size=7)
SCRIPT = st.text(string.digits, min_size=1, max_size=3)
# How an output writes a script in maths, by the mark: the base and the script.
MATHS = {
    "sub": [
        "${b}_{{{s}}}$",
        "\\({b}_{{{s}}}\\)",
        "$${b}_{{{s}}}$$",
        "\\[{b}_{{{s}}}\\]",
        "$\\mathrm{{{b}}}_{{{s}}}$",
        "$\\mathrm{{{b}_{{{s}}}}}$",
        "$\\text{{{b}}}_{{{s}}}$",
        "$ {b} _ {{{s}}} $",
    ],
    "sup": [
        "${b}^{{{s}}}$",
        "\\({b}^{{{s}}}\\)",
        "$${b}^{{{s}}}$$",
        "\\[{b}^{{{s}}}\\]",
        "$\\mathrm{{{b}}}^{{{s}}}$",
        "$\\mathrm{{{b}^{{{s}}}}}$",
        "$\\text{{{b}}}^{{{s}}}$",
        "$ {b} ^ {{{s}}} $",
    ],
}
MARKUP = {"sub": "{b}<sub>{s}</sub>", "sup": "{b}<sup>{s}</sup>"}
OTHER = {"sub": "sup", "sup": "sub"}


def format_test(before: str, span: str, after: str, marks=(), absent=()):
    return layout_format.Format(before, span, after, 0, tuple(marks), tuple(absent))


@example(words=("the volume ", " was"), base="V", script="1", kind="sub")
@given(
    st.tuples(_EQ_WORDS.map(lambda w: w + " "), _EQ_WORDS.map(lambda w: " " + w)),
    st.sampled_from(BASES),
    SCRIPT,
    st.sampled_from(["sub", "sup"]),
)
def test_a_script_written_in_maths_gets_the_verdicts_of_the_same_script_in_markup(words, base, script, kind):
    r"""A format test for a subscript or a superscript (`V` then `1` as `$V_1$`, `x^{2}`, `\(..\)`, `$$..$$`,
    `\[..\]`, a `\mathrm` or `\text` base, spaces around the operator) has on the maths page the verdict
    it has on the same text in `<sub>` or `<sup>`: pass for its own kind, fail for the other kind, and the
    same verdict for each negative test.
    Why it matters for a score: a system that writes an index as maths is as right as one that writes
    markup."""
    # Given words around a base and a script, written in maths and in markup
    before, after = words
    markup = f"<p>{before}{MARKUP[kind].format(b=base, s=script)}{after}</p>"
    tests = [
        format_test(before + base, script, after, marks=[kind]),
        format_test(before + base, script, after, marks=[OTHER[kind]]),
        format_test(before + base, script, after, absent=[kind]),
        format_test(before + base, script, after, absent=[OTHER[kind]]),
    ]

    def verdicts(page):
        with chain.page_run():
            return [passes(p, page) for p in tests]

    expected = verdicts(markup)
    assert expected == [True, False, False, True], expected
    for spelling in MATHS[kind]:
        # When the same script is written in maths; Then each test has the verdict it has on the markup
        page = f"<p>{before}{spelling.format(b=base, s=script)}{after}</p>"
        with witness_check(locals()):
            assert verdicts(page) == expected, spelling


@pytest.mark.parametrize(
    "maths, markup, before, span, after, kind",
    [
        ("word${}^{a}$ note", "word<sup>a</sup> note", "word", "a", " note", "sup"),
        ("$0.06^{a}$ m", "0.06<sup>a</sup> m", "0.06", "a", " m", "sup"),
        ("${}^{14}\\mathrm{C}$", "<sup>14</sup>C", "", "14", "C", "sup"),
        ("$E_{c}$ is", "E<sub>c</sub> is", "E", "c", " is", "sub"),
        (r"$\mathrm{H_2O}$", "H<sub>2</sub>O", "H", "2", "O", "sub"),
        (r"$1.5 \times 10^{-3}$ m", "1.5×10<sup>-3</sup> m", "1.5×10", "-3", " m", "sup"),
        (r"$\Delta T_c$", "ΔT<sub>c</sub>", "ΔT", "c", "", "sub"),
        (r"$\epsilon_r$ and", "ε<sub>r</sub> and", "ε", "r", " and", "sub"),
        (r"$\mu_0 x$", "μ<sub>0</sub>x", "μ", "0", "x", "sub"),
        (r"$\left( x^2 \right)$", "(x<sup>2</sup>)", "(x", "2", ")", "sup"),
    ],
)
def test_a_footnote_mark_an_isotope_or_a_symbol_script_in_maths_matches_its_markup(
    maths, markup, before, span, after, kind
):
    r"""A script after an empty base (`${}^{a}$`, `${}^{14}\mathrm{C}$`), inside a font group
    (`\mathrm{H_2O}`) or beside a symbol command (`\times`, `\Delta`, `\epsilon`, `\mu`, `\left(`) has the
    verdicts of the same text in markup, for the test of its kind and the negative test of its kind.
    Why it matters for a score: footnote marks, isotopes, chemical formulas and physical quantities are
    what format tests of scripts hold."""
    # Given the same text in maths and in markup; When the positive and the negative test run on both
    for p in (
        format_test(before, span, after, marks=[kind]),
        format_test(before, span, after, absent=[kind]),
        format_test(before, span, after, marks=[OTHER[kind]]),
    ):
        # Then the verdicts agree, and the positive one passes
        with witness_check(locals()):
            assert passes(p, f"<p>{escaped_maths(maths)}</p>") == passes(p, f"<p>{markup}</p>"), (maths, p)
    assert passes(format_test(before, span, after, marks=[kind]), f"<p>{escaped_maths(maths)}</p>")


def escaped_maths(s: str) -> str:
    """Maths as a page holds it: `<` and `&` escaped, so the page is the text."""
    return s.replace("&", "&amp;").replace("<", "&lt;")


KINDS_OF_MARK = ("bold", "italic", "underline", "strike")
V1 = ("the volume V", "1", " was")


@pytest.mark.parametrize("kind", KINDS_OF_MARK)
def test_maths_never_satisfies_a_bold_italic_underline_or_strike_test(kind):
    r"""A bold, italic, underline or strikethrough test fails on a page whose only marks are scripts in
    maths (`$V_1$`, `$\mathrm{V}_1$`, `\(V^{2}\)`), and the negative test for the mark passes there: maths
    carries no such mark.
    Why it matters for a score: maths is not bold or italic markup, so it never satisfies the test of one,
    and it is not one either, so the negative test holds (a negative claim needs no mark anywhere)."""
    # Given pages that write the span's script, a bold letter or an italic one in maths and nothing in markup
    pages = [
        "<p>the volume $V_1$ was</p>",
        "<p>the volume \\(V_1\\) was</p>",
        "<p>the volume $$V_1$$ was</p>",
        "<p>the volume $V^{1}$ was</p>",
        "<p>the volume $\\mathrm{V}_1$ was</p>",
    ]
    # Note: `$\\mathbf{V}_1$` and `$\\mathit{V}_1$` left this list: a style command in maths is the style, one
    # form (styled letter = element = LaTeX command), so the page has the mark
    for page in pages:
        # When the positive test and the negative test of the mark run; Then the positive fails, the negative
        # holds
        with witness_check(locals()):
            assert not passes(format_test(*V1, marks=[kind]), page), page
        with witness_check(locals()):
            assert passes(format_test(*V1, absent=[kind]), page), page


@pytest.mark.parametrize(
    "page, marks, absent",
    [
        ("<p>the volume $V_2$ was</p>", ["sub"], []),
        ("<p>the volume $V_{12}$ was</p>", ["sub"], []),
        ("<p>the volume $V^1$ was</p>", ["sub"], []),
        ("<p>the volume $V_1$ was</p>", ["sup"], []),
        ("<p>the volume $\\frac{V}{2}_1$ was</p>", ["sub"], []),
        ("<p>the volume $V_{1_2}$ was</p>", ["sub"], []),
        ("<p>the volume <code>$V_1$</code> was</p>", ["sub"], []),
        ("<p>the volume $V_1$ was</p>", [], ["sub"]),
        ("<p>the volume $V^1$ was</p>", [], ["sup"]),
        ("<p>it cost $5 and then $6_1, so the volume V1 was</p>", ["sub"], []),
    ],
)
def test_a_script_that_is_not_the_span_or_not_a_script_does_not_pass_a_script_test(page, marks, absent):
    """A subscript test for span `1` fails on `$V_2$` and `$V_{12}$`, on a superscript, on a script after a
    fraction or a root or inside another script, on maths in `<code>`, and on a price; the superscript
    test fails on a subscript; the negative tests for `sub` or `sup` fail on a page that writes that
    script in maths.
    Why it matters for a score: the fold of a script must not read a script that is not there, nor read
    the wrong one."""
    # Given a page that does not write the span as the mark the test asks for
    # When the test runs; Then it fails
    assert not passes(format_test(*V1, marks=marks, absent=absent), page), page


def test_maths_in_code_is_not_read_as_a_script_and_maths_beside_it_is():
    """A negative test for `sub` passes on a page whose only maths is in `<code>`, `<pre>` or `<kbd>` (no
    script is on the page) and fails once the same maths stands outside code, where its script is a mark; a
    positive test for `sub` passes only on that page.
    Why it matters for a score: a shell variable in a listing is not a subscript, and a script printed as
    running text is one."""
    # Given a context with no script of its own, and maths with a script in code or beside the code
    negative, positive = (
        format_test("the volume V", "1", " was", absent=["sub"]),
        format_test("the volume V", "1", " was", marks=["sub"]),
    )
    for code in ("<code>$a_2$</code>", "<pre>$a_2$</pre>", "<kbd>\\(a_2\\)</kbd>"):
        with witness_check(locals()):
            assert passes(negative, f"<p>the volume V1 was</p>{code}"), code
        # When the maths stands outside the code; Then its script is a mark on the page, and the span's
        # context is not it
        with witness_check(locals()):
            assert passes(negative, "<p>the volume V1 was</p><p>$a_2$</p>")
    assert not passes(positive, "<p>the volume <code>$V_1$</code> was</p>")
    assert passes(positive, "<p>the volume $V_1$ was</p>")


SUN_EARTH_TEXT = [("M⊙", "M☉"), ("M⊕", "M♁"), ("M⊕", "M🜨"), ("M♁", "M🜨"), ("M☉", "M⊙")]


def test_rewriting_an_equation_into_an_equivalent_spelling_keeps_its_verdict():
    r"""Each rewrite that keeps the rendered symbols (a transpose, a norm bar, double brackets, a bar or
    vector arrow over one symbol, a long arrow, a binary or big operator with limits, Σ or Π over a
    relation, a triangle, a subset, an angle fence, a blackboard or fraktur letter, a prime, a Greek
    variant, a double integral, `\mbox`, `\mid`, an empty script), applied to a loaded equation test's
    gold or to the page that writes its answer, leaves the test passing.
    Why it matters for a score: the real equations of the dataset are written in one spelling, and a
    system that writes the other must be graded the same."""
    # Given each loaded equation test (the gold, and the page that holds exactly its answer), and each rewrite
    ran, bad = _applies(EQUIVALENT_REWRITES, True)
    # When the rewrite changes the gold or the page; Then the test still passes in both
    assert not bad, bad[:5]
    assert ran >= _fixed_cover(EQUIVALENT_REWRITES) and _fixed_cover(EQUIVALENT_REWRITES) == len(
        EQUIVALENT_REWRITES
    ), "every rewrite applies to some fixed equation"


def test_rewriting_an_equation_into_a_different_symbol_fails_its_test():
    """Each rewrite that changes the rendered symbols (a transpose into a blackboard, script or fraktur T, a
    bar over two symbols into a long overline, a binary operator into a big one with no limit, a Σ for a
    sum with no relation, a blackboard, script or fraktur letter into a plain one, α into a, ℓ into l,
    angle fences into signs, a dot into a bullet), applied to a loaded equation test's gold or to the page
    that writes its answer, makes the test fail.
    Why it matters for a score: a fold that joined distinct symbols would pass a page with the wrong
    symbol."""
    # Given each loaded equation test, and each rewrite that changes a symbol
    ran, bad = _applies(DISTINCT_REWRITES, False)
    # When the rewrite changes the gold or the page; Then the test fails in both
    assert not bad, bad[:5]
    assert _fixed_cover(DISTINCT_REWRITES) == len(DISTINCT_REWRITES), (
        "every rewrite applies to some fixed equation"
    )
    assert ran


@example(opening="", digits="79", shown="word")
@given(st.sampled_from(BEFORE_A_DECIMAL), DIGITS, SHOWN)
def test_a_leading_raised_dot_is_not_a_decimal_point_in_either_order(opening, digits, shown):
    """A text test for a leading decimal written with a full stop (`.79`, `p<.05`, `(.5)`, `-.25`, `£.5`)
    fails on a page that writes it with a raised dot (`·`), and the other way round, after the start of the
    text, a space, an opening bracket, a sign, a currency symbol, a relation or an operator: a raised dot is
    a mark of its own, not a decimal point (law "Each fold family folds exactly the set it names").
    Why it matters for a score: the raised dot separates and multiplies; a number that a model prints
    with one is not the number the gold writes with a full stop."""
    # Given a leading decimal with an opening before it, in the gold with a full stop, in the page with a dot
    # (preceded by a word and a space, so the opening is not at the start of the text)
    for lead in ("", f"{shown} "):
        stop, raised = f"{lead}{opening}.{digits}", f"{lead}{opening}·{digits}"
        # When each is the gold and the other the page; Then the test fails
        assert not passes(text_test(stop), f"<p>{escaped(raised)}</p>"), (stop, raised)
        assert not passes(text_test(raised), f"<p>{escaped(stop)}</p>"), (raised, stop)
        # And a text test with its own spelling passes (so the fold does not lose the digits)
        assert passes(text_test(raised), f"<p>{escaped(raised)}</p>")


@example(before="A", digits="1")
@given(st.sampled_from(BEFORE_A_SEPARATOR), DIGITS)
def test_a_raised_dot_after_a_letter_or_a_closing_bracket_is_not_a_decimal_point(before, digits):
    """A text test for `A·1`, `(a)·1`, `x)·2`, `x]·2`, `x}·2`, `ab·5`, `太原·2020` fails on a page that writes
    the same with a full stop, and the other way round: after a letter, a digit-less word or a closing
    bracket the dot separates or multiplies, and is not a decimal point.
    Why it matters for a score: `太原·2020` is a place and a year, not a number."""
    # Given a raised dot after a letter or a closing bracket; When the gold has the dot, the page a full stop
    raised, stop = f"{before}·{digits}", f"{before}.{digits}"
    # Then the test fails in both orders, and passes on its own spelling
    assert not passes(text_test(stop), f"<p>{escaped(raised)}</p>"), (stop, raised)
    assert not passes(text_test(raised), f"<p>{escaped(stop)}</p>"), (raised, stop)
    assert passes(text_test(raised), f"<p>{escaped(raised)}</p>")


# --- test_markdown_math_spans


# Bodies whose underscores and asterisks markdown would read as emphasis.
BODIES = [
    r"{X_i}_{i>n_0}",
    r"\sigma({W_i}_{i})",
    "a_1*b_2",
    "x_i_j",
    r"\{x\}",
    "a*b_1*c",
    r"\frac{a_1}{b_2}_k",
    "u_{n}_m",
]
DELIMITERS = ["$ {} $", "${}$", "$$ {} $$", "$${}$$", r"\( {} \)", r"\({}\)", r"\[ {} \]"]


@given(st.sampled_from(BODIES), st.sampled_from(DELIMITERS))
def test_math_in_markdown_is_left_as_written_and_the_rest_is_read(body, delimiter):
    """The markdown converter returns a math span byte for byte, padded with spaces or not, in
    `$..$`, `$$..$$`, `\\(..\\)` and `\\[..\\]`, and still reads the emphasis outside it.
    Why it matters for a score: an underscore inside math is a subscript, not emphasis; a page
    that writes `$ X_i $` has written the equation, which markdown must not change."""
    math = delimiter.replace("{}", body, 1)
    assert math in markdown.to_html(f"Then {math} holds."), math
    html = markdown.to_html(f"*e* then {math} and _f_ then")
    assert math in html and "<em>e</em>" in html and "<em>f</em>" in html, (math, html)


PRICES = ["costs $5 and $6 today", "$5 and $6", "a $5 fee, a $6 fee, and _more_", "from $10 to $20 *each*"]


@given(st.sampled_from(PRICES))
def test_two_prices_are_not_math_and_convert_as_before(text):
    """A sentence with two prices (`$5 and $6`) is no math span: its dollars stay as written and the
    emphasis around them converts as it does without dollars.
    Why it matters for a score: a price is not an equation, so protecting math must not hold the
    text between two prices."""
    plain = markdown.to_html(text.replace("$", "USD"))
    assert markdown.to_html(text) == plain.replace("USD", "$"), text


HELD_SPANS = [
    "$x$",
    "$ x $",
    "$$x$$",
    r"\(x\)",
    r"\[x\]",
    r"$\alpha+1$",
    "<table><tr><td>a</td></tr></table>",
]
MARKS = ["**", "__", "*", "_", "~~"]
NEIGHBOURS = ["", "w", ".", " ", "("]


@given(
    st.sampled_from(HELD_SPANS),
    st.sampled_from(MARKS),
    st.sampled_from(NEIGHBOURS),
    st.sampled_from(["before", "after"]),
)
def test_holding_a_span_is_invisible_to_the_markdown_parse(span, mark, neighbour, side):
    """The markdown converter opens and closes emphasis beside a held span (math, a table) as it
    does beside the text it stands for: a stand-in of the same first and last character class, left
    unheld, gives the same emphasis.
    Why it matters for a score: `**a** $x$**. Later we show** $y$ **b**` lost its bold when the
    placeholder read as a letter beside the marker, and a page's emphasis shifts the words a text
    test finds."""
    stand = "".join("!" if not c.isalnum() else c for c in (span[0], "q", span[-1]))
    if side == "before":
        make = lambda s: f"{mark}a{neighbour}{mark}{s} z"
    else:
        make = lambda s: f"z {s}{mark}{neighbour}a{mark}"
    got = markdown.to_html(make(span)).replace(span, "S")
    want = markdown.to_html(make(stand)).replace(stand, "S")
    assert got == want, (make(span), got, want)
    assert markdown.to_html("**a** $x$**. Later we show** $y$ **b**").count("<strong>") == 3


# --- test_tex_symbols


COMMANDS = sorted(texsymbols.SYMBOLS)
WRAPPERS = ["${}$", "$${}$$", "\\({}\\)", "\\[{}\\]"]


def gold(text: str):
    return schema.Present(schema.Text(text, 0))


SPANS = [
    "'$' + r'\\dots ' * 15000 + '$'",
    "'$$' + r'\\dots\\dots' * 5000 + '$$'",
    "'$' + '{' * 3000 + 'x' + '}' * 3000 + '$'",
    "r'$\\frac{1}{' * 500 + 'x' + '}$' * 500",
    "'$' + r'\\sqrt' * 3000 + ' x$'",
    "'$' + r'\\left(' * 3000 + 'x' + r'\\right)' * 3000 + '$'",
]




@given(st.integers(1, 70), st.sampled_from(["brace", "left", "frac"]))
def test_nesting_up_to_the_bound_renders_and_past_it_does_not(depth, shape):
    """Math nested up to `caps.MAX_NESTING` levels renders, and past it does not: the same input gives
    the same verdict every time, whatever the machine's stack.
    Why it matters for a score: the bound is a documented rule, not an accident of a thread's stack."""
    # Given x nested `depth` levels in one of three shapes
    tex = {
        "brace": "{" * depth + "x" + "}" * depth,
        "left": "\\left(" * depth + "x" + "\\right)" * depth,
        "frac": "\\frac{1}{" * depth + "x" + "}" * depth,
    }[shape]
    # When KaTeX reads it; Then it renders exactly when the depth is within the bound
    assert (katexread.symbols(tex) is not None) == (depth <= caps.MAX_NESTING)


HUGE = [
    "'x+' * 2_500_000",
    "'x' * 5_000_000",
    "'{' * 60 + 'x' * 5_000_000 + '}' * 60",
    "r'\\dots' * 1_000_000",
]


LINES = {HUGE[0]: 600, HUGE[1]: 600, HUGE[2]: 1700, HUGE[3]: 600}


@pytest.mark.cpu_relative
@pytest.mark.parametrize("span", HUGE)  # (one row each: a row reads five million characters, minutes)
def test_a_span_of_millions_of_characters_is_cut_off_within_the_limits_and_reads_as_no_math(span):
    """A math span of five million characters is cut off by the engine's time, memory or stack limit
    (`caps.TIME_MS`, `MEMORY_MB`, `STACK_KB`) and reads as no math: the call returns within the time
    limit and a margin, the span gives no symbols, the page's other math still counts, and the same thread
    reads ordinary math after the cut-off.
    Why it matters for a score: one huge output must cost a bounded time and memory, never hang the run."""
    # Given a page of an ordinary equation and a huge span, and the same span at a tenth of its size
    # Note: the page holds the span cut to half the read-text cap: a page over that cap is a degenerate output
    # and is not read (`bounded_pages`)
    # Note: -I drops PYTHONPATH, so the child is pointed at the package this test imported (the mutation
    # check's copy of it) and at the tests' `support` folder
    tenth = re.sub(r"\d[\d_]{6,}", lambda m: str(int(m[0].replace("_", "")) // 10), span)
    code = (
        f"import sys, time\n"
        f"sys.path.insert(0, {str(Path(katexread.__file__).parents[2])!r})\n"
        f"sys.path.insert(0, {str(Path(__file__).parents[1])!r})\n"
        f"from omni_parse_bench.math import katex, katexread\n"
        f"from omni_parse_bench.scorers.unit_tests import ops\n"
        f"from support.work_lines import lines_run\n"
        f"import resource\n"
        f"tex = {span}\n"
        f"small = {tenth}\n"
        "lines = []\n"
        "katexread.symbols('a+b')\n"
        "rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss\n"
        "for text in (small, tex):\n"
        "    katexread.clear_caches()\n"
        "    katex.parse_equation_mathml.cache_clear()\n"
        "    t = time.monotonic()\n"
        "    n, cut = lines_run(lambda: katexread.symbols(text))\n"
        "    took = time.monotonic() - t\n"
        "    lines.append(n)\n"
        "grown = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - rss\n"
        f"html = '<p>$x^2 + y$</p><p>$' + tex[: {caps.MAX_TEXT // 2}] + '$</p>'\n"
        "print(cut, took < 120, ops.match_math('x^2 + y', html), "
        "katexread.symbols('a+b') is not None)\n"
        "print(lines)\n"
        "print(grown, sys.platform)\n"
    )
    # When a process reads it; Then it ends in bounded time, the span reads as no math, the rest still reads
    # Note: the 120 s are the backstop for the engine's own time limit (a line count cannot see it; the call
    # took 2 to 4 s here, counting lines); the 360 s on the process cover both calls and the startup
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=360)
    assert out.returncode == 0, (out.returncode, out.stderr[-300:])
    verdict, lines, grown = out.stdout.strip().split("\n")
    assert verdict == "None True (True, '') True", out.stdout
    # And a span over the size limit is refused on its length, before any copy or parse of it: the process
    # grows by little more than the string itself (`ru_maxrss` is bytes on macOS, kilobytes elsewhere)
    kb, platform = grown.split()
    assert int(kb) * (1 if platform == "darwin" else 1024) < 40_000_000, grown
    # And the Python side did a bounded amount of work however long the span: measured 210 lines (810 for
    # the nested one) at a tenth and at the full size, for twice that
    assert all(n <= LINES[span] for n in eval(lines)), (lines, LINES[span])


# --- test_bracket_surd_heading
RADICANDS = st.sampled_from(["2", "q", "x", "{x+1}", "n"])

SPACES = st.sampled_from(["\\,", "\\;", "\\:", "\\quad", "\\ ", "\\qquad", "\\!"])

SYMBOLS = st.sampled_from(["\\surd", "\\sqrt"])

LEFT = st.sampled_from(["a ", "x + ", "f = "])

RIGHT = st.sampled_from(["= 0", "+ 1", ""])


def eq(gold: str, page: str) -> bool:
    return passes(schema.Present(schema.Latex(gold)), f"<p>$${page}$$</p>")




@given(SYMBOLS, RADICANDS, SPACES, LEFT, RIGHT, st.integers(0, 1))
def test_a_changed_radicand_or_symbol_still_fails_beside_spacing(sym, rad, space, left, right, how):
    """The same test fails the page with another radicand or another symbol, whatever spacing stands
    beside it.
    Why it matters for a score: the spacing is free, the equation's symbols are not."""
    gold = f"{left}{sym} {rad} {right}".strip()
    other_rad = "k" if rad != "k" else "m"
    page = (
        f"{left}{sym} {other_rad} {space} {right}".strip()
        if how == 0
        else f"{left}\\partial {rad} {space} {right}".strip()
    )
    assert not eq(gold, page), (gold, page)


# --- test_doc_contradictions


def test_a_math_span_reads_its_colon_degree_and_range_as_plain_text_does():
    """A gold of plain text passes on a page that writes it inside a math span when the span only
    holds what the
    text holds: a time or ratio with a colon (`$1:22$`), a number and a degree sign written `^\\circ` then a
    number (`$09^\\circ 15$`), a range inside `\\text` (`$\\text{x 12-34}$`); with one digit or the separator
    changed it fails.
    Why it matters for a score: a system that sets a time or an angle in math has transcribed the
    same text."""

    @given(st.integers(0, 9), st.integers(10, 59), st.integers(10, 59))
    def check(h, m, n):
        for gold, math in (
            (f"{h}:{m}", f"${h}:{m}$"),
            (f"0{h}° {m}", f"$0{h}^\\circ {m}$"),
            (f"x {m}-{m + 1}", f"$\\text{{x {m}-{m + 1}}}$"),
        ):
            assert reads(gold, f"<p>{math}</p>"), (gold, math)
        assert not reads(f"{h}:{m}", f"<p>${h}:{m + 1}$</p>")
        assert not reads(f"{h}:{m}", f"<p>${h};{m}$</p>")
        assert not reads(f"0{h}° {m}", f"<p>$0{h}^\\circ {m + 1}$</p>")
        assert not reads(f"x {m}-{m + 1}", f"<p>$\\text{{x {m}-{m + 2}}}$</p>")

    check()




def test_a_number_in_math_is_found_whatever_the_delimiter():
    """A gold `r = −0.23` passes on a page whose math holds `r = -0.23^b` in `$ $`, `\\( \\)` or `\\[ \\]`
    delimiters alike; with another digit it fails in each.
    Why it matters for a score: the delimiters are how a system writes math, not what it says."""

    @given(st.integers(10, 99), st.sampled_from(["b", "a", "*"]))
    def check(d, mark):
        for left, right in (("$", "$"), ("\\(", "\\)"), ("\\[", "\\]")):
            assert reads(f"r = −0.{d}", f"<p>{left} r = -0.{d}^{mark} {right}</p>"), (left, d)
            assert not reads(f"r = −0.{d}", f"<p>{left} r = -0.{d + 1}^{mark} {right}</p>"), (left, d)

    check()




# --- test_fold_steps_and_table_rules


def reads(gold: str, page: str, max_diffs: int = 0) -> bool:
    """Whether a text test of `gold` passes on a page whose one paragraph is `page`."""
    return passes(_fs_text_test(gold, max_diffs), f"<p>{escaped(page)}</p>")










PLAIN_AS_MATH = [  # (the text the gold writes, its inline LaTeX, the same with a wrong digit or letter)
    ("(n = 15)", "($ n=15 $)", "($ n=16 $)"),
    ("(n = 15)", "($n=15$)", "($n=51$)"),
    ("(n = 15)", "(\\( n=15 \\))", "(\\( m=15 \\))"),
    # (maths draws no blank, laws.md section on spacing: the blanks between a number and its words are the
    # blanks of a text group, `\\text{ to }`; written bare, `0.40 to` is `0.40to`, one edit away)
    (
        "<0.40 to ≥0.30 g/L",
        "$ <0.40\\text{ to }\\ge0.30\\text{ g/L} $",
        "$ <0.40\\text{ to }\\ge0.31\\text{ g/L} $",
    ),
    ("p < 0.05", "$p < 0.05 $", "$p < 0.06 $"),
    ("channels 256 + 320 = 576 ok", "channels $ 256+320=576 $ ok", "channels $ 256+320=577 $ ok"),
    ("on 15th June", "on 15$ ^{th} $ June", "on 15$ ^{st} $ June"),
]


def test_plain_text_written_as_inline_latex_is_the_text_it_renders():
    """A gold written as plain text (`(n = 15)`, `<0.40 to ≥0.30 g/L`, `15th`) is found in an output
    that writes the
    same text as inline LaTeX (`($ n=15 $)`, `$ <0.40 to \\ge0.30 g/L $`), for `present`, `order`,
    `repeat` and a
    `table_cell` cell alike; a wrong digit or letter inside the math still fails.
    Why it matters for a score: a model that sets plain text in a math span has read the page; the
    page's text is
    what the span renders."""
    for gold, math, wrong in PLAIN_AS_MATH:
        page, bad = f"<p>{math}</p>", f"<p>{wrong}</p>"
        with witness_check(locals()):
            assert passes(_fs_text_test(gold), page), (gold, math)
        with witness_check(locals()):
            assert not passes(_fs_text_test(gold), bad), (gold, wrong)
        order = text_claims.Order("zzz", gold, 0)
        with witness_check(locals()):
            assert passes(order, f"<p>zzz</p>{page}"), (gold, math)
        with witness_check(locals()):
            assert not passes(order, f"<p>zzz</p>{bad}"), (gold, wrong)
        with witness_check(locals()):
            assert passes(repeat_runner.Repeat(schema.Text(gold, 0), 1), page), (gold, math)
        with witness_check(locals()):
            assert not passes(repeat_runner.Repeat(schema.Text(gold, 0), 1), bad), (gold, wrong)
        with witness_check(locals()):
            assert _fs_cell_passes(_fs_cell_test(gold), _fs_rows_html([[_fs_td(math)]])), (gold, math)
        with witness_check(locals()):
            assert not _fs_cell_passes(_fs_cell_test(gold), _fs_rows_html([[_fs_td(wrong)]])), (gold, wrong)
    for n in range(1, 21):
        paren, stop = chr(0x2474 + n - 1), chr(0x2488 + n - 1)
        with witness_check(locals()):
            assert reads(f"see ({n})", f"see {paren}") and reads(f"see {paren}", f"see ({n})"), n
        with witness_check(locals()):
            assert reads(f"see {n}.", f"see {stop}") and reads(f"see {stop}", f"see {n}."), n
        with witness_check(locals()):
            assert not reads(f"see {n}", f"see {paren}") and not reads(f"see {paren}", f"see {n}"), n


# --- test_operator_classes


# --- test_reader_uniform




OPERATOR_PAIRS = [
    ("Cannabis (n=22464)", "Cannabis (n = 22464)"),
    ("n=5", "n = 5"),
    ("a=5", "a = 5"),
    ("60+ 5432", "60 + 5432"),
    ("60+5432", "60 + 5432"),
    ("x<3", "x < 3"),
    ("kg=40", "kg = 40"),
]


@given(
    st.sampled_from(["a=b", "x=1", "f=g"]),
    st.sampled_from(["+", "-", "/", "*", "\\cdot", "\\times", "\\div"]),
    st.sampled_from(["c", "2"]),
)
def test_an_equation_with_a_term_added_after_it_is_not_the_equation(gold, op, operand):
    """On a page that holds `gold` as `$gold$`, `present` finds it; on `$gold op operand$` (a term
    added) or `$operand op gold$` (a term before it) it does not; and the equation followed by a
    comma, a full stop or a second span, or after another statement, is still found.
    Why it matters for a score: `ops.match_math` says an added term fails
    (docs/scoring/present-latex.md); a match that ends mid-expression passes a different
    equation."""

    def found(tex):
        return _ops.match_math(gold, views.html(f"<p>{tex}</p>").html)[0]

    assert found(f"${gold}$")
    tight = " " if op.startswith("\\") else ""  # `\cdot c`, not the unknown command `\cdotc`
    assert not found(f"${gold}{op}{tight}{operand}$"), (gold, op, operand)
    assert not found(f"${gold} {op} {operand}$"), (gold, op, operand)
    assert found(f"${gold}.$") and found(f"${gold}$, ${operand}$")
    # and before it: an operand and an operator continue its first term
    assert not found(f"${operand}{op}{tight}{gold}$"), (gold, op, operand)
    assert found(f"$x=1, {gold}$") and found(f"${operand}$ and ${gold}$")
    # the border of a span is the border of an expression: neighbouring spans never continue each other
    assert found(f"${operand}$ ${gold}$")
    assert found(f"${gold}$ ${op}{tight}{operand}$"), (gold, op, operand)
    assert _ops.match_math("-" + gold, views.html(f"<p>${operand}$ $-{gold}$</p>").html)[0]






@given(
    st.sampled_from(["L", "f", "x"]),
    st.sampled_from(["i", "ab", "n+1"]),
    st.sampled_from(["'", "''", "\\prime"]),
    st.booleans(),
)
def test_a_prime_after_a_braced_subscripted_base_reads_as_after_the_bare_base(base, sub, prime, flip):
    """`{L_i}'`, `L_i'`, `L_i^\\prime` and `L_{i}'` are one symbol: each is found for another, and none for a
    different subscript or a different number of primes.
    Why it matters for a score: the braces only group the base; the glyphs on the page are the same."""
    spellings = [
        f"{{{base}_{{{sub}}}}}{prime}",
        f"{base}_{{{sub}}}{prime}",
        f"{base}_{{{sub}}}^{{{prime}}}" if prime == "\\prime" else f"{base}_{{{sub}}}{prime}",
    ]
    gold, page = (spellings[1], spellings[0]) if flip else (spellings[0], spellings[1])

    def found(g, tex):
        return _ops.match_math(g, views.html(f"<p>${tex}$</p>").html)[0]

    assert found(gold, page) and found(page, gold), (gold, page)
    assert not found(gold, f"{{{base}_{{z}}}}{prime}")
    assert not found(gold, f"{{{base}_{{{sub}}}}}")


@given(st.sampled_from(["ax^2", "x^{n}", "y^2z", "e^{-x}"]), st.integers(min_value=0, max_value=2))
def test_a_claim_cut_inside_a_dollar_span_reads_its_dollar_as_a_character(body, cut):
    """A text claim quoted from a page up to a point inside a `$..$` span (its `$` opened, never
    closed) is not the page's span: its `$` is a character and its caret stays a caret, as they read on a
    page, so the claim does not find the page that has the whole span (A1: the claim and the page are read
    by one reader; present-text.md, case `text-caret-open-dollar`).
    Why it matters for a score: gold text cut mid-span is a quote of the page (dickson_p017 ordD0, 4 runs):
    it names a text the page does not draw."""
    head = f"${body} + b"
    quote = ["what is $" + body, "what is " + head, "what is " + head + " + c"][cut]
    page = "<p>what is " + head + " + c = 0$ shall</p>"
    assert not text_claims.found(schema.Text(quote, 0, (), False), views.html(page))[0], quote




# --- test_release_defects
SUBS = st.sampled_from(["i", "0", "j", "n"])

PRIMES = st.sampled_from([("'", "′"), ("''", "″"), ("'''", "‴")])


def equation(gold: str, page: str) -> bool:
    return passes(schema.Present(schema.Latex(gold)), "<p>$$" + page + "$$</p>")


def _rd_present(gold: str, page: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), f"<p>{page}</p>")


TEXT_CMDS = st.sampled_from(["text", "textbf", "textit", "textrm", "mbox"])

PHRASES = st.sampled_from(
    [
        "retain a copy of this request",
        "keep this notice for your own records",
        "return the form to the office by mail",
    ]
)


def page_passes(gold: str, html: str) -> bool:
    return passes(schema.Present(schema.Text(gold, 0)), "<p>" + html + "</p>")


EQUATIONS = st.sampled_from(
    [("x^2+(2m-4)x<0", "x²+(2m-4)x&lt;0"), ("y^2=4ax", "y²=4ax"), ("a^2+b^2=c^2", "a²+b²=c²")]
)

CJK_RUNS = st.text(alphabet=st.sampled_from("因为所以解得由此可故のこうしてカタカナ"), min_size=1, max_size=3)


def latex_page(gold: str, html: str) -> bool:
    return passes(schema.Present(schema.Latex(gold)), f"<p>{html}</p>")


def _rd_repeated(content, count: int, page: str) -> bool:
    return passes(repeat.Repeat(content, count), page)


NAMES = st.sampled_from(["Marcus Thompson", "Albert Smith", "Wolfe Powell"])


_PRIME_BASES = st.sampled_from(["L", "g", "a", "x", "f"])


@given(_PRIME_BASES, SUBS, PRIMES, st.booleans(), st.booleans())
def test_a_unicode_prime_is_the_latex_prime_after_a_subscript_too(base, sub, primes, prime_first, braced):
    """An equation test whose LaTeX writes primes (`L_i'`, `g_0''`) passes the page that writes them
    as the Unicode marks
    (`L_i′`, `g_0″`), and the page that writes the marks passes the test the other way round,
    whether the primes come before or
    after the subscript.
    Why it matters for a score: `′` is a prime, so a system that writes the mark is not penalized
    for an equation it has right."""
    tex, mark = primes
    s = "{" + sub + "}" if braced else sub

    def form(p):
        return f"{base}{p}_{s}" if prime_first else f"{base}_{s}{p}"

    assert equation(form(tex), form(tex))
    assert equation(form(tex), form(mark)), (form(tex), form(mark))
    assert equation(form(mark), form(tex)), (form(mark), form(tex))


@given(_PRIME_BASES, SUBS, PRIMES, st.integers(0, 2))
def test_a_unicode_prime_is_no_other_equation(base, sub, primes, how):
    """The same test fails the page with one prime more, one less (or none), and the page with
    another subscript, whether the
    primes are written as LaTeX or as the Unicode marks.
    Why it matters for a score: reading the mark as a prime must not make a different equation equal."""
    tex, mark = primes
    gold = f"{base}_{sub}{tex}"
    other_sub = "k" if sub != "k" else "m"
    page = {0: f"{base}_{sub}{mark}′", 1: f"{base}_{sub}", 2: f"{base}_{other_sub}{mark}"}[how]
    assert not equation(gold, page), (gold, page)


@given(TEXT_CMDS, PHRASES, st.booleans())
def test_a_text_group_in_math_is_read_as_words_however_long(cmd, phrase, under):
    """A text test that runs from the words before a `$...$` span into the words of its
    `\\text`-style group passes, however many
    blanks or characters the group holds.
    Why it matters for a score: the group is words as printed, so a page that sets a phrase in a
    text group, as many models set
    a bold line of a form, is not marked missing for the limits that apply to math."""
    inner = f"\\{cmd}{{{phrase}}}"
    span = f"$\\underline{{{inner}}}$" if under else f"${inner}$"
    first = " ".join(phrase.split()[:2])
    assert page_passes(f"please note {first}", f"please note {span}"), (cmd, phrase)
    assert page_passes(f"please note {phrase}", f"please note {span}"), (cmd, phrase)


@given(TEXT_CMDS, PHRASES)
def test_a_text_group_with_another_word_still_fails(cmd, phrase):
    """The same test fails when the text group holds another word than the gold's.
    Why it matters for a score: reading a text group as words must not make the page match what
    it does not say."""
    words = phrase.split()
    other = " ".join([*words[:-1], "unrelated"])
    assert not page_passes(f"please note {phrase}", f"please note $\\{cmd}{{{other}}}$"), (cmd, phrase)


@given(PHRASES)
def test_a_long_math_span_is_still_left_as_written(phrase):
    """A math-mode span of more than four rendered blanks, or more than 120 characters, stays as
    written, with its dollars: a
    test that runs from the words before it into it fails.
    Why it matters for a score: the limit keeps two prices (`$5 ... $6`) from being read as math;
    it still applies to math mode."""
    assert not page_passes(f"please note {phrase}", f"please note ${phrase}$"), phrase
    assert not page_passes("costs 5 dollars and then 6", "costs $5 dollars and then $6 more"), phrase


@given(TEXT_CMDS)
def test_a_text_group_past_the_character_limit_is_read_as_words(cmd):
    """A text group of more than 120 characters is read as its words as well.
    Why it matters for a score: the character limit, like the blank limit, counts math mode only."""
    phrase = " ".join(["retain a copy of this request"] * 5)
    assert page_passes(f"please note {phrase}", f"please note $\\{cmd}{{{phrase}}}$"), cmd


@given(EQUATIONS, CJK_RUNS, CJK_RUNS)
def test_a_cjk_character_is_a_word_edge_of_a_plain_equation(eq, before, after):
    """An equation test passes the page that writes it as plain text with CJK characters glued to it
    on either side, as it passes
    with a blank or nothing there.
    Why it matters for a score: CJK text writes no blank between a sentence and its formula
    (`因为x²+...`); the formula is
    there, and one character of it glued is read the same as three."""
    gold, text = eq
    assert latex_page(gold, text)
    assert latex_page(gold, before + text), (gold, before)
    assert latex_page(gold, text + after), (gold, after)
    assert latex_page(gold, before + text + after), (gold, before, after)


@given(EQUATIONS, st.booleans())
def test_full_width_forms_are_their_ascii_in_a_plain_equation(eq, cjk):
    """An equation test passes the page that writes the equation with full-width forms (`（2m-4）`,
    `＜`, `＝`, `＋`, `ｘ`), as it
    passes the ASCII.
    Why it matters for a score: the text fold reads a full-width form as its ASCII; the
    plain-text equation is read as the text is."""
    gold, text = eq
    wide = "".join(
        chr(ord(c) + 0xFEE0) if c in "()=+<" or (c.isascii() and c.isalpha() and c in "xy") else c
        for c in text.replace("&lt;", "<")
    )
    assert latex_page(gold, ("因为" if cjk else "") + wide.replace("<", "&lt;")), (gold, wide)


@given(EQUATIONS)
def test_a_cjk_edge_does_not_make_a_digit_exponent_pass(eq):
    """An equation test whose gold has an exponent fails the page that writes the digit on the line
    (`x2`), with CJK characters
    before it as without.
    Why it matters for a score: the edge frees what stands beside the equation, never a change inside it."""
    gold, text = eq
    flat = text.replace("²", "2")
    assert not latex_page(gold, "因为" + flat), gold


@given(st.sampled_from(["Armijo", "Wolfe", "Newton"]))
def test_text_groups_in_math_are_copies_once(word):
    """A repeat test of a word counts the copies in the text of the page and in the text-mode groups
    of math spans that also hold math, and a span of a
    text group alone once.
    Why it matters for a score: the words of a `\\text{..}` group are prose wherever they stand
    (law `text_groups_are_prose`), as `present` finds them."""
    content = schema.Text(word, 0)
    mixed = f"<p>an {word} rule</p><p>$a \\xleftarrow{{\\text{{{word} conditions}}}} b$</p>"
    assert _rd_repeated(content, 2, mixed) and not _rd_repeated(content, 1, mixed), word
    whole = f"<p>an {word} rule</p><p>$\\text{{{word}}}$</p>"
    assert _rd_repeated(content, 2, whole) and not _rd_repeated(content, 3, whole), word


@given(
    NAMES,
    st.sampled_from(
        [
            "\\underline{{\\text{{{n}}}}}",
            "\\frac{{\\text{{{n}}}}}{{2}}",
            "\\begin{{array}}{{c}} \\text{{{n}}} \\\\ x \\end{{array}}",
            "a + \\text{{{n}}} + b",
        ]
    ),
)
def test_a_text_group_in_math_is_counted_once(name, form):
    """A repeat test of a name written in the paragraph and in a text group of a span of math with
    math beside it counts it twice, and not three or four times,
    whether the page's own reading finds the group or not.
    Why it matters for a score: the words of a `\\text` group are prose wherever they stand (law
    `text_groups_are_prose`), once: a place the page's reading already
    counts is not counted again."""
    page = f"<p>{name} was here</p><p>${form.format(n=name)}$</p>"
    content = schema.Text(name, 0)
    assert _rd_repeated(content, 2, page), page
    assert not _rd_repeated(content, 3, page) and not _rd_repeated(content, 4, page), page
    two = f"<p>${form.format(n=name)}$</p><p>again ${form.format(n=name)}$</p>"
    assert _rd_repeated(content, 2, two), two




@given(
    st.sampled_from(["M + N \\surd q", "a \\surd x + 1", "\\surd q", "N \\surd p"]),
    st.sampled_from(["_{}", "^{}"]),
)
def test_an_empty_script_on_the_radicand_of_a_surd_changes_nothing(tex, script):
    """An equation test that writes `\\surd` over a symbol passes the page that writes that symbol
    with an empty script (`q_{}`), and fails the page whose script holds a symbol.
    Why it matters for a score: an empty script is no symbol, and the radicand it follows is
    still one symbol."""

    def equation(page: str) -> bool:
        return passes(schema.Present(schema.Latex(tex)), "<p>$$" + page + "$$</p>")

    import re

    last = re.search(r"\\surd (\w)", tex)
    marked = tex[: last.end()] + script + tex[last.end() :]
    assert equation(tex) and equation(marked), marked
    assert not equation(tex[: last.end()] + "_{a}" + tex[last.end() :]), tex


@given(
    st.sampled_from(["", "\\underline", "\\textbf", "\\emph", "\\mathrm", "\\boxed"]),
    st.booleans(),
    st.booleans(),
)
def test_an_order_end_inside_a_text_group_of_a_math_span_is_found(command, anchor_inside, right):
    """An order test whose `after` string is written inside the `\\text` group of a `$...$` span
    passes when the words before it are the gold's and fails when they are not, as when the
    string is written after the span.
    Why it matters for a score: the content of a text group is words (law
    `text_groups_are_prose`); a string in it is as findable as one after it."""
    words = "alpha beta" if right else "alpha gamma"
    group = "\\text{" + (words + " (section 3)." if anchor_inside else words) + "}"
    span = "$ " + (command + "{" + group + "}" if command else group) + " $"
    page = f"<p>Adds a {span}{'' if anchor_inside else ' (section 3).'}</p>"
    test = text_claims.Order("alpha beta", "(section 3).", 0)
    assert passes(test, page) == right, (page, right)


# --- test_step2_one_fold
_SPACED_SUBSTRING_PAIRS = [
    ("Arabic", "كتب", "مكتبة"),
    ("Hebrew", "ספר", "ספרים"),
    ("Devanagari", "कर", "करना"),
    ("Armenian", "տուն", "տունը"),
    ("Georgian", "სახლი", "სახლის"),
    ("Latin", "cancer", "cancers"),
]

_SPACED_WHOLE_WORD_PAIRS = [
    ("Arabic", "كتب", "قرأ كتب كثيرة"),
    ("Hebrew", "ספר", "קרא ספר חדש"),
    ("Devanagari", "कर", "यह कर दो"),
    ("Armenian", "տուն", "մեր տուն մեծ"),
    ("Georgian", "სახლი", "ჩემი სახლი აქ"),
    ("CJK", "東京", "東京都"),
]


def _order_test(before: str, after: str) -> T.Test:
    return T.test(
        "p1",
        {
            "id": "t1",
            "test_type": "order",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"before": {"text": before, "max_diffs": 0}, "after": {"text": after, "max_diffs": 0}},
            "settings": {},
        },
    )


@given(st.sampled_from(_SPACED_SUBSTRING_PAIRS))
def test_order_containment_uses_reader_spaced_script_facts_in_both_directions(pair):
    """`lint.r_order_containment` uses `charscripts.script_class == SPACED`, not a Latin/Greek/Cyrillic list:
    a word inside a longer word in Arabic, Hebrew, Indic, Armenian or Georgian is not a containment hit
    (in either before/after direction), while whole-word containment in those scripts and substring
    containment in unspaced scripts (CJK) are hits.
    Why it matters for a score: hard-coding Latin/Greek/Cyrillic flagged valid non-Latin order tests."""
    _script, short, longer = pair
    assert lint.r_order_containment(_order_test(short, longer), "s") == []
    assert lint.r_order_containment(_order_test(longer, short), "s") == []
    for _sc, inner, outer in _SPACED_WHOLE_WORD_PAIRS:
        with witness_check(locals()):
            assert lint.r_order_containment(_order_test(inner, outer), "s") != []
        with witness_check(locals()):
            assert lint.r_order_containment(_order_test(outer, inner), "s") != []


# --- test_step7c_one_latex_reader
def _fmt(
    before: str | None, span: str, after: str | None, kind: str | None = None, absent: str | None = None
):
    return layout_format.Format(before, span, after, 0, (kind,) if kind else (), (absent,) if absent else ())


def _present(gold: str):
    return schema.Present(schema.Text(gold, 0))


FORMAT_PAIRS = [
    (
        "mathbf-pos",
        r"<p>the $\mathbf{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", kind="bold"),
        True,
    ),
    (
        "mathbf-neg",
        r"<p>the $\mathbf{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", absent="bold"),
        False,
    ),
    (
        "textbf-pos",
        r"<p>the $\textbf{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", kind="bold"),
        True,
    ),
    (
        "boldsymbol-pos",
        r"<p>the $\boldsymbol{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", kind="bold"),
        True,
    ),
    (
        "boldsymbol-not-italic",
        r"<p>the $\boldsymbol{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", kind="italic"),
        False,
    ),
    (
        "mathit-pos",
        r"<p>the $\mathit{2023}$ due</p>",
        "<p>the <i>2023</i> due</p>",
        _fmt("the ", "2023", " due", kind="italic"),
        True,
    ),
    (
        "mathit-neg",
        r"<p>the $\mathit{total}$ due</p>",
        "<p>the total due</p>",
        _fmt("the ", "total", " due", absent="italic"),
        True,
    ),
    (
        "textit-pos",
        r"<p>the $\textit{total}$ due</p>",
        "<p>the <i>total</i> due</p>",
        _fmt("the ", "total", " due", kind="italic"),
        True,
    ),
    (
        "emph-pos",
        r"<p>the $\emph{total}$ due</p>",
        "<p>the <i>total</i> due</p>",
        _fmt("the ", "total", " due", kind="italic"),
        True,
    ),
    (
        "underline-pos",
        r"<p>the $\underline{total}$ due</p>",
        "<p>the <u>total</u> due</p>",
        _fmt("the ", "total", " due", kind="underline"),
        True,
    ),
    (
        "sout-pos",
        r"<p>the $\sout{total}$ due</p>",
        "<p>the <s>total</s> due</p>",
        _fmt("the ", "total", " due", kind="strike"),
        True,
    ),
    (
        "st-pos",
        r"<p>the $\st{total}$ due</p>",
        "<p>the <s>total</s> due</p>",
        _fmt("the ", "total", " due", kind="strike"),
        True,
    ),
    (
        "sub-pos",
        r"<p>the volume $V_1$ was</p>",
        "<p>the volume V<sub>1</sub> was</p>",
        _fmt("the volume V", "1", " was", kind="sub"),
        True,
    ),
    (
        "sub-neg",
        r"<p>the volume $V_1$ was</p>",
        "<p>the volume V<sub>1</sub> was</p>",
        _fmt("the volume V", "1", " was", absent="sub"),
        False,
    ),
    (
        "sup-pos",
        r"<p>value $x^{2}$ here</p>",
        "<p>value x<sup>2</sup> here</p>",
        _fmt("value x", "2", " here", kind="sup"),
        True,
    ),
    (
        "max-sub-pos",
        r"<p>peak $T_{\max}$ value</p>",
        "<p>peak T<sub>max</sub> value</p>",
        _fmt("peak T", "max", " value", kind="sub"),
        True,
    ),
    (
        "text-script-pos",
        r"<p>gas $\text{CO}_2$ level</p>",
        "<p>gas CO<sub>2</sub> level</p>",
        _fmt("gas CO", "2", " level", kind="sub"),
        True,
    ),
    (
        "text-script-neg",
        r"<p>gas $\text{CO}_2$ level</p>",
        "<p>gas CO<sub>2</sub> level</p>",
        _fmt("gas CO", "2", " level", absent="sub"),
        False,
    ),
    (
        "plain-no-italic",
        r"<p>the $total_1$ due</p><p><b>x</b></p>",
        "<p>the total<sub>1</sub> due</p><p><b>x</b></p>",
        _fmt("the ", "total", "1 due", absent="italic"),
        True,
    ),
    (
        "frac-script",
        r"<p>ratio $\frac{x}{y}_1$ end</p><p><b>x</b></p>",
        "<p>ratio x/y <sub>1</sub> end</p><p><b>x</b></p>",
        _fmt(None, "1", None, kind="sub"),
        True,
    ),
]

TEXT_PAIRS = [
    ("frac", r"<p>ratio $\frac{1}{2}$ end</p>", "<p>ratio 1/2 end</p>", _present("ratio 1/2 end"), True),
    ("dfrac", r"<p>ratio $\dfrac{3}{4}$ end</p>", "<p>ratio 3/4 end</p>", _present("ratio 3/4 end"), True),
    ("tfrac", r"<p>ratio $\tfrac{5}{6}$ end</p>", "<p>ratio 5/6 end</p>", _present("ratio 5/6 end"), True),
    ("cfrac", r"<p>ratio $\cfrac{7}{8}$ end</p>", "<p>ratio 7/8 end</p>", _present("ratio 7/8 end"), True),
    (
        "cfrac-aligned",
        r"<p>ratio $\cfrac[l]{7}{8}$ end</p>",
        "<p>ratio 7/8 end</p>",
        _present("ratio 7/8 end"),
        True,
    ),
    ("sqrt", r"<p>val $\sqrt{x}$ end</p>", "<p>val √x end</p>", _present("val √x end"), True),
    ("cbrt", r"<p>val $\sqrt[3]{x}$ end</p>", "<p>val ∛x end</p>", _present("val ∛x end"), True),
    ("bar", r"<p>mean $\bar{x}$ end</p>", "<p>mean x\u0304 end</p>", _present("mean x\u0304 end"), True),
    ("hat", r"<p>est $\hat{x}$ end</p>", "<p>est x\u0302 end</p>", _present("est x\u0302 end"), True),
    ("ce-water", r"<p>sample $\ce{H2O}$ end</p>", "<p>sample H₂O end</p>", _present("sample H₂O end"), True),
    ("ce-wrong", r"<p>sample $\ce{H2O}$ end</p>", "<p>sample H₂O end</p>", _present("sample H₃O end"), False),
    (
        "backslash",
        r"<p>set $a \backslash b$ end</p>",
        "<p>set a \\ b end</p>",
        _present("set a \\ b end"),
        True,
    ),
    (
        "blacktriangle-small",
        r"<p>mark $a \blacktriangle b$ end</p>",
        "<p>mark a▴b end</p>",
        _present("mark a▴b end"),
        True,
    ),
    (
        "blacktriangle-large",
        r"<p>mark $a \blacktriangle b$ end</p>",
        "<p>mark a▲b end</p>",
        _present("mark a▲b end"),
        True,
    ),
]

ALL_PAIRS = FORMAT_PAIRS + TEXT_PAIRS


@given(st.sampled_from(ALL_PAIRS))
def test_one_katex_reader_gives_text_and_format_marks_in_both_directions(case):
    """Text projection (`mathread`) and format marks (the reader's pieces) both read from the one cached
    KaTeX tree (`math/katexread.py`), so every style, script, fraction, root, accent, chemical formula and
    symbol agrees with its HTML/Unicode equivalent in both positive and negative directions.
    Why it matters for a score: deleting pylatexenc and the hand-written `_seq`/`_argument` TeX parser ensures
    equations, text projections and format marks never disagree on what a LaTeX span says."""
    label, tex_html, equiv_html, test, expected = case
    v_tex = passes(test, tex_html)
    v_eq = passes(test, equiv_html)
    assert v_tex is expected, (label, tex_html, v_tex, expected)
    assert v_eq is expected, (label, equiv_html, v_eq, expected)
    assert v_tex is v_eq, (label, tex_html, equiv_html, v_tex, v_eq)


# --- test_text_edges
def _page(p: str) -> str:
    return p if p.startswith("<") else f"<p>{p}</p>"


def _agree(pairs: list[tuple[str, str]], expected: bool) -> list:
    """The (gold, page, verdicts) of the pairs on which the claims disagree or do not give `expected`."""
    bad = []
    for gold, page in pairs:
        v = claim_verdicts(gold, _page(page))
        if set(v.values()) != {expected}:
            bad.append((gold, page, v))
    return bad


_PADDED_TEXT = [
    ("Total", "$ Total $"),
    ("Total", "$ Total$"),
    ("Total", "$Total $"),
    ("kg", "$ kg $"),
    ("a b", "$ a b $"),
    ("mg/L", "$ mg/L $"),
    ("Total due", "$ Total due $"),
    ("n = 15", "$ n = 15 $"),
    ("Total", "<table><tr><td>$ Total $</td></tr></table>"),
]

_PADDED_TEXT_WRONG = [
    ("Totals", "$ Total $"),
    ("Total", "$ Totals $"),
    ("1 001", "\\(1 000\\)"),
    ("1 000", "\\(1 000\\)"),  # TeX drops the blank: the span reads `1000`, a different quantity
    ("a c", "$ a b $"),
]

_VALUES = [".77", "5%", "31.5%", "−0.5", "-0.5", "12", "0.77"]

_PADS = ["$ {} $", "$ {}$", "${} $", "${}$"]

_PADDED_VALUE = [(v, p.format(v)) for v in _VALUES for p in _PADS]

_SPACED_BODIES = ["5 kg", "10 mg", "1 000"]

_PADDED_UNIT = [("".join(b.split()), p.format(b)) for b in _SPACED_BODIES for p in _PADS]

_PADDED_UNIT_SPACED = [(b, f"${b}$") for b in _SPACED_BODIES]

_PADDED_VALUE_WRONG = [("0.78", "$ .77 $"), ("5 g", "$ 5 kg $"), ("6%", "$ 5% $"), ("0.5", "$ −0.5 $")]

_TWO_PRICES = [("5 - 3", "$ 5 - 3 $")]

_QUOTES = [("“", "”"), ("‘", "’"), ("«", "»"), ("„", "“"), ("(", ")"), ('"', '"'), ("'", "'")]

_QUOTED = [
    (f"{a}{w}{b}", f"{a}{w}<sup>{m}</sup>{b}")
    for a, b in _QUOTES
    for w in ("Appearance", "a")
    for m in ("a", "ab", "abcd", "wrong text", "1234567890123")
]

_QUOTED_WRONG = [
    ("“Appearance”", "“Appearances<sup>a</sup>”"),
    ("“Appearance”", "“Appearanc<sup>wrong text</sup>”"),
    ("“Appearance”", "“Appearance<sup>abcd</sup>s”"),
]

_INTERLINED = [
    ("−1.61", "<p><del>x</del><sup>ab</sup> −1.61</p>"),
    ("-1.61", "<p><del>x</del><sup>ab</sup> -1.61</p>"),
    ("–5", "<p><del>x</del><sup>ab</sup> –5</p>"),
    ("+5", "<p><del>x</del><sup>ab</sup> +5</p>"),
    ("[25]", "<p><del>x</del><sup>ab</sup> [25]</p>"),
    ("[25]", "<p>foo<sup>ab</sup> [25]</p>"),
    ("”a", "”<sup>a</sup>a"),
    ("“a", "“<sup>a</sup>a"),
    ("”a", "”<sup>ab</sup>a"),
]

_INTERLINED_WRONG = [
    ("−1.62", "<p><del>x</del><sup>ab</sup> −1.61</p>"),
    ("[26]", "<p><del>x</del><sup>ab</sup> [25]</p>"),
    ("”b", "”<sup>a</sup>a"),
]

_LEADERS = [
    ("x.... a b", "x.... a .... b"),
    ("x..... a b", "x..... a .... b"),
    ("etc..... a b", "etc..... a .... b"),
    ("[double meaning] ok.... etc.....", "[double .... meaning] ok.... etc....."),
    ("a b c", "a .... b .... c"),
    ("a.... b c d", "a.... b .... c .... d"),
    ("a b.... c", "a .... b.... c"),
    ("x…. a b", "x…. a …. b"),
]

_LEADERS_WRONG = [
    ("x.... a b", "x.... a .... c"),
    ("x.... a b", "x... a .... b"),
    ("x.... a b", "x.... a ..b"),
    ("x.... a b", "x.... a ... b"),
    ("x... a b", "x... a ... b"),
]

_WRAPPED = [
    ("Meet", "Me-\net"),
    ("Meet", "me-\net"),
    ("Moet", "Mo-\net"),
    ("Develop", "Deve-\nlop"),
    ("develop", "de-\nvelop"),
    ("Developers", "Develop-\ners"),
    ("Meeting", "Meet-\ning"),
    ("Mee", "Me-\ne"),
    ("Meet", "Me-\n et"),
]

_WRAPPED_WRONG = [("Meat", "Me-\net"), ("Meet", "Me-\nat"), ("Me et", "Me-\net")]

_NAMES = ["FL", "AB", "ABC", "TNFSF", "FeS", "ID"]

_CLOSED = [(f"{n}160", p.format(n=n, d="160")) for n in _NAMES for p in ("${n}${d}", "\\({n}\\){d}")]
_CLOSED += [(f"{n}10", f"$ {n} $10") for n in ("TNFSF", "FL", "AB")] + [("FL 160", "$FL$ 160")]

_CLOSED_WRONG = [("FL161", "$FL$160"), ("FM160", "$FL$160"), ("TNFSF11", "$ TNFSF $10")]

_PRICES = [("US$5", "US$5"), ("5 $5", "5 $5"), ("$5 $6", "$5 $6")]

_CDOT_GOLDS = [
    ("3 kJ·mol", "kJ", "mol", ""),
    ("−252.79 kJ·mol⁻¹", "kJ", "mol", "^{-1}"),
    ("0.010 mol·kg⁻¹", "mol", "kg", "^{-1}"),
    ("5 mg·L", "mg", "L", ""),
    ("kJ·mol", "kJ", "mol", ""),
]

_CDOT_SAME = []  # the product of two units, the number (if any) and its unit apart as the gold has them
_CDOT_GLUED = []  # a number glued to its text group (`3\text{kJ}` draws `3kJ`): one edit from `3 kJ`
for _g, _a, _b, _e in _CDOT_GOLDS:
    _num = "-252.79 " if _g.startswith("\u2212") else _g.split(" ")[0] + " " if _g[0].isdigit() else ""
    for _cmd in ("text", "mathrm"):
        for _sp in ((" ", " "), ("", ""), (" ", ""), ("", " ")):
            for _lead in ("", " "):
                if _cmd == "mathrm" and _lead:
                    continue
                _row = (_g, f"${_num}\\{_cmd}{{{_lead}{_a}}}{_sp[0]}\\cdot{_sp[1]}\\{_cmd}{{{_b}}}{_e}$")
                (_CDOT_GLUED if _num and not _lead else _CDOT_SAME).append(_row)

_CDOT_WRONG = [
    ("3 kJ·mol", "$3 \\text{ kJ} \\cdot \\text{kg}$"),
    ("3 kJ·mol", "$3 \\text{ J} \\cdot \\text{mol}$"),
    ("−252.79 kJ·mol⁻¹", "$-252.79 \\text{ kJ} \\cdot \\text{mol}^{-2}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}^{-2}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}$"),
    ("0.010 mol·kg⁻¹", "$0.011 \\text{ mol} \\cdot \\text{kg}^{-1}$"),
]

_PRODUCT_DOTS = equiv.of([["·", "⋅"]])  # the test declares the look-alike class (equiv.md: LOOKALIKE_MARKS)


def test_a_table_cell_reads_padded_inline_latex_as_the_text_it_renders():
    """Plain text written as inline LaTeX, padded inside its dollars (`$ Total $`, `$ kg $`, `$ a b $`) or
    written `\\(..\\)`, is read as the text by `table_cell` as by `present`, `order` and `repeat`; a wrong
    word or digit in it fails every claim alike.
    Why it matters for a score: a cell read one way by the cell claim and another by the text claims."""
    assert not _agree(_PADDED_TEXT, True)
    assert not _agree(_PADDED_TEXT_WRONG, False)


def test_a_padded_number_or_value_in_dollars_is_math_as_rendered():
    """A padded span `$ x $` (also `$ x$` and `$x $`) whose body is one number or one value (`.77`, `5%`,
    `−0.5`) is read as math, as the unpadded `$x$` is, by every claim; a different value
    fails, and two prices (`$ 5 - 3 $`) stay text. A blank of the source draws nothing: `$ 5 kg $` is the gold
    `5kg` and, as the number-unit blank costs one (laws.md#quantities-match-atomically), not `5 kg`.
    Why it matters for a score: a page that pads its math scored differently from one that does not."""
    assert not _agree(_PADDED_VALUE, True)
    assert not _agree(_PADDED_UNIT, True)
    assert not _agree(_PADDED_UNIT_SPACED, False)
    assert not _agree(_PADDED_VALUE_WRONG, False)
    assert not _agree(_TWO_PRICES, False)


def test_the_closing_dollar_of_a_math_span_is_never_a_price_sign():
    """A `$` that closes a math span is no currency sign before digits: `$FL$160`, `$AB$160` and `$ TNFSF $10`
    are `FL160`, `AB160` and `TNFSF10` in every claim, as `$TNFSF$10` and `\\(FL\\)160` are; a different name
    or digit fails, and prices (`US$5`, `$5 $6`) stay prices.
    Why it matters for a score: the closing dollar was read as the price sign of the digits after it."""
    assert not _agree(_CLOSED, True)
    assert not _agree(_CLOSED_WRONG, False)
    assert not _agree(_PRICES, True)


def test_a_blank_in_a_text_group_around_a_cdot_is_not_text():
    """A product of units written `\\text{ kJ} \\cdot \\text{mol}` (blanks inside the group, around
    the middle dot) reads as `\\mathrm{kJ} \\cdot \\mathrm{mol}` and `\\text{kJ}\\cdot\\text{mol}` do,
    in every claim, and is the gold `kJ·mol` where the test declares the product dots one class
    (`args.equiv: [["·", "⋅"]]`, equiv.md: `\\cdot` draws `⋅`, a typed `·` is another character: equal only
    where declared); without the declaration it is not; another unit, exponent or number fails even with
    it.
    Why it matters for a score: a model that writes its units in `\\text` with blanks failed a gold
    that dots.mocr
    and lightonocr's outputs matched in every other form."""
    with equiv.using(_PRODUCT_DOTS):
        assert not _agree(_CDOT_SAME, True)
        assert not _agree(_CDOT_WRONG, False)
    assert not _agree(_CDOT_SAME, False)  # undeclared: `⋅` is not `·`


def test_a_number_glued_to_a_text_group_unit_costs_one_blank():
    """`$3 \\text{kJ} \\cdot \\text{mol}$` draws `3kJ` (TeX sets no blank between a number and a text
    group), so against the gold `3 kJ·mol` the number-unit blank is one edit (laws.md: a spaced run is an
    ordinary word and the blank between it and the number is one edit when it is absent on one side): found
    within one edit, not at none.
    Why it matters for a score: `10kg` and `10 kg` are one blank apart, in a span as in prose."""
    with equiv.using(_PRODUCT_DOTS):
        for gold, page in _CDOT_GLUED:
            assert not passes(text_test(gold, 0), _page(page)), (gold, page)
            if not gold.startswith("\u2212"):  # (a signed number glued to a unit: no one-edit reading)
                assert passes(text_test(gold, 1), _page(page)), (gold, page)












