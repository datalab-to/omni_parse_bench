"""Math in table cells and headings (math in table cells AND headings must grade fairly).

For each concept (a unit with an exponent, a Greek letter, an operator, a subscript, a root, an accent, a
fraction) a gold written in Unicode or flattened is looked up (a) as a cell, (b) under a top
heading, (c) beside a
left heading, on a page that writes it in every form: glyphs, `<sup>`/`<sub>`, `$..$`, `\\(..\\)`,
MathML, `\\text` /
`\\mathrm` groups, spaced KaTeX style. Every combination must be found. KNOWN_GAPS lists the
combinations the engine
does not yet read as one form; each is a strict xfail (it fails the suite when it starts to pass, so
the list is
kept honest). The same matrix as a dataset-mode relation: see the OPB_DATASET tests in tests/metamorphic."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells as TCm

CONCEPTS = {
    "m2": (
        ["m²", "m2"],
        {
            "glyph": "m²",
            "sup": "m<sup>2</sup>",
            "tex": "$m^2$",
            "tex_bare": "m$^2$",
            "mathrm_spaced": "$\\mathrm { m } ^ { 2 }$",
            "paren": "\\(m^{2}\\)",
            "mathml": "<math><msup><mi>m</mi><mn>2</mn></msup></math>",
            "text_group": "$\\text{m}^2$",
        },
    ),
    "kg_m-3": (
        ["kg·m⁻³", "kg·m-3"],
        {
            "glyph": "kg·m⁻³",
            "sup": "kg·m<sup>-3</sup>",
            "tex": "$kg \\cdot m^{-3}$",
            "mathrm": "$\\mathrm{kg}\\cdot\\mathrm{m}^{-3}$",
            "spaced": "$\\mathrm { k g } \\cdot \\mathrm { m } ^ { - 3 }$",
            "mathml": "<math><mi>kg</mi><mo>·</mo><msup><mi>m</mi><mn>-3</mn></msup></math>",
        },
    ),
    "s-1": (
        ["s⁻¹", "s-1"],
        {
            "glyph": "s⁻¹",
            "sup": "s<sup>-1</sup>",
            "tex": "$s^{-1}$",
            "tex_bare": "s$^{-1}$",
            "paren": "\\(s^{-1}\\)",
            "mathml": "<math><msup><mi>s</mi><mn>-1</mn></msup></math>",
        },
    ),
    "W_m2K": (
        ["W/m²K", "W/m2K"],
        {
            "glyph": "W/m²K",
            "sup": "W/m<sup>2</sup>K",
            "tex": "$W/m^2K$",
            "mathrm": "$\\mathrm{W}/\\mathrm{m}^{2}\\mathrm{K}$",
        },
    ),
    "alpha": (
        ["α"],
        {
            "glyph": "α",
            "tex": "$\\alpha$",
            "paren": "\\(\\alpha\\)",
            "mathml": "<math><mi>α</mi></math>",
            "mathrm": "$\\mathrm{\\alpha}$",
        },
    ),
    "pm": (
        ["±"],
        {
            "glyph": "±",
            "tex": "$\\pm$",
            "paren": "\\(\\pm\\)",
            "mathml": "<math><mo>±</mo></math>",
        },
    ),
    "times": (
        ["×"],
        {
            "glyph": "×",
            "tex": "$\\times$",
            "mathml": "<math><mo>×</mo></math>",
        },
    ),
    "leq": (
        ["≤"],
        {
            "glyph": "≤",
            "tex": "$\\leq$",
            "tex_le": "$\\le$",
            "mathml": "<math><mo>≤</mo></math>",
        },
    ),
    "sci": (
        ["1.5 × 10⁻³", "1.5 × 10-3"],
        {
            "glyph": "1.5 × 10⁻³",
            "sup": "1.5 × 10<sup>-3</sup>",
            "tex": "$1.5 \\times 10^{-3}$",
            "mathml": "<math><mn>1.5</mn><mo>×</mo><msup><mn>10</mn><mn>-3</mn></msup></math>",
        },
    ),
    "h2o": (
        ["H₂O", "H2O"],
        {
            "glyph": "H₂O",
            "sub": "H<sub>2</sub>O",
            "tex": "H$_2$O",
            "tex_all": "$H_2O$",
            "mathml": "<math><msub><mi>H</mi><mn>2</mn></msub><mi>O</mi></math>",
        },
    ),
    "root": (
        ["√x"],
        {
            "glyph": "√x",
            "tex": "$\\sqrt{x}$",
            "mathml": "<math><msqrt><mi>x</mi></msqrt></math>",
        },
    ),
    "root2": (
        ["√2"],
        {
            "glyph": "√2",
            "tex": "$\\sqrt{2}$",
            "mathml": "<math><msqrt><mn>2</mn></msqrt></math>",
        },
    ),
    "cuberoot": (
        ["∛x"],
        {
            "glyph": "∛x",
            "tex": "$\\sqrt[3]{x}$",
        },
    ),
    "bar": (
        ["x̄"],
        {
            "glyph": "x̄",
            "tex": "$\\bar{x}$",
            "hat": "$\\bar x$",
        },
    ),
    "hat": (
        ["x̂"],
        {
            "glyph": "x̂",
            "tex": "$\\hat{x}$",
        },
    ),
    "frac": (
        ["a/b"],
        {
            "slash": "a/b",
            "tex": "$\\frac{a}{b}$",
            "mathml": "<math><mfrac><mi>a</mi><mi>b</mi></mfrac></math>",
        },
    ),
    "omega_sub": (
        ["Ω Eff., ε"],
        {
            "glyph": "Ω Eff., ε",
            "sub": "Ω<sub>Eff., ε</sub>",
            "tex": "$\\Omega_{\\text{Eff.}, \\varepsilon}$",
            "mathrm": "$\\Omega_{\\mathrm{Eff.},\\varepsilon}$",
        },
    ),
    "k_s": (
        ["k (s⁻¹)"],
        {
            "glyph": "k (s⁻¹)",
            "sup": "k (s<sup>-1</sup>)",
            "tex": "k (s$^{-1}$)",
        },
    ),
}

# (concept, gold, page form): not yet one form (none left)
KNOWN_GAPS: set[tuple[str, str, str]] = set()


def cell(gold, page):
    v = views.html(f"<table><tr><th>A</th><th>B</th></tr><tr><td>{page}</td><td>7</td></tr></table>")
    return TCm.table_cell(TCm.TableCell(gold, {"right": "7"}, 0), v)[0]


def top(gold, page):
    v = views.html(f"<table><tr><th>{page}</th><th>B</th></tr><tr><td>7</td><td>8</td></tr></table>")
    return TCm.table_cell(TCm.TableCell("7", {}, 0, headings=(gold,)), v)[0]


def left(gold, page):
    v = views.html(f"<table><tr><th>{page}</th><td>7</td></tr><tr><th>Z</th><td>8</td></tr></table>")
    return TCm.table_cell(TCm.TableCell("7", {"left_heading": gold}, 0), v)[0]


ROLES = {"cell": cell, "top_heading": top, "left_heading": left}
CASES = [
    pytest.param(
        name,
        gold,
        form,
        id=f"{name}|{gold}|{form}",
        marks=[pytest.mark.xfail(strict=True, reason="known gap")]
        if (name, gold, form) in KNOWN_GAPS
        else [],
    )
    for name, (golds, pages) in CONCEPTS.items()
    for gold in golds
    for form in pages
]


@pytest.mark.parametrize("name,gold,form", CASES)
def test_the_math_form_is_found_as_a_cell_and_under_both_headings(name, gold, form):
    page = CONCEPTS[name][1][form]
    missing = [role for role, fn in ROLES.items() if not fn(gold, page)]
    assert not missing, missing


@pytest.mark.parametrize(
    "gold,page",
    [
        ("m²", "m<sup>3</sup>"),
        ("s⁻¹", "$s^{-2}$"),
        ("s⁻¹", "$s^{1}$"),
        ("x⁻²", "x²"),
        ("α", "$\\beta$"),
        ("±", "$\\mp$"),
        ("H₂O", "H<sub>3</sub>O"),
        ("1.5 × 10⁻³", "1.5 × 10<sup>-4</sup>"),
    ],
)
def test_a_changed_symbol_or_digit_is_not_found_in_a_cell_or_a_heading(gold, page):
    assert not cell(gold, page) and not top(gold, page) and not left(gold, page)
