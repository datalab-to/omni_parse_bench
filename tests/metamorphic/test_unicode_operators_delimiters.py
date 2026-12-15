"""Relations of a big operator written with `<sub>` and `<sup>` scripts (M403, M404) and of Unicode
delimiters (M405, M406): an equation
whose operator carries scripts, or whose fence is a bracket, passes a page that writes it in
Unicode, and the wrong operator, script or
fence still fails."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims

# (LaTeX operator, its Unicode glyph, a LaTeX operator that is not it, that one's glyph)
OPERATORS = [
    (r"\int", "∫", r"\oint", "∮"),
    (r"\oint", "∮", r"\int", "∫"),
    (r"\sum", "∑", r"\prod", "∏"),
    (r"\prod", "∏", r"\sum", "∑"),
    (r"\bigcup", "⋃", r"\bigcap", "⋂"),
    (r"\bigcap", "⋂", r"\bigcup", "⋃"),
    (r"\int", "∫", r"\sum", "∑"),
]
# (LaTeX lower, upper, the same in HTML, and another lower and upper)
SCRIPTS = [
    (r"_{i \in I}", "", "<sub>i∈I</sub>", r"_{i \in J}", "<sub>i∈J</sub>"),
    (r"_0^\infty", "", "<sub>0</sub><sup>∞</sup>", r"_0^1", "<sub>0</sub><sup>1</sup>"),
    (r"_{\alpha \le n}", "", "<sub>α≤n</sub>", r"_{\alpha \ge n}", "<sub>α≥n</sub>"),
    (r"_\Omega", "", "<sub>Ω</sub>", r"_\Gamma", "<sub>Γ</sub>"),
    ("_{i=1}^{n}", "", "<sub>i=1</sub><sup>n</sup>", "_{i=1}^{m}", "<sub>i=1</sub><sup>m</sup>"),
    ("_a^b", "", "<sub>a</sub><sup>b</sup>", "_b^a", "<sub>b</sub><sup>a</sup>"),
    ("_{k}", "", "<sub>k</sub>", "", ""),
    ("_{0}^{1}", "", "<sub>0</sub><sup>1</sup>", "_{0}^{2}", "<sub>0</sub><sup>2</sup>"),
]
BODY = st.sampled_from([("f dx", "f dx"), ("a_i", "a<sub>i</sub>"), ("x_k^2", "x<sub>k</sub><sup>2</sup>")])
OP = st.sampled_from(OPERATORS)
SC = st.sampled_from(SCRIPTS)


def want(tex: str):
    return text_claims.Present(text_claims.Latex(tex))


def html(body: str) -> str:
    return f"<p>Then {body} holds.</p>"


@relation(
    HOLDS,
    domain="7 operator pairs (integral, contour integral, sum, product, union, intersection), 8 script "
    "shapes (one sub, sub and sup, braced numbers, a relation, Greek or infinity), 3 bodies; the "
    "page writes the glyph with <sub> and <sup>, or as LaTeX math",
    pool=None,
)
@given(OP, SC, BODY)
def test_a_big_operator_with_html_scripts_reads_as_its_latex(op, sc, body):
    """An equation with a big operator and scripts passes a page that writes the operator glyph with
    `<sub>` and `<sup>` scripts, or the same LaTeX in
    dollars, whichever the test is. [M403]
    Why it matters for a score: `∫<sub>Ω</sub> f dx` and `\\int_\\Omega f\\,dx` are one equation;
    a correct transcription must not fail for the markup."""
    latex, glyph, _, _ = op
    low, _, markup, _, _ = sc
    gold = f"{latex}{low} {body[0]}"
    assert passes(want(gold), html(f"{glyph}{markup} {body[1]}")), (gold, markup)
    assert passes(want(gold), html(f"${latex}{low}\\, {body[0]}$")), gold


@relation(
    HOLDS,
    domain="7 operator pairs, 8 script shapes, 3 bodies; the page has another operator, another or no "
    "limit, or the limits swapped",
    pool=None,
)
@given(OP, SC, BODY)
def test_a_wrong_operator_or_script_still_fails(op, sc, body):
    """The same test fails when the page writes another operator (∫ for ∮, ∑ for ∏, ⋃ for ⋂, ∑ for
    ∫), another limit (`∫<sub>Ω</sub>` for `\\int_\\Gamma`), the limits swapped, or no script.
    [M404]
    Why it matters for a score: the reading joins the spellings of one operator with its scripts,
    and nothing else."""
    latex, glyph, _, other_glyph = op
    low, _, markup, _, other_markup = sc
    gold = f"{latex}{low} {body[0]}"
    assert not passes(want(gold), html(f"{other_glyph}{markup} {body[1]}")), (gold, other_glyph)
    if other_markup:
        assert not passes(want(gold), html(f"{glyph}{other_markup} {body[1]}")), (gold, other_markup)
    assert not passes(want(gold), html(f"{glyph} {body[1]}")), gold


FENCES = [
    (r"\langle", r"\rangle", "⟨", "⟩"),
    (r"\lfloor", r"\rfloor", "⌊", "⌋"),
    (r"\lceil", r"\rceil", "⌈", "⌉"),
    (r"\lVert", r"\rVert", "‖", "‖"),
    (r"\|", r"\|", "‖", "‖"),
    (r"\vert", r"\vert", "|", "|"),
    (r"\lvert", r"\rvert", "|", "|"),
]
INNER = st.sampled_from(
    [("u, v", "u, v"), ("x", "x"), ("x + 1", "x + 1"), ("a_i", "a<sub>i</sub>"), ("x^2", "x<sup>2</sup>")]
)


@relation(
    HOLDS,
    domain="7 fences (angle, floor, ceiling, double bar, bar, in both LaTeX spellings), 5 insides; the "
    "page writes the Unicode characters, or LaTeX math",
    pool=None,
)
@given(st.sampled_from(FENCES), INNER)
def test_unicode_fences_read_as_their_latex_commands(fence, inner):
    """An equation fenced by `\\langle \\rangle`, `\\lfloor \\rfloor`, `\\lceil \\rceil`, `\\|`,
    `\\vert` or `\\lvert \\rvert` passes a page that writes ⟨ ⟩, ⌊ ⌋, ⌈ ⌉, ‖ or | around it, or the
    same LaTeX. [M405]
    Why it matters for a score: the Unicode fence is what the LaTeX command draws."""
    lo, hi, ulo, uhi = fence
    gold = f"{lo} {inner[0]} {hi}"
    assert passes(want(gold), html(f"{ulo}{inner[1]}{uhi}")), gold
    assert passes(want(gold), html(f"${gold}$")), gold


@relation(
    HOLDS,
    domain="7 fences, 5 insides; the page writes parentheses, another fence, one bar for two, or no fence",
    pool=None,
)
@given(st.sampled_from(FENCES), INNER)
def test_a_wrong_fence_still_fails(fence, inner):
    """The same test fails when the page writes parentheses (`(u, v)` for `\\langle u, v \\rangle`),
    another fence, a single bar for a double bar, or none. [M406]
    Why it matters for a score: the fences read alike when they draw alike, and no others."""
    lo, hi, ulo, uhi = fence
    gold = f"{lo} {inner[0]} {hi}"
    wrong = [f"({inner[1]})", f"[{inner[1]}]", inner[1]]
    wrong += [
        f"{a}{inner[1]}{b}"
        for a, b in (("⟨", "⟩"), ("⌊", "⌋"), ("⌈", "⌉"), ("‖", "‖"), ("|", "|"))
        if (a, b) != (ulo, uhi)
    ]
    for page in wrong:
        # Note: a single bar found inside a double bar is the matcher's documented nesting
        # (docs/scoring/present-latex.md), not a fence swap.
        if ulo == "|" and page.startswith("‖"):
            continue
        assert not passes(want(gold), html(page)), (gold, page)
