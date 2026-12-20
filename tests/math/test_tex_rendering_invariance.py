"""Equivalent KaTeX renderings preserve a math match, and the oracle equates only what laws license.

The texgen grammar is expressed both as a Hypothesis strategy (tested with `@given` properties and
explicit `@example` cases) and as an exhaustive enumeration up to `BOUND`. The oracle reach table checks
each canonicalisation step in both directions.
"""

import atexit
import json
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).parent))

import texgen  # noqa: E402
import texgen_check  # noqa: E402

BOUND = 2
MIN_BOUND_PAIRS = 1000
HYP_EXAMPLES = 20
MAX_SEQ_TERMS = 3
MAX_RECURSION_LEAVES = 6

_NON_ASCII_ATOMS = ("β", "γ", "é")
_STRATEGY_ATOMS = (*texgen.ATOMS, *_NON_ASCII_ATOMS)

_RENDER_WORKER_JS = r"""
const k = require(process.argv[1]);
const rl = require('readline').createInterface({input: process.stdin});
rl.on('line', line => {
  const x = JSON.parse(line);
  let out;
  try {
    out = k.renderToString(x, {
      output: 'mathml',
      throwOnError: true,
      strict: 'ignore',
      displayMode: /\\begin\{(align|gather)/.test(x),
    });
  } catch (e) {
    out = null;
  }
  process.stdout.write(JSON.stringify(out) + '\n');
});
"""

_NODE_PROC: subprocess.Popen[str] | None = None
_CANON_CACHE: dict[str, object] = {}


def _render_one(expr: str) -> str | None:
    global _NODE_PROC
    if _NODE_PROC is None or _NODE_PROC.poll() is not None:
        _NODE_PROC = subprocess.Popen(
            ["node", "-e", _RENDER_WORKER_JS, str(texgen.KATEX)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        atexit.register(_NODE_PROC.terminate)
    assert _NODE_PROC.stdin is not None and _NODE_PROC.stdout is not None
    _NODE_PROC.stdin.write(json.dumps(expr) + "\n")
    _NODE_PROC.stdin.flush()
    return json.loads(_NODE_PROC.stdout.readline())


def canonical_tree(expr: str):
    if expr not in _CANON_CACHE:
        _CANON_CACHE[expr] = texgen.canonical(_render_one(expr))
    return _CANON_CACHE[expr]


# ------------------------------------------------------------------ texgen grammar as Hypothesis strategies


@st.composite
def tex_arg(draw) -> str:
    """A script argument: an atom or a braced atom/pair."""
    if draw(st.booleans()):
        return draw(st.sampled_from(_STRATEGY_ATOMS))
    inner = draw(st.lists(st.sampled_from(_STRATEGY_ATOMS), min_size=1, max_size=2))
    return "{" + texgen._join(inner) + "}"


def tex_base() -> st.SearchStrategy[str]:
    """A scriptable base term from the texgen grammar."""
    return st.one_of(
        st.sampled_from(_STRATEGY_ATOMS),
        st.sampled_from(_STRATEGY_ATOMS).map(lambda a: "{" + a + "}"),
        st.sampled_from(_STRATEGY_ATOMS).map(lambda a: r"\sqrt{" + a + "}"),
    )


def tex_expr(*, include_spaces: bool = False) -> st.SearchStrategy[str]:
    """Recursive Hypothesis strategy for the texgen grammar (atoms, braces, scripts, frac, sqrt, seqs)."""
    leaves = (
        st.sampled_from((*_STRATEGY_ATOMS, *texgen.SPACES))
        if include_spaces
        else st.sampled_from(_STRATEGY_ATOMS)
    )

    def extend(children: st.SearchStrategy[str]) -> st.SearchStrategy[str]:
        return st.one_of(
            children.map(lambda s: "{" + s + "}"),
            children.map(lambda s: r"\sqrt{" + s + "}"),
            st.tuples(children, children).map(lambda ab: r"\frac{" + ab[0] + "}{" + ab[1] + "}"),
            st.tuples(tex_base(), st.sampled_from(("_", "^")), tex_arg()).map(
                lambda t: texgen._join([t[0], t[1], t[2]])
            ),
            st.tuples(tex_base(), tex_arg(), tex_arg()).map(
                lambda t: texgen._join([t[0], "_", t[1], "^", t[2]])
            ),
            st.lists(children, min_size=2, max_size=MAX_SEQ_TERMS).map(texgen._join),
        )

    return st.recursive(leaves, extend, max_leaves=MAX_RECURSION_LEAVES)


# ------------------------------------------------------------------ @given rendering-invariance properties


@settings(max_examples=HYP_EXAMPLES, deadline=None)
@given(expr=tex_expr())
@example(expr="x")
@example(expr="x_i^2")
@example(expr=r"\frac{x}{y}")
@example(expr=r"\sqrt{\alpha}")
def test_redundant_braces_preserve_rendering_and_verdict(expr):
    assume(not texgen_check.degenerate(expr))
    braced = "{" + expr + "}"
    t_plain, t_braced = canonical_tree(expr), canonical_tree(braced)
    assume(t_plain is not None and t_braced is not None)
    assert t_plain == t_braced
    assert texgen_check.passes(expr, braced) is True
    assert texgen_check.passes(braced, expr) is True


@settings(max_examples=HYP_EXAMPLES, deadline=None)
@given(base=tex_base(), sub=tex_arg(), sup=tex_arg())
@example(base="x", sub="i", sup="2")
@example(base=r"\alpha", sub="x", sup="y")
@example(base="β", sub="2", sup="i")
def test_script_order_preserves_rendering_and_verdict(base, sub, sup):
    sub_first = texgen._join([base, "_", sub, "^", sup])
    sup_first = texgen._join([base, "^", sup, "_", sub])
    assume(not texgen_check.degenerate(sub_first) and not texgen_check.degenerate(sup_first))
    t_a, t_b = canonical_tree(sub_first), canonical_tree(sup_first)
    assume(t_a is not None and t_b is not None)
    assert t_a == t_b
    assert texgen_check.passes(sub_first, sup_first) is True
    assert texgen_check.passes(sup_first, sub_first) is True


@settings(max_examples=HYP_EXAMPLES, deadline=None)
@given(expr=tex_expr())
@example(expr="x")
@example(expr=r"\sqrt{x}")
@example(expr=r"\frac{x}{2}")
@example(expr="γ_2^i")
def test_every_renderable_expression_matches_itself(expr):
    assume(not texgen_check.degenerate(expr))
    assume(canonical_tree(expr) is not None)
    assert texgen_check.passes(expr, expr) is True


# ------------------------------------------------------------------ exhaustive bound check


def test_the_generator_enumerates_the_bound_exactly():
    exprs_1 = texgen.expressions(1)
    exprs_b = texgen.expressions(BOUND)
    assert exprs_1 == list(dict.fromkeys(texgen.seqs(1, True)))
    assert exprs_b == list(dict.fromkeys(s for n in range(1, BOUND + 1) for s in texgen.seqs(n, True)))
    assert set(texgen.ATOMS) <= set(exprs_1)


def test_script_order_and_redundant_braces_render_alike():
    ids = texgen.classes(["x_i^2", "x^2_i", "{x}", "x", "x_2^i"])
    assert ids["x_i^2"] == ids["x^2_i"] and ids["{x}"] == ids["x"] and ids["x_2^i"] != ids["x_i^2"]


def test_same_rendering_same_verdict_and_different_rendering_no_match_up_to_the_bound():
    n_exprs, n_pairs, fails = texgen_check.run(BOUND)
    assert n_exprs > 0 and n_pairs > MIN_BOUND_PAIRS
    assert not fails, fails[:5]


# ------------------------------------------------------------------ oracle reach (exact law boundaries)

ORACLE_REACH_PAIRS = [
    # fraction bar, enclosure, table rules are drawn
    (r"\binom{n}{k}", "(n/k)", False),
    (r"\boxed{x}", r"\cancel{x}", False),
    (r"\cancel{x}", r"\sout{x}", False),
    (r"\begin{array}{c|c}a&b\end{array}", r"\begin{array}{cc}a&b\end{array}", False),
    # group spaces join digits, wide ones do not, a font is never erased
    (r"2\!2", "22", True),
    (r"2\,2", "22", True),
    (r"2~2", "22", False),
    (r"2\ 2", "22", False),
    (r"2\qquad2", "22", False),
    (r"2\;2", "2~2", True),
    (r"2\,2", r"2\:2", True),
    (r"2\;2", "22", False),
    (r"2\:2", "22", True),
    (r"2\quad2", "22", False),
    # adjacent spacing commands add their widths before comparison with the wide threshold
    (r"2\:\,2", r"2\:\;2", True),
    (r"2\,\,2", "22", False),
    (r"2\,\!2", "22", True),
    (r"2\,\!2", r"2\,\,2", False),
    (r"2\,\,2", r"2\;\,2", True),
    (r"2\,\,2", r"2\!\,2", False),
    (r"2\,\mathbf{2}", "22", False),
    (r"\mathbf{2}\,2", r"\mathbf{22}", False),
    (r"2\text{²}", "22", False),
    # a script on a digit run covers the number, at one level only
    (r"2\,2_x", "22_x", True),
    (r"2\,2_x^y", "22_x^y", True),
    (r"2\,{2_x}^y", r"{22_x}^y", False),
    (r"2\,\mathbf{2}_x", "22_x", False),
    # a decimal never joins another number; a group may precede a decimal
    (r"2.5\,3.4", "2.53.4", False),
    (r"2.5\,3", "2.53", False),
    (r"1\,234.5", "1234.5", True),
    (r"2.5\,3.4_x", "2.53.4_x", False),
    # an empty fraction side and a custom bar are kept
    (r"\frac{\,}{x}", "/x", False),
    (r"\frac{x}{\,}", "x/", False),
    (r"\frac{\,}{x}", r"\frac{\;}{x}", True),
    (r"\genfrac{}{}{2pt}{}{a}{b}", "a/b", False),
    # a script's group without visible delimiters can move; one with parentheses cannot
    (r"{xy}^2", "xy^2", True),
    (r"xy^2", r"{xy}^2", True),
    (r"(xy)^2", "xy^2", False),
    (r"{xy}^2", "(xy)^2", False),
    (r"x{yz}_a", "xyz_a", True),
    (r"\left(xy\right)^2", "xy^2", False),
    (r"{x{yz}}^2", "xyz^2", True),
    (r"{x(yz)}^2", "x(yz)^2", True),
    (r"{x(yz)}^2", "xyz^2", False),
    (r"22_x", "{22}_x", True),
    (r"2\;2_x", r"2\,2_x", False),
    (r"2\;2_x", "22_x", False),
    # a script ends a digit run: beside a scripted number any space follows the script-kind rule
    (r"2_x\,2_y", r"2_x\;2_y", True),
    (r"2_x\,2_y", "2_x2_y", True),
    (r"\alpha2^x\,2", r"\alpha2^x\;2", True),
    (r"2^22", r"2^2\,2", True),
    (r"2\;2~2", "222", True),
    (r"2\;2", "22", False),
    (r"2_2\,2^2", r"2_2\;2^2", False),
    (r"2^y~\,2", r"2^y\,2", True),
    (r"2^i\,2_x", r"2^i\;2_x", True),
    (r"2^i\;2_x", "2^i2_x", True),
    (r"2^i\,2_x", "2^i2_x", True),
    # fractions are linear notation
    (r"\frac{x}{y}", "x/y", True),
    (r"\frac{xy}{2}", "(xy)/2", True),
    (r"\frac{xy}{2}", "xy/2", False),
    (r"\frac{22}{x}", "22/x", True),
    (r"2\frac{2}{x}", "22/x", False),
    (r"\frac{2\;2_x}{y}", "(22_x)/y", False),
    (r"\frac{2\;2_x}{y}", r"(2\;2_x)/y", True),
    (r"\frac{\,}{x}", "()/x", False),
    (r"\frac{1}{\frac{2}{3}}", "1/(2/3)", True),
    (r"x^{\frac{a}{b}}", "x^{a/b}", True),
    (r"\sqrt{\frac{a}{b}}", r"\sqrt{a/b}", True),
    (r"\frac{\:y}{x}", r"\frac{y}{x}", True),
    # one-character identifiers are only mapped for the slash and the bars
    (r"\infty", "/", False),
    (r"\left|x\right|", "|x|", True),
    (r"\left(x\right)", r"\big(x\big)", True),
    (r"(x)", "[x]", False),
    # fonts
    (r"\mathrm{d}x", "dx", True),
    (r"\mathbf{x}", r"\boldsymbol{x}", True),
    (r"\mathbb{x}", r"\mathcal{x}", False),
    (r"\sin x", r"\operatorname{sin}x", True),
    # braces, script order, source blanks
    (r"x_i^2", r"x^2_i", True),
    (r"{x}", "x", True),
    ("x y", "xy", True),
    # a source blank draws nothing; a cell seam stays
    (r"\begin{matrix} a & b \end{matrix}", r"\begin{matrix} ab \end{matrix}", False),
    (r"\begin{matrix}a&b\end{matrix}", r"\begin{matrix} a & b \end{matrix}", True),
]


@pytest.mark.parametrize("a,b,same", ORACLE_REACH_PAIRS)
def test_the_oracle_equates_exactly_what_a_law_licenses(a, b, same):
    ta, tb = canonical_tree(a), canonical_tree(b)
    assert ta is not None and tb is not None
    assert (ta == tb) == same
