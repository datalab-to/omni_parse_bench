"""Atomic quantities, exact digits & separators, number guard, sign role, scientific exponents,
units & ISO codes, currency/percent atoms, mixed numbers, and numeral invariance (A4, A5, D13, D14;
chain.md `qty_atomic`, `number_in_qty`, `digit_runs`, `quantity_spec`, N1–N3; present-number.md)."""

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from metamorphic.gate1 import number as gate_number
from metamorphic.gate1 import para as gate_para
from metamorphic.gate1 import present as gate_present
from support.matching import collect_windows_reference
from support.strategies import DIGIT_SCRIPTS
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests import compare, schema, table_cells, text_claims
from omni_parse_bench.scorers.unit_tests import tests as gold_tests


def _ok(gold: str, html: str, point: str = "Words", k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


def _found_words(gold: str, page: str, budget: int = 0) -> bool:
    return bool(chain.windows(chain.tokens_of_gold(gold), chain.tokens_of_output(page), chain.WORDS, budget))


def _passes(gold: str, page: str, k: int) -> bool:
    return text_claims.found(schema.Text(gold, k), views.html(f"<p>{page}</p>"))[0]


def _present(gold: str, page: str, md: int) -> bool:
    return text_claims.present(schema.Present(schema.Text(gold, md)), views.html(f"<p>{page}</p>"))[0]


def _order(before: str, after: str, page: str, md: int) -> bool:
    return text_claims.order(text_claims.Order(before, after, md), views.html(page))[0]


def _cell(gold: str, page: str, md: int, **relations) -> bool:
    html = f"<table><tr><td>{page}</td></tr></table>"
    return table_cells.table_cell(table_cells.TableCell(gold, relations, md), views.html(html))[0]


def _all_types(gold: str, page: str, md: int) -> list[bool]:
    return [
        _present(gold, page, md),
        _order(gold, "zzzz", f"<p>{page}</p><p>zzzz</p>", md),
        _cell(gold, page, md),
    ]


# --- Atomic quantities & leading-dot decimals


@pytest.mark.parametrize(
    "gold, html, want",
    [
        ("45", "<p>45%</p>", True),
        ("45%", "<p>45</p>", False),
        ("$45", "<p>45</p>", False),
        ("45", "<p>$45</p>", True),
        ("45", "<p>$450</p>", False),
        ("45", "<p>4.5%</p>", False),
        ("10-12", "<p>10-12</p>", True),
        ("-5", "<p>x-5</p>", False),
        ("5", "<p>x-5</p>", True),
        ("10", "<p>10<sup>2</sup></p>", False),
        ("4.2", "<p>4.2<sup>1</sup></p>", False),
        ("10²", "<p>10<sup>2</sup></p>", True),
        ("1M", "<p>1m</p>", False),
        ("123", "<p>x123y</p>", False),
        ("A4", "<p>A4</p>", True),
    ],
)
def test_quantities_are_atomic(gold, html, want):
    assert _ok(gold, html) is want and _ok(gold, html, k=1) is want


@pytest.mark.parametrize(
    "gold, html", [("10kg", "<p>10mg</p>"), ("3万", "<p>3千</p>"), ("1/2", "<p>1/3</p>")]
)
def test_an_edit_touching_a_quantity_fails_at_any_budget(gold, html):
    assert not _ok(gold, html, k=1) and not _ok(gold, html, k=5)


def test_a_signed_or_fractional_leading_dot_decimal_is_one_quantity():
    for s, want in (("-.5", "-.5"), ("$.50", "$.50"), ("$ .5", "$ .5")):
        qs = [t.canon for t in chain.tokens_of_gold(s) if t.cls == "Qty"]
        with witness_check(locals()):
            assert qs == [want], (s, [(t.cls, t.canon) for t in chain.tokens_of_gold(s)])
    assert [t.canon for t in chain.tokens_of_gold("1/.5") if t.cls == "Qty"] == ["1", ".5"]
    assert not _ok(".5", "<p>− .5</p>") and not _ok("1/.5", "<p>1 .5</p>", k=1)


# --- Exact digits & separators


@pytest.mark.parametrize(
    "gold, page, k, want",
    [
        ("Total: 41", "Total: 41", 1, True),
        ("Total: 41", "Total: 40", 1, False),
        ("Total: 41", "Total: 40", 3, False),
        ("Total: 41", "Total: 400", 1, False),
        ("Total: 41", "Totel: 41", 1, True),
        ("Total: 41", "Totel: 41", 2, True),
        ("Total: 41", "Total: 4 1", 1, False),
        ("Total: 41", "Total: 4 1", 3, False),
        ("Total: 41", "Total 4.1", 3, False),
        ("Total 41", "Tota1 41", 1, False),
        ("Total 41", "Tota1 41", 3, False),
        ("Figure 3", "Figure 3 2019 data", 0, True),
        ("Figure 3", "Figure 3 2019 data", 1, True),
        ("Figure 3", "Figure 3 2019 data", 3, True),
        ("Pages 1 to 2", "Pages 12", 3, False),
        ("1,000", "1000", 1, False),
        ("1000", "1,000", 1, False),
        ("3.", "๓.", 1, False),
        ("3 x", "３ x", 1, True),
        ("ab 12", "ab 12", 1, True),
        ("Total 41", "41 Total", 2, False),
        ("price 1", "price 1,000 and price 2", 1, False),
        ("total 4", "total 4.5 and total 7", 1, False),
        ("total 4", "total 4.5 and totl 4", 1, True),
    ],
)
def test_the_documented_consequences(gold, page, k, want):
    assert _passes(gold, page, k) is want


@pytest.mark.parametrize("md", [1, 2, 3])
@pytest.mark.parametrize(
    "gold, page",
    [
        ("Totl: 41", "Total: 41"),
        ("Total: 41", "Totl: 41"),
        ("Total due 1,240 units", "Totel due 1,240 units"),
        ("Total due 1,240 units", "Total due 1,240 unts"),
        ("ratio of 3.5 to 12 cells", "ratio of 3.5 to 12 cels"),
        ("dose -4.8 mg daily", "dose -4.8 mg dally"),
    ],
)
def test_a_letter_edit_within_the_budget_still_passes(gold, page, md):
    """One-letter edits beside an exact number pass in both directions across all text-family types."""
    assert all(_all_types(gold, page, md))
    assert all(_all_types(page, gold, md))


def test_a_spaced_unit_changed_within_the_budget_is_a_word_edit_in_either_direction():
    assert not _passes("Total 41 kg", "Total 41 kgs", 0) and _passes("Total 41 kg", "Total 41 kgs", 1)
    assert not _passes("Total 41 kgs", "Total 41 kg", 0) and _passes("Total 41 kgs", "Total 41 kg", 1)
    assert not _passes("Total 41kg", "Total 41kgs", 1) and not _passes("Total 41kgs", "Total 41kg", 1)


@pytest.mark.parametrize("md", [1, 2, 3])
@pytest.mark.parametrize(
    "gold, wrong",
    [
        ("Total: 41", "Total: 40"),
        ("Total: 41", "Total: 4.1"),
        ("1,000", "1000"),
        ("Pages 1 to 2", "Pages 12"),
        ("Tota 41", "Tota1 41"),
        ("Total 1982 here", "Total 1983 here"),
        ("Total 1982 here", "Total 1928 here"),
        ("Total 12 here", "Total 1.2 here"),
        ("Total 1.2 here", "Total 12 here"),
        ("Total 1,240 here", "Total 1240 here"),
        ("Total 12 here", "Total 120 here"),
        ("Total 12 here", "Total  here"),
    ],
)
def test_a_budget_never_pays_for_a_digit(gold, wrong, md):
    """Changing, splitting, or dropping a digit or separator fails in both directions at any budget."""
    assert all(_all_types(gold, gold, md))
    assert not any(_all_types(gold, wrong, md))
    assert not any(_all_types(wrong, gold, md))


def test_no_digit_keeps_todays_verdicts():
    assert _passes("Totl", "Total 400", 1)
    assert not _passes("Total due", "TotalDue 41", 0) and _passes("Total due", "TotalDue 41", 1)


@pytest.mark.parametrize(
    "gold, page, want",
    [
        ("Total: 41", "Total: 41", True),
        ("Total: 41", "Total:41", True),
        ("Total: 41", "Total: 40", False),
        ("21", "2 1 2", False),
        ("11", "2ab 1 1 bb", False),
        ("305357", "3 0 5 3 5 7", True),
        ("40", "400 4 0", False),
        ("1 2", "12", False),
        ("1 2 3", "123", True),
        ("12", "1<sup>2</sup>", True),
    ],
)
def test_with_no_budget_numbers_are_exact_too(gold, page, want):
    assert _passes(gold, page, 0) is want
    assert _passes(gold, page, 1) is want


@pytest.mark.parametrize(
    "gold, page, want",
    [
        ("1½", "1 1/2", True),
        ("1 1/2", "1½", True),
        ("1½", "11/2", False),
        ("11/2", "1½", False),
        ("1½", "1/2", False),
        ("¾", "3/4", True),
        ("3/4", "¾", True),
        ('10½" pitch', '10 1/2" pitch', True),
    ],
)
def test_a_vulgar_fraction_after_a_digit_is_a_number_of_its_own(gold, page, want):
    assert chain.fold_text("½") == "1/2"
    assert _passes(gold, page, 0) is want


@pytest.mark.explain
def test_the_failure_says_a_number_differs():
    ok, why = text_claims.found(schema.Text("Total: 41", 1), views.html("<p>Total: 40</p>"))
    assert not ok and why == "[chain] 'Total: 41' not found within 1 edits at Words"


def test_the_retries_keep_numbers_exact():
    assert _passes("Smith and Jones 41", "Smith[1] and Jones 41", 1)
    assert not _passes("Smith and Jones 41", "Smith[1] and Jones 4 1", 1)
    assert _passes("Smith and Jones 411", "Smith[1] and Jones 4 1 1", 1)
    assert _passes("Developers have 41", "Develop- ers have 41", 1)
    assert not _passes("Developers have 41", "Develop- ers have 4 1", 1)
    assert not _passes("Developers have 4 1", "Develop- ers have 41", 1)
    assert _passes("Developers have 411", "Develop- ers have 4 1 1", 1)
    assert not _passes("Total 41 kg", "Total41kg", 1)
    assert not _passes("1 2 kg", "12 kg", 1)
    assert _passes("1 2 3 kg", "123 kg", 1)


def test_a_private_use_character_on_the_page_is_not_a_number():
    assert not _passes("Total 41", "Total \U000f0001", 1)


@example("21", "2 1 2", 0)
@example("11", "2ab 1 1 bb", 0)
@given(st.text("ab12 .,", min_size=1, max_size=8), st.text("ab12 .,", max_size=16), st.integers(0, 3))
def test_a_pass_at_one_budget_passes_at_the_next(gold, page, k):
    if _passes(gold, page, k):
        assert _passes(gold, page, k + 1)


# --- Number guard across `present`, `order`, `table_cell`


@pytest.mark.parametrize("md", [0, 1, 2, 3])
@pytest.mark.parametrize(
    "gold, same", [("Total 12 here", "Total 1 2 here"), ("Total 1 2 here", "Total 12 here")]
)
def test_two_single_digits_apart_are_not_the_number_joined(gold, same, md):
    assert not any(_all_types(gold, same, md))


@pytest.mark.parametrize("md", [0, 1, 2, 3])
@pytest.mark.parametrize(
    "gold, same", [("Total 123 here", "Total 1 2 3 here"), ("Total 1 2 3 here", "Total 123 here")]
)
def test_three_single_digits_apart_are_the_number_joined(gold, same, md):
    assert all(_all_types(gold, same, md))


@pytest.mark.parametrize("md", [1, 2, 3])
@pytest.mark.parametrize(
    "gold, wrong",
    [
        ("net -5 total", "net 5 total"),
        ("net 5 total", "net -5 total"),
        ("(-5) margin", "(5) margin"),
        ("x = −5 kg", "x = 5 kg"),
        ("-5 net", "5 net"),
        ("net 5 total", "net −5 total"),
    ],
)
def test_a_budget_never_pays_for_a_minus_sign(gold, wrong, md):
    assert all(_all_types(gold, gold, md))
    assert not any(_all_types(gold, wrong, md))


@pytest.mark.parametrize(
    "gold, same",
    [("net -5 total", "net −5 total"), ("net -5 total", "net –5 total"), ("net −5 total", "net -5 total")],
)
def test_a_minus_sign_is_one_sign_in_any_spelling(gold, same):
    assert all(_all_types(gold, same, 0)) and all(_all_types(gold, same, 2))


@pytest.mark.parametrize(
    "gold, page",
    [
        ("see A-12 and B-7", "see A12 and B-7"),
        ("pages 1-2 here", "pages 1 2 here"),
        ("COVID-19 cases", "COVID19 cases"),
    ],
)
def test_a_hyphen_between_figures_or_after_a_letter_is_not_a_sign(gold, page):
    assert all(_all_types(gold, gold, 0))
    assert all(_all_types(gold, page, 1))
    assert not any(_all_types(gold, page, 0))


@pytest.mark.parametrize("md", [0, 1, 2, 3])
def test_a_spaced_dash_between_numbers_is_never_dropped_by_the_budget(md):
    assert not any(_all_types("3 - 2 = 1", "3 2 = 1", md))


@pytest.mark.parametrize("md", [0, 1, 2, 3])
def test_a_date_with_its_hyphen_made_a_space_is_another_date(md):
    assert all(_all_types("table 2026-11-26 ok", "table 2026 11-26 ok", md)) is (md >= 1)


def test_the_neighbors_headings_section_and_row_groups_of_a_cell_are_exact_too():
    def table(up="x 12", head="Total 2024", sect="Cohort 1982", group="Group 7"):
        return (
            f"<table><tr><td></td><th>{head}</th></tr><tr><td colspan=2>{sect}</td></tr>"
            f"<tr><td></td><td>{up}</td></tr><tr><td>{group}</td><td>a</td></tr></table>"
        )

    def passes(t, page):
        return table_cells.table_cell(t, views.html(page))[0]

    assert passes(table_cells.TableCell("a", {"up": "x 12"}, 1), table())
    assert not passes(table_cells.TableCell("a", {"up": "x 13"}, 1), table())
    assert passes(table_cells.TableCell("a", {"up": "x 12"}, 1, headings=("Totel 2024",)), table())
    assert not passes(table_cells.TableCell("a", {"up": "x 12"}, 1, headings=("Total 2025",)), table())
    assert passes(table_cells.TableCell("a", {}, 1, section="Cohort 1982"), table())
    assert not passes(table_cells.TableCell("a", {}, 1, section="Cohort 1983"), table())
    assert passes(table_cells.TableCell("a", {}, 1, row_groups=("Grop 7",)), table())
    assert not passes(table_cells.TableCell("a", {}, 1, row_groups=("Group 8",)), table())
    assert passes(table_cells.TableCell("a", {}, 1, row_groups=("Gr 7",)), table(group="Grp 7"))


def test_the_why_says_a_number_differs():
    ok, why = table_cells.table_cell(
        table_cells.TableCell("a", {"up": "Total 12"}, 1),
        views.html("<table><tr><td>Total 13</td></tr><tr><td>a</td></tr></table>"),
    )
    assert not ok and "doesn't match 'Total 12'" in why
    ok, why = text_claims.order(
        text_claims.Order("Total: 40", "ZZZ", 0), views.html("<p>Total: 400</p><p>ZZZ</p>")
    )
    assert not ok and why == "[chain] 'before' text 'Total: 40' not found within 0 edits"


def test_an_order_pair_is_found_with_exact_numbers_in_either_order_of_spacing():
    assert _order("Alpha 1", "Beta 2", "<p>Alpha 1</p><p>Beta 2</p>", 1)
    assert not _order("Alpha 1", "Beta 2", "<p>Beta 2</p><p>Alpha 1</p>", 1)
    assert not _order("Alpha 1", "Beta 2", "<p>Alpha 1</p><p>Beta 3</p>", 1)
    assert _order("To tal 12", "ZZZ", "<p>Total12</p><p>ZZZ</p>", 2)
    assert not _order("To tal 12", "ZZZ", "<p>Total12</p><p>ZZZ</p>", 1)
    assert not _order("12 500", "ZZZ", "<p>1 2500</p><p>ZZZ</p>", 1)
    assert _order("Alpha 12", "Beta", "<p>x 13 y</p><p>Alpha 12</p><p>Beta</p>", 1)


def test_a_whole_quantity_the_gold_lacks_is_never_paid_for_by_the_budget():
    assert not any(_all_types("Total here", "Total 12 here", 3))


@pytest.mark.parametrize(
    "gold, page",
    [("周环变化 -0.1% 较", "周环变化-0.1% 较"), ("周环变化-0.1% 较", "周环变化 -0.1% 较")],
)
def test_a_minus_is_kept_whatever_the_spacing(gold, page):
    assert all(_all_types(gold, page, 0))


@pytest.mark.parametrize("md", [0, 1, 2])
@pytest.mark.parametrize(
    "gold, page",
    [
        ("mM kg-1 24 h-1", "mM kg -1 24 h -1"),
        ("0.010 mol·kg-1 的", "0.010 mol·kg -1 的"),
        ("conc 0.100 mol·dm -3 here", "conc 0.100 mol·dm-3 here"),
        ("conc 0.100 mol·dm-3 here", "conc 0.100 mol·dm -3 here"),
    ],
)
def test_a_glued_and_a_spaced_unit_exponent_differ_at_every_budget(gold, page, md):
    assert not any(_all_types(gold, page, md))


@pytest.mark.parametrize(
    "gold, page",
    [("周环变化 -0.1% 较", "周环变化 0.1% 较"), ("周环变化 0.1% 较", "周环变化-0.1% 较")],
)
def test_a_lost_or_added_minus_still_fails_after_a_cjk_character(gold, page):
    assert not any(_all_types(gold, page, 2))


@pytest.mark.parametrize(
    "gold, page, kept",
    [
        ("− 0.756", "−0.756", True),
        ("− 0.756", "- 0.756", False),
        ("− 0.756", "0.756", False),
        ("0.756", "− 0.756", False),
        ("(− 5) net", "(-5) net", True),
        ("(− 5) net", "(5) net", False),
    ],
)
def test_a_spaced_minus_at_the_start_of_a_cell_or_after_a_bracket_is_a_sign(gold, page, kept):
    assert _cell(gold, page, 1) == kept


def test_a_list_marker_before_a_number_is_no_sign_in_a_page_text():
    assert all(_all_types("12", "- 12", 0)[:2])


@pytest.mark.parametrize(
    "gold, lost",
    [("−11.7–11.8", "11.7–11.8"), ("−8.054–8.054", "8.054–8.054"), ("a -5 to 5-5", "a 5 to 5-5")],
)
def test_a_signed_number_that_shares_digits_with_a_hyphenated_one_is_kept(gold, lost):
    assert all(_all_types(gold, gold, 0)) and all(_all_types(gold, gold, 2))
    assert not any(_all_types(gold, lost, 1))


@pytest.mark.parametrize("gold, lost", [("rate 1e-3 per", "rate 1e3 per"), ("p 2.5E-4 ok", "p 2.5E4 ok")])
def test_the_sign_of_an_exponent_is_kept(gold, lost):
    assert all(_all_types(gold, gold, 0))
    assert not any(_all_types(gold, lost, 1))


@pytest.mark.parametrize(
    "gold, split",
    [
        ("rate 1e-3 per", "rate 1 -3 per"),
        ("rate 1e3 per", "rate 1 3 per"),
        ("n 6.02e23 ok", "n 6.02 23 ok"),
        ("p 2.5E+4 ok", "p 2.5 +4 ok"),
    ],
)
def test_a_number_in_scientific_notation_is_one_number(gold, split):
    assert all(_all_types(gold, gold, 0))
    assert not any(_all_types(gold, split, 2))


@pytest.mark.parametrize("md", [0, 1, 2])
@pytest.mark.parametrize(
    "gold, page",
    [("mda 2.45E-002 here", "mda 2.45E-002x here"), ("mda 2.45E-002 here", "mda x2.45E-002 here")],
)
def test_a_letter_glued_to_a_number_in_scientific_notation_is_never_an_edit(gold, page, md):
    assert not any(_all_types(gold, page, md))


@pytest.mark.parametrize(
    "gold, page",
    [
        ("rate 1.2 per", "rate 1,2 per"),
        ("rate 1,2 per", "rate 1.2 per"),
        ("rate 1.2 per", "rate 12 per"),
        ("rate 12 per", "rate 1.2 per"),
        ("rate 1.2 per", "rate 1 2 per"),
        ("rate 1.25 per", "rate 12.5 per"),
        ("rate 1,240 per", "rate 1.240 per"),
        ("rate 1,240 per", "rate 1240 per"),
        ("area .5 ha", "area 5 ha"),
        ("area 5 ha", "area .5 ha"),
        ("area .5 ha", "area 0.5 ha"),
    ],
)
@pytest.mark.parametrize("md", [1, 2, 3])
def test_a_budget_never_pays_for_a_decimal_separator(gold, page, md):
    assert all(_all_types(gold, gold, md))
    assert not any(_all_types(gold, page, md))


@pytest.mark.parametrize(
    "gold, lost",
    [
        ("dose +1.55 mg", "dose 1.55 mg"),
        ("dose ±0.3 mg", "dose 0.3 mg"),
        ("(+5) and", "(5) and"),
        ("+1.55", "1.55"),
        ("x = +5 ok", "x = 5 ok"),
    ],
)
@pytest.mark.parametrize("md", [1, 2, 3])
def test_a_plus_or_plus_minus_sign_is_kept_and_not_added(gold, lost, md):
    assert all(_all_types(gold, gold, md))
    assert not any(_all_types(gold, lost, md))
    assert not any(_all_types(lost, gold, md))


@pytest.mark.parametrize("gold, page", [("A+5 here", "A5 here"), ("n=1+ x", "n=1 x")])
def test_a_plus_after_a_letter_or_digit_is_no_sign(gold, page):
    assert all(_all_types(gold, page, 1))


@pytest.mark.parametrize(
    "gold, page", [("area .5 ha", "area .5 ha"), ("total, .5", "total, .5"), ("A.5 here", "A.5 here")]
)
def test_a_leading_point_number_matches_itself(gold, page):
    assert all(_all_types(gold, page, 0))


@pytest.mark.parametrize("gold, page", [("end of it. 5 more", "end of it.5 more")])
def test_a_missing_space_after_a_comma_or_full_stop_is_not_a_number_change(gold, page):
    assert all(_all_types(gold, page, 1))


@pytest.mark.parametrize("md", [1, 2])
@pytest.mark.parametrize(
    "gold, page",
    [("december 7, 2016 here", "december 7,2016 here"), ("said 'ok'. 2 men", "said 'ok'.2 men")],
)
def test_a_glued_digit_comma_digit_or_a_point_before_a_digit_is_another_number(gold, page, md):
    assert not any(_all_types(gold, page, md))


@pytest.mark.parametrize(
    "gold, page",
    [("shall hold 6% ± 2% here", "shall hold 6% ±2% here"), ("a 0.2 ± 0.1 b", "a 0.2 ±0.1 b")],
)
def test_spacing_around_a_unit_exponent_or_a_plus_minus_between_values_is_free(gold, page):
    assert all(_all_types(gold, page, 0)) and all(_all_types(page, gold, 0))


@pytest.mark.parametrize(
    "gold, lost", [("conc 0.100 mol·dm -3 here", "conc 0.100 mol·dm 3 here"), ("a ±0.1 b", "a 0.1 b")]
)
def test_a_lost_sign_still_fails_with_the_spacing_tolerance(gold, lost):
    assert not any(_all_types(gold, lost, 2))


@pytest.mark.parametrize(
    "gold, lost",
    [
        ("net -$1,234 total", "net $1,234 total"),
        ("net −€5.5 total", "net €5.5 total"),
        ("(−$5) net", "($5) net"),
        ("loss -£5 here", "loss £5 here"),
        ("-¥500 paid", "¥500 paid"),
        ("-₹12 paid", "₹12 paid"),
        ("net $-1,234 total", "net $1,234 total"),
        ("net +$5 total", "net $5 total"),
    ],
)
@pytest.mark.parametrize("md", [1, 2, 3])
def test_a_sign_before_a_currency_symbol_is_kept_and_not_added(gold, lost, md):
    assert all(_all_types(gold, gold, md))
    assert not any(_all_types(gold, lost, md))
    assert not any(_all_types(lost, gold, md))


@pytest.mark.parametrize(
    "gold, page",
    [("Case A-5 and 5 units", "Case A-5 and -5 units"), ("A-5 vs 5 mg", "A-5 vs -5 mg")],
)
@pytest.mark.parametrize("md", [1, 2])
def test_an_invented_sign_is_not_taken_for_a_hyphen(gold, page, md):
    assert not any(_all_types(gold, page, md))


@pytest.mark.parametrize("gold, page", [("−0.756", "− 0.756"), ("x = −5", "x = − 5")])
def test_a_spaced_minus_on_the_page_is_the_golds_minus(gold, page):
    assert all(_all_types(gold, page, 1))


@pytest.mark.parametrize(
    "gold, page", [("5 6", "6 5"), ("5", "5 5"), ("5 and 6", "6 and 5"), ("5 6", "5 6 6")]
)
def test_the_numbers_of_a_cell_are_in_order_and_as_many(gold, page):
    assert not _cell(gold, page, 3)


@pytest.mark.parametrize(
    "gold, page",
    [
        ("CI (1.13, 3.99) here", "CI (1.13,3.99) here"),
        ("CI (1.13,3.99) here", "CI (1.13, 3.99) here"),
        ("[-100, -60, 80,10]", "[-100, -60, 80, 10]"),
        ("(0.39, 1.56)", "(0.39,1.56)"),
    ],
)
def test_the_space_after_a_comma_between_numbers_is_not_a_number_change(gold, page):
    assert all(_all_types(gold, page, 1))


@pytest.mark.parametrize(
    "gold, page",
    [
        ("on 12, 19 November 2012", "on 12,19 November 2012"),
        ("on 12,19 November 2012", "on 12, 19 November 2012"),
        ("sum 1,240 here", "sum 1240 here"),
        ("sum 1, 240 here", "sum 1240 here"),
        ("rate 1.2 per", "rate 1, 2 per"),
    ],
)
@pytest.mark.parametrize("md", [1, 3])
def test_a_thousands_or_decimal_comma_that_is_dropped_or_moved_is_a_number_change(gold, page, md):
    assert not any(_all_types(gold, page, md))


def test_a_spaced_minus_after_a_comma_in_a_cell_is_a_sign():
    gold, page = "− 0.075 (− 0.15, − 0.001)", "−0.075 (−0.15, −0.001)"
    blanks = abs(gold.count(" ") - page.count(" "))
    assert not _cell(gold, page, blanks - 1) and _cell(gold, page, blanks) and _cell(page, gold, blanks)
    assert not _cell(gold, "−0.075 (−0.15, 0.001)", 3) and not _cell(gold, "0.075 (0.15, 0.001)", 3)


def test_a_leading_zero_the_page_adds_is_a_digit_the_guard_refuses():
    assert not any(_all_types(".150 (4.07)", "0.150 (4.07)", 1))
    assert not any(_all_types("0.150 (4.07)", ".150 (4.07)", 1))


@pytest.mark.parametrize(
    "gold, page", [("rate 7,2016 per", "rate 7;2016 per"), ("on 7,2016 and", "on 7 2016 and")]
)
def test_a_protected_digit_comma_digit_span_is_never_split_by_the_budget(gold, page):
    assert not any(_all_types(gold, page, 1))


@pytest.mark.parametrize(
    "gold, page",
    [
        ("6 people came", "In 2018, 6 people came"),
        ("6. Enter the total", "2018, 6. Enter the total"),
        ("12 cases", "n = 5, 12 cases"),
    ],
)
def test_a_number_after_a_comma_and_a_space_is_its_own_number(gold, page):
    assert all(_all_types(gold, page, 0)[:2])


@pytest.mark.parametrize(
    "gold, page",
    [
        ("meet C&MS Items 630,", "meet C&MS Items 630, 632, 633 and"),
        ("A 630", "A 630, 632"),
        ("pages 5 and 7", "pages 5 and 7, 9"),
        ("conform with C&MS 625.11 and 725.06,", "conform with C&MS 625.11 and 725.06, 730"),
        ("Items 630, 632", "see Items 630, 632, 633"),
    ],
)
def test_a_gold_that_stops_inside_a_list_of_numbers_passes(gold, page):
    assert all(_all_types(gold, page, 0)[:2])


@pytest.mark.parametrize(
    "gold, page",
    [
        ("+ 0.30 (+ 23%)", "+0.30 (+23%)"),
        ("+0.30 (+23%)", "+ 0.30 (+ 23%)"),
        ("− 32.9 (− 42.0, − 23.4)", "−32.9 (−42.0, −23.4)"),
        ("−32.9 (−42.0, −23.4)", "− 32.9 (− 42.0, − 23.4)"),
    ],
)
def test_spaced_signs_in_a_cell_read_as_the_same_signs_unspaced(gold, page):
    blanks = abs(gold.count(" ") - page.count(" "))
    assert not _cell(gold, page, blanks - 1) and _cell(gold, page, blanks)


@pytest.mark.parametrize(
    "gold, lost",
    [
        ("+ 0.30 (+ 23%)", "0.30 (23%)"),
        ("− 32.9 (− 42.0, − 23.4)", "−32.9 (−42.0, 23.4)"),
        ("± 0.3 here", "0.3 here"),
    ],
)
def test_a_lost_spaced_sign_in_a_cell_still_fails(gold, lost):
    assert not _cell(gold, lost, 3)


def test_a_spaced_dash_between_values_is_no_sign_in_a_cell():
    assert not any(_cell("3 - 5", "3 5", k) for k in range(5))
    assert _cell("3 - 5", "3-5", 0) and _cell("3-5", "3 - 5", 0)


@pytest.mark.parametrize(
    "gold, page",
    [("12.20 -13.20 Discussion", "12.20 - 13.20 discussion"), ("12.20 -13.20 here", "12.20 - 13.20 here")],
)
def test_a_time_range_with_a_spaced_hyphen_is_the_golds_hyphen(gold, page):
    assert not any(any(_all_types(a, b, k)[:2]) for a, b in ((gold, page), (page, gold)) for k in range(1, 5))


@pytest.mark.parametrize(
    "gold, lost", [("at 5 -3 here", "at 5 3 here"), ("12.20 -13.20 here", "12.20 13.20 here")]
)
def test_a_lost_hyphen_before_a_number_after_a_value_still_fails(gold, lost):
    assert not any(_all_types(gold, lost, 0)[:2])


def test_a_page_that_tightens_a_spaced_range_gains_a_sign():
    assert not any(_all_types("12.20 - 13.20 here", "12.20 -13.20 here", 1))
    assert not any(_all_types("net 100 - 20 = 80", "net 100 -20 = 80", 1))


@pytest.mark.parametrize(
    "gold, page, blanks",
    [
        ("+ 0.54 (+ 24%)", "+0.54 (+24%)", 2),
        ("+0.54 (+24%)", "+ 0.54 (+ 24%)", 2),
        ("− 0.756", "−0.756", 1),
        ("(+ 24%)", "(+24%)", 1),
    ],
)
def test_each_blank_of_a_spaced_sign_costs_one_edit_both_ways(gold, page, blanks):
    for md in range(blanks + 1):
        with witness_check(locals()):
            assert _cell(gold, page, md) is (md >= blanks), (gold, page, md)
        with witness_check(locals()):
            assert _present(gold, page, md) is (md >= blanks), (gold, page, md)


# --- Separator dash & scientific exponent signs


@pytest.mark.parametrize(("gold", "out"), [("D - 1", "D -1"), ("D -1", "D - 1")])
def test_sign_versus_separator_fails_at_every_budget(gold, out):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    assert next((k for k in range(7) if chain.match(g, o, "Words", k)), None) is None


def test_the_control():
    g, o = chain.tokens_of_gold("D -1"), chain.tokens_of_output("<p>D -1</p>")
    assert chain.match(g, o, "Words", 0)


@pytest.mark.parametrize("form", ["1e+5", "1e-5", "1e\u22125", "1e\uff0d5", "1e\ufe635", "1e\uff0b5"])
def test_signed_exponents_read_as_explicit_exponents(form):
    assert gate_present(form, gate_para(form))
    assert not gate_present(f"{form} 10", f"<p>{form} 10<sup>2</sup></p>")


@pytest.mark.parametrize("page_form", ["1e-5", "1e\u22125", "1e\uff0d5", "1e\ufe635"])
def test_minus_exponent_forms_match_each_other(page_form):
    assert gate_present("1e-5", gate_para(page_form))
    assert gate_present(page_form, gate_para("1e-5"))


@pytest.mark.parametrize("page_form", ["1e+5", "1e\uff0b5"])
def test_plus_exponent_forms_match_each_other(page_form):
    assert gate_present("1e+5", gate_para(page_form))
    assert gate_present(page_form, gate_para("1e+5"))
    assert not gate_present("1e-5", gate_para(page_form))


@pytest.mark.parametrize("ch", [",", ".", "/", "x", "A", "=", "\u00b7"])
def test_non_sign_in_old_range_does_not_read_as_exponent(ch):
    token = f"1e{ch}5"
    assert gate_present(token, gate_para(token))
    assert not gate_present("1e-5", gate_para(token))
    assert not gate_present("1e+5", gate_para(token))
    assert gate_present(f"{token} 10²", f"<p>{token} 10<sup>2</sup></p>")
    assert gate_number("10²", f"<p>{token} 10<sup>2</sup></p>")
    assert not gate_number("10", f"<p>{token} 10<sup>2</sup></p>")


# --- Glued vs spaced units, ISO codes, dimension operators


@pytest.mark.parametrize("gold, out", [("50х50", "50x50"), ("50Х50", "50X50"), ("(2,0х1,0)", "(2,0x1,0)")])
def test_a_capital_cyrillic_dimension_operator_is_the_operator_at_words(gold, out):
    assert _ok(gold, f"<p>{out}</p>", "Words")
    assert _ok(gold, f"<p>{out.swapcase()}</p>", "Words")
    assert not _ok(gold, f"<p>{out.swapcase()}</p>", "Cased", 0)
    assert not _ok(gold, f"<p>{out.replace('0', '1', 1)}</p>", "Words", 0)


def test_a_letter_between_digits_in_a_postal_code_has_no_between_operator_role():
    for s in ("X0X 0X0", "0X0 X0X"):
        assert _ok(s, f"<p>{s}</p>", "Words")
        assert not _ok(s, f"<p>{s.replace('X', 'Y', 1)}</p>", "Words", 0)
        assert not _ok(s, f"<p>{s.replace('0', '1', 1)}</p>", "Words", 0)
        for pt in ("Id", "Cased", "Words"):
            assert not any(c.between for c in chain.cells(chain.tokens_of_gold(s), pt, gold=True))
            out_cells = chain.cells(chain.tokens_of_output(f"<p>{s}</p>"), pt, gold=False)
            assert not any(c.between for c in out_cells)


def test_glued_letter_runs_of_any_length_and_glued_unit_exponents():
    for glued, spaced in [("5meters", "5 meters"), ("meters5", "meters 5")]:
        assert _ok(glued, f"<p>{glued}</p>", "Words")
        assert not _ok(glued, f"<p>{glued.upper()}</p>", "Words", 0)
        assert not _ok(glued, f"<p>{spaced}</p>", "Words", 0)
        assert _ok(glued, f"<p>{spaced}</p>", "Words", 1)
    assert _ok("5kg-1", "<p>5kg<sup>-1</sup></p>", "Words")
    assert not _ok("1", "<p>5kg-1</p>", "Words", 0)
    assert _ok("Attachment-1", "<p>Attachment-1</p>", "Words")
    assert _ok("1", "<p>Attachment-1</p>", "Words", 0)


@settings(deadline=None)
@given(
    num=st.sampled_from(["5", "30", "1,000.50", "1–2", "0.5–1", "1-2"]),
    unit=st.sampled_from(["kg", "lb", "usd", "EUR", "all", "mg"]),
)
@example(num="1–2", unit="kg")
@example(num="0.5–1", unit="lb/week; adults")
@example(num="30", unit="USD")
@example(num="7", unit="ALL")
@example(num="-30", unit="USD")
@example(num="1,000.50", unit="EUR")
def test_spaced_unit_folds_at_words_while_glued_is_atomic(num, unit):
    """Spaced `n u` folds case at `Words` and keeps case at `Cased`; glued `nu` is atomic at `Words`."""
    spaced_low = f"{num} {unit.lower()}"
    spaced_up = f"{num} {unit.upper()}"
    assert _ok(spaced_low, f"<p>{spaced_up}</p>", "Words", 0)
    assert _ok(spaced_up, f"<p>{spaced_low}</p>", "Words", 0)
    assert not _ok(spaced_low, f"<p>{spaced_up}</p>", "Cased", 0)
    if unit.isalpha():
        glued_up = f"{num}{unit.upper()}"
        assert not _ok(glued_up, f"<p>{spaced_low}</p>", "Words", 0)
        assert not _ok(glued_up, f"<p>{num}{unit.lower()}</p>", "Words", 0)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("1–2 kg", "1–2 KG"),
        ("0.5–1 lb", "0.5–1 LB"),
        ("1-2 kg", "1-2 KG"),
        ("0.5–1 lb/week; adults", "0.5–1 LB/WEEK; adults"),
        ("30USD", "30 usd"),
        ("7 ALL", "7 all"),
        ("-30 USD", "-30 usd"),
        ("1,000.50 EUR", "1,000.50 eur"),
    ],
)
def test_range_and_iso_unit_examples(gold, out):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    assert chain.match(g, o, "Words", 0) is ("30USD" not in gold)
    assert not chain.match(g, o, "Cased", 0)


@pytest.mark.parametrize("gold, out", [("30 USD", "31 usd"), ("30 USD", "30 eur"), ("30 usd", "30 usdx")])
def test_a_lowercase_iso_code_after_a_number_still_differs_by_its_letters_or_number(gold, out):
    assert not _ok(gold, f"<p>{out}</p>", "Words", 0)


@pytest.mark.parametrize("gold", ["goals-20 min", "goals\u201420 min"])
def test_a_spaced_unit_after_a_dash_number_binds_by_its_unique_fold(gold):
    g = chain.tokens_of_gold(gold)
    for out in (gold.upper(), gold.swapcase()):
        with witness_check(locals()):
            assert chain.match(g, chain.tokens_of_output(f"<p>{out}</p>"), "Words", 0), out


@pytest.mark.parametrize("sign", ["€", "$", "£"])
@pytest.mark.parametrize("word", ["Ist", "tax"])
def test_a_word_after_a_currency_suffix_folds_case_in_both_directions(sign, word):
    lower = f"12 {sign} {word.lower()}"
    upper = f"12 {sign} {word.upper()}"
    assert _ok(lower, f"<p>{lower}</p>") and _ok(upper, f"<p>{upper}</p>")
    assert _ok(lower, f"<p>{upper}</p>") and _ok(upper, f"<p>{lower}</p>")
    assert not _ok(lower, f"<p>{upper.replace('12', '13')}</p>")


def test_a_spaced_unit_after_a_number_is_a_word_whose_case_folds_at_words():
    """Spaced units/words beside a number fold case at `Words` and keep case at `Cased`."""
    assert _ok("12 kg", "<p>12 kg</p>") and _ok("12 kg", "<p>12 KG</p>") and _ok("12 KG", "<p>12 kg</p>")
    assert not _ok("12 kg", "<p>12 KG</p>", "Cased", 0)
    for gold, unit_out, case_out in (
        ("a-5 min", "a-5 MIN", "A-5 min"),
        (
            "weekly goals\u201420 min on 6 days",
            "WEEKLY GOALS\u201420 MIN on 6 DAYS",
            "weekly goals\u201420 min ON 6 days",
        ),
    ):
        assert _ok(gold, f"<p>{unit_out}</p>", "Words", 0)
        assert _ok(gold, f"<p>{case_out}</p>", "Words", 0)


@pytest.mark.parametrize("gold", ["#4-MV90-2.4KV", "A-12-3.5KV", "2.4KV"])
def test_a_decimal_quantity_unit_is_not_lowercased(gold):
    assert _found_words(gold, gold)
    assert not _found_words(gold, gold.lower().replace("#4-mv90", "#4-MV90").replace("a-12", "A-12"))
    assert not _found_words(gold, gold.replace("KV", "kv"), 1)


@pytest.mark.parametrize("gold", ["#4-MV90-24KV", "X-12-5KV"])
def test_a_hyphen_code_is_no_context_for_the_case_of_a_glued_unit(gold):
    assert _found_words(gold, gold)
    assert not _found_words(gold, gold.replace("KV", "kv"))
    assert not _found_words("24KV", "#4-MV90-24kv")


@pytest.mark.parametrize("gold, page", [("#4-MV90-2.4KV", "#4-MV90-2.4VK"), ("A-12-3.5KV", "A-12-3.5VK")])
def test_a_transposed_glued_unit_fails(gold, page):
    assert not _found_words(gold, page, 1)


def test_dotless_i_after_a_number_folds_like_an_ordinary_word():
    assert _found_words("ıstanbul", "2 Istanbul")
    assert _found_words("Istanbul", "2 ıstanbul")
    assert not _found_words("istanbul", "2 ıstanbul")


def test_cased_word_after_number_does_not_shadow_substitution():
    assert chain.windows(chain.tokens_of_gold("PCR"), chain.tokens_of_output("2 PCR"), chain.CASED, 0)


@pytest.mark.parametrize(
    "page, unit",
    [("428 ml min1", "428 ml"), ("428 kg min1", "428 kg"), ("5 ml kg1", "5 ml"), ("428 mg kg1", "428 mg")],
)
def test_a_unit_before_a_word_that_is_not_a_unit_chain_stays_a_word(page, unit):
    toks = [(t.text, t.cls) for t in chain.tokens_of_output(f"<p>{page}</p>")]
    num, suffix = unit.split()
    assert toks[:3] == [(num, "Qty"), (" ", "Space"), (suffix, "Word")]
    assert _present(unit, page, 0)
    assert not _present(unit.replace(" ", ""), page, 0)
    assert not _present(unit, page.replace(unit, unit.replace(" ", "")), 0)


@pytest.mark.parametrize(
    "page, bare", [("428 ml min1", "428"), ("0.05 ml min1", "0.05"), ("428 kg min1", "428")]
)
@pytest.mark.parametrize("k", [0, 1])
def test_the_number_is_a_witness_in_the_number_part_of_a_bound_quantity(page, bare, k):
    assert _present(bare, page, k)
    assert not _present(bare + "0", page, k)


@pytest.mark.parametrize("page", ["5 m away", "5 s later", "4.8 at home"])
def test_a_reserved_word_after_a_number_stays_a_word(page):
    toks = [(t.text, t.cls) for t in chain.tokens_of_output(f"<p>{page}</p>")]
    assert toks[0][1] == "Qty" and " " not in toks[0][0]


# --- Currency/percent atom & position (D14)


def test_currency_order_is_exact_at_id_and_equal_at_cased_words():
    assert not _ok("5€", "<p>€5</p>", "Id", 0)
    assert not _ok("€5", "<p>5€</p>", "Id", 0)
    for pt in ("Cased", "Words"):
        assert _ok("5€", "<p>€5</p>", pt, 0)
        assert _ok("€5", "<p>5€</p>", pt, 0)


@settings(deadline=None)
@given(
    d=st.sampled_from(["7", "12", "45"]),
    sign_side=st.sampled_from(
        [
            ("$", "left"),
            ("$", "right"),
            ("\u20ac", "left"),
            ("\u20ac", "right"),
            ("£", "left"),
            ("¥", "left"),
            ("%", "right"),
        ]
    ),
    punct=st.sampled_from([".", ",", ";", ":", "-"]),
    k=st.sampled_from([0, 1, 2]),
    exact=st.booleans(),
)
@example(d="7", sign_side=("$", "left"), punct=".", k=0, exact=False)
def test_number_with_trailing_punct_never_matches_currency_or_percent_atom(d, sign_side, punct, k, exact):
    """`d+punct` never matches `sign+d` or `d+sign` (with or without `punct`) at k <= 2 (A4, D14)."""
    sign, side = sign_side
    page_text = f"{sign}{d}" if side == "left" else f"{d}{sign}"
    claim_text = f"{d}{punct}"
    for page_html in (f"<p>{page_text}</p>", f"<p>{page_text}{punct}</p>"):
        ok, _ = text_claims.present(
            schema.Present(schema.Text(claim_text, k, exact_case=exact)), views.html(page_html)
        )
        assert not ok, (claim_text, page_html, k, exact)


@pytest.mark.parametrize("closer", [")", "]", "}", "\uff09", "\uff3d", "\uff5d"])
def test_a_raised_dot_after_a_closing_bracket_separates_in_either_width(closer):
    for g, o in ((f"ab{closer}.5", f"ab{closer}\u00b75"), (f"ab{closer}\u00b75", f"ab{closer}.5")):
        with witness_check(locals()):
            assert not chain.match(chain.tokens_of_gold(g), chain.tokens_of_output(f"<p>{o}</p>"), "Words", 0)


def test_a_raised_dot_after_a_thai_tone_mark_separates_like_after_its_letter():
    for x in ("\u0e22\u0e39\u0e49", "\u0e01\u0e32"):
        for g, o in ((f"{x}.5", f"{x}\u00b75"), (f"{x}\u00b75", f"{x}.5")):
            with witness_check(locals()):
                assert not chain.match(
                    chain.tokens_of_gold(g), chain.tokens_of_output(f"<p>{o}</p>"), "Words", 0
                )


# --- Mixed numbers & cell offset ordering


def _spaced_sign_blank(cells):
    return any(
        a.sym in "-+±" and a.glue and b.kind == "s" and not b.free and c.kind == "n"
        for a, b, c in zip(cells, cells[1:], cells[2:], strict=False)
    )


_MIXED_TEXTS = ["− 5 1½", "a = − 5, 1½", "(− 5) 1½"]


@pytest.mark.parametrize("text", _MIXED_TEXTS)
@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("gold", [True, False])
def test_the_mixed_seam_is_protected_where_it_is_after_the_sign_blank_is_inserted(text, point, gold):
    cs = chain.cells(reader.tokenize(text), point, gold=gold)
    assert _spaced_sign_blank(cs)
    seam = next(x for x, c in enumerate(cs) if c.sym == " " and c.kind == "n")
    assert cs[seam - 1].kind == "n" and cs[seam + 1].kind == "n"
    assert cs[seam - 1].end and cs[seam + 1].start


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("gold", [True, False])
def test_no_window_starts_at_the_digit_after_a_formulas_sign_when_a_spaced_sign_came_before(point, gold):
    cs = chain.cells(reader.tokenize("\u2212 5 x ^-2"), point, gold=gold)
    assert _spaced_sign_blank(cs)
    assert cs[-1].sym == "2" and not cs[-1].start and cs[-2].sym == "-"


@pytest.mark.parametrize("text", _MIXED_TEXTS)
def test_the_whole_mixed_number_is_found_and_so_is_its_fraction(text):
    def run_p(g, h):
        t = gold_tests.test(
            "p",
            {
                "id": "x",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": g, "max_diffs": 0}},
                "settings": {},
            },
        )
        return compare.score({"html": h}, [t])[0].result == "pass"

    assert run_p(text, f"<p>{text}</p>")
    assert run_p("1½", f"<p>{text}</p>")
    assert run_p("½", f"<p>{text}</p>")


# --- Decimal numeral system invariance (A5)


def _numeral_verdicts(prefix: str, digit: str, exact: bool) -> list[bool]:
    forms = [
        f"{prefix}$^{digit}$",
        f"{prefix}<sup>{digit}</sup>",
        f"{prefix}$_{digit}$",
        f"{prefix}<sub>{digit}</sub>",
        f"{prefix}{digit}",
    ]
    return [
        text_claims.present(
            schema.Present(schema.Text(gold, 0, exact_case=exact)), views.html(f"<p>{page}</p>")
        )[0]
        for gold in forms
        for page in forms
    ]


@settings(deadline=None)
@given(
    prefix=st.sampled_from(["a*", "a]", "a^", "a-", "a."]),
    exact=st.booleans(),
    digit=st.sampled_from(["١", "১", "१", "１"]),
)
@example(prefix="a*", exact=False, digit="١")
def test_punctuation_and_script_forms_follow_the_same_numeral_law(prefix, exact, digit):
    """The 5x5 script-form verdict matrix for non-ASCII numerals equals ASCII `"1"` (A5)."""
    assert _numeral_verdicts(prefix, digit, exact) == _numeral_verdicts(prefix, "1", exact)


def _trans_digits(text: str, script: str) -> str:
    return text.translate(str.maketrans("0123456789", DIGIT_SCRIPTS[script]))


@given(
    num=st.integers(min_value=10, max_value=99999),
    script=st.sampled_from(list(DIGIT_SCRIPTS)),
    match=st.booleans(),
)
@settings(max_examples=80, deadline=None)
def test_window_existence_is_invariant_across_digit_scripts(num: int, script: str, match: bool):
    """Window existence gives the same verdict across decimal digit scripts and agrees cross-script (A5)."""
    page_num = num if match else num + 1
    ascii_gold = chain.tokens_of_gold(f"Invoice {num}")
    ascii_out = chain.tokens_of_output(f"<p>Invoice {page_num}</p>")
    script_gold = chain.tokens_of_gold(f"Invoice {_trans_digits(str(num), script)}")
    script_out = chain.tokens_of_output(f"<p>Invoice {_trans_digits(str(page_num), script)}</p>")
    ascii_got = bool(chain.windows(ascii_gold, ascii_out, chain.WORDS, 0, first=True))
    script_got = bool(chain.windows(script_gold, script_out, chain.WORDS, 0, first=True))
    assert script_got is ascii_got
    assert script_got is match
    # Cross-script (ASCII claim vs non-ASCII page) also agrees with collect_windows.
    cross_fast = bool(chain.windows(ascii_gold, script_out, chain.WORDS, 0, first=True))
    cross_ref = bool(collect_windows_reference(ascii_gold, script_out, chain.WORDS, 0, first=True))
    assert cross_fast is cross_ref
