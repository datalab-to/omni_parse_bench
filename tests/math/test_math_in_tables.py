"""Math and chemical formulas in table cells, headings, and prose: glyphs, HTML, TeX, mhchem, and MathML."""

import pytest
from support.witness import witness_check

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims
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
            "mathml": "<math><mi>kg</mi><mo>·</mo><msup><mi>m</mi><mn>-3</mn></msup></math>",
        },
    ),
    "kg_m-3_tex": (
        ["kg⋅m⁻³", "kg⋅m-3"],
        {
            "tex": "$kg \\cdot m^{-3}$",
            "mathrm": "$\\mathrm{kg}\\cdot\\mathrm{m}^{-3}$",
            "spaced": "$\\mathrm { k g } \\cdot \\mathrm { m } ^ { - 3 }$",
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
        },
    ),
    "omega_sub_glued": (
        ["ΩEff., ε"],
        {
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

FORMULAS = {
    "water": ("H₂O", ["H<sub>2</sub>O", "$\\mathrm{H_2O}$", "$\\ce{H2O}$", "H$_2$O"]),
    "sulfate": (
        "SO₄²⁻",
        [
            "SO<sub>4</sub><sup>2−</sup>",
            "SO<sub>4</sub><sup>2-</sup>",
            "SO₄<sup>2−</sup>",
            "$\\mathrm{SO_4^{2-}}$",
            "$\\ce{SO4^2-}$",
            "SO₄²−",
            "SO₄²-",
        ],
    ),
    "ammonium": ("NH₄⁺", ["NH<sub>4</sub><sup>+</sup>", "$\\mathrm{NH_4^+}$", "$\\ce{NH4+}$"]),
    "calcium": ("Ca²⁺", ["Ca<sup>2+</sup>", "$\\mathrm{Ca^{2+}}$", "$\\ce{Ca^2+}$", "Ca²+"]),
    "carbon14": ("¹⁴C", ["<sup>14</sup>C", "$^{14}\\mathrm{C}$", "$\\ce{^{14}C}$", "$^{14}$C"]),
    "uranium235": ("²³⁵U", ["<sup>235</sup>U", "$^{235}\\mathrm{U}$", "$\\ce{^{235}U}$"]),
    "two_water": ("2H₂O", ["2H<sub>2</sub>O", "$2\\mathrm{H_2O}$", "$\\ce{2H2O}$"]),
    "hydrate": (
        "CuSO₄·5H₂O",
        ["CuSO<sub>4</sub>·5H₂O"],
    ),
    "hydrate_tex": (
        "CuSO₄⋅5H₂O",
        ["$\\mathrm{CuSO_4 \\cdot 5H_2O}$", "$\\ce{CuSO4.5H2O}$"],
    ),
    "ferricyanide": (
        "[Fe(CN)₆]³⁻",
        [
            "[Fe(CN)<sub>6</sub>]<sup>3−</sup>",
            "[Fe(CN)<sub>6</sub>]<sup>3-</sup>",
            "$[\\mathrm{Fe(CN)_6}]^{3-}$",
            "$\\ce{[Fe(CN)6]^3-}$",
        ],
    ),
    "acetate": (
        "CH₃COO⁻",
        [
            "CH<sub>3</sub>COO<sup>−</sup>",
            "CH<sub>3</sub>COO<sup>-</sup>",
            "$\\mathrm{CH_3COO^-}$",
            "$\\ce{CH3COO-}$",
        ],
    ),
    "iron_oxide": ("Fe₂O₃", ["Fe<sub>2</sub>O<sub>3</sub>", "$\\mathrm{Fe_2O_3}$", "$\\ce{Fe2O3}$"]),
}

MSUP = "<math><msup><mi>x</mi><mn>2</mn></msup></math>"


def text_role(gold: str, page: str) -> bool:
    return text_claims.found(schema.Text(gold, 0), views.html(f"<p>Result: {page} found.</p>"))[0]


def cell_role(gold: str, page: str) -> bool:
    v = views.html(f"<table><tr><th>A</th><th>B</th></tr><tr><td>{page}</td><td>7</td></tr></table>")
    return TCm.table_cell(TCm.TableCell(gold, {"right": "7"}, 0), v)[0]


def top_role(gold: str, page: str) -> bool:
    v = views.html(f"<table><tr><th>{page}</th><th>B</th></tr><tr><td>7</td><td>8</td></tr></table>")
    return TCm.table_cell(TCm.TableCell("7", {}, 0, headings=(gold,)), v)[0]


def left_role(gold: str, page: str) -> bool:
    v = views.html(f"<table><tr><th>{page}</th><td>7</td></tr><tr><th>Z</th><td>8</td></tr></table>")
    return TCm.table_cell(TCm.TableCell("7", {"left_heading": gold}, 0), v)[0]


TABLE_ROLES = {"cell": cell_role, "top_heading": top_role, "left_heading": left_role}
ALL_ROLES = {"text": text_role, **TABLE_ROLES}

CONCEPT_CASES = [
    pytest.param(name, gold, form, id=f"{name}|{gold}|{form}")
    for name, (golds, pages) in CONCEPTS.items()
    for gold in golds
    for form in pages
]

FORMULA_CASES = [
    pytest.param(name, gold, page, id=f"{name}|{page}")
    for name, (gold, pages) in FORMULAS.items()
    for page in pages
]


# ------------------------------------------------------------------ concept matrix in cells and headings


@pytest.mark.parametrize("name,gold,form", CONCEPT_CASES)
def test_the_math_form_is_found_as_a_cell_and_under_both_headings(name, gold, form):
    page = CONCEPTS[name][1][form]
    missing = [role for role, fn in TABLE_ROLES.items() if not fn(gold, page)]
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
    assert not cell_role(gold, page) and not top_role(gold, page) and not left_role(gold, page)


# ------------------------------------------------------------------ chemistry in text, cells and headings


@pytest.mark.parametrize("name,gold,page", FORMULA_CASES)
def test_a_formula_is_found_in_every_form_in_text_a_cell_and_both_headings(name, gold, page):
    missing = [role for role, fn in ALL_ROLES.items() if not fn(gold, page)]
    assert not missing, missing


@pytest.mark.parametrize(
    "gold,page",
    [
        ("SO₄²⁻", "SO₄²⁺"),
        ("SO₄²⁻", "SO<sub>4</sub><sup>3−</sup>"),
        ("SO₄²⁻", "$\\mathrm{SO_4^{2+}}$"),
        ("SO₄²⁻", "SO<sub>3</sub><sup>2−</sup>"),
        ("Ca²⁺", "Ca³⁺"),
        ("Ca²⁺", "Ca<sup>2−</sup>"),
        ("NH₄⁺", "NH₄⁻"),
        ("¹⁴C", "<sup>13</sup>C"),
        ("¹⁴C", "$^{12}\\mathrm{C}$"),
        ("²³⁵U", "<sup>238</sup>U"),
        ("2H₂O", "3H<sub>2</sub>O"),
        ("CuSO₄·5H₂O", "CuSO<sub>4</sub>·4H<sub>2</sub>O"),
        ("[Fe(CN)₆]³⁻", "[Fe(CN)<sub>6</sub>]<sup>4−</sup>"),
        ("CH₃COO⁻", "CH<sub>3</sub>COO<sup>+</sup>"),
        ("Fe₂O₃", "Fe<sub>2</sub>O<sub>4</sub>"),
    ],
)
def test_a_changed_digit_or_charge_is_not_found(gold, page):
    found = [role for role, fn in ALL_ROLES.items() if fn(gold, page)]
    assert not found, found


SWAPS = [
    ("H₂O", "H²O"),
    ("H₂O", "H<sup>2</sup>O"),
    ("Ca²⁺", "Ca₂⁺"),
    ("Ca²⁺", "Ca<sub>2</sub><sup>+</sup>"),
    ("SO₄²⁻", "SO⁴²⁻"),
    ("SO₄²⁻", "SO<sup>4</sup><sup>2−</sup>"),
    ("Fe₂O₃", "Fe²O³"),
]


@pytest.mark.parametrize("gold,page", SWAPS)
def test_a_sub_sup_swap_is_found_at_words_where_raised_and_lowered_forms_fold(gold, page):
    found = [role for role, fn in ALL_ROLES.items() if role != "top_heading" and fn(gold, page)]
    assert found == ["text", "cell", "left_heading"], found


# ------------------------------------------------------------------ MathML, breaks, spaced KaTeX in cells


@pytest.mark.parametrize("gold", ["x²", "$x^2$"])
def test_a_msup_cell_equals_the_glyph_and_the_tex_gold(gold):
    cell = views.html(f"<table><tr><td>{MSUP}</td><td>7</td></tr></table>")
    assert TCm.table_cell(TCm.TableCell("7", {"left": gold}, 0), cell)[0]
    assert text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(f"<p>{MSUP}</p>"))[0]


@pytest.mark.parametrize("cell_text", ["x²", "x<sup>2</sup>", "$x^2$", MSUP])
def test_every_form_of_the_exponent_matches_every_other_in_a_cell(cell_text):
    cell = views.html(f"<table><tr><td>{cell_text}</td><td>7</td></tr></table>")
    assert TCm.table_cell(TCm.TableCell("7", {"left": "x²"}, 0), cell)[0]


@pytest.mark.parametrize(
    "td",
    [
        "A<br/>mean <math>\\pm</math> SD",
        "A mean <math>\\pm</math> SD",
        "A<br/>mean ± SD",
        "A<br/>mean $\\pm$ SD",
    ],
)
def test_a_cell_with_mathml_and_a_break_is_read_like_one_without(td):
    page = f"<table><tr><td>H</td><td>L</td></tr><tr><td>{td}</td><td>9</td></tr></table>"
    assert TCm.table_cell(TCm.TableCell("A mean ± SD", {}, 0), views.html(page))[0]


def test_spaced_katex_in_a_cell_is_the_plain_text():
    for tex, gold in [
        (r"$\mathrm { m } ^ { 2 }$", "m²"),
        (r"$\mathrm { k g } \cdot \mathrm { m } ^ { - 3 }$", "kg⋅m⁻³"),
    ]:
        v = views.html(f"<table><tr><th>A</th><th>B</th></tr><tr><td>{tex}</td><td>7</td></tr></table>")
        with witness_check(locals()):
            assert TCm.table_cell(TCm.TableCell(gold, {"right": "7"}, 0), v)[0]


def test_a_list_of_signed_numbers_in_a_cell():
    v = views.html("<table><tr><th>A</th><th>B</th></tr><tr><td>[-100, -60, 20]</td><td>7</td></tr></table>")
    assert TCm.table_cell(TCm.TableCell("[-100, -60, 20]", {"right": "7"}, 0), v)[0]


@pytest.mark.parametrize("page", ["$[-100,-60,20]$", "$[-100, -60, 20]$"])
def test_a_source_blank_inside_a_math_cell_draws_nothing(page):
    v = views.html(f"<table><tr><th>A</th><th>B</th></tr><tr><td>{page}</td><td>7</td></tr></table>")
    assert not TCm.table_cell(TCm.TableCell("[-100, -60, 20]", {"right": "7"}, 0), v)[0]
