"""Chemistry in text, in a table cell and under a heading: one formula, one verdict, in every form
it is written:
glyphs (`SO₄²⁻`), `<sub>`/`<sup>`, `$\\mathrm{..}$` and mhchem `\\ce{..}`. A raised charge (digits,
then +, −, - or ⁺⁻) after an element symbol, a closing bracket or a lowered count is one form in all
of them, `⁻` = `−`
= `-` inside a raised run, and a leading isotope mass `<sup>14</sup>C` is `¹⁴C`. A sub/sup swap
where both sides are
marked (`H²O` for `H₂O`) costs one edit per run, so it fails at budget 0 (the direction-edit rule)."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells as TCm
from omni_parse_bench.scorers.unit_tests import text_claims

# gold (the glyph form) -> the other forms of the same formula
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
        ["CuSO<sub>4</sub>·5H<sub>2</sub>O", "$\\mathrm{CuSO_4 \\cdot 5H_2O}$", "$\\ce{CuSO4.5H2O}$"],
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


def text(gold, page):
    return text_claims.found(text_claims.Text(gold, 0), views.html(f"<p>Result: {page} found.</p>"))[0]


def cell(gold, page):
    v = views.html(f"<table><tr><th>A</th><th>B</th></tr><tr><td>{page}</td><td>7</td></tr></table>")
    return TCm.table_cell(TCm.TableCell(gold, {"right": "7"}, 0), v)[0]


def top(gold, page):
    v = views.html(f"<table><tr><th>{page}</th><th>B</th></tr><tr><td>7</td><td>8</td></tr></table>")
    return TCm.table_cell(TCm.TableCell("7", {}, 0, headings=(gold,)), v)[0]


def left(gold, page):
    v = views.html(f"<table><tr><th>{page}</th><td>7</td></tr><tr><th>Z</th><td>8</td></tr></table>")
    return TCm.table_cell(TCm.TableCell("7", {"left_heading": gold}, 0), v)[0]


ROLES = {"text": text, "cell": cell, "top_heading": top, "left_heading": left}
# a raised charge after a closing bracket written in math keeps the bracket's printed-exponent
# cells: not yet one form
KNOWN_GAPS: set = set()  # the two ferricyanide gaps closed with the rendered reading of math (P4)
CASES = [
    pytest.param(
        name,
        gold,
        page,
        id=f"{name}|{page}",
        marks=[pytest.mark.xfail(strict=True, reason="known gap")] if (name, page) in KNOWN_GAPS else [],
    )
    for name, (gold, pages) in FORMULAS.items()
    for page in pages
]


@pytest.mark.parametrize("name,gold,page", CASES)
def test_a_formula_is_found_in_every_form_in_text_a_cell_and_both_headings(name, gold, page):
    missing = [role for role, fn in ROLES.items() if not fn(gold, page)]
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
    found = [role for role, fn in ROLES.items() if fn(gold, page)]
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
# a `<sup>` digit after a word is still read as a free footnote mark or digit, so the swap is not
# yet one edit there
SWAP_GAPS = {("SO₄²⁻", "SO<sup>4</sup><sup>2−</sup>")}


@pytest.mark.parametrize(
    "gold,page",
    [
        pytest.param(
            g, p, marks=[pytest.mark.xfail(strict=True, reason="known gap")] if (g, p) in SWAP_GAPS else []
        )
        for g, p in SWAPS
    ],
)
def test_a_sub_sup_swap_costs_an_edit_so_it_fails_at_budget_zero(gold, page):
    """the direction-edit rule: both sides marked, one edit per run; a plain digit matches either.
    (A heading is matched with
    a budget of one edit, so it is left out here.)"""
    found = [role for role, fn in ROLES.items() if role != "top_heading" and fn(gold, page)]
    assert not found, found
